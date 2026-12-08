"""Testes byte-a-byte dos empacotadores e execução nativa de executáveis PE (.exe)."""

from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

import pytest

from empacotadores.binario_puro import empacotar_binario_puro, empacotar_intel_hex
from empacotadores.pe import empacotar_pe_executavel, gravar_pe_executavel
from nucleo.erros import ErroEmpacotamento
from nucleo.montador import montar_codigo_fonte, montar_ficheiro
from nucleo.tabela import TabelaArquitetura


@pytest.mark.binario
def test_empacotador_binario_puro_e_intel_hex(tabela_x86_64: TabelaArquitetura) -> None:
    res = montar_codigo_fonte("NENHUMA_OPERAÇÃO\nRETORNAR\n", tabela_x86_64)
    assert empacotar_binario_puro(res) == b"\x90\xC3"
    hex_str = empacotar_intel_hex(res, endereco_inicial=0x0000)
    assert hex_str == ":0200000090C3AB\n:00000001FF\n"


@pytest.mark.binario
def test_estrutura_cabecalho_pe32_mais(tabela_x86_64: TabelaArquitetura) -> None:
    res = montar_codigo_fonte("MOVER_VALOR ACUMULADOR, 42\nRETORNAR\n", tabela_x86_64)
    pe = empacotar_pe_executavel(res)

    # Assinaturas MZ e PE\0\0
    assert pe[0:2] == b"MZ"
    e_lfanew = struct.unpack_from("<I", pe, 60)[0]
    assert e_lfanew == 0x80
    assert pe[e_lfanew : e_lfanew + 4] == b"PE\x00\x00"

    # COFF Machine = 0x8664 (AMD64) e NumberOfSections = 1
    machine, num_sections = struct.unpack_from("<HH", pe, e_lfanew + 4)
    assert machine == 0x8664
    assert num_sections == 1

    # Optional Header Magic = 0x020B (PE32+) e EntryPoint = 0x1000
    opt_offset = e_lfanew + 24
    magic = struct.unpack_from("<H", pe, opt_offset)[0]
    entry_rva = struct.unpack_from("<I", pe, opt_offset + 16)[0]
    assert magic == 0x020B
    assert entry_rva == 0x1000

    # Código colocado exatamente no início da secção .text (0x200)
    assert pe[0x200 : 0x200 + len(res.codigo)] == res.codigo
    assert len(pe) == 0x400  # 512 bytes cabeçalhos + 512 bytes .text


@pytest.mark.binario
def test_empacotador_pe_rejeita_codigo_vazio(tabela_x86_64: TabelaArquitetura) -> None:
    res = montar_codigo_fonte("; ficheiro vazio\n", tabela_x86_64)
    with pytest.raises(ErroEmpacotamento):
        empacotar_pe_executavel(res)


@pytest.mark.binario
@pytest.mark.skipif(sys.platform != "win32", reason="Execução nativa PE requer Windows")
def test_execucao_nativa_pe_ciclo_soma_ate_10(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    ficheiro_luso = tmp_path / "soma.luso"
    ficheiro_luso.write_text(
        """
        ; Calcula 1 + 2 + ... + 10 = 55 e devolve no código de saída
        inicio:
            MOVER_VALOR ACUMULADOR, 0
            MOVER_VALOR CONTADOR, 10
        ciclo:
            SOMAR ACUMULADOR, CONTADOR
            DECREMENTAR CONTADOR
            COMPARAR CONTADOR, 0
            SALTAR_SE_DIFERENTE ciclo
            RETORNAR
        """,
        encoding="utf-8",
    )
    resultado = montar_ficheiro(ficheiro_luso, tabela_x86_64)
    caminho_exe = gravar_pe_executavel(
        resultado,
        tmp_path / "soma.exe",
        ponto_entrada_simbolo="inicio",
    )
    execucao = subprocess.run([str(caminho_exe)], check=False)
    assert execucao.returncode == 55


@pytest.mark.binario
@pytest.mark.skipif(sys.platform != "win32", reason="Execução nativa PE requer Windows")
def test_execucao_nativa_pe_subrotina_e_pilha(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    ficheiro_luso = tmp_path / "subrotina.luso"
    ficheiro_luso.write_text(
        """
        principal:
            EMPILHAR PONTEIRO_BASE
            MOVER_REGISTO PONTEIRO_BASE, PONTEIRO_PILHA
            SUBTRAIR PONTEIRO_PILHA, 16
            MOVER_VALOR ACUMULADOR, 20
            GUARDAR_MEMÓRIA [PONTEIRO_BASE - 8], ACUMULADOR
            CHAMAR_ROTINA calcular_extra
            CARREGAR_MEMÓRIA CONTADOR, [PONTEIRO_BASE - 8]
            SOMAR ACUMULADOR, CONTADOR
            SOMAR PONTEIRO_PILHA, 16
            DESEMPILHAR PONTEIRO_BASE
            RETORNAR

        calcular_extra:
            MOVER_VALOR ACUMULADOR, 22
            RETORNAR
        """,
        encoding="utf-8",
    )
    resultado = montar_ficheiro(ficheiro_luso, tabela_x86_64)
    caminho_exe = gravar_pe_executavel(
        resultado,
        tmp_path / "subrotina.exe",
        ponto_entrada_simbolo="principal",
    )
    execucao = subprocess.run([str(caminho_exe)], check=False)
    assert execucao.returncode == 42
