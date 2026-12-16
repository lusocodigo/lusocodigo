"""Testes do empacotador ELF64 e prova de portabilidade multi-arquitetura (.luso)."""

from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

import pytest

from lusocodigo.empacotadores.executavel_linux import empacotar_elf64_executavel, gravar_elf64_executavel
from lusocodigo.empacotadores.executavel_windows import gravar_pe_executavel
from lusocodigo.nucleo.erros import ErroEmpacotamento
from lusocodigo.nucleo.montador import montar_codigo_fonte, montar_ficheiro
from lusocodigo.nucleo.tabela import TabelaArquitetura


@pytest.mark.binario
@pytest.mark.parametrize(
    ("fixture_nome", "maquina_esperada"),
    [
        ("tabela_x86_64", 62),   # EM_X86_64
        ("tabela_arm64", 183),   # EM_AARCH64
    ],
)
def test_estrutura_elf64_por_arquitetura(
    request: pytest.FixtureRequest,
    fixture_nome: str,
    maquina_esperada: int,
) -> None:
    tabela: TabelaArquitetura = request.getfixturevalue(fixture_nome)
    res = montar_codigo_fonte(
        "nenhuma_operação\ninicio:\nmover_valor 42, acumulador\nretornar\n",
        tabela,
    )
    elf = empacotar_elf64_executavel(res, ponto_entrada_simbolo="inicio")

    # Magic ELF64 little-endian
    assert elf[0:4] == b"\x7fELF"
    assert elf[4] == 2  # ELFCLASS64
    assert elf[5] == 1  # ELFDATA2LSB

    e_type, e_machine, e_version, e_entry, e_phoff = struct.unpack_from("<HHIQQ", elf, 16)
    assert e_type == 2  # ET_EXEC
    assert e_machine == maquina_esperada
    assert e_version == 1
    assert e_phoff == 64
    assert e_entry == 0x400000 + 176 + res.simbolos["inicio"]

    # Código colocado exatamente após os 176 bytes de cabeçalhos (0xB0: Ehdr + PT_LOAD + PT_GNU_STACK)
    assert elf[176:] == res.codigo


@pytest.mark.binario
def test_elf64_erros_validacao(tabela_arm64: TabelaArquitetura) -> None:
    vazio = montar_codigo_fonte("; sem instruções\n", tabela_arm64)
    with pytest.raises(ErroEmpacotamento):
        empacotar_elf64_executavel(vazio)

    valido = montar_codigo_fonte("retornar\n", tabela_arm64)
    with pytest.raises(ErroEmpacotamento, match="inexistente"):
        empacotar_elf64_executavel(valido, ponto_entrada_simbolo="inexistente")


@pytest.mark.binario
def test_portabilidade_mesmo_codigo_luso_x86_64_e_arm64(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    """O mesmo ficheiro .luso compila sem alterações para x86-64 (PE/ELF) e ARM64 (ELF)."""
    ficheiro_luso = tmp_path / "soma_portatil.luso"
    ficheiro_luso.write_text(
        """
        ; Soma 1 + 2 + ... + 10 = 55 usando apenas registos universais
        inicio:
            mover_valor 0, acumulador
            mover_valor 10, contador
        ciclo:
            somar contador, acumulador
            decrementar contador
            comparar contador, 0
            saltar_se_diferente ciclo
            retornar
        """,
        encoding="utf-8",
    )

    # 1. Alvo ARM64 -> ELF64
    res_arm64 = montar_ficheiro(ficheiro_luso, tabela_arm64)
    assert res_arm64.codigo.hex().upper() == (
        "000080D2"  # MOVZ X0, #0
        "410180D2"  # MOVZ X1, #10
        "0000018B"  # ADD X0, X0, X1
        "210400F1"  # SUBS X1, X1, #1
        "3F0000F1"  # CMP X1, #0
        "A1FFFF54"  # B.NE ciclo (-3 instruções)
        "C0035FD6"  # RET
    )
    caminho_elf_arm64 = gravar_elf64_executavel(
        res_arm64,
        tmp_path / "soma_arm64.elf",
        ponto_entrada_simbolo="inicio",
    )
    assert caminho_elf_arm64.is_file()
    assert struct.unpack_from("<H", caminho_elf_arm64.read_bytes(), 18)[0] == 183

    # 2. Alvo x86-64 -> ELF64 e PE32+ (.exe nativo)
    res_x86 = montar_ficheiro(ficheiro_luso, tabela_x86_64)
    caminho_elf_x86 = gravar_elf64_executavel(
        res_x86,
        tmp_path / "soma_x86_64.elf",
        ponto_entrada_simbolo="inicio",
    )
    assert struct.unpack_from("<H", caminho_elf_x86.read_bytes(), 18)[0] == 62

    if sys.platform == "win32":
        caminho_exe = gravar_pe_executavel(
            res_x86,
            tmp_path / "soma_x86_64.exe",
            ponto_entrada_simbolo="inicio",
        )
        execucao = subprocess.run([str(caminho_exe)], check=False)
        assert execucao.returncode == 55
