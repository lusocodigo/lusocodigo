"""Auditoria de cobertura binária byte-a-byte e ponta-a-ponta para 8-bit e RISC-V64."""

from __future__ import annotations

from pathlib import Path

from empacotadores.binario_puro import gravar_binario_puro, gravar_intel_hex
from nucleo.desmontador import DesmontadorBinario
from nucleo.montador import montar_codigo_fonte
from nucleo.tabela import carregar_tabela_arquivo


def _tabela(nome: str) -> object:
    return carregar_tabela_arquivo(Path(f"tabelas_arquitetura/{nome}.json"))


def test_z80_instrucoes_hardware_e_ponta_a_ponta(tmp_path: Path) -> None:
    tab = carregar_tabela_arquivo(Path("tabelas_arquitetura/z80.json"))
    codigo = """
    .arquitetura "z80"
    .nível "1"
    inicio:
        MOVER_VALOR(ACUMULADOR, 0x2A)
        ESCREVER_PORTA_ES(0x10, ACUMULADOR)
        LER_PORTA_ES(ACUMULADOR, 0x10)
        INCREMENTAR(ACUMULADOR)
        COMPARAR(ACUMULADOR, 0x2B)
        SALTAR_SE_IGUAL(fim)
        DECREMENTAR_E_SALTAR(inicio)
    fim:
        PARAR_PROCESSADOR()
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
    assert "MOVER_VALOR" in mnems
    assert "ESCREVER_PORTA_ES" in mnems
    assert "PARAR_PROCESSADOR" in mnems


def test_mos6502_instrucoes_e_empacotamento(tmp_path: Path) -> None:
    tab = carregar_tabela_arquivo(Path("tabelas_arquitetura/mos6502.json"))
    codigo = """
    .arquitetura "mos6502"
    .nível "1"
    ORIGEM 0x0600
    inicio:
        LIMPAR_TRANSPORTE()
        MOVER_VALOR(ACUMULADOR, 0x05)
        SOMAR(ACUMULADOR, 0x03)
        DESLOCAR_ESQUERDA(ACUMULADOR)
        COMPARAR(ACUMULADOR, 0x10)
        SALTAR_SE_IGUAL(fim)
        NENHUMA_OPERAÇÃO()
    fim:
        RETORNAR()
    """
    res = montar_codigo_fonte(codigo, tabela=tab)
    # CLC=0x18, LDA #05=0xA9 0x05, ADC #03=0x69 0x03, ASL A=0x0A, CMP #10=0xC9 0x10
    assert res.codigo[:8] == bytes([0x18, 0xA9, 0x05, 0x69, 0x03, 0x0A, 0xC9, 0x10])
    assert res.codigo[-1] == 0x60

    bin_path = tmp_path / "prog_6502.bin"
    gravar_binario_puro(res, bin_path)
    assert bin_path.read_bytes() == res.codigo

    insts = DesmontadorBinario(tab).desmontar(res.codigo, endereco_base=0x0600)
    assert insts[0].mnemonica == "LIMPAR_TRANSPORTE"
    assert insts[-1].mnemonica == "RETORNAR"


def test_avr_pilha_subrotina_e_desmontagem(tmp_path: Path) -> None:
    tab = carregar_tabela_arquivo(Path("tabelas_arquitetura/avr.json"))
    codigo = """
    .arquitetura "avr"
    .nível "1"
    inicio:
        MOVER_VALOR(REGISTO_R16_8, 0x07)
        EMPILHAR(REGISTO_R16_8)
        INCREMENTAR(REGISTO_R16_8)
        DESEMPILHAR(REGISTO_R17_8)
        CHAMAR_ROTINA(aux)
        SALTAR(fim)
    aux:
        RETORNAR()
    fim:
        NENHUMA_OPERAÇÃO()
    """
    res = montar_codigo_fonte(codigo, tabela=tab)
    assert len(res.codigo) >= 16
    hex_path = tmp_path / "prog_avr.hex"
    gravar_intel_hex(res, hex_path)
    assert ":00000001FF" in hex_path.read_text(encoding="utf-8")

    insts = DesmontadorBinario(tab).desmontar(res.codigo, endereco_base=0)
    mnems = [i.mnemonica for i in insts]
    assert "MOVER_VALOR" in mnems
    assert "EMPILHAR" in mnems
    assert "DESEMPILHAR" in mnems
    assert "RETORNAR" in mnems


def test_riscv64_extensao_m_e_deslocamentos() -> None:
    tab = carregar_tabela_arquivo(Path("tabelas_arquitetura/riscv64.json"))
    codigo = """
    .arquitetura "riscv64"
    .nível "1"
    inicio:
        MOVER_VALOR(ACUMULADOR, 12)
        MOVER_VALOR(CONTADOR, 5)
        MULTIPLICAR(ACUMULADOR, CONTADOR)
        DIVIDIR(ACUMULADOR, CONTADOR)
        RESTO_DIVISÃO(ACUMULADOR, CONTADOR)
        DESLOCAR_ESQUERDA(ACUMULADOR, 2)
        DESLOCAR_DIREITA_ARITMÉTICO(ACUMULADOR, 1)
        RETORNAR()
    """
    res = montar_codigo_fonte(codigo, tabela=tab)
    assert len(res.codigo) == 8 * 4
    insts = DesmontadorBinario(tab).desmontar(res.codigo, endereco_base=0)
    mnems = [i.mnemonica for i in insts]
    assert "MULTIPLICAR" in mnems
    assert "DIVIDIR" in mnems
    assert "RESTO_DIVISÃO" in mnems
    assert "RETORNAR" in mnems
