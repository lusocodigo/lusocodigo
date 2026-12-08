"""Analisador léxico estrito para a linguagem LusoCódigo (.luso)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from nucleo.erros import ErroLexico

_CARACTERES_ALFABETO_PT = (
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "áàâãéêíóôõúç"
    "ÁÀÂÃÉÊÍÓÔÕÚÇ"
)


class TipoToken(Enum):
    """Tipos de tokens produzidos pelo analisador léxico do Nível 1."""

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
    """Unidade léxica com texto original e posição exata no código-fonte."""

    tipo: TipoToken
    texto: str
    linha: int
    coluna: int


def _eh_inicio_identificador(caractere: str) -> bool:
    return caractere in _CARACTERES_ALFABETO_PT or caractere == "_"


def _eh_continuacao_identificador(caractere: str) -> bool:
    return _eh_inicio_identificador(caractere) or ("0" <= caractere <= "9")


def _ler_numero(codigo: str, indice: int, linha: int, coluna: int) -> tuple[str, int]:
    tamanho = len(codigo)
    inicio = indice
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
    """Converte o texto fonte em uma lista de tokens com rigor ortográfico."""
    tokens: list[Token] = []
    indice = 0
    tamanho = len(codigo_fonte)
    linha = 1
    coluna = 1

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

        if caractere in {" ", "\t", "\r"}:
            indice += 1
            coluna += 1
            continue

        if caractere == "\n":
            tokens.append(Token(TipoToken.NOVA_LINHA, "\n", linha, coluna))
            indice += 1
            linha += 1
            coluna = 1
            continue

        if caractere == ";":
            while indice < tamanho and codigo_fonte[indice] != "\n":
                indice += 1
            continue

        if caractere == "/" and indice + 1 < tamanho and codigo_fonte[indice + 1] == "/":
            while indice < tamanho and codigo_fonte[indice] != "\n":
                indice += 1
            continue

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

    tokens.append(Token(TipoToken.FIM_FICHEIRO, "", linha, coluna))
    return tokens
