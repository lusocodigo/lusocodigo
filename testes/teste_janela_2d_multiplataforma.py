"""Testes multiplataforma de empacotamento e runtime 2D (Windows PE, Linux ELF64 X11, macOS Mach-O)."""

from __future__ import annotations

import struct

import pytest

from lusocodigo.empacotadores.executavel_linux import (
    VA_LINUX_DADOS_JANELA,
    empacotar_elf64_executavel,
)
from lusocodigo.empacotadores.executavel_macos import empacotar_macho64_executavel
from lusocodigo.empacotadores.executavel_windows import empacotar_pe_executavel
from lusocodigo.nucleo.nivel3 import compilar_nivel3
from lusocodigo.nucleo.tabela import TabelaArquitetura

_PROGRAMA_2D_MINIMO = """
função principal devolve inteiro_64:
    ponteiro j = sistema_criar_janela("Luso 2D", 160, 120, 2)
    se j igual 0:
        devolver 1
    se sistema_janela_ativa(j):
        sistema_limpar_janela(j, 6067452)
        sistema_desenhar_retângulo(j, 8, 8, 16, 16, 14688288)
        sistema_mostrar_janela(j)
        se sistema_tecla_premida(27):
            sistema_esperar_milissegundos(10)
    devolver 0
"""


@pytest.mark.binario
def test_empacotadores_2d_windows_linux_macos(tabela_x86_64: TabelaArquitetura) -> None:
    # 1. Windows PE32+
    res_win = compilar_nivel3(_PROGRAMA_2D_MINIMO, tabela_x86_64, alvo_so="windows_pe")
    pe_bytes = empacotar_pe_executavel(res_win)
    assert b"KERNEL32.dll" in pe_bytes
    assert b"USER32.dll" in pe_bytes
    assert b"GDI32.dll" in pe_bytes

    # 2. Linux ELF64 (X11 estático via syscalls + segmento rw- em 0x600000)
    res_lin = compilar_nivel3(_PROGRAMA_2D_MINIMO, tabela_x86_64, alvo_so="linux_x86_64")
    elf_bytes = empacotar_elf64_executavel(res_lin)
    assert elf_bytes[0:4] == b"\x7fELF"
    e_phnum = struct.unpack_from("<H", elf_bytes, 56)[0]
    assert e_phnum == 3
    ph2_type, ph2_flags, _off, ph2_vaddr = struct.unpack_from("<IIQQ", elf_bytes, 64 + 56)
    assert ph2_type == 1
    assert ph2_flags == 6
    assert ph2_vaddr == VA_LINUX_DADOS_JANELA

    # 3. macOS Mach-O 64-bit (AppKit + CoreGraphics + __DATA + chained fixups + assinatura)
    res_mac = compilar_nivel3(_PROGRAMA_2D_MINIMO, tabela_x86_64, alvo_so="macho")
    macho_bytes = empacotar_macho64_executavel(res_mac)
    assert struct.unpack_from("<I", macho_bytes, 0)[0] == 0xFEEDFACF
    assert b"/usr/lib/libSystem.B.dylib" in macho_bytes
    assert b"/usr/lib/libobjc.A.dylib" in macho_bytes
    assert b"CoreGraphics.framework" in macho_bytes
    assert b"AppKit.framework" in macho_bytes
    assert b"__DATA" in macho_bytes
    assert b"_CGColorSpaceCreateDeviceRGB" in macho_bytes
