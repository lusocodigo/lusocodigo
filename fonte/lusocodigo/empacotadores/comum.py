"""Utilitários comuns partilhados pelos empacotadores de executáveis e objetos."""

from __future__ import annotations

from collections.abc import Iterable

from lusocodigo.nucleo.erros import ErroEmpacotamento
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario

# Prefixos de etiquetas internas geradas pelo compilador (fluxo de controlo, gestor de memória e arranque)
# que permanecem locais ao ficheiro objeto salvo indicação explícita em contrário.
PREFIXOS_LOCAIS_INTERNOS: tuple[str, ...] = (
    "__se_",
    "__senao_",
    "__fim_se_",
    "__enquanto_",
    "__para_",
    "__epilogo_",
    "__alocar_tam_ok",
    "__alocar_fl_",
    "__alocar_bump",
    "__alocar_slab",
    "__alocar_sem_",
    "__alocar_esgotado",
    "__libertar_check_",
    "__libertar_inserir",
    "__libertar_sem_",
    "__libertar_fim",
    "__libertar_slabs_",
    "__lit_texto_",
    "__bool_",
    "__e_",
    "__ou_",
    "__nao_",
    "__cmp_",
    "__cmpd_",
    "__arranque_",
)


def codificar_uleb128(valor: int) -> bytes:
    """Codifica um inteiro não negativo em representação inteira sem sinal de comprimento variável (ULEB128)."""
    if valor < 0:
        raise ErroEmpacotamento(f"Valor negativo inválido para ULEB128: {valor}.")
    saida = bytearray()
    atual = valor
    while True:
        octeto = atual & 0x7F
        atual >>= 7
        if atual:
            saida.append(octeto | 0x80)
        else:
            saida.append(octeto)
            break
    return bytes(saida)


def resolver_deslocamento_entrada(
    resultado: ResultadoBinario,
    ponto_entrada_simbolo: str | None,
) -> int:
    """Calcula e valida o deslocamento do símbolo inicial dentro do segmento de código."""
    if ponto_entrada_simbolo is None:
        return 0
    if ponto_entrada_simbolo not in resultado.simbolos:
        raise ErroEmpacotamento(
            f"Símbolo de ponto de entrada '{ponto_entrada_simbolo}' não encontrado."
        )
    deslocamento = resultado.simbolos[ponto_entrada_simbolo] - resultado.endereco_base
    if deslocamento < 0 or deslocamento >= len(resultado.codigo):
        raise ErroEmpacotamento(
            f"Deslocamento inválido ({deslocamento}) para '{ponto_entrada_simbolo}'."
        )
    return deslocamento


def alinhar(valor: int, alinhamento: int) -> int:
    """Arredonda um valor por excesso até ao múltiplo mais próximo de ``alinhamento``."""
    if alinhamento <= 0:
        raise ErroEmpacotamento(f"Alinhamento inválido: {alinhamento}.")
    resto = valor % alinhamento
    return valor if resto == 0 else valor + (alinhamento - resto)


def eh_simbolo_interno(nome: str) -> bool:
    """Indica se o símbolo corresponde a uma etiqueta interna gerada pelo compilador."""
    return nome.startswith(PREFIXOS_LOCAIS_INTERNOS)


def classificar_simbolos(
    resultado: ResultadoBinario,
    simbolos_globais: Iterable[str] | None = None,
) -> tuple[list[tuple[str, int]], list[tuple[str, int]], list[str]]:
    """Classifica os símbolos em locais, globais exportados e externos indefinidos.

    A ordenação garante que todos os símbolos locais precedam os globais na tabela
    de símbolos, conforme exigido pelas especificações dos formatos objeto.
    """
    ordenados = sorted(resultado.simbolos.items(), key=lambda kv: kv[1])
    if simbolos_globais is not None:
        globais_explicitos: set[str] | None = set(simbolos_globais)
    else:
        globais_explicitos = set(resultado.simbolos_globais) if resultado.simbolos_globais else None

    if globais_explicitos is not None:
        locais = [(n, a) for n, a in ordenados if n not in globais_explicitos]
        globais = [(n, a) for n, a in ordenados if n in globais_explicitos]
    else:
        locais = [(n, a) for n, a in ordenados if eh_simbolo_interno(n)]
        globais = [(n, a) for n, a in ordenados if not eh_simbolo_interno(n)]

    externos = [
        n for n in sorted(set(resultado.simbolos_externos))
        if n not in resultado.simbolos
    ]
    return locais, globais, externos
