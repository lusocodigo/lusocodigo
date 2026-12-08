"""Testes do empacotador Mach-O 64-bit, da arquitetura AVR (16-bit Harvard) e prova tri-arquitetura."""

from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

import pytest

from empacotadores.binario_puro import empacotar_intel_hex
from empacotadores.elf import empacotar_elf64_executavel
from empacotadores.macho import empacotar_macho64_executavel
from empacotadores.pe import gravar_pe_executavel
from ferramentas.cli import executar_cli
from nucleo.modelo_ir import (
    DefinicaoEtiqueta,
    InstrucaoMontagem,
    OperandoEtiqueta,
    OperandoImediato,
    OperandoRegisto,
)
from nucleo.montador import montar_ficheiro
from nucleo.motor_binario import MotorBinario
from nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo


@pytest.fixture(scope="module")
def tabela_avr(diretorio_raiz: Path) -> TabelaArquitetura:
    return carregar_tabela_arquivo(diretorio_raiz / "tabelas_arquitetura" / "avr.json")


@pytest.mark.binario
@pytest.mark.parametrize(
    ("fixture_nome", "cpu_esperado"),
    [
        ("tabela_x86_64", 16777223),  # CPU_TYPE_X86_64
        ("tabela_arm64", 16777228),   # CPU_TYPE_ARM64
    ],
)
def test_macho64_por_arquitetura(
    request: pytest.FixtureRequest,
    tmp_path: Path,
    fixture_nome: str,
    cpu_esperado: int,
) -> None:
    tabela: TabelaArquitetura = request.getfixturevalue(fixture_nome)
    luso = tmp_path / "m.luso"
    luso.write_text("MOVER_VALOR(ACUMULADOR, 42)\nRETORNAR()\n", encoding="utf-8")
    res = montar_ficheiro(luso, tabela)
    macho = empacotar_macho64_executavel(res)

    magic, cputype, _sub, filetype, ncmds = struct.unpack_from("<IiiII", macho, 0)
    assert magic == 0xFEEDFACF
    assert cputype == cpu_esperado
    assert filetype == 2  # MH_EXECUTE
    assert ncmds == 12
    _secname, _segname, _addr, sec_size, sec_offset = struct.unpack_from("<16s16sQQI", macho, 32 + 72 + 72)
    assert macho[sec_offset : sec_offset + sec_size] == res.codigo

    out_cli = tmp_path / f"{fixture_nome}.macho"
    alvo_cli = "x86_64" if fixture_nome == "tabela_x86_64" else "arm64"
    assert executar_cli(["compilar", str(luso), "--alvo", alvo_cli, "--formato", "macho", "-o", str(out_cli)]) == 0
    assert out_cli.read_bytes() == macho


@pytest.mark.binario
@pytest.mark.parametrize(
    ("mnemonica", "operandos", "hex_esperado"),
    [
        ("MOVER_VALOR", (OperandoRegisto("ACUMULADOR"), OperandoImediato(42)), "0AE2"),
        ("MOVER_REGISTO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "022F"),
        ("SOMAR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "020F"),
        ("SUBTRAIR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "021B"),
        ("SUBTRAIR", (OperandoRegisto("ACUMULADOR"), OperandoImediato(5)), "0550"),
        ("INCREMENTAR", (OperandoRegisto("CONTADOR"),), "2395"),
        ("DECREMENTAR", (OperandoRegisto("CONTADOR"),), "2A95"),
        ("E_LÓGICO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "0223"),
        ("OU_LÓGICO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "022B"),
        ("OU_EXCLUSIVO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("ACUMULADOR")), "0027"),
        ("COMPARAR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "0217"),
        ("COMPARAR", (OperandoRegisto("CONTADOR"), OperandoImediato(0)), "2030"),
        ("EMPILHAR", (OperandoRegisto("ACUMULADOR"),), "0F93"),
        ("DESEMPILHAR", (OperandoRegisto("ACUMULADOR"),), "0F91"),
        ("RETORNAR", (), "0895"),
        ("NENHUMA_OPERAÇÃO", (), "0000"),
    ],
)
def test_codificacao_exata_avr(
    tabela_avr: TabelaArquitetura,
    mnemonica: str,
    operandos: tuple[object, ...],
    hex_esperado: str,
) -> None:
    motor = MotorBinario(tabela_avr)
    gerado = motor.codificar_instrucao(
        InstrucaoMontagem(mnemonica=mnemonica, operandos=operandos)  # type: ignore[arg-type]
    )
    assert gerado.hex().upper() == hex_esperado


@pytest.mark.binario
def test_saltos_harvard_palavra_16_avr(tabela_avr: TabelaArquitetura) -> None:
    motor = MotorBinario(tabela_avr)
    programa = [
        DefinicaoEtiqueta("inicio"),
        InstrucaoMontagem("SALTAR_SE_IGUAL", (OperandoEtiqueta("fim"),)),
        InstrucaoMontagem("SALTAR_SE_DIFERENTE", (OperandoEtiqueta("inicio"),)),
        InstrucaoMontagem("CHAMAR_ROTINA", (OperandoEtiqueta("fim"),)),
        InstrucaoMontagem("RETORNAR", ()),
        DefinicaoEtiqueta("fim"),
        InstrucaoMontagem("SALTAR", (OperandoEtiqueta("inicio"),)),
    ]
    res = motor.codificar_programa(programa)
    assert res.codigo.hex().upper() == "19F0F1F701D00895FBCF"


@pytest.mark.binario
def test_prova_tri_arquitetura_mesmo_exemplo_luso(
    diretorio_raiz: Path,
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
    tabela_avr: TabelaArquitetura,
) -> None:
    exemplo = diretorio_raiz / "exemplos" / "nivel1_soma_portatil.luso"
    assert exemplo.is_file()

    # 1. x86-64 -> PE .exe nativo
    res_x86 = montar_ficheiro(exemplo, tabela_x86_64)
    if sys.platform == "win32":
        exe = gravar_pe_executavel(res_x86, tmp_path / "soma_x86.exe", ponto_entrada_simbolo="inicio")
        assert subprocess.run([str(exe)], check=False).returncode == 55

    # 2. ARM64 -> ELF64 + Mach-O
    res_arm64 = montar_ficheiro(exemplo, tabela_arm64)
    assert struct.unpack_from("<H", empacotar_elf64_executavel(res_arm64, ponto_entrada_simbolo="inicio"), 18)[0] == 183
    assert struct.unpack_from("<i", empacotar_macho64_executavel(res_arm64, ponto_entrada_simbolo="inicio"), 4)[0] == 16777228

    # 3. AVR -> Intel HEX (.hex)
    res_avr = montar_ficheiro(exemplo, tabela_avr)
    hex_avr = empacotar_intel_hex(res_avr)
    assert hex_avr.startswith(":0E000000")
    assert ":00000001FF" in hex_avr
