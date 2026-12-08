"""Testes TDD da Fase 2: bits, sem sinal e DECIMAL IEEE-754 nos Níveis 1, 2 e 3."""

from __future__ import annotations

import subprocess
import textwrap
from pathlib import Path

import pytest

from empacotadores.elf import empacotar_elf64_executavel
from empacotadores.pe import gravar_pe_executavel
from nucleo.erros import ErroTipo
from nucleo.montador import montar_codigo_fonte
from nucleo.nivel2 import compilar_nivel2
from nucleo.nivel3 import compilar_nivel3
from nucleo.tabela import TabelaArquitetura


@pytest.mark.binario
@pytest.mark.parametrize(
    ("codigo", "hex_esperado"),
    [
        ("DESLOCAR_ESQUERDA(ACUMULADOR, 16)", "48C1E010"),
        ("DESLOCAR_ESQUERDA(REGISTO_R8_64, REGISTO_CL_8)", "49D3E0"),
        ("DESLOCAR_DIREITA_LÓGICO(ACUMULADOR, 4)", "48C1E804"),
        ("DESLOCAR_DIREITA_ARITMÉTICO(CONTADOR, 3)", "48C1F903"),
        ("RODAR_ESQUERDA(ACUMULADOR, 5)", "48C1C005"),
        ("RODAR_DIREITA(REGISTO_R9_64, 7)", "49C1C907"),
        ("INVERTER_BITS(ACUMULADOR)", "48F7D0"),
        ("ENCONTRAR_PRIMEIRO_BIT(ACUMULADOR, CONTADOR)", "480FBCC1"),
        ("ENCONTRAR_ÚLTIMO_BIT(REGISTO_R8_64, REGISTO_R9_64)", "4D0FBDC1"),
        ("DIVIDIR_SEM_SINAL(ACUMULADOR, CONTADOR)", "4831D248F7F1"),
        ("CARREGAR_BYTE_SEM_SINAL(ACUMULADOR, [BASE])", "480FB603"),
        ("CARREGAR_BYTE_SEM_SINAL(ACUMULADOR, [PONTEIRO_BASE - 4])", "480FB645FC"),
        ("BITS_PARA_DECIMAL(DECIMAL_0, ACUMULADOR)", "66480F6EC0"),
        ("DECIMAL_PARA_BITS(ACUMULADOR, DECIMAL_0)", "66480F7EC0"),
        ("BITS_PARA_DECIMAL(REGISTO_XMM8_128, REGISTO_R9_64)", "664D0F6EC1"),
        ("DECIMAL_PARA_BITS(REGISTO_R9_64, REGISTO_XMM8_128)", "664D0F7EC1"),
    ],
)
def test_x86_64_fase2_byte_a_byte(
    codigo: str,
    hex_esperado: str,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    res = montar_codigo_fonte(codigo, tabela_x86_64)
    assert res.codigo.hex().upper() == hex_esperado


@pytest.mark.binario
@pytest.mark.parametrize(
    ("codigo", "hex_esperado"),
    [
        ("DESLOCAR_ESQUERDA(ACUMULADOR, 16)", "00BC70D3"),
        ("DESLOCAR_ESQUERDA(ACUMULADOR, CONTADOR)", "0020C19A"),
        ("DESLOCAR_DIREITA_LÓGICO(ACUMULADOR, 4)", "00FC44D3"),
        ("DESLOCAR_DIREITA_ARITMÉTICO(ACUMULADOR, 3)", "00FC4393"),
        ("RODAR_ESQUERDA(ACUMULADOR, 5)", "00ECC093"),
        ("RODAR_DIREITA(ACUMULADOR, 7)", "001CC093"),
        ("INVERTER_BITS(ACUMULADOR)", "E00320AA"),
        ("CONTAR_ZEROS_ESQUERDA(ACUMULADOR, CONTADOR)", "2010C0DA"),
        ("DIVIDIR_SEM_SINAL(ACUMULADOR, CONTADOR)", "0008C19A"),
        ("CARREGAR_BYTE_SEM_SINAL(ACUMULADOR, [BASE])", "60024039"),
        ("CARREGAR_BYTE_SEM_SINAL(ACUMULADOR, [PONTEIRO_BASE - 4])", "A0C35F38"),
        ("BITS_PARA_DECIMAL(DECIMAL_0, ACUMULADOR)", "0000679E"),
        ("DECIMAL_PARA_BITS(ACUMULADOR, DECIMAL_0)", "0000669E"),
    ],
)
def test_arm64_fase2_byte_a_byte(
    codigo: str,
    hex_esperado: str,
    tabela_arm64: TabelaArquitetura,
) -> None:
    res = montar_codigo_fonte(codigo, tabela_arm64)
    assert res.codigo.hex().upper() == hex_esperado


def test_nivel2_decimal_aritmetica_comparacoes_e_conversoes_em_execucao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = textwrap.dedent("""
    FUNÇÃO hipotenusa_quadrada(DECIMAL a, DECIMAL b) -> DECIMAL:
        DEVOLVER a * a + b * b

    FUNÇÃO principal() -> INTEIRO_64:
        DECIMAL x = 3.5
        DECIMAL y = -1.5
        DECIMAL soma = (x + y) * 2.0
        DECIMAL div = soma / 0.5
        DECIMAL h = hipotenusa_quadrada(para_decimal(3), para_decimal(4))
        DECIMAL neg = -y
        SE x > y E y < 0.0 E h == 25.0 E div >= 8.0 E neg <= 1.5 E x != y:
            DEVOLVER para_inteiro(h + div + neg + 0.5)
        DEVOLVER 0
    """)
    # h = 25.0, div = ((3.5 - 1.5)*2.0)/0.5 = 8.0, neg = 1.5 -> 25 + 8 + 1.5 + 0.5 = 35
    res_x64 = compilar_nivel2(codigo, tabela_x86_64)
    exe = gravar_pe_executavel(res_x64, tmp_path / "decimal_n2.exe")
    proc = subprocess.run([str(exe)], capture_output=True, timeout=10, check=False)
    assert proc.returncode == 35

    res_arm = compilar_nivel2(codigo, tabela_arm64)
    elf = empacotar_elf64_executavel(res_arm)
    assert elf[:4] == b"\x7fELF"


def test_nivel2_decimal_rejeita_mistura_implicita_e_modulo(
    tabela_x86_64: TabelaArquitetura,
) -> None:
    with pytest.raises(ErroTipo, match="para_decimal"):
        compilar_nivel2(
            "FUNÇÃO principal() -> INTEIRO_64:\n    DECIMAL a = 1.5 + 2\n    DEVOLVER 0\n",
            tabela_x86_64,
        )
    with pytest.raises(ErroTipo, match="não é suportado para valores DECIMAL"):
        compilar_nivel2(
            "FUNÇÃO principal() -> INTEIRO_64:\n    DECIMAL a = 5.0 % 2.0\n    DEVOLVER 0\n",
            tabela_x86_64,
        )


def test_nivel3_decimal_em_estrutura_e_arc_em_execucao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = textwrap.dedent("""
    ESTRUTURA Vetor2D:
        DECIMAL x
        DECIMAL y

    FUNÇÃO principal() -> INTEIRO_64:
        Vetor2D v = Vetor2D(3.0, 4.0)
        DECIMAL norma2 = v.x * v.x + v.y * v.y
        DECIMAL metade = norma2 / para_decimal(2)
        DEVOLVER para_inteiro(metade + 1.5)
    """)
    # norma2 = 25.0, metade = 12.5, metade + 1.5 = 14.0 -> 14
    res_x64 = compilar_nivel3(codigo, tabela_x86_64)
    exe = gravar_pe_executavel(res_x64, tmp_path / "decimal_n3.exe")
    proc = subprocess.run([str(exe)], capture_output=True, timeout=10, check=False)
    assert proc.returncode == 14

    res_arm = compilar_nivel3(codigo, tabela_arm64)
    elf = empacotar_elf64_executavel(res_arm)
    assert elf[:4] == b"\x7fELF"
