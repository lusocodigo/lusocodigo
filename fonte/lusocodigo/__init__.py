"""Pacote principal do compilador multinível LusoCódigo (`.luso`).

Expõe a versão instalada do pacote e os utilitários de localização dos
diretórios oficiais de tabelas de arquiteturas, perfis de processador e
biblioteca padrão.
"""

from __future__ import annotations

from lusocodigo.nucleo.recursos import (
    obter_diretorio_biblioteca,
    obter_diretorio_perfis,
    obter_diretorio_tabelas,
    obter_versao_pacote,
)

__version__ = obter_versao_pacote()

__all__ = [
    "__version__",
    "obter_versao_pacote",
    "obter_diretorio_tabelas",
    "obter_diretorio_perfis",
    "obter_diretorio_biblioteca",
]
