"""Testes P1 (Onda B): diretivas bare-metal, I32HEX, ELF64 .o e AVR/6502/Z80/RISC-V."""

from __future__ import annotations

import struct
from pathlib import Path

from lusocodigo.empacotadores.binario_puro import empacotar_intel_hex
from lusocodigo.empacotadores.objeto_linux import empacotar_elf64_objeto, gravar_elf64_objeto
from lusocodigo.ferramentas.validacao_cruzada import _executar_objdump, objdump_disponivel
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas

_DIR_TABELAS = obter_diretorio_tabelas()


def test_bare_metal_origem_bytes_palavras_e_i32hex() -> None:
    tabela_6502 = carregar_tabela_arquivo(_DIR_TABELAS / "mos6502.json")
    codigo = """
    origem 0x8000
inicio:
    mover_valor 0x42, acumulador
    guardar_memória acumulador, [0x0010]
    origem 0x8008
tabela:
    octetos "LUSO", 0
    palavras 0x1234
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
    res_alto = montar_codigo_fonte("origem 0x10000\nnenhuma_operação\n", tabela_x64)
    hex_i32 = empacotar_intel_hex(res_alto)
    assert ":020000040001F9" in hex_i32
    assert ":01000000906F" in hex_i32


def test_elf64_objeto_relocavel_x86_64_e_riscv64(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo_x64 = """
soma:
    mover_registo argumento_1, acumulador
    somar argumento_2, acumulador
    retornar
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
    res_rv = montar_codigo_fonte("inicio:\n    mover_valor 7, acumulador\n    retornar\n", tabela_rv)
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
    ativar_interrupções
    ativar_bit_porta 5, 3
    limpar_bit_porta 5, 3
    ler_porta_entrada_saída 0x16, registo_geral_16_8
    escrever_porta_entrada_saída registo_geral_16_8, 0x18
    carregar_memória [0x0100], registo_geral_17_8
    guardar_memória registo_geral_17_8, [0x0100]
    multiplicar registo_geral_17_8, registo_geral_16_8
    deslocar_direita_lógico registo_geral_16_8
    inverter_bits registo_geral_16_8
    desativar_interrupções
    retornar_interrupção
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
    origem 0x8000
    mover_valor 10, acumulador
    limpar_transporte
    somar 5, acumulador
    guardar_memória acumulador, [0x0040]
    guardar_memória acumulador, [0x2000]
    comparar acumulador, 15
    saltar_se_igual ok
    interrupção_programa
ok:
    retornar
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
    mover_valor 0x4000, registo_par_hl_16
    mover_valor 0x55, acumulador
    guardar_memória acumulador, [registo_par_hl_16]
    escrever_porta_entrada_saída acumulador, 0xFE
    comparar acumulador, 0x55
    saltar_se_igual fim
    nenhuma_operação
fim:
    parar_processador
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
    mover_valor 6, registo_geral_10_64
    mover_valor 7, registo_geral_11_64
    multiplicar registo_geral_11_64, registo_geral_10_64
    saltar_se_igual registo_geral_10_64, registo_geral_11_64, fim
    somar 1, registo_geral_10_64
fim:
    retornar
"""
    res_rv = montar_codigo_fonte(codigo_rv, tabela_rv)
    # ADDI a0, x0, 6 -> 0x00600513 -> 13056000
    # ADDI a1, x0, 7 -> 0x00700593 -> 93057000
    # MUL a0, a0, a1 -> 0x02B50533 -> 3305B502
    # BEQ a0, a1, +8 -> 0x00B50463 -> 6304B500
    # ADDI a0, a0, 1 -> 0x00150513 -> 13051500
    # RET            -> 0x00008067 -> 67800000
    assert res_rv.codigo == bytes.fromhex("13056000930570003305B5026304B5001305150067800000")
