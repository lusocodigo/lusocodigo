"""Testes de E/S real via .idata no Windows PE32+ e 'Olá, Mundo!' em Nível 3."""

from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

import pytest

from lusocodigo.empacotadores.executavel_linux import empacotar_elf64_executavel
from lusocodigo.empacotadores.executavel_windows import empacotar_pe_executavel, gravar_pe_executavel
from lusocodigo.nucleo.nivel3 import compilar_ficheiro_nivel3
from lusocodigo.nucleo.tabela import TabelaArquitetura


@pytest.mark.binario
def test_pe_com_idata_e_ola_mundo_nativo(
    diretorio_raiz: Path,
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    exemplo = diretorio_raiz / "exemplos" / "nivel3_ola_mundo.luso"
    assert exemplo.is_file()

    # 1. Portabilidade ARM64 -> ELF64 (usa syscall write=64)
    res_arm64 = compilar_ficheiro_nivel3(exemplo, tabela_arm64)
    elf_arm64 = empacotar_elf64_executavel(res_arm64)
    assert elf_arm64[0:4] == b"\x7fELF"
    assert struct.unpack_from("<H", elf_arm64, 18)[0] == 183

    # 2. Windows x86-64 -> PE32+ com 3 secções (.idata + .text + .reloc ASLR)
    res_x86 = compilar_ficheiro_nivel3(exemplo, tabela_x86_64)
    pe_bytes = empacotar_pe_executavel(res_x86)
    e_lfanew = struct.unpack_from("<I", pe_bytes, 60)[0]
    num_secoes = struct.unpack_from("<H", pe_bytes, e_lfanew + 6)[0]
    assert num_secoes == 3
    assert b"KERNEL32.dll" in pe_bytes
    assert b"GetStdHandle" in pe_bytes
    assert b"WriteFile" in pe_bytes

    if sys.platform == "win32":
        exe_path = gravar_pe_executavel(res_x86, tmp_path / "ola_mundo.exe")
        proc = subprocess.run([str(exe_path)], capture_output=True, check=False)
        assert proc.returncode == 0
        assert proc.stdout.decode("utf-8") == "Olá, Mundo em LusoCódigo!\n"


@pytest.mark.binario
def test_nivel3_gestor_energia_solar_nativo(
    diretorio_raiz: Path,
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    exemplo = diretorio_raiz / "exemplos" / "nivel3_gestor_energia_solar.luso"
    assert exemplo.is_file()

    res_arm64 = compilar_ficheiro_nivel3(exemplo, tabela_arm64)
    elf_arm64 = empacotar_elf64_executavel(res_arm64)
    assert elf_arm64[0:4] == b"\x7fELF"

    res_x86 = compilar_ficheiro_nivel3(exemplo, tabela_x86_64)
    if sys.platform == "win32":
        exe_path = gravar_pe_executavel(res_x86, tmp_path / "gestor_solar.exe")
        proc = subprocess.run([str(exe_path)], capture_output=True, timeout=10, check=False)
        assert proc.returncode == 0
        esperado = (
            "=== Relatório Solar ===\n"
            "Local: Parque Alentejo\n"
            "Total (Wh): 10100\n"
            "Pico (Wh): 2650\n"
            "Eficiência (%): 56.11\n"
            "Receita (EUR): 1.82\n"
            "Horas pico: 3\n"
            "Processador (dígitos binários): 64\n"
            "Estado: Meta atingida!\n"
        )
        assert proc.stdout.decode("utf-8") == esperado
