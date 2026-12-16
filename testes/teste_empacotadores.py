"""Testes byte-a-byte dos empacotadores e execução nativa de executáveis PE (.exe)."""

from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

import pytest

from lusocodigo.empacotadores.binario_puro import empacotar_binario_puro, empacotar_intel_hex
from lusocodigo.empacotadores.executavel_windows import empacotar_pe_executavel, gravar_pe_executavel
from lusocodigo.nucleo.erros import ErroEmpacotamento
from lusocodigo.nucleo.montador import montar_codigo_fonte, montar_ficheiro
from lusocodigo.nucleo.tabela import TabelaArquitetura


@pytest.mark.binario
def test_empacotador_binario_puro_e_intel_hex(tabela_x86_64: TabelaArquitetura) -> None:
    res = montar_codigo_fonte("nenhuma_operação\nretornar\n", tabela_x86_64)
    assert empacotar_binario_puro(res) == b"\x90\xC3"
    hex_str = empacotar_intel_hex(res, endereco_inicial=0x0000)
    assert hex_str == ":0200000090C3AB\n:00000001FF\n"


@pytest.mark.binario
def test_estrutura_cabecalho_pe32_mais(tabela_x86_64: TabelaArquitetura) -> None:
    res = montar_codigo_fonte("mover_valor 42, acumulador\nretornar\n", tabela_x86_64)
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
            empilhar ponteiro_base
            mover_registo ponteiro_pilha, ponteiro_base
            subtrair 16, ponteiro_pilha
            mover_valor 20, acumulador
            guardar_memória acumulador, [ponteiro_base - 8]
            chamar_rotina calcular_extra
            carregar_memória [ponteiro_base - 8], contador
            somar contador, acumulador
            somar 16, ponteiro_pilha
            desempilhar ponteiro_base
            retornar

        calcular_extra:
            mover_valor 22, acumulador
            retornar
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
