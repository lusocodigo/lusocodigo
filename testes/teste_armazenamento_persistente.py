"""Testes de armazenamento persistente (`sistema_guardar_valor` / `sistema_ler_valor`) em múltiplos SOs."""

from __future__ import annotations

import os
import platform
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from lusocodigo.empacotadores.executavel_linux import empacotar_elf64_executavel, gravar_elf64_executavel
from lusocodigo.empacotadores.executavel_macos import empacotar_macho64_executavel, gravar_macho64_executavel
from lusocodigo.empacotadores.executavel_web import empacotar_html_web
from lusocodigo.empacotadores.executavel_windows import empacotar_pe_executavel, gravar_pe_executavel
from lusocodigo.nucleo.nivel3 import compilar_nivel3
from lusocodigo.nucleo.tabela import TabelaArquitetura

_CODIGO_ARMAZENAMENTO = """
função principal devolve inteiro_64:
    inteiro_64 fase = sistema_ler_valor(1, 1)
    inteiro_64 moedas = sistema_ler_valor(4, 10)
    se fase igual 1:
        sistema_guardar_valor(1, 3)
        sistema_guardar_valor(4, 25)
        devolver 10
    se fase igual 3 e moedas igual 25:
        sistema_guardar_valor(1, 4)
        devolver 20
    se fase igual 4 e moedas igual 25:
        devolver 30
    devolver 99
"""


@pytest.mark.binario
def test_armazenamento_persistente_windows(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    res = compilar_nivel3(_CODIGO_ARMAZENAMENTO, tabela_x86_64, alvo_so="windows_pe")
    pe_bytes = empacotar_pe_executavel(res)
    assert b"CreateFileA" in pe_bytes
    assert b"CloseHandle" in pe_bytes
    assert b"CreateDirectoryA" in pe_bytes
    assert b"GetEnvironmentVariableA" in pe_bytes
    assert b"GetModuleFileNameA" in pe_bytes

    if sys.platform == "win32":
        exe = gravar_pe_executavel(res, tmp_path / "jogo_teste.exe")
        env = os.environ.copy()
        local_app = tmp_path / "localappdata"
        local_app.mkdir()
        env["LOCALAPPDATA"] = str(local_app)

        p1 = subprocess.run([str(exe)], env=env, capture_output=True, timeout=10, check=False)
        assert p1.returncode == 10
        assert (local_app / "LusoCodigo" / "jogo_teste.estado").is_file()

        p2 = subprocess.run([str(exe)], env=env, capture_output=True, timeout=10, check=False)
        assert p2.returncode == 20

        p3 = subprocess.run([str(exe)], env=env, capture_output=True, timeout=10, check=False)
        assert p3.returncode == 30


@pytest.mark.binario
def test_armazenamento_persistente_linux(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    res = compilar_nivel3(_CODIGO_ARMAZENAMENTO, tabela_x86_64, alvo_so="linux_x86_64")
    elf_bytes = empacotar_elf64_executavel(res)
    assert elf_bytes[:4] == b"\x7fELF"

    if sys.platform.startswith("linux") and platform.machine().lower() in {"x86_64", "amd64"}:
        exe = gravar_elf64_executavel(res, tmp_path / "jogo_teste_linux")
        os.chmod(exe, 0o755)
        env = os.environ.copy()
        home_dir = tmp_path / "home_linux"
        home_dir.mkdir()
        env["HOME"] = str(home_dir)

        p1 = subprocess.run([str(exe)], env=env, capture_output=True, timeout=10, check=False)
        assert p1.returncode == 10
        assert (home_dir / ".local" / "share" / "lusocodigo" / "jogo_teste_linux.estado").is_file()

        p2 = subprocess.run([str(exe)], env=env, capture_output=True, timeout=10, check=False)
        assert p2.returncode == 20

        p3 = subprocess.run([str(exe)], env=env, capture_output=True, timeout=10, check=False)
        assert p3.returncode == 30


@pytest.mark.binario
def test_armazenamento_persistente_macos(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    res = compilar_nivel3(_CODIGO_ARMAZENAMENTO, tabela_x86_64, alvo_so="macho")
    macho_bytes = empacotar_macho64_executavel(res)
    assert b"_open\x00" in macho_bytes
    assert b"_getenv\x00" in macho_bytes
    assert b"__NSGetExecutablePath\x00" in macho_bytes
    assert b"\x48\x8d\x05" in macho_bytes
    assert struct.pack("<Q", 0x4C55534F4D414300) not in macho_bytes

    if sys.platform == "darwin" and platform.machine().lower() in {"x86_64", "amd64"}:
        exe = gravar_macho64_executavel(res, tmp_path / "jogo_teste_macos")
        os.chmod(exe, 0o755)
        subprocess.run(["codesign", "--force", "-s", "-", str(exe)], check=True)
        env = os.environ.copy()
        home_dir = tmp_path / "home_macos"
        home_dir.mkdir()
        env["HOME"] = str(home_dir)

        p1 = subprocess.run([str(exe)], env=env, capture_output=True, timeout=10, check=False)
        assert p1.returncode == 10
        assert (
            home_dir / "Library" / "Application Support" / "LusoCodigo" / "jogo_teste_macos.estado"
        ).is_file()

        p2 = subprocess.run([str(exe)], env=env, capture_output=True, timeout=10, check=False)
        assert p2.returncode == 20

        p3 = subprocess.run([str(exe)], env=env, capture_output=True, timeout=10, check=False)
        assert p3.returncode == 30


def test_armazenamento_web_prefixo_isolado_e_compatibilidade() -> None:
    html = empacotar_html_web(b"\x00asm\x01\x00\x00\x00", titulo="Super Mario Luso")
    assert "lusocodigo_v1_" in html
    assert "document.title" in html
