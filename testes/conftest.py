"""Fixtures partilhadas para a suíte de testes pytest."""

import json
from pathlib import Path
from typing import Any

import pytest

from lusocodigo.nucleo.recursos import obter_diretorio_tabelas
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo


@pytest.fixture(scope="session")
def diretorio_raiz() -> Path:
    """Devolve o caminho absoluto para a raiz do repositório."""
    return Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def caminho_esquema_tabela() -> Path:
    """Devolve o caminho para o contrato JSON Schema das tabelas de arquitetura."""
    return obter_diretorio_tabelas() / "esquema_tabela.json"


@pytest.fixture(scope="session")
def esquema_tabela(caminho_esquema_tabela: Path) -> dict[str, Any]:
    """Carrega e devolve o conteúdo JSON do esquema universal de tabelas."""
    with caminho_esquema_tabela.open("r", encoding="utf-8") as ficheiro:
        dados: dict[str, Any] = json.load(ficheiro)
    return dados


@pytest.fixture(scope="session")
def tabela_x86_64() -> TabelaArquitetura:
    """Carrega a tabela de arquitetura x86-64 de referência."""
    return carregar_tabela_arquivo(obter_diretorio_tabelas() / "x86_64.json")


@pytest.fixture(scope="session")
def tabela_arm64() -> TabelaArquitetura:
    """Carrega a tabela de arquitetura ARM64 (AArch64) de referência."""
    return carregar_tabela_arquivo(obter_diretorio_tabelas() / "arm64.json")
