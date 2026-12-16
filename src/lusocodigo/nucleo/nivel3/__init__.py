"""Compilador da camada de alto nível Nível 3 (estilo Python + contagem automática de referências) para LusoCódigo."""

from __future__ import annotations

from lusocodigo.nucleo.nivel3.tradutor_n3 import (
    compilar_ficheiro_nivel3,
    compilar_nivel3,
    traduzir_nivel3_para_nivel2,
)

__all__ = [
    "traduzir_nivel3_para_nivel2",
    "compilar_nivel3",
    "compilar_ficheiro_nivel3",
]
