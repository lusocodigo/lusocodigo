"""Testes P1 (Onda B): diretivas bare-metal, I32HEX, ELF64 .o e AVR/6502/Z80/RISC-V."""

from __future__ import annotations

import struct
from pathlib import Path

from empacotadores.binario_puro import empacotar_intel_hex
from empacotadores.objeto_elf import empacotar_elf64_objeto, gravar_elf64_objeto
from ferramentas.validacao_cruzada import _executar_objdump, objdump_disponivel
from nucleo.montador import montar_codigo_fonte
from nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo

_DIR_TABELAS = Path(__file__).resolve().parent.parent / "tabelas_arquitetura"


def test_bare_metal_origem_bytes_palavras_e_i32hex() -> None:
    tabela_6502 = carregar_tabela_arquivo(_DIR_TABELAS / "mos6502.json")
    codigo = """
    ORIGEM 0x8000
inicio:
    MOVER_VALOR(ACUMULADOR, 0x42)
    GUARDAR_MEMÓRIA([0x0010], ACUMULADOR)
    ORIGEM 0x8008
tabela:
    BYTES "LUSO", 0
    PALAVRAS 0x1234
"""
    res = montar_codigo_fonte(codigo, tabela_6502)
    assert res.endereco_base == 0x8000
    assert res.simbolos["inicio"] == 0x8000
    assert res.simbolos["tabela"] == 0x8008
    # A9 42 (2B) + 85 10 (2B) + 4 NOPs (EA * 4) + "LUSO\0" + 34 12
    esperado = bytes.fromhex("A9428510EAEAEAEA") + b"LUSO\x00\x34\x12"
    assert res.codigo == esperado

    # I8HEX (< 64 KiB) não deve emitir registo tipo 04
    hex_i8 = empacotar_intel_hex(res)
    assert ":02000004" not in hex_i8
    assert hex_i8.startswith(":0F800000")

    # I32HEX (> 64 KiB) deve emitir registo tipo 04
    tabela_x64 = carregar_tabela_arquivo(_DIR_TABELAS / "x86_64.json")
    res_alto = montar_codigo_fonte("ORIGEM 0x10000\nNENHUMA_OPERAÇÃO\n", tabela_x64)
    hex_i32 = empacotar_intel_hex(res_alto)
    assert ":020000040001F9" in hex_i32
    assert ":01000000906F" in hex_i32


def test_elf64_objeto_relocavel_x86_64_e_riscv64(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo_x64 = """
soma:
    MOVER_REGISTO(ACUMULADOR, ARGUMENTO_1)
    SOMAR(ACUMULADOR, ARGUMENTO_2)
    RETORNAR
"""
    res = montar_codigo_fonte(codigo_x64, tabela_x86_64)
    obj_bytes = empacotar_elf64_objeto(res)
    assert obj_bytes[:4] == b"\x7fELF"
    e_type, e_machine = struct.unpack_from("<HH", obj_bytes, 16)
    assert e_type == 1  # ET_REL
    assert e_machine == 62  # EM_X86_64

    caminho_o = tmp_path / "soma.o"
    gravar_elf64_objeto(res, caminho_o)

    tabela_rv = carregar_tabela_arquivo(_DIR_TABELAS / "riscv64.json")
    res_rv = montar_codigo_fonte("inicio:\n    MOVER_VALOR(ACUMULADOR, 7)\n    RETORNAR\n", tabela_rv)
    obj_rv = empacotar_elf64_objeto(res_rv)
    e_type_rv, e_machine_rv = struct.unpack_from("<HH", obj_rv, 16)
    assert e_type_rv == 1
    assert e_machine_rv == 243  # EM_RISCV

    disp, _ = objdump_disponivel()
    if disp:
        out = _executar_objdump(["-t", "-d"], caminho_o)
        assert "soma" in out
        assert "ret" in out


def test_avr_hardware_completo_byte_a_byte() -> None:
    tabela_avr = carregar_tabela_arquivo(_DIR_TABELAS / "avr.json")
    codigo = """
    ATIVAR_INTERRUPÇÕES
    ATIVAR_BIT_PORTA(5, 3)
    LIMPAR_BIT_PORTA(5, 3)
    LER_PORTA_ES(REGISTO_R16_8, 0x16)
    ESCREVER_PORTA_ES(0x18, REGISTO_R16_8)
    CARREGAR_MEMÓRIA(REGISTO_R17_8, [0x0100])
    GUARDAR_MEMÓRIA([0x0100], REGISTO_R17_8)
    MULTIPLICAR(REGISTO_R16_8, REGISTO_R17_8)
    DESLOCAR_DIREITA_LÓGICO(REGISTO_R16_8)
    INVERTER_BITS(REGISTO_R16_8)
    DESATIVAR_INTERRUPÇÕES
    RETORNAR_INTERRUPÇÃO
"""
    res = montar_codigo_fonte(codigo, tabela_avr)
    esperado = bytes.fromhex(
        "7894"      # SEI
        "2B9A"      # SBI 5, 3
        "2B98"      # CBI 5, 3
        "06B3"      # IN r16, 0x16
        "08BB"      # OUT 0x18, r16
        "10910001"  # LDS r17, 0x0100
        "10930001"  # STS 0x0100, r17
        "019F"      # MUL r16, r17
        "0695"      # LSR r16
        "0095"      # COM r16
        "F894"      # CLI
        "1895"      # RETI
    )
    assert res.codigo == esperado


def test_mos6502_e_z80_byte_a_byte() -> None:
    tabela_6502 = carregar_tabela_arquivo(_DIR_TABELAS / "mos6502.json")
    codigo_6502 = """
    ORIGEM 0x8000
    MOVER_VALOR(ACUMULADOR, 10)
    LIMPAR_TRANSPORTE
    SOMAR(ACUMULADOR, 5)
    GUARDAR_MEMÓRIA([0x0040], ACUMULADOR)
    GUARDAR_MEMÓRIA([0x2000], ACUMULADOR)
    COMPARAR(ACUMULADOR, 15)
    SALTAR_SE_IGUAL(ok)
    INTERRUPÇÃO_SOFTWARE
ok:
    RETORNAR
"""
    res_6502 = montar_codigo_fonte(codigo_6502, tabela_6502)
    assert res_6502.codigo == bytes.fromhex(
        "A90A"      # LDA #10
        "18"        # CLC
        "6905"      # ADC #5
        "8540"      # STA $40
        "8D0020"    # STA $2000
        "C90F"      # CMP #15
        "F001"      # BEQ +1 (salta BRK)
        "00"        # BRK
        "60"        # RTS
    )

    tabela_z80 = carregar_tabela_arquivo(_DIR_TABELAS / "z80.json")
    codigo_z80 = """
    MOVER_VALOR(REGISTO_HL_16, 0x4000)
    MOVER_VALOR(ACUMULADOR, 0x55)
    GUARDAR_MEMÓRIA([REGISTO_HL_16], ACUMULADOR)
    ESCREVER_PORTA_ES(0xFE, ACUMULADOR)
    COMPARAR(ACUMULADOR, 0x55)
    SALTAR_SE_IGUAL(fim)
    NENHUMA_OPERAÇÃO
fim:
    PARAR_PROCESSADOR
"""
    res_z80 = montar_codigo_fonte(codigo_z80, tabela_z80)
    assert res_z80.codigo == bytes.fromhex(
        "210040"    # LD HL, 0x4000
        "3E55"      # LD A, 0x55
        "77"        # LD (HL), A
        "D3FE"      # OUT (0xFE), A
        "FE55"      # CP 0x55
        "2801"      # JR Z, +1
        "00"        # NOP
        "76"        # HALT
    )


def test_riscv64_rv64im_byte_a_byte() -> None:
    tabela_rv = carregar_tabela_arquivo(_DIR_TABELAS / "riscv64.json")
    codigo_rv = """
    MOVER_VALOR(REGISTO_X10_64, 6)
    MOVER_VALOR(REGISTO_X11_64, 7)
    MULTIPLICAR(REGISTO_X10_64, REGISTO_X11_64)
    SALTAR_SE_IGUAL(REGISTO_X10_64, REGISTO_X11_64, fim)
    SOMAR(REGISTO_X10_64, 1)
fim:
    RETORNAR
"""
    res_rv = montar_codigo_fonte(codigo_rv, tabela_rv)
    # ADDI a0, x0, 6 -> 0x00600513 -> 13056000
    # ADDI a1, x0, 7 -> 0x00700593 -> 93057000
    # MUL a0, a0, a1 -> 0x02B50533 -> 3305B502
    # BEQ a0, a1, +8 -> 0x00B50463 -> 6304B500
    # ADDI a0, a0, 1 -> 0x00150513 -> 13051500
    # RET            -> 0x00008067 -> 67800000
    assert res_rv.codigo == bytes.fromhex("13056000930570003305B5026304B5001305150067800000")
