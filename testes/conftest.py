"""Fixtures partilhadas para a suíte de testes pytest."""

import json
from pathlib import Path
from typing import Any

import pytest

from nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo


@pytest.fixture(scope="session")
def diretorio_raiz() -> Path:
    """Devolve o caminho absoluto para a raiz do repositório."""
    return Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def caminho_esquema_tabela(diretorio_raiz: Path) -> Path:
    """Devolve o caminho para o contrato JSON Schema das tabelas de arquitetura."""
    return diretorio_raiz / "tabelas_arquitetura" / "esquema_tabela.json"


@pytest.fixture(scope="session")
def esquema_tabela(caminho_esquema_tabela: Path) -> dict[str, Any]:
    """Carrega e devolve o conteúdo JSON do esquema universal de tabelas."""
    with caminho_esquema_tabela.open("r", encoding="utf-8") as ficheiro:
        dados: dict[str, Any] = json.load(ficheiro)
    return dados


@pytest.fixture(scope="session")
def tabela_x86_64(diretorio_raiz: Path) -> TabelaArquitetura:
    """Carrega a tabela de arquitetura x86-64 de referência."""
    return carregar_tabela_arquivo(diretorio_raiz / "tabelas_arquitetura" / "x86_64.json")


@pytest.fixture(scope="session")
def tabela_arm64(diretorio_raiz: Path) -> TabelaArquitetura:
    """Carrega a tabela de arquitetura ARM64 (AArch64) de referência."""
    return carregar_tabela_arquivo(diretorio_raiz / "tabelas_arquitetura" / "arm64.json")
