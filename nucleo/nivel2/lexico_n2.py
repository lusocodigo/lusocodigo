"""Analisador léxico com indentação significativa e rigor ortográfico para o Nível 2."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import Enum

from nucleo.erros import ErroLexico

_CARACTERES_ALFABETO_PT = (
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "áàâãéêíóôõúç"
    "ÁÀÂÃÉÊÍÓÔÕÚÇ"
)

PALAVRAS_CHAVE_N2: frozenset[str] = frozenset(
    {
        "FUNÇÃO",
        "EXTERNO",
        "DEVOLVER",
        "SE",
        "SE_NÃO_SE",
        "SE_NÃO",
        "ENQUANTO",
        "PARA_CADA",
        "QUEBRAR",
        "CONTINUAR",
        "EM",
        "E",
        "OU",
        "NÃO",
        "IMPORTAR",
        "ALOCAR_MEMÓRIA",
        "LIBERTAR_MEMÓRIA",
        "MONTADOR_INÍCIO",
        "MONTADOR_FIM",
        "INTEIRO_8",
        "INTEIRO_16",
        "INTEIRO_32",
        "INTEIRO_64",
        "DECIMAL",
        "PONTEIRO",
        "CARACTERE",
        "BOOLEANO",
        "VERDADEIRO",
        "FALSO",
        "VAZIO",
    }
)


def _remover_diacriticos(texto: str) -> str:
    normalizado = unicodedata.normalize("NFD", texto)
    return "".join(ch for ch in normalizado if unicodedata.category(ch) != "Mn")


_MAPA_SUGESTOES: dict[str, str] = {
    _remover_diacriticos(palavra).upper(): palavra
    for palavra in PALAVRAS_CHAVE_N2
    if _remover_diacriticos(palavra) != palavra
}


class TipoTokenN2(Enum):
    """Tipos de tokens do Nível 2."""

    PALAVRA_CHAVE = "PALAVRA_CHAVE"
    IDENTIFICADOR = "IDENTIFICADOR"
    INTEIRO = "INTEIRO"
    DECIMAL = "DECIMAL"
    CARACTERE = "CARACTERE"
    BLOCO_MAQUINA = "BLOCO_MAQUINA"
    OPERADOR = "OPERADOR"
    SETA = "SETA"
    INTERVALO = "INTERVALO"
    ABRE_PARENTESE = "ABRE_PARENTESE"
    FECHA_PARENTESE = "FECHA_PARENTESE"
    ABRE_COLCHETE = "ABRE_COLCHETE"
    FECHA_COLCHETE = "FECHA_COLCHETE"
    VIRGULA = "VIRGULA"
    DOIS_PONTOS = "DOIS_PONTOS"
    NOVA_LINHA = "NOVA_LINHA"
    INDENTAR = "INDENTAR"
    DESINDENTAR = "DESINDENTAR"
    FIM_FICHEIRO = "FIM_FICHEIRO"


@dataclass(frozen=True)
class TokenN2:
    """Token léxico do Nível 2."""

    tipo: TipoTokenN2
    texto: str
    linha: int
    coluna: int
    extra: str | None = None


_PADRAO_CABECALHO_MONTADOR = re.compile(
    r'^(MONTADOR_IN[ÍI]CIO)(?:\s*\((.*)\))?\s*:?$'
)


def _analisar_cabecalho_montador(
    conteudo: str,
    num_linha: int,
    coluna: int,
) -> tuple[bool, str | None]:
    m = _PADRAO_CABECALHO_MONTADOR.fullmatch(conteudo.strip())
    if m is None:
        return False, None
    palavra = m.group(1)
    if palavra != "MONTADOR_INÍCIO":
        raise ErroLexico(
            f"Palavra reservada '{palavra}' escrita sem rigor ortográfico. "
            "Use exatamente 'MONTADOR_INÍCIO'.",
            linha=num_linha,
            coluna=coluna,
        )
    arg = m.group(2)
    if arg is None:
        return True, None
    arg_limpo = arg.strip()
    if len(arg_limpo) < 3 or not (arg_limpo.startswith('"') and arg_limpo.endswith('"')):
        raise ErroLexico(
            "O alvo de MONTADOR_INÍCIO(\"arquitetura\") deve ser uma cadeia entre aspas.",
            linha=num_linha,
            coluna=coluna,
        )
    alvo = arg_limpo[1:-1].strip()
    if not alvo:
        raise ErroLexico(
            "O alvo de MONTADOR_INÍCIO(\"arquitetura\") não pode estar vazio.",
            linha=num_linha,
            coluna=coluna,
        )
    return True, alvo


def _eh_inicio_id(ch: str) -> bool:
    return ch in _CARACTERES_ALFABETO_PT or ch == "_"


def _eh_cont_id(ch: str) -> bool:
    return _eh_inicio_id(ch) or ("0" <= ch <= "9")


def _validar_palavra_ou_sugerir(texto: str, linha: int, coluna: int) -> None:
    if texto in PALAVRAS_CHAVE_N2:
        return
    if texto != texto.upper():
        return
    chave = _remover_diacriticos(texto).upper()
    if chave in _MAPA_SUGESTOES:
        sugestao = _MAPA_SUGESTOES[chave]
        raise ErroLexico(
            f"Palavra reservada '{texto}' escrita sem rigor ortográfico. "
            f"Use exatamente '{sugestao}'.",
            linha=linha,
            coluna=coluna,
        )


def _expandir_indentacao_tabs(linha_texto: str) -> str:
    sem_cr = linha_texto.rstrip("\r")
    i = 0
    comp = len(sem_cr)
    while i < comp and sem_cr[i] in {" ", "\t"}:
        i += 1
    return sem_cr[:i].replace("\t", "    ") + sem_cr[i:]


def _linha_vazia_ou_comentario(linha_texto: str) -> bool:
    s = linha_texto.lstrip(" ")
    return s == "" or s.startswith(";") or s.startswith("//") or s.startswith("#")


def analisar_lexico_nivel2(codigo_fonte: str) -> list[TokenN2]:
    """Analisa código Nível 2 com pilha de indentação e captura de blocos de máquina."""
    linhas = codigo_fonte.splitlines()
    tokens: list[TokenN2] = []
    pilha_indentacao: list[int] = [0]

    idx_linha = 0
    total_linhas = len(linhas)

    while idx_linha < total_linhas:
        bruta = _expandir_indentacao_tabs(linhas[idx_linha])
        num_linha = idx_linha + 1

        if _linha_vazia_ou_comentario(bruta):
            idx_linha += 1
            continue

        indent = len(bruta) - len(bruta.lstrip(" "))
        conteudo = bruta[indent:]

        if indent > pilha_indentacao[-1]:
            pilha_indentacao.append(indent)
            tokens.append(TokenN2(TipoTokenN2.INDENTAR, "", num_linha, 1))
        elif indent < pilha_indentacao[-1]:
            while pilha_indentacao and indent < pilha_indentacao[-1]:
                pilha_indentacao.pop()
                tokens.append(TokenN2(TipoTokenN2.DESINDENTAR, "", num_linha, 1))
            if not pilha_indentacao or pilha_indentacao[-1] != indent:
                raise ErroLexico(
                    "Indentação inconsistente.",
                    linha=num_linha,
                    coluna=1,
                )

        # Captura especial de bloco MONTADOR_INÍCIO[(alvo)] ... MONTADOR_FIM
        eh_montador, arquitetura_alvo = _analisar_cabecalho_montador(
            conteudo, num_linha, indent + 1
        )
        if eh_montador:
            linha_inicio = num_linha
            linhas_maquina: list[str] = []
            idx_linha += 1
            encontrou_fim = False
            while idx_linha < total_linhas:
                linha_m = linhas[idx_linha].rstrip("\r")
                if linha_m.strip() == "MONTADOR_FIM":
                    encontrou_fim = True
                    idx_linha += 1
                    break
                linhas_maquina.append(linha_m)
                idx_linha += 1
            if not encontrou_fim:
                raise ErroLexico(
                    "Bloco 'MONTADOR_INÍCIO' sem 'MONTADOR_FIM' correspondente.",
                    linha=linha_inicio,
                    coluna=indent + 1,
                )
            tokens.append(
                TokenN2(
                    TipoTokenN2.BLOCO_MAQUINA,
                    "\n".join(linhas_maquina),
                    linha_inicio,
                    indent + 1,
                    extra=arquitetura_alvo,
                )
            )
            tokens.append(TokenN2(TipoTokenN2.NOVA_LINHA, "\n", linha_inicio, indent + 1))
            continue

        # Tokenização da linha atual
        pos = 0
        comp = len(conteudo)
        tokens_inicio_linha = len(tokens)
        while pos < comp:
            ch = conteudo[pos]
            col = indent + pos + 1

            if ch in {" ", "\t"}:
                pos += 1
                continue

            if ch == ";":
                if len(tokens) > tokens_inicio_linha and conteudo[pos + 1 :].strip(" \t") == "":
                    raise ErroLexico(
                        "Delimitador ';' estilo C não é permitido em LusoCódigo.",
                        linha=num_linha,
                        coluna=col,
                    )
                break
            if ch == "#" or (ch == "/" and pos + 1 < comp and conteudo[pos + 1] == "/"):
                break

            dois = conteudo[pos : pos + 2]
            if dois == "->":
                tokens.append(TokenN2(TipoTokenN2.SETA, "->", num_linha, col))
                pos += 2
                continue
            if dois == "..":
                tokens.append(TokenN2(TipoTokenN2.INTERVALO, "..", num_linha, col))
                pos += 2
                continue
            if dois in {"==", "!=", "<=", ">=", "<<", ">>"}:
                tokens.append(TokenN2(TipoTokenN2.OPERADOR, dois, num_linha, col))
                pos += 2
                continue

            if ch in {"+", "-", "*", "/", "%", "<", ">", "=", "&", "|", "^", "~"}:
                tokens.append(TokenN2(TipoTokenN2.OPERADOR, ch, num_linha, col))
                pos += 1
                continue

            simples = {
                "(": TipoTokenN2.ABRE_PARENTESE,
                ")": TipoTokenN2.FECHA_PARENTESE,
                "[": TipoTokenN2.ABRE_COLCHETE,
                "]": TipoTokenN2.FECHA_COLCHETE,
                ",": TipoTokenN2.VIRGULA,
                ":": TipoTokenN2.DOIS_PONTOS,
            }
            if ch in simples:
                tokens.append(TokenN2(simples[ch], ch, num_linha, col))
                pos += 1
                continue

            if ch == "'":
                pos += 1
                if pos >= comp:
                    raise ErroLexico("Literal de caractere não terminado.", linha=num_linha, coluna=col)
                if conteudo[pos] == "\\":
                    pos += 1
                    if pos >= comp:
                        raise ErroLexico("Sequência de escape incompleta.", linha=num_linha, coluna=col)
                    escapes = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\", "'": "'"}
                    if conteudo[pos] not in escapes:
                        raise ErroLexico(
                            f"Sequência de escape desconhecida '\\{conteudo[pos]}'.",
                            linha=num_linha,
                            coluna=col,
                        )
                    valor_char = escapes[conteudo[pos]]
                    pos += 1
                else:
                    valor_char = conteudo[pos]
                    pos += 1
                if pos >= comp or conteudo[pos] != "'":
                    raise ErroLexico("Esperado \"'\" a fechar literal de caractere.", linha=num_linha, coluna=col)
                pos += 1
                tokens.append(TokenN2(TipoTokenN2.CARACTERE, valor_char, num_linha, col))
                continue

            if "0" <= ch <= "9":
                inicio = pos
                if ch == "0" and pos + 1 < comp and conteudo[pos + 1] in {"x", "X", "b", "B"}:
                    pref = conteudo[pos + 1].lower()
                    pos += 2
                    digs = "0123456789abcdefABCDEF" if pref == "x" else "01"
                    contagem_digs = 0
                    while pos < comp and (conteudo[pos] in digs or conteudo[pos] == "_"):
                        if conteudo[pos] != "_":
                            contagem_digs += 1
                        pos += 1
                    if contagem_digs == 0:
                        raise ErroLexico(
                            f"Literal numérico inválido '{conteudo[inicio:pos]}'.",
                            linha=num_linha,
                            coluna=col,
                        )
                    tokens.append(TokenN2(TipoTokenN2.INTEIRO, conteudo[inicio:pos], num_linha, col))
                    continue
                while pos < comp and ("0" <= conteudo[pos] <= "9" or conteudo[pos] == "_"):
                    pos += 1
                eh_decimal = False
                if (
                    pos + 1 < comp
                    and conteudo[pos] == "."
                    and conteudo[pos + 1] != "."
                    and ("0" <= conteudo[pos + 1] <= "9")
                ):
                    eh_decimal = True
                    pos += 1
                    while pos < comp and ("0" <= conteudo[pos] <= "9" or conteudo[pos] == "_"):
                        pos += 1
                if pos < comp and conteudo[pos] in {"e", "E"}:
                    exp_pos = pos + 1
                    if exp_pos < comp and conteudo[exp_pos] in {"+", "-"}:
                        exp_pos += 1
                    if exp_pos < comp and "0" <= conteudo[exp_pos] <= "9":
                        eh_decimal = True
                        pos = exp_pos
                        while pos < comp and ("0" <= conteudo[pos] <= "9" or conteudo[pos] == "_"):
                            pos += 1
                if eh_decimal:
                    tokens.append(TokenN2(TipoTokenN2.DECIMAL, conteudo[inicio:pos], num_linha, col))
                else:
                    tokens.append(TokenN2(TipoTokenN2.INTEIRO, conteudo[inicio:pos], num_linha, col))
                continue

            if _eh_inicio_id(ch):
                inicio = pos
                while pos < comp and _eh_cont_id(conteudo[pos]):
                    pos += 1
                palavra = conteudo[inicio:pos]
                _validar_palavra_ou_sugerir(palavra, num_linha, col)
                tipo_tok = (
                    TipoTokenN2.PALAVRA_CHAVE if palavra in PALAVRAS_CHAVE_N2 else TipoTokenN2.IDENTIFICADOR
                )
                tokens.append(TokenN2(tipo_tok, palavra, num_linha, col))
                continue

            raise ErroLexico(f"Caractere inesperado '{ch}'.", linha=num_linha, coluna=col)

        tokens.append(TokenN2(TipoTokenN2.NOVA_LINHA, "\n", num_linha, indent + comp + 1))
        idx_linha += 1

    while len(pilha_indentacao) > 1:
        pilha_indentacao.pop()
        tokens.append(TokenN2(TipoTokenN2.DESINDENTAR, "", total_linhas + 1, 1))

    tokens.append(TokenN2(TipoTokenN2.FIM_FICHEIRO, "", total_linhas + 1, 1))
    return tokens
