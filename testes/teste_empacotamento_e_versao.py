"""Testes de coerência de versão e integridade do pacote distribuível (`.whl`)."""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import lusocodigo
from lusocodigo.nucleo.recursos import VERSAO_PADRAO


def test_coerencia_versao_projeto_pacote_e_extensao(diretorio_raiz: Path) -> None:
    """Garante que `pyproject.toml`, `recursos.py`, `__version__` e a extensão têm a mesma versão."""
    dados_toml = tomllib.loads((diretorio_raiz / "pyproject.toml").read_text(encoding="utf-8"))
    versao_toml = str(dados_toml["project"]["version"])
    pkg_ext = json.loads((diretorio_raiz / "extensao_editor" / "package.json").read_text(encoding="utf-8"))
    versao_ext = str(pkg_ext["version"])

    assert VERSAO_PADRAO == versao_toml
    assert lusocodigo.__version__ == versao_toml
    assert versao_ext == versao_toml


def test_conteudo_wheel_inclui_todos_os_recursos_sem_colisoes(
    diretorio_raiz: Path,
    tmp_path: Path,
) -> None:
    """Verifica que o `.whl` contém apenas `lusocodigo/` no topo e inclui 100% dos JSON e `.luso`."""
    dados_toml = tomllib.loads((diretorio_raiz / "pyproject.toml").read_text(encoding="utf-8"))
    versao = str(dados_toml["project"]["version"])

    dist_dir = tmp_path / "dist"
    subprocess.run(
        [sys.executable, "-m", "pip", "wheel", str(diretorio_raiz), "--no-deps", "-w", str(dist_dir)],
        check=True,
    )
    wheels = list(dist_dir.glob("lusocodigo-*.whl"))
    assert len(wheels) == 1, f"Esperado 1 ficheiro wheel, obtido: {wheels}"

    with zipfile.ZipFile(wheels[0]) as zf:
        entradas = set(zf.namelist())

    diretorios_topo = {entrada.split("/")[0] for entrada in entradas}
    assert diretorios_topo == {"lusocodigo", f"lusocodigo-{versao}.dist-info"}

    pacote_fonte = diretorio_raiz / "fonte" / "lusocodigo"
    recursos_esperados: list[str] = []
    for subpasta, padrao in (
        ("tabelas_arquitetura", "*.json"),
        ("perfis_processador", "*.json"),
        ("biblioteca", "*.luso"),
    ):
        for ficheiro in sorted((pacote_fonte / subpasta).rglob(padrao)):
            rel = ficheiro.relative_to(pacote_fonte).as_posix()
            recursos_esperados.append(f"lusocodigo/{rel}")

    em_falta = [r for r in recursos_esperados if r not in entradas]
    assert em_falta == [], f"Recursos em falta no pacote distribuível: {em_falta}"
