"""Testes da CLI oficial lusocodigo (compilar, traduzir, verificar, corrigir)."""

from __future__ import annotations

import struct
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from ferramentas.cli import executar_cli


def test_cli_compilar_nivel1_nivel2_nivel3_e_arm64(tmp_path: Path) -> None:
    # Nível 1 -> bin e hex
    n1 = tmp_path / "prog_n1.luso"
    n1.write_text("MOVER_VALOR(ACUMULADOR, 42)\nRETORNAR()\n", encoding="utf-8")
    bin_out = tmp_path / "prog_n1.bin"
    hex_out = tmp_path / "prog_n1.hex"
    assert executar_cli(["compilar", str(n1), "--formato", "bin", "-o", str(bin_out)]) == 0
    assert bin_out.read_bytes().hex().upper() == "48C7C02A000000C3"
    assert executar_cli(["compilar", str(n1), "--formato", "hex", "-o", str(hex_out)]) == 0
    assert ":00000001FF" in hex_out.read_text(encoding="utf-8")

    # Nível 3 -> ARM64 ELF64 + Windows PE .exe
    n3 = tmp_path / "prog_n3.luso"
    n3.write_text(
        textwrap.dedent(
            """
            FUNÇÃO principal() -> INTEIRO_64:
                LISTA valores = [10, 12, 20]
                DEVOLVER somar_lista(valores)
            """
        ),
        encoding="utf-8",
    )
    elf_out = tmp_path / "prog_n3_arm64.elf"
    assert executar_cli(["compilar", str(n3), "--alvo", "arm64", "-o", str(elf_out)]) == 0
    assert struct.unpack_from("<H", elf_out.read_bytes(), 18)[0] == 183

    if sys.platform == "win32":
        exe_out = tmp_path / "prog_n3.exe"
        assert executar_cli(["compilar", str(n3), "--alvo", "x86_64", "-o", str(exe_out)]) == 0
        assert subprocess.run([str(exe_out)], check=False).returncode == 42


def test_cli_traduzir_verificar_e_corrigir(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ficheiro = tmp_path / "com_erros.luso"
    ficheiro.write_text(
        textwrap.dedent(
            """
            FUNCAO principal() -> INTEIRO_64:
                DICIONARIO d = {"x": 42}
                SE contem_chave(d, "x"):
                    DEVOLVER d["x"]
                SE_NAO:
                    DEVOLVER 0
            """
        ),
        encoding="utf-8",
    )

    # verificar deve falhar (código 1) e reportar sugestões
    assert executar_cli(["verificar", str(ficheiro)]) == 1
    capturado = capsys.readouterr()
    assert "FUNÇÃO" in capturado.err

    # corrigir --aplicar corrige o ficheiro no disco
    assert executar_cli(["corrigir", str(ficheiro), "--aplicar"]) == 0
    assert executar_cli(["verificar", str(ficheiro)]) == 0

    # traduzir gera código Nível 2 com ARC
    n2_out = tmp_path / "traduzido_n2.luso"
    assert executar_cli(["traduzir", str(ficheiro), "-o", str(n2_out)]) == 0
    texto_n2 = n2_out.read_text(encoding="utf-8")
    assert "__arc_reter(" in texto_n2
    assert "__arc_libertar(" in texto_n2

    # compilar o ficheiro corrigido e executar nativamente
    if sys.platform == "win32":
        exe_out = tmp_path / "corrigido.exe"
        assert executar_cli(["compilar", str(ficheiro), "-o", str(exe_out)]) == 0
        assert subprocess.run([str(exe_out)], check=False).returncode == 42
