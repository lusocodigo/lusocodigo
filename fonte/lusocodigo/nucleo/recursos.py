"""Resolução centralizada de diretórios de recursos e metadados do pacote LusoCódigo.

Tanto na árvore-fonte (`fonte/lusocodigo/`) como após instalação através de um
pacote de distribuição, os diretórios ``tabelas_arquitetura/``,
``perfis_processador/`` e ``biblioteca/`` residem diretamente dentro do pacote
``lusocodigo`` e são localizados de forma uniforme através de
``importlib.resources`` (com recurso direto ao diretório do pacote).
"""

from __future__ import annotations

from importlib import metadata, resources
from pathlib import Path
import sys

VERSAO_PADRAO = "0.4.0"
_RAIZ_PACOTE = Path(__file__).resolve().parent.parent


def obter_versao_pacote() -> str:
    """Devolve a versão instalada do pacote ``lusocodigo``, com recurso à versão padrão."""
    try:
        return metadata.version("lusocodigo")
    except metadata.PackageNotFoundError:
        return VERSAO_PADRAO


def obter_diretorio_recurso(nome: str) -> Path:
    """Localiza um diretório de dados dentro do pacote ``lusocodigo``."""
    base_empacotada = getattr(sys, "_MEIPASS", None)
    if base_empacotada:
        caminho_emp = Path(str(base_empacotada)) / "lusocodigo" / nome
        if caminho_emp.is_dir():
            return caminho_emp
    try:
        recurso = resources.files("lusocodigo").joinpath(nome)
        if isinstance(recurso, Path) and recurso.is_dir():
            return recurso
        caminho_recurso = Path(str(recurso))
        if caminho_recurso.is_dir():
            return caminho_recurso
    except (ModuleNotFoundError, TypeError):
        pass

    return _RAIZ_PACOTE / nome


def obter_diretorio_tabelas() -> Path:
    """Devolve o diretório que contém as tabelas externas de arquiteturas."""
    return obter_diretorio_recurso("tabelas_arquitetura")


def obter_diretorio_perfis() -> Path:
    """Devolve o diretório que contém os perfis de processador."""
    return obter_diretorio_recurso("perfis_processador")


def obter_diretorio_biblioteca() -> Path:
    """Devolve o diretório da biblioteca padrão em LusoCódigo."""
    return obter_diretorio_recurso("biblioteca")
