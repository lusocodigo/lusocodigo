"""Analisador léxico estrito para a linguagem LusoCódigo (.luso).

A análise léxica é a primeira etapa de um compilador: transforma uma sequência
contínua de caracteres (o texto do programa) numa lista estruturada de unidades
léxicas, como identificadores, números inteiros, literais de texto e
pontuação, descartando espaços e comentários enquanto guarda a linha e a coluna
exatas para diagnósticos precisos.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from lusocodigo.nucleo.erros import ErroLexico

# Conjunto exaustivo de letras permitidas em identificadores, exigindo acentuação
# portuguesa correta desde a fase léxica.
_CARACTERES_ALFABETO_PT = (
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "áàâãéêíóôõúç"
    "ÁÀÂÃÉÊÍÓÔÕÚÇ"
)


class TipoToken(Enum):
    """Tipos de unidades léxicas produzidos pelo analisador léxico do Nível 1."""

    IDENTIFICADOR = "IDENTIFICADOR"
    INTEIRO = "INTEIRO"
    TEXTO = "TEXTO"
    VIRGULA = "VIRGULA"
    DOIS_PONTOS = "DOIS_PONTOS"
    ABRE_COLCHETE = "ABRE_COLCHETE"
    FECHA_COLCHETE = "FECHA_COLCHETE"
    ABRE_PARENTESE = "ABRE_PARENTESE"
    FECHA_PARENTESE = "FECHA_PARENTESE"
    MAIS = "MAIS"
    MENOS = "MENOS"
    ASTERISCO = "ASTERISCO"
    NOVA_LINHA = "NOVA_LINHA"
    FIM_FICHEIRO = "FIM_FICHEIRO"


@dataclass(frozen=True)
class Token:
    """Unidade léxica com o texto original e a posição exata no código-fonte."""

    tipo: TipoToken
    texto: str
    linha: int
    coluna: int


def _eh_inicio_identificador(caractere: str) -> bool:
    """Verifica se o caractere pode iniciar um identificador (letra portuguesa ou '_')."""
    return caractere in _CARACTERES_ALFABETO_PT or caractere == "_"


def _eh_continuacao_identificador(caractere: str) -> bool:
    """Verifica se o caractere pode continuar um identificador (inclui dígitos decimais)."""
    return _eh_inicio_identificador(caractere) or ("0" <= caractere <= "9")


def _ler_numero(codigo: str, indice: int, linha: int, coluna: int) -> tuple[str, int]:
    """Lê um literal numérico inteiro em base hexadecimal ('0x'), binária ('0b') ou decimal."""
    tamanho = len(codigo)
    inicio = indice
    # Trata prefixos de base explícita ('0x'/'0X' para hexadecimal, '0b'/'0B' para binário),
    # permitindo o uso de '_' como separador visual de dígitos.
    if codigo[indice] == "0" and indice + 1 < tamanho and codigo[indice + 1] in {"x", "X", "b", "B"}:
        prefixo = codigo[indice + 1].lower()
        indice += 2
        digitos_validos = "0123456789abcdefABCDEF" if prefixo == "x" else "01"
        contagem_digitos = 0
        while indice < tamanho and (codigo[indice] in digitos_validos or codigo[indice] == "_"):
            if codigo[indice] != "_":
                contagem_digitos += 1
            indice += 1
        if contagem_digitos == 0:
            raise ErroLexico(
                f"Literal numérico inválido '{codigo[inicio:indice]}'.",
                linha=linha,
                coluna=coluna,
            )
        if indice < tamanho and _eh_inicio_identificador(codigo[indice]):
            raise ErroLexico(
                f"Sufixo inválido no literal numérico '{codigo[inicio:indice + 1]}'.",
                linha=linha,
                coluna=coluna,
            )
        return codigo[inicio:indice], indice

    while indice < tamanho and ("0" <= codigo[indice] <= "9" or codigo[indice] == "_"):
        indice += 1
    if indice < tamanho and _eh_inicio_identificador(codigo[indice]):
        raise ErroLexico(
            f"Identificador ou literal numérico malformado '{codigo[inicio:indice + 1]}'.",
            linha=linha,
            coluna=coluna,
        )
    return codigo[inicio:indice], indice


def analisar_lexico(codigo_fonte: str) -> list[Token]:
    """Converte o código-fonte numa lista de unidades léxicas com rigor ortográfico."""
    tokens: list[Token] = []
    indice = 0
    tamanho = len(codigo_fonte)
    linha = 1
    coluna = 1

    # Mapeamento direto de pontuadores e operadores de um único caractere.
    simbolos_simples = {
        ",": TipoToken.VIRGULA,
        ":": TipoToken.DOIS_PONTOS,
        "[": TipoToken.ABRE_COLCHETE,
        "]": TipoToken.FECHA_COLCHETE,
        "(": TipoToken.ABRE_PARENTESE,
        ")": TipoToken.FECHA_PARENTESE,
        "+": TipoToken.MAIS,
        "-": TipoToken.MENOS,
        "*": TipoToken.ASTERISCO,
    }

    while indice < tamanho:
        caractere = codigo_fonte[indice]

        # Ignora espaços horizontais mantendo a contagem exata da coluna.
        if caractere in {" ", "\t", "\r"}:
            indice += 1
            coluna += 1
            continue

        # Preserva quebras de linha como unidades léxicas porque as instruções de
        # montagem são delimitadas pelo fim de linha.
        if caractere == "\n":
            tokens.append(Token(TipoToken.NOVA_LINHA, "\n", linha, coluna))
            indice += 1
            linha += 1
            coluna = 1
            continue

        # Comentário único em LusoCódigo (';') é ignorado até ao final da linha.
        if caractere == ";":
            while indice < tamanho and codigo_fonte[indice] != "\n":
                indice += 1
            continue

        if caractere == "#" or (caractere == "/" and indice + 1 < tamanho and codigo_fonte[indice + 1] == "/"):
            marcador = "#" if caractere == "#" else "//"
            raise ErroLexico(
                f"Marcador de comentário '{marcador}' não é permitido; use ';' para comentários.",
                linha=linha,
                coluna=coluna,
            )

        if caractere in simbolos_simples:
            tokens.append(Token(simbolos_simples[caractere], caractere, linha, coluna))
            indice += 1
            coluna += 1
            continue

        if "0" <= caractere <= "9":
            texto_num, novo_indice = _ler_numero(codigo_fonte, indice, linha, coluna)
            tokens.append(Token(TipoToken.INTEIRO, texto_num, linha, coluna))
            coluna += novo_indice - indice
            indice = novo_indice
            continue

        # Literais de texto delimitados por aspas duplas, com suporte para sequências
        # de escape controladas (\n, \r, \t, \0, \\, \").
        if caractere == '"':
            inicio_col = coluna
            indice += 1
            coluna += 1
            chars: list[str] = []
            fechou = False
            escapes = {"n": "\n", "r": "\r", "t": "\t", "0": "\0", "\\": "\\", '"': '"'}
            while indice < tamanho:
                c = codigo_fonte[indice]
                if c == '"':
                    fechou = True
                    indice += 1
                    coluna += 1
                    break
                if c == "\n":
                    break
                if c == "\\":
                    indice += 1
                    coluna += 1
                    if indice >= tamanho or codigo_fonte[indice] not in escapes:
                        raise ErroLexico(
                            "Sequência de escape inválida em literal de texto.",
                            linha=linha,
                            coluna=coluna,
                        )
                    chars.append(escapes[codigo_fonte[indice]])
                    indice += 1
                    coluna += 1
                    continue
                chars.append(c)
                indice += 1
                coluna += 1
            if not fechou:
                raise ErroLexico("Literal de texto não terminado.", linha=linha, coluna=inicio_col)
            tokens.append(Token(TipoToken.TEXTO, "".join(chars), linha, inicio_col))
            continue

        if _eh_inicio_identificador(caractere):
            inicio = indice
            while indice < tamanho and _eh_continuacao_identificador(codigo_fonte[indice]):
                indice += 1
            texto_id = codigo_fonte[inicio:indice]
            tokens.append(Token(TipoToken.IDENTIFICADOR, texto_id, linha, coluna))
            coluna += indice - inicio
            continue

        raise ErroLexico(
            f"Caractere inesperado '{caractere}'.",
            linha=linha,
            coluna=coluna,
        )

    # Marca sentinela de fim de ficheiro para simplificar a leitura à frente no analisador sintático.
    tokens.append(Token(TipoToken.FIM_FICHEIRO, "", linha, coluna))
    return tokens
