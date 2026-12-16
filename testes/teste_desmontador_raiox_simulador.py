"""Testes P2 (Onda C): Desmontador Automático, Raio-X Pedagógico e Simulador."""

from __future__ import annotations

from pathlib import Path

import pytest

from lusocodigo.ferramentas.linha_comandos import executar_cli
from lusocodigo.ferramentas.raio_x import gerar_relatorio_raio_x
from lusocodigo.nucleo.desmontador import DesmontadorBinario
from lusocodigo.nucleo.representacao_intermedia import InstrucaoMontagem
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.motor_binario import MotorBinario
from lusocodigo.nucleo.simulador import simular_codigo_nivel1, simular_codigo_nivel2
from lusocodigo.nucleo.tabela import carregar_tabela_arquivo
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas

_DIR_TABELAS = obter_diretorio_tabelas()


@pytest.mark.parametrize(
    ("arquivo_tabela", "codigo"),
    [
        (
            "x86_64.json",
            """
inicio:
    mover_valor 10, acumulador
    somar 5, acumulador
    comparar acumulador, 15
    saltar_se_igual fim
    nenhuma_operação
fim:
    retornar
""",
        ),
        (
            "arm64.json",
            """
inicio:
    mover_valor 10, registo_geral_0_64
    somar 5, registo_geral_0_64
    comparar registo_geral_0_64, 15
    saltar_se_igual fim
    nenhuma_operação
fim:
    retornar
""",
        ),
        (
            "avr.json",
            """
inicio:
    mover_valor 42, registo_geral_16_8
    ativar_bit_porta 5, 3
    decrementar registo_geral_16_8
    saltar_se_diferente inicio
    retornar
""",
        ),
        (
            "mos6502.json",
            """
    origem 0x8000
inicio:
    mover_valor 12, acumulador
    guardar_memória acumulador, [0x0040]
    saltar_se_diferente inicio
    retornar
""",
        ),
        (
            "z80.json",
            """
inicio:
    mover_valor 0x4000, registo_par_hl_16
    mover_valor 0x55, acumulador
    escrever_porta_entrada_saída acumulador, 0xFE
    parar_processador
""",
        ),
        (
            "riscv64.json",
            """
inicio:
    mover_valor 6, registo_geral_10_64
    mover_valor 7, registo_geral_11_64
    multiplicar registo_geral_11_64, registo_geral_10_64
    saltar_se_igual registo_geral_10_64, registo_geral_11_64, fim
    somar 1, registo_geral_10_64
fim:
    retornar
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
    assert all(d.mnemonica != "octetos" for d in desmontadas)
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


def test_raio_x_pedagogico_e_cli_inspecionar(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    tabela_x64 = carregar_tabela_arquivo(_DIR_TABELAS / "x86_64.json")
    codigo_n3 = """
função principal devolve inteiro_64:
    texto msg = inteiro_para_texto(20 + 22)
    escrever_linha(msg)
    devolver 42
"""
    rel = gerar_relatorio_raio_x(codigo_n3, tabela_x64)
    assert "RAIO-X PEDAGÓGICO LUSOCÓDIGO" in rel
    assert "Camada Intermédia Nível 2" in rel
    assert "Código Máquina e Mapa de Bits" in rel
    assert "mover_valor" in rel

    arq = tmp_path / "insp.luso"
    arq.write_text(codigo_n3, encoding="utf-8")
    rc = executar_cli(["inspecionar", str(arq), "arquitetura", "x86_64"])
    assert rc == 0
    captured = capsys.readouterr()
    assert "RAIO-X PEDAGÓGICO LUSOCÓDIGO" in captured.out


def test_simulador_avr_6502_z80_riscv_e_nivel2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 1. AVR com porta E/S e ciclo
    tabela_avr = carregar_tabela_arquivo(_DIR_TABELAS / "avr.json")
    prog_avr = """
    mover_valor 4, registo_geral_16_8
    ativar_bit_porta 5, 2
ciclo:
    decrementar registo_geral_16_8
    saltar_se_diferente ciclo
    escrever_porta_entrada_saída registo_geral_16_8, 0x18
    dormir_processador
"""
    sim_avr = simular_codigo_nivel1(prog_avr, tabela_avr)
    assert sim_avr.parou_normalmente is True
    assert sim_avr.estado.registos["registo_geral_16_8"] == 0
    assert sim_avr.estado.portas_es[5] == 4
    assert sim_avr.estado.portas_es[0x18] == 0
    assert len(sim_avr.trace) > 4

    # 2. MOS 6502 com página zero e soma
    tabela_6502 = carregar_tabela_arquivo(_DIR_TABELAS / "mos6502.json")
    prog_6502 = """
    origem 0x8000
    mover_valor 10, acumulador
    limpar_transporte
    somar 32, acumulador
    guardar_memória acumulador, [0x0040]
    interrupção_programa
"""
    sim_6502 = simular_codigo_nivel1(prog_6502, tabela_6502)
    assert sim_6502.estado.registos["registo_acumulador_8"] == 42
    assert sim_6502.estado.memoria[0x0040] == 42

    # 3. Z80 com portas E/S
    tabela_z80 = carregar_tabela_arquivo(_DIR_TABELAS / "z80.json")
    prog_z80 = """
    mover_valor 20, acumulador
    somar 22, acumulador
    escrever_porta_entrada_saída acumulador, 0xFE
    parar_processador
"""
    sim_z80 = simular_codigo_nivel1(prog_z80, tabela_z80)
    assert sim_z80.estado.registos["registo_acumulador_8"] == 42
    assert sim_z80.estado.portas_es[0xFE] == 42

    # 4. RISC-V RV64IM com chamada e multiplicação
    tabela_rv = carregar_tabela_arquivo(_DIR_TABELAS / "riscv64.json")
    prog_rv = """
    mover_valor 6, registo_geral_10_64
    mover_valor 7, registo_geral_11_64
    chamar_rotina mult
    chamada_sistema
mult:
    multiplicar registo_geral_11_64, registo_geral_10_64
    retornar
"""
    sim_rv = simular_codigo_nivel1(prog_rv, tabela_rv)
    assert sim_rv.estado.registos["registo_geral_10_64"] == 42

    # 5. Nível 2 simulado em x86_64 e CLI simular
    tabela_x64 = carregar_tabela_arquivo(_DIR_TABELAS / "x86_64.json")
    prog_n2 = """
função fatorial(inteiro_64 n) devolve inteiro_64:
    se n menor_ou_igual 1:
        devolver 1
    devolver n * fatorial(n - 1)

função principal devolve inteiro_64:
    devolver fatorial(5)
"""
    sim_n2 = simular_codigo_nivel2(prog_n2, tabela_x64)
    assert sim_n2.estado.registos["registo_acumulador_64"] == 120

    arq = tmp_path / "sim.luso"
    arq.write_text(prog_avr, encoding="utf-8")
    rc = executar_cli(["simular", str(arq), "arquitetura", "avr", "com", "rastreio"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Simulação (avr)" in out
    assert "ativar_bit_porta" in out
