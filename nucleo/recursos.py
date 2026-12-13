"""Resolução centralizada de diretórios de recursos e metadados do pacote LusoCódigo.

Em modo de desenvolvimento na árvore-fonte, os diretórios ``tabelas_arquitetura/``,
``perfis_processador/`` e ``biblioteca/`` residem na raiz do repositório. Quando
instalado através de um pacote distribuível (``wheel``), esses mesmos recursos são
instalados como pacotes de dados e localizados através de ``importlib.resources``.
"""

from __future__ import annotations

from importlib import metadata, resources
from pathlib import Path

VERSAO_PADRAO = "0.1.0"
_RAIZ_REPOSITORIO = Path(__file__).resolve().parent.parent


def obter_versao_pacote() -> str:
    """Devolve a versão instalada do pacote ``lusocodigo``, com recurso à versão padrão."""
    try:
        return metadata.version("lusocodigo")
    except metadata.PackageNotFoundError:
        return VERSAO_PADRAO


def obter_diretorio_recurso(nome: str) -> Path:
    """Localiza um diretório de dados do compilador na árvore-fonte ou no pacote instalado."""
    caminho_repo = _RAIZ_REPOSITORIO / nome
    if caminho_repo.is_dir():
        return caminho_repo

    try:
        recurso = resources.files(nome)
        if isinstance(recurso, Path) and recurso.is_dir():
            return recurso
        caminho_recurso = Path(str(recurso))
        if caminho_recurso.is_dir():
            return caminho_recurso
    except (ModuleNotFoundError, TypeError):
        pass

    return caminho_repo


def obter_diretorio_tabelas() -> Path:
    """Devolve o diretório que contém as tabelas externas de arquiteturas."""
    return obter_diretorio_recurso("tabelas_arquitetura")


def obter_diretorio_perfis() -> Path:
    """Devolve o diretório que contém os perfis de processador."""
    return obter_diretorio_recurso("perfis_processador")


def obter_diretorio_biblioteca() -> Path:
    """Devolve o diretório da biblioteca padrão em LusoCódigo."""
    return obter_diretorio_recurso("biblioteca")
