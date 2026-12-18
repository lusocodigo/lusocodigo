"""Testes do empacotador Mach-O 64-bit, da arquitetura AVR (16-bit Harvard) e prova tri-arquitetura."""

from __future__ import annotations

import os
import platform
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from lusocodigo.empacotadores.binario_puro import empacotar_intel_hex
from lusocodigo.empacotadores.executavel_linux import empacotar_elf64_executavel
from lusocodigo.empacotadores.executavel_macos import (
    empacotar_macho64_executavel,
    gravar_macho64_executavel,
)
from lusocodigo.empacotadores.executavel_windows import gravar_pe_executavel
from lusocodigo.ferramentas.linha_comandos import executar_cli
from lusocodigo.nucleo.nivel2 import compilar_nivel2
from lusocodigo.nucleo.representacao_intermedia import (
    DefinicaoEtiqueta,
    InstrucaoMontagem,
    ItemPrograma,
    OperandoEtiqueta,
    OperandoImediato,
    OperandoRegisto,
)
from lusocodigo.nucleo.montador import montar_ficheiro
from lusocodigo.nucleo.motor_binario import MotorBinario
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas


@pytest.fixture(scope="module")
def tabela_avr(diretorio_raiz: Path) -> TabelaArquitetura:
    return carregar_tabela_arquivo(obter_diretorio_tabelas() / "avr.json")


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
    luso.write_text("mover_valor 42, acumulador\nretornar\n", encoding="utf-8")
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
    assert executar_cli(["compilar", str(luso), "arquitetura", alvo_cli, "formato", "executavel_macos", "saida", str(out_cli)]) == 0
    assert out_cli.read_bytes() == macho


@pytest.mark.binario
@pytest.mark.parametrize(
    ("mnemonica", "operandos", "hex_esperado"),
    [
        ("mover_valor", (OperandoRegisto("acumulador"), OperandoImediato(42)), "0AE2"),
        ("mover_registo", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "022F"),
        ("somar", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "020F"),
        ("subtrair", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "021B"),
        ("subtrair", (OperandoRegisto("acumulador"), OperandoImediato(5)), "0550"),
        ("incrementar", (OperandoRegisto("contador"),), "2395"),
        ("decrementar", (OperandoRegisto("contador"),), "2A95"),
        ("e_lógico", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "0223"),
        ("ou_lógico", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "022B"),
        ("ou_exclusivo", (OperandoRegisto("acumulador"), OperandoRegisto("acumulador")), "0027"),
        ("comparar", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "0217"),
        ("comparar", (OperandoRegisto("contador"), OperandoImediato(0)), "2030"),
        ("empilhar", (OperandoRegisto("acumulador"),), "0F93"),
        ("desempilhar", (OperandoRegisto("acumulador"),), "0F91"),
        ("retornar", (), "0895"),
        ("nenhuma_operação", (), "0000"),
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
    programa: list[ItemPrograma] = [
        DefinicaoEtiqueta("inicio"),
        InstrucaoMontagem("saltar_se_igual", (OperandoEtiqueta("fim"),)),
        InstrucaoMontagem("saltar_se_diferente", (OperandoEtiqueta("inicio"),)),
        InstrucaoMontagem("chamar_rotina", (OperandoEtiqueta("fim"),)),
        InstrucaoMontagem("retornar", ()),
        DefinicaoEtiqueta("fim"),
        InstrucaoMontagem("saltar", (OperandoEtiqueta("inicio"),)),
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


@pytest.mark.skipif(sys.platform != "darwin", reason="Execução nativa Mach-O requer macOS")
def test_macho64_execucao_nativa_macos(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    maquina = platform.machine().lower()
    tabela = tabela_arm64 if maquina in {"arm64", "aarch64"} else tabela_x86_64
    res = compilar_nivel2("função principal devolve inteiro_64:\n    devolver 42\n", tabela)
    exe = gravar_macho64_executavel(res, tmp_path / "programa_macos", ponto_entrada_simbolo="principal")
    os.chmod(exe, 0o755)
    subprocess.run(["codesign", "--force", "-s", "-", str(exe)], check=True)
    proc = subprocess.run([str(exe)], check=False)
    assert proc.returncode == 42
