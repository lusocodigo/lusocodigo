"""Validação de execução simulada nas seis arquiteturas suportadas (Níveis 1, 2 e 3)."""

from __future__ import annotations

import pytest

from lusocodigo.nucleo.recursos import obter_diretorio_tabelas
from lusocodigo.nucleo.simulador import (
    simular_codigo_nivel1,
    simular_codigo_nivel2,
    simular_codigo_nivel3,
)
from lusocodigo.nucleo.tabela import carregar_tabela_arquivo

_DIR_TABELAS = obter_diretorio_tabelas()


@pytest.mark.parametrize(
    ("arquitetura", "reg_retorno", "codigo_n1", "esperado"),
    [
        (
            "x86_64",
            "registo_acumulador_64",
            """
mover_valor 0, acumulador
mover_valor 10, contador
ciclo:
    somar contador, acumulador
    decrementar contador
    comparar contador, 0
    saltar_se_diferente ciclo
retornar
""",
            55,
        ),
        (
            "arm64",
            "registo_geral_0_64",
            """
mover_valor 0, acumulador
mover_valor 10, contador
ciclo:
    somar contador, acumulador
    subtrair 1, contador
    comparar contador, 0
    saltar_se_diferente ciclo
retornar
""",
            55,
        ),
        (
            "riscv64",
            "registo_geral_10_64",
            """
mover_valor 0, acumulador
mover_valor 10, contador
ciclo:
    somar contador, acumulador
    somar -1, contador
    saltar_se_diferente contador, registo_geral_0_64, ciclo
retornar
""",
            55,
        ),
        (
            "avr",
            "registo_geral_16_8",
            """
mover_valor 0, acumulador
mover_valor 10, contador
ciclo:
    somar contador, acumulador
    decrementar contador
    comparar contador, 0
    saltar_se_diferente ciclo
dormir_processador
""",
            55,
        ),
        (
            "z80",
            "registo_acumulador_8",
            """
mover_valor 0, acumulador
mover_valor 10, contador
ciclo:
    somar contador, acumulador
    decrementar contador
    saltar_se_diferente ciclo
parar_processador
""",
            55,
        ),
        (
            "mos6502",
            "registo_acumulador_8",
            """
mover_valor 0, acumulador
mover_valor 10, contador
ciclo:
    somar 5, acumulador
    decrementar contador
    saltar_se_diferente ciclo
interrupção_programa
""",
            50,
        ),
    ],
)
def test_execucao_simulada_nivel1_seis_arquiteturas(
    arquitetura: str,
    reg_retorno: str,
    codigo_n1: str,
    esperado: int,
) -> None:
    tabela = carregar_tabela_arquivo(_DIR_TABELAS / f"{arquitetura}.json")
    res = simular_codigo_nivel1(codigo_n1, tabela)
    assert res.parou_normalmente is True
    assert res.estado.registos[reg_retorno] == esperado


@pytest.mark.parametrize(
    ("arquitetura", "reg_retorno"),
    [
        ("x86_64", "registo_acumulador_64"),
        ("arm64", "registo_geral_0_64"),
        ("riscv64", "registo_geral_10_64"),
    ],
)
def test_execucao_simulada_nivel2_e_nivel3_64bits(
    arquitetura: str,
    reg_retorno: str,
) -> None:
    tabela = carregar_tabela_arquivo(_DIR_TABELAS / f"{arquitetura}.json")

    codigo_n2 = """
função somar_ate(inteiro_64 limite) devolve inteiro_64:
    inteiro_64 s = 0
    inteiro_64 i = 1
    enquanto i menor_ou_igual limite:
        s = s + i
        i = i + 1
    devolver s

função principal devolve inteiro_64:
    devolver somar_ate(10)
"""
    res_n2 = simular_codigo_nivel2(codigo_n2, tabela)
    assert res_n2.parou_normalmente is True
    assert res_n2.estado.registos[reg_retorno] == 55

    codigo_n3 = """
estrutura Caixa:
    inteiro_64 valor
    texto nome

função principal devolve inteiro_64:
    lista[texto] palavras = ["Luso", "Código"]
    adicionar(palavras, "2026")
    Caixa c = Caixa(40, palavras[1])
    devolver c.valor + comprimento(palavras)
"""
    res_n3 = simular_codigo_nivel3(codigo_n3, tabela)
    assert res_n3.parou_normalmente is True
    assert res_n3.estado.registos[reg_retorno] == 43
