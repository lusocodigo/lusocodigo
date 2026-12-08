"""Utilitários de protocolo JSON-RPC, posições UTF-16 e extração de símbolos LSP."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import unquote, urlparse

from ferramentas.dicionario_ortografico import DiagnosticoLuso

_CARACTERES_ID = frozenset(
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "áàâãéêíóôõúç"
    "ÁÀÂÃÉÊÍÓÔÕÚÇ"
    "0123456789_"
)

_MAPA_COMPLETION_KIND: dict[str, int] = {
    "palavra_chave": 14,  # Keyword
    "tipo": 25,           # TypeParameter
    "funcao_padrao": 3,   # Function
    "instrucao": 3,       # Function
    "registo": 6,         # Variable
}


def ler_mensagem_lsp(entrada: BinaryIO) -> dict[str, Any] | None:
    """Lê uma mensagem JSON-RPC com cabeçalho Content-Length em bytes UTF-8."""
    content_length: int | None = None
    erro_cabecalho: ValueError | None = None
    while True:
        linha_bytes = entrada.readline()
        if not linha_bytes:
            return None
        linha = linha_bytes.decode("ascii", errors="replace").strip()
        if linha == "":
            break
        if linha.lower().startswith("content-length:"):
            try:
                content_length = int(linha.split(":", 1)[1].strip())
            except ValueError as erro:
                erro_cabecalho = erro

    if erro_cabecalho is not None:
        raise erro_cabecalho
    if content_length is None or content_length <= 0:
        return None

    corpo = entrada.read(content_length)
    if len(corpo) < content_length:
        return None
    dados: dict[str, Any] = json.loads(corpo.decode("utf-8"))
    return dados


def escrever_mensagem_lsp(saida: BinaryIO, mensagem: dict[str, Any]) -> None:
    """Escreve uma mensagem JSON-RPC com Content-Length calculado em bytes UTF-8."""
    corpo = json.dumps(mensagem, ensure_ascii=False).encode("utf-8")
    cabecalho = f"Content-Length: {len(corpo)}\r\n\r\n".encode("ascii")
    saida.write(cabecalho)
    saida.write(corpo)
    saida.flush()


def _col_py_para_utf16(linha_txt: str, col_py: int) -> int:
    c = max(0, min(col_py, len(linha_txt)))
    return len(linha_txt[:c].encode("utf-16-le")) // 2


def _col_utf16_para_py(linha_txt: str, col_u16: int) -> int:
    if col_u16 <= 0:
        return 0
    acum = 0
    for idx, ch in enumerate(linha_txt):
        if acum >= col_u16:
            return idx
        acum += 2 if ord(ch) > 0xFFFF else 1
    return len(linha_txt)


def _diagnostico_para_lsp(diag: DiagnosticoLuso, linhas_doc: list[str] | None = None) -> dict[str, Any]:
    linha_txt = linhas_doc[diag.linha] if (linhas_doc and 0 <= diag.linha < len(linhas_doc)) else ""
    c_ini = _col_py_para_utf16(linha_txt, diag.col_inicio) if linha_txt else diag.col_inicio
    c_fim = _col_py_para_utf16(linha_txt, diag.col_fim) if linha_txt else diag.col_fim
    return {
        "range": {
            "start": {"line": diag.linha, "character": c_ini},
            "end": {"line": diag.linha, "character": c_fim},
        },
        "severity": diag.severidade,
        "code": diag.codigo,
        "source": "lusocodigo-lsp",
        "message": diag.mensagem,
    }


def _extrair_palavra_em_posicao(
    texto: str,
    linha: int,
    caractere_utf16: int,
) -> tuple[str, int, int]:
    """Devolve (palavra, col_inicio_utf16, col_fim_utf16) na posição dada."""
    linhas = texto.splitlines()
    if linha < 0 or linha >= len(linhas):
        return "", caractere_utf16, caractere_utf16
    conteudo = linhas[linha]
    pos = _col_utf16_para_py(conteudo, caractere_utf16)
    ini = pos
    while ini > 0 and conteudo[ini - 1] in _CARACTERES_ID:
        ini -= 1
    fim = pos
    while fim < len(conteudo) and conteudo[fim] in _CARACTERES_ID:
        fim += 1
    return conteudo[ini:fim], _col_py_para_utf16(conteudo, ini), _col_py_para_utf16(conteudo, fim)


def _intervalos_sobrepoem(a_ini: tuple[int, int], a_fim: tuple[int, int], b_ini: tuple[int, int], b_fim: tuple[int, int]) -> bool:
    return not (a_fim < b_ini or b_fim < a_ini)


def _diretorio_de_uri(uri: str) -> Path | None:
    if not uri.startswith("file://"):
        return None
    parsed = urlparse(uri)
    caminho_str = unquote(parsed.path)
    if len(caminho_str) >= 3 and caminho_str[0] == "/" and caminho_str[2] == ":":
        caminho_str = caminho_str[1:]
    try:
        return Path(caminho_str).parent
    except OSError:
        return None


_PADRAO_FUNCAO_LSP = re.compile(
    r"^\s*(?:EXTERNO\s+)?FUNÇÃO\s+([A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç_][A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç0-9_]*)\b"
)
_PADRAO_ESTRUTURA_LSP = re.compile(r"^\s*ESTRUTURA\s+([A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç_][A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç0-9_]*)\b")
_PADRAO_ETIQUETA_LSP = re.compile(r"^\s*([A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç_][A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç0-9_]*)\s*:")
_PALAVRAS_CABECALHO = frozenset({"SE", "SE_NÃO", "SE_NÃO_SE", "ENQUANTO", "PARA_CADA", "MONTADOR_INÍCIO"})
_PADRAO_MNEMONICA_LSP = re.compile(r"^\s*([A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç_][A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç0-9_]*)\b")
_DIRETIVAS_MONTAGEM_LSP: tuple[str, ...] = ("ORIGEM", "BYTES", "PALAVRAS")
_PALAVRAS_SECCAO_DADOS = frozenset(
    {
        "SECCAO",
        "DADOS",
        "CODIGO",
        "TEXTO",
        "GLOBAL",
        "EXTERNO",
        "ORIGEM",
        "BYTE",
        "PALAVRA",
        "PALAVRAS",
        "DUPLA",
        "QUADRUPLA",
        "ALINHAR",
        "RESERVAR",
        "BYTES",
    }
)


def _extrair_simbolos_documento(texto: str) -> list[tuple[str, int, int, int, int]]:
    """Devolve (nome, symbol_kind, linha, col_ini, col_fim) para funções, estruturas e etiquetas."""
    simbolos: list[tuple[str, int, int, int, int]] = []
    em_estrutura = False
    indent_estrutura = 0
    for idx_linha, linha in enumerate(texto.splitlines()):
        if not linha.strip():
            continue
        indent = len(linha) - len(linha.lstrip(" \t"))
        if em_estrutura and indent <= indent_estrutura:
            em_estrutura = False

        m_fn = _PADRAO_FUNCAO_LSP.match(linha)
        if m_fn:
            em_estrutura = False
            simbolos.append((m_fn.group(1), 12, idx_linha, m_fn.start(1), m_fn.end(1)))
            continue
        m_est = _PADRAO_ESTRUTURA_LSP.match(linha)
        if m_est:
            em_estrutura = True
            indent_estrutura = indent
            simbolos.append((m_est.group(1), 23, idx_linha, m_est.start(1), m_est.end(1)))
            continue
        if em_estrutura:
            continue
        m_etq = _PADRAO_ETIQUETA_LSP.match(linha)
        if m_etq and m_etq.group(1) not in _PALAVRAS_CABECALHO:
            simbolos.append((m_etq.group(1), 13, idx_linha, m_etq.start(1), m_etq.end(1)))
    return simbolos

