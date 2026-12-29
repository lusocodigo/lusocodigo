"""Analisador léxico com indentação significativa e rigor ortográfico para o Nível 2.

Na análise léxica por indentação, o texto-fonte é convertido numa sequência
linear de unidades léxicas, mantendo uma pilha com os níveis de
recuo de cada bloco para emitir marcações explícitas de abertura (`INDENTAR`)
e fecho (`DESINDENTAR`), à semelhança de linguagens estruturadas por recuo.
Também valida a grafia correta das palavras reservadas em Português e captura
literalmente os blocos de montagem embutidos.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import Enum

from lusocodigo.nucleo.erros import ErroLexico

_CARACTERES_ALFABETO_PT = (
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "áàâãéêíóôõúç"
    "ÁÀÂÃÉÊÍÓÔÕÚÇ"
)

PALAVRAS_CHAVE_N2: frozenset[str] = frozenset(
    {
        "função",
        "externo",
        "devolver",
        "devolve",
        "se",
        "se_não_se",
        "se_não",
        "enquanto",
        "para_cada",
        "de",
        "até",
        "quebrar",
        "continuar",
        "em",
        "e",
        "ou",
        "não",
        "igual",
        "diferente",
        "menor_que",
        "maior_que",
        "menor_ou_igual",
        "maior_ou_igual",
        "resto",
        "e_bit",
        "ou_bit",
        "ou_exclusivo_bit",
        "inverter_bits",
        "deslocar_esquerda",
        "deslocar_direita",
        "importar",
        "alocar_memória",
        "libertar_memória",
        "montador_início",
        "montador_fim",
        "inteiro_8",
        "inteiro_16",
        "inteiro_32",
        "inteiro_64",
        "decimal",
        "ponteiro",
        "caractere",
        "booleano",
        "verdadeiro",
        "falso",
        "vazio",
    }
)


def _remover_diacriticos(texto: str) -> str:
    """Remove acentos e cedilhas para detetar palavras reservadas mal grafadas."""
    normalizado = unicodedata.normalize("NFD", texto)
    return "".join(ch for ch in normalizado if unicodedata.category(ch) != "Mn")


# Mapa auxiliar: forma sem acentos em minúsculas -> palavra reservada oficial
_MAPA_SUGESTOES: dict[str, str] = {
    _remover_diacriticos(palavra).lower(): palavra
    for palavra in PALAVRAS_CHAVE_N2
    if _remover_diacriticos(palavra) != palavra
}


class TipoTokenN2(Enum):
    """Tipos de unidades léxicas do Nível 2."""

    PALAVRA_CHAVE = "PALAVRA_CHAVE"
    IDENTIFICADOR = "IDENTIFICADOR"
    INTEIRO = "INTEIRO"
    DECIMAL = "DECIMAL"
    CARACTERE = "CARACTERE"
    BLOCO_MAQUINA = "BLOCO_MAQUINA"
    OPERADOR = "OPERADOR"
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
    """Unidade léxica produzida pelo analisador léxico do Nível 2."""

    tipo: TipoTokenN2
    texto: str
    linha: int
    coluna: int
    extra: str | None = None


_PADRAO_CABECALHO_MONTADOR = re.compile(
    r'^(montador_in[íi]cio)(?:\s+(\(.*\)|[A-Za-z0-9_]+))?\s*:?$'
)


def _analisar_cabecalho_montador(
    conteudo: str,
    num_linha: int,
    coluna: int,
) -> tuple[bool, str | None]:
    """Reconhece o cabeçalho `montador_início [arquitetura]:` e extrai o alvo."""
    limpo = conteudo.strip()
    if re.match(r'^montador_in[íi]cio\s*\(', limpo):
        raise ErroLexico(
            "Sintaxe com parênteses em 'montador_início' não é permitida; "
            "use 'montador_início x86_64:' ou 'montador_início:'.",
            linha=num_linha,
            coluna=coluna,
        )
    m = _PADRAO_CABECALHO_MONTADOR.fullmatch(limpo)
    if m is None:
        return False, None
    palavra = m.group(1)
    if palavra != "montador_início":
        raise ErroLexico(
            f"Palavra reservada '{palavra}' escrita sem rigor ortográfico. "
            "Use exatamente 'montador_início'.",
            linha=num_linha,
            coluna=coluna,
        )
    arg = m.group(2)
    if arg is None:
        return True, None
    alvo = arg.strip()
    if not alvo:
        return True, None
    return True, alvo


def _eh_inicio_id(ch: str) -> bool:
    return ch in _CARACTERES_ALFABETO_PT or ch == "_"


def _eh_cont_id(ch: str) -> bool:
    return _eh_inicio_id(ch) or ("0" <= ch <= "9")


def _validar_palavra_ou_sugerir(texto: str, linha: int, coluna: int) -> None:
    """Exige rigor ortográfico nas palavras reservadas escritas em minúsculas."""
    if texto in PALAVRAS_CHAVE_N2:
        return
    if texto != texto.lower():
        return
    chave = _remover_diacriticos(texto).lower()
    if chave in _MAPA_SUGESTOES:
        sugestao = _MAPA_SUGESTOES[chave]
        raise ErroLexico(
            f"Palavra reservada '{texto}' escrita sem rigor ortográfico. "
            f"Use exatamente '{sugestao}'.",
            linha=linha,
            coluna=coluna,
        )


def _expandir_indentacao_tabs(linha_texto: str) -> str:
    """Converte tabulações iniciais em 4 espaços para uniformizar a medição de recuo."""
    sem_cr = linha_texto.rstrip("\r")
    i = 0
    comp = len(sem_cr)
    while i < comp and sem_cr[i] in {" ", "\t"}:
        i += 1
    return sem_cr[:i].replace("\t", "    ") + sem_cr[i:]


def _linha_vazia_ou_comentario(linha_texto: str) -> bool:
    s = linha_texto.lstrip(" ")
    return s == "" or s.startswith(";")


def analisar_lexico_nivel2(codigo_fonte: str) -> list[TokenN2]:
    """Analisa código do Nível 2 com pilha de indentação e captura de blocos de máquina.

    A pilha `pilha_indentacao` guarda os recuos ativos (iniciando em `[0]`):
    - quando o recuo da linha aumenta, empilha o novo nível e emite `INDENTAR`;
    - quando diminui, desempilha níveis e emite um `DESINDENTAR` por cada bloco fechado;
    - no fim do ficheiro, fecha todos os blocos ainda abertos na pilha.
    """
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

        # Captura literal do bloco `montador_início [alvo]: ... montador_fim`
        # sem segmentar as instruções do Nível 1 no seu interior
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
                if linha_m.strip() == "montador_fim":
                    encontrou_fim = True
                    idx_linha += 1
                    break
                linhas_maquina.append(linha_m)
                idx_linha += 1
            if not encontrou_fim:
                raise ErroLexico(
                    "Bloco 'montador_início' sem 'montador_fim' correspondente.",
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

        # Conversão do conteúdo da linha atual em unidades léxicas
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
                marcador = "#" if ch == "#" else "//"
                raise ErroLexico(
                    f"Marcador de comentário '{marcador}' não é permitido; use ';' para comentários.",
                    linha=num_linha,
                    coluna=col,
                )

            dois = conteudo[pos : pos + 2]
            _mensagens_dois = {
                "->": "Símbolo '->' não é permitido; use 'devolve'.",
                "..": "Operador '..' não é permitido; use 'de <início> até <fim>'.",
                "==": "Operador '==' não é permitido; use 'igual'.",
                "!=": "Operador '!=' não é permitido; use 'diferente'.",
                "<=": "Operador '<=' não é permitido; use 'menor_ou_igual'.",
                ">=": "Operador '>=' não é permitido; use 'maior_ou_igual'.",
                "<<": "Operador '<<' não é permitido; use 'deslocar_esquerda'.",
                ">>": "Operador '>>' não é permitido; use 'deslocar_direita'.",
            }
            if dois in _mensagens_dois:
                raise ErroLexico(_mensagens_dois[dois], linha=num_linha, coluna=col)

            _mensagens_um = {
                "<": "Operador '<' não é permitido; use 'menor_que'.",
                ">": "Operador '>' não é permitido; use 'maior_que'.",
                "%": "Operador '%' não é permitido; use 'resto'.",
                "&": "Operador '&' não é permitido; use 'e_bit'.",
                "|": "Operador '|' não é permitido; use 'ou_bit'.",
                "^": "Operador '^' não é permitido; use 'ou_exclusivo_bit'.",
                "~": "Operador '~' não é permitido; use 'inverter_bits'.",
            }
            if ch in _mensagens_um:
                raise ErroLexico(_mensagens_um[ch], linha=num_linha, coluna=col)

            if ch in {"+", "-", "*", "/", "="}:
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
                # Garante que '1..10' aciona o diagnóstico explícito do operador inválido '..' em vez de ser lido como número decimal.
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
