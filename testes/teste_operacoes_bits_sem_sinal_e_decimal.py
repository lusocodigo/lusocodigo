"""Testes TDD da Fase 2: bits, sem sinal e DECIMAL IEEE-754 nos Níveis 1, 2 e 3."""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from lusocodigo.empacotadores.executavel_linux import empacotar_elf64_executavel
from lusocodigo.empacotadores.executavel_windows import gravar_pe_executavel
from lusocodigo.nucleo.erros import ErroTipo
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.nivel2 import compilar_nivel2
from lusocodigo.nucleo.nivel3 import compilar_nivel3
from lusocodigo.nucleo.tabela import TabelaArquitetura


@pytest.mark.binario
@pytest.mark.parametrize(
    ("codigo", "hex_esperado"),
    [
        ("deslocar_esquerda 16, acumulador", "48C1E010"),
        ("deslocar_esquerda registo_contador_8, registo_geral_8_64", "49D3E0"),
        ("deslocar_direita_lógico 4, acumulador", "48C1E804"),
        ("deslocar_direita_aritmético 3, contador", "48C1F903"),
        ("rodar_esquerda 5, acumulador", "48C1C005"),
        ("rodar_direita 7, registo_geral_9_64", "49C1C907"),
        ("inverter_bits acumulador", "48F7D0"),
        ("encontrar_primeiro_bit contador, acumulador", "480FBCC1"),
        ("encontrar_último_bit registo_geral_9_64, registo_geral_8_64", "4D0FBDC1"),
        ("dividir_sem_sinal contador, acumulador", "4831D248F7F1"),
        ("carregar_octeto_sem_sinal [base], acumulador", "480FB603"),
        ("carregar_octeto_sem_sinal [ponteiro_base - 4], acumulador", "480FB645FC"),
        ("bits_para_decimal acumulador, decimal_0", "66480F6EC0"),
        ("decimal_para_bits decimal_0, acumulador", "66480F7EC0"),
        ("bits_para_decimal registo_geral_9_64, registo_vetor_8_128", "664D0F6EC1"),
        ("decimal_para_bits registo_vetor_8_128, registo_geral_9_64", "664D0F7EC1"),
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
        ("deslocar_esquerda 16, acumulador", "00BC70D3"),
        ("deslocar_esquerda contador, acumulador", "0020C19A"),
        ("deslocar_direita_lógico 4, acumulador", "00FC44D3"),
        ("deslocar_direita_aritmético 3, acumulador", "00FC4393"),
        ("rodar_esquerda 5, acumulador", "00ECC093"),
        ("rodar_direita 7, acumulador", "001CC093"),
        ("inverter_bits acumulador", "E00320AA"),
        ("contar_zeros_esquerda contador, acumulador", "2010C0DA"),
        ("dividir_sem_sinal contador, acumulador", "0008C19A"),
        ("carregar_octeto_sem_sinal [base], acumulador", "60024039"),
        ("carregar_octeto_sem_sinal [ponteiro_base - 4], acumulador", "A0C35F38"),
        ("bits_para_decimal acumulador, decimal_0", "0000679E"),
        ("decimal_para_bits decimal_0, acumulador", "0000669E"),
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
    função hipotenusa_quadrada(decimal a, decimal b) devolve decimal:
        devolver a * a + b * b

    função principal devolve inteiro_64:
        decimal x = 3.5
        decimal y = -1.5
        decimal soma = (x + y) * 2.0
        decimal div = soma / 0.5
        decimal h = hipotenusa_quadrada(para_decimal(3), para_decimal(4))
        decimal neg = -y
        se x maior_que y e y menor_que 0.0 e h igual 25.0 e div maior_ou_igual 8.0 e neg menor_ou_igual 1.5 e x diferente y:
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
            "função principal devolve inteiro_64:\n    decimal a = 1.5 + 2\n    devolver 0\n",
            tabela_x86_64,
        )
    with pytest.raises(ErroTipo, match="não é suportado para valores 'decimal'"):
        compilar_nivel2(
            "função principal devolve inteiro_64:\n    decimal a = 5.0 resto 2.0\n    devolver 0\n",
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

    função principal devolve inteiro_64:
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
