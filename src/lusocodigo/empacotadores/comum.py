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
        attr_globais = getattr(resultado, "simbolos_globais", None)
        globais_explicitos = set(attr_globais) if attr_globais else None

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
