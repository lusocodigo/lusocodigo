"""Testes P2 (Onda C): Desmontador Automático, Raio-X Pedagógico e Simulador."""

from __future__ import annotations

from pathlib import Path

import pytest

from ferramentas.cli import executar_cli
from ferramentas.raio_x import gerar_relatorio_raio_x
from nucleo.desmontador import DesmontadorBinario
from nucleo.modelo_ir import InstrucaoMontagem
from nucleo.montador import montar_codigo_fonte
from nucleo.motor_binario import MotorBinario
from nucleo.simulador import simular_codigo_nivel1, simular_codigo_nivel2
from nucleo.tabela import carregar_tabela_arquivo

_DIR_TABELAS = Path(__file__).resolve().parent.parent / "tabelas_arquitetura"


@pytest.mark.parametrize(
    ("arquivo_tabela", "codigo"),
    [
        (
            "x86_64.json",
            """
inicio:
    MOVER_VALOR(ACUMULADOR, 10)
    SOMAR(ACUMULADOR, 5)
    COMPARAR(ACUMULADOR, 15)
    SALTAR_SE_IGUAL(fim)
    NENHUMA_OPERAÇÃO
fim:
    RETORNAR
""",
        ),
        (
            "arm64.json",
            """
inicio:
    MOVER_VALOR(REGISTO_X0_64, 10)
    SOMAR(REGISTO_X0_64, 5)
    COMPARAR(REGISTO_X0_64, 15)
    SALTAR_SE_IGUAL(fim)
    NENHUMA_OPERAÇÃO
fim:
    RETORNAR
""",
        ),
        (
            "avr.json",
            """
inicio:
    MOVER_VALOR(REGISTO_R16_8, 42)
    ATIVAR_BIT_PORTA(5, 3)
    DECREMENTAR(REGISTO_R16_8)
    SALTAR_SE_DIFERENTE(inicio)
    RETORNAR
""",
        ),
        (
            "mos6502.json",
            """
    ORIGEM 0x8000
inicio:
    MOVER_VALOR(ACUMULADOR, 12)
    GUARDAR_MEMÓRIA([0x0040], ACUMULADOR)
    SALTAR_SE_DIFERENTE(inicio)
    RETORNAR
""",
        ),
        (
            "z80.json",
            """
inicio:
    MOVER_VALOR(REGISTO_HL_16, 0x4000)
    MOVER_VALOR(ACUMULADOR, 0x55)
    ESCREVER_PORTA_ES(0xFE, ACUMULADOR)
    PARAR_PROCESSADOR
""",
        ),
        (
            "riscv64.json",
            """
inicio:
    MOVER_VALOR(REGISTO_X10_64, 6)
    MOVER_VALOR(REGISTO_X11_64, 7)
    MULTIPLICAR(REGISTO_X10_64, REGISTO_X11_64)
    SALTAR_SE_IGUAL(REGISTO_X10_64, REGISTO_X11_64, fim)
    SOMAR(REGISTO_X10_64, 1)
fim:
    RETORNAR
""",
        ),
    ],
)
def test_desmontador_round_trip_todas_arquiteturas(arquivo_tabela: str, codigo: str) -> None:
    tabela = carregar_tabela_arquivo(_DIR_TABELAS / arquivo_tabela)
    res = montar_codigo_fonte(codigo, tabela)
    desmontador = DesmontadorBinario(tabela)
    desmontadas = desmontador.desmontar(
        res.codigo,
        endereco_base=res.endereco_base,
        simbolos=res.simbolos,
    )
    assert desmontadas
    assert all(d.mnemonica != "BYTES" for d in desmontadas)
    assert all(len(d.mapa_bits) > 0 for d in desmontadas)

    # Re-montar a partir das instruções desmontadas deve produzir exatamente os mesmos bytes!
    motor = MotorBinario(tabela)
    reemitido = bytearray()
    for d in desmontadas:
        reemitido.extend(
            motor.codificar_instrucao(
                InstrucaoMontagem(mnemonica=d.mnemonica, operandos=d.operandos),
                simbolos=res.simbolos,
                endereco_atual=d.endereco,
                endereco_base=res.endereco_base,
            )
        )
    assert bytes(reemitido) == res.codigo


def test_raio_x_pedagogico_e_cli_inspecionar(tmp_path: Path, capsys) -> None:
    tabela_x64 = carregar_tabela_arquivo(_DIR_TABELAS / "x86_64.json")
    codigo_n3 = """
FUNÇÃO principal() -> INTEIRO_64:
    TEXTO msg = inteiro_para_texto(20 + 22)
    escrever_linha(msg)
    DEVOLVER 42
"""
    rel = gerar_relatorio_raio_x(codigo_n3, tabela_x64)
    assert "RAIO-X PEDAGÓGICO LUSOCÓDIGO" in rel
    assert "Camada Intermédia Nível 2" in rel
    assert "Código Máquina e Mapa de Bits" in rel
    assert "MOVER_VALOR" in rel

    arq = tmp_path / "insp.luso"
    arq.write_text(codigo_n3, encoding="utf-8")
    rc = executar_cli(["inspecionar", str(arq), "--alvo", "x86_64"])
    assert rc == 0
    captured = capsys.readouterr()
    assert "RAIO-X PEDAGÓGICO LUSOCÓDIGO" in captured.out


def test_simulador_avr_6502_z80_riscv_e_nivel2(tmp_path: Path, capsys) -> None:
    # 1. AVR com porta E/S e ciclo
    tabela_avr = carregar_tabela_arquivo(_DIR_TABELAS / "avr.json")
    prog_avr = """
    MOVER_VALOR(REGISTO_R16_8, 4)
    ATIVAR_BIT_PORTA(5, 2)
ciclo:
    DECREMENTAR(REGISTO_R16_8)
    SALTAR_SE_DIFERENTE(ciclo)
    ESCREVER_PORTA_ES(0x18, REGISTO_R16_8)
    DORMIR_PROCESSADOR
"""
    sim_avr = simular_codigo_nivel1(prog_avr, tabela_avr)
    assert sim_avr.parou_normalmente is True
    assert sim_avr.estado.registos["REGISTO_R16_8"] == 0
    assert sim_avr.estado.portas_es[5] == 4
    assert sim_avr.estado.portas_es[0x18] == 0
    assert len(sim_avr.trace) > 4

    # 2. MOS 6502 com página zero e soma
    tabela_6502 = carregar_tabela_arquivo(_DIR_TABELAS / "mos6502.json")
    prog_6502 = """
    ORIGEM 0x8000
    MOVER_VALOR(ACUMULADOR, 10)
    LIMPAR_TRANSPORTE
    SOMAR(ACUMULADOR, 32)
    GUARDAR_MEMÓRIA([0x0040], ACUMULADOR)
    INTERRUPÇÃO_SOFTWARE
"""
    sim_6502 = simular_codigo_nivel1(prog_6502, tabela_6502)
    assert sim_6502.estado.registos["REGISTO_A_8"] == 42
    assert sim_6502.estado.memoria[0x0040] == 42

    # 3. Z80 com portas E/S
    tabela_z80 = carregar_tabela_arquivo(_DIR_TABELAS / "z80.json")
    prog_z80 = """
    MOVER_VALOR(ACUMULADOR, 20)
    SOMAR(ACUMULADOR, 22)
    ESCREVER_PORTA_ES(0xFE, ACUMULADOR)
    PARAR_PROCESSADOR
"""
    sim_z80 = simular_codigo_nivel1(prog_z80, tabela_z80)
    assert sim_z80.estado.registos["REGISTO_A_8"] == 42
    assert sim_z80.estado.portas_es[0xFE] == 42

    # 4. RISC-V RV64IM com chamada e multiplicação
    tabela_rv = carregar_tabela_arquivo(_DIR_TABELAS / "riscv64.json")
    prog_rv = """
    MOVER_VALOR(REGISTO_X10_64, 6)
    MOVER_VALOR(REGISTO_X11_64, 7)
    CHAMAR_ROTINA(mult)
    CHAMADA_SISTEMA
mult:
    MULTIPLICAR(REGISTO_X10_64, REGISTO_X11_64)
    RETORNAR
"""
    sim_rv = simular_codigo_nivel1(prog_rv, tabela_rv)
    assert sim_rv.estado.registos["REGISTO_X10_64"] == 42

    # 5. Nível 2 simulado em x86_64 e CLI simular
    tabela_x64 = carregar_tabela_arquivo(_DIR_TABELAS / "x86_64.json")
    prog_n2 = """
FUNÇÃO fatorial(INTEIRO_64 n) -> INTEIRO_64:
    SE n <= 1:
        DEVOLVER 1
    DEVOLVER n * fatorial(n - 1)

FUNÇÃO principal() -> INTEIRO_64:
    DEVOLVER fatorial(5)
"""
    sim_n2 = simular_codigo_nivel2(prog_n2, tabela_x64)
    assert sim_n2.estado.registos["REGISTO_RAX_64"] == 120

    arq = tmp_path / "sim.luso"
    arq.write_text(prog_avr, encoding="utf-8")
    rc = executar_cli(["simular", str(arq), "--alvo", "avr", "--trace"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Simulação (avr)" in out
    assert "ATIVAR_BIT_PORTA" in out
