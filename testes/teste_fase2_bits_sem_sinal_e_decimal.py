"""Testes TDD da Fase 2: bits, sem sinal e DECIMAL IEEE-754 nos Níveis 1, 2 e 3."""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from empacotadores.executavel_linux import empacotar_elf64_executavel
from empacotadores.executavel_windows import gravar_pe_executavel
from nucleo.erros import ErroTipo
from nucleo.montador import montar_codigo_fonte
from nucleo.nivel2 import compilar_nivel2
from nucleo.nivel3 import compilar_nivel3
from nucleo.tabela import TabelaArquitetura


@pytest.mark.binario
@pytest.mark.parametrize(
    ("codigo", "hex_esperado"),
    [
        ("deslocar_esquerda(acumulador, 16)", "48C1E010"),
        ("deslocar_esquerda(registo_geral_8_64, registo_contador_8)", "49D3E0"),
        ("deslocar_direita_lógico(acumulador, 4)", "48C1E804"),
        ("deslocar_direita_aritmético(contador, 3)", "48C1F903"),
        ("rodar_esquerda(acumulador, 5)", "48C1C005"),
        ("rodar_direita(registo_geral_9_64, 7)", "49C1C907"),
        ("inverter_bits(acumulador)", "48F7D0"),
        ("encontrar_primeiro_bit(acumulador, contador)", "480FBCC1"),
        ("encontrar_último_bit(registo_geral_8_64, registo_geral_9_64)", "4D0FBDC1"),
        ("dividir_sem_sinal(acumulador, contador)", "4831D248F7F1"),
        ("carregar_octeto_sem_sinal(acumulador, [base])", "480FB603"),
        ("carregar_octeto_sem_sinal(acumulador, [ponteiro_base - 4])", "480FB645FC"),
        ("bits_para_decimal(decimal_0, acumulador)", "66480F6EC0"),
        ("decimal_para_bits(acumulador, decimal_0)", "66480F7EC0"),
        ("bits_para_decimal(registo_vetor_8_128, registo_geral_9_64)", "664D0F6EC1"),
        ("decimal_para_bits(registo_geral_9_64, registo_vetor_8_128)", "664D0F7EC1"),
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
        ("deslocar_esquerda(acumulador, 16)", "00BC70D3"),
        ("deslocar_esquerda(acumulador, contador)", "0020C19A"),
        ("deslocar_direita_lógico(acumulador, 4)", "00FC44D3"),
        ("deslocar_direita_aritmético(acumulador, 3)", "00FC4393"),
        ("rodar_esquerda(acumulador, 5)", "00ECC093"),
        ("rodar_direita(acumulador, 7)", "001CC093"),
        ("inverter_bits(acumulador)", "E00320AA"),
        ("contar_zeros_esquerda(acumulador, contador)", "2010C0DA"),
        ("dividir_sem_sinal(acumulador, contador)", "0008C19A"),
        ("carregar_octeto_sem_sinal(acumulador, [base])", "60024039"),
        ("carregar_octeto_sem_sinal(acumulador, [ponteiro_base - 4])", "A0C35F38"),
        ("bits_para_decimal(decimal_0, acumulador)", "0000679E"),
        ("decimal_para_bits(acumulador, decimal_0)", "0000669E"),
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
    função hipotenusa_quadrada(decimal a, decimal b) -> decimal:
        devolver a * a + b * b

    função principal() -> inteiro_64:
        decimal x = 3.5
        decimal y = -1.5
        decimal soma = (x + y) * 2.0
        decimal div = soma / 0.5
        decimal h = hipotenusa_quadrada(para_decimal(3), para_decimal(4))
        decimal neg = -y
        se x > y e y < 0.0 e h == 25.0 e div >= 8.0 e neg <= 1.5 e x != y:
            devolver para_inteiro(h + div + neg + 0.5)
        devolver 0
    """)
    # h = 25.0, div = ((3.5 - 1.5)*2.0)/0.5 = 8.0, neg = 1.5 -> 25 + 8 + 1.5 + 0.5 = 35
    res_x64 = compilar_nivel2(codigo, tabela_x86_64)
    exe = gravar_pe_executavel(res_x64, tmp_path / "decimal_n2.exe")
    assert exe.read_bytes()[:2] == b"MZ"
    if sys.platform == "win32":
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
            "função principal() -> inteiro_64:\n    decimal a = 1.5 + 2\n    devolver 0\n",
            tabela_x86_64,
        )
    with pytest.raises(ErroTipo, match="não é suportado para valores 'decimal'"):
        compilar_nivel2(
            "função principal() -> inteiro_64:\n    decimal a = 5.0 % 2.0\n    devolver 0\n",
            tabela_x86_64,
        )


def test_nivel3_decimal_em_estrutura_e_arc_em_execucao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = textwrap.dedent("""
    estrutura Vetor2D:
        decimal x
        decimal y

    função principal() -> inteiro_64:
        Vetor2D v = Vetor2D(3.0, 4.0)
        decimal norma2 = v.x * v.x + v.y * v.y
        decimal metade = norma2 / para_decimal(2)
        devolver para_inteiro(metade + 1.5)
    """)
    # norma2 = 25.0, metade = 12.5, metade + 1.5 = 14.0 -> 14
    res_x64 = compilar_nivel3(codigo, tabela_x86_64)
    exe = gravar_pe_executavel(res_x64, tmp_path / "decimal_n3.exe")
    assert exe.read_bytes()[:2] == b"MZ"
    if sys.platform == "win32":
        proc = subprocess.run([str(exe)], capture_output=True, timeout=10, check=False)
        assert proc.returncode == 14

    res_arm = compilar_nivel3(codigo, tabela_arm64)
    elf = empacotar_elf64_executavel(res_arm)
    assert elf[:4] == b"\x7fELF"
