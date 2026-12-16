"""Auditoria de cobertura binária byte-a-byte e ponta-a-ponta para 8-bit e RISC-V64."""

from __future__ import annotations

from pathlib import Path

from lusocodigo.empacotadores.binario_puro import gravar_binario_puro, gravar_intel_hex
from lusocodigo.nucleo.desmontador import DesmontadorBinario
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.tabela import carregar_tabela_arquivo
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas


def _tabela(nome: str) -> object:
    return carregar_tabela_arquivo((obter_diretorio_tabelas() / f"{nome}.json"))


def test_z80_instrucoes_hardware_e_ponta_a_ponta(tmp_path: Path) -> None:
    tab = carregar_tabela_arquivo((obter_diretorio_tabelas() / "z80.json"))
    codigo = """
    .arquitetura "z80"
    .nível "1"
    inicio:
        mover_valor 0x2A, acumulador
        escrever_porta_entrada_saída acumulador, 0x10
        ler_porta_entrada_saída 0x10, acumulador
        incrementar acumulador
        comparar acumulador, 0x2B
        saltar_se_igual fim
        decrementar_e_saltar inicio
    fim:
        parar_processador
    """
    res = montar_codigo_fonte(codigo, tabela=tab)
    # 0x3E 0x2A | 0xD3 0x10 | 0xDB 0x10 | 0x3C | 0xFE 0x2B | 0xCA .. | 0x10 .. | 0x76
    assert res.codigo[:8] == bytes([0x3E, 0x2A, 0xD3, 0x10, 0xDB, 0x10, 0x3C, 0xFE])
    assert res.codigo[-1] == 0x76

    hex_path = tmp_path / "prog_z80.hex"
    gravar_intel_hex(res, hex_path)
    assert hex_path.read_text(encoding="utf-8").startswith(":")

    insts = DesmontadorBinario(tab).desmontar(res.codigo, endereco_base=0)
    mnems = [i.mnemonica for i in insts]
    assert "mover_valor" in mnems
    assert "escrever_porta_entrada_saída" in mnems
    assert "parar_processador" in mnems


def test_mos6502_instrucoes_e_empacotamento(tmp_path: Path) -> None:
    tab = carregar_tabela_arquivo((obter_diretorio_tabelas() / "mos6502.json"))
    codigo = """
    .arquitetura "mos6502"
    .nível "1"
    origem 0x0600
    inicio:
        limpar_transporte
        mover_valor 0x05, acumulador
        somar 0x03, acumulador
        deslocar_esquerda acumulador
        comparar acumulador, 0x10
        saltar_se_igual fim
        nenhuma_operação
    fim:
        retornar
    """
    res = montar_codigo_fonte(codigo, tabela=tab)
    # CLC=0x18, LDA #05=0xA9 0x05, ADC #03=0x69 0x03, ASL A=0x0A, CMP #10=0xC9 0x10
    assert res.codigo[:8] == bytes([0x18, 0xA9, 0x05, 0x69, 0x03, 0x0A, 0xC9, 0x10])
    assert res.codigo[-1] == 0x60

    bin_path = tmp_path / "prog_6502.bin"
    gravar_binario_puro(res, bin_path)
    assert bin_path.read_bytes() == res.codigo

    insts = DesmontadorBinario(tab).desmontar(res.codigo, endereco_base=0x0600)
    assert insts[0].mnemonica == "limpar_transporte"
    assert insts[-1].mnemonica == "retornar"


def test_avr_pilha_subrotina_e_desmontagem(tmp_path: Path) -> None:
    tab = carregar_tabela_arquivo((obter_diretorio_tabelas() / "avr.json"))
    codigo = """
    .arquitetura "avr"
    .nível "1"
    inicio:
        mover_valor 0x07, registo_geral_16_8
        empilhar registo_geral_16_8
        incrementar registo_geral_16_8
        desempilhar registo_geral_17_8
        chamar_rotina aux
        saltar fim
    aux:
        retornar
    fim:
        nenhuma_operação
    """
    res = montar_codigo_fonte(codigo, tabela=tab)
    assert len(res.codigo) >= 16
    hex_path = tmp_path / "prog_avr.hex"
    gravar_intel_hex(res, hex_path)
    assert ":00000001FF" in hex_path.read_text(encoding="utf-8")

    insts = DesmontadorBinario(tab).desmontar(res.codigo, endereco_base=0)
    mnems = [i.mnemonica for i in insts]
    assert "mover_valor" in mnems
    assert "empilhar" in mnems
    assert "desempilhar" in mnems
    assert "retornar" in mnems


def test_riscv64_extensao_m_e_deslocamentos() -> None:
    tab = carregar_tabela_arquivo((obter_diretorio_tabelas() / "riscv64.json"))
    codigo = """
    .arquitetura "riscv64"
    .nível "1"
    inicio:
        mover_valor 12, acumulador
        mover_valor 5, contador
        multiplicar contador, acumulador
        dividir contador, acumulador
        resto_divisão contador, acumulador
        deslocar_esquerda 2, acumulador
        deslocar_direita_aritmético 1, acumulador
        retornar
    """
    res = montar_codigo_fonte(codigo, tabela=tab)
    assert len(res.codigo) == 8 * 4
    insts = DesmontadorBinario(tab).desmontar(res.codigo, endereco_base=0)
    mnems = [i.mnemonica for i in insts]
    assert "multiplicar" in mnems
    assert "dividir" in mnems
    assert "resto_divisão" in mnems
    assert "retornar" in mnems
