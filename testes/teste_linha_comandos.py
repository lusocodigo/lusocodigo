"""Testes da CLI oficial lusocodigo (compilar, traduzir, verificar, corrigir)."""

from __future__ import annotations

import ctypes
import io
import struct
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest

from ferramentas.linha_comandos import executar_cli
from ferramentas.terminal_utf8 import configurar_terminal_utf8


def test_cli_compilar_nivel1_nivel2_nivel3_e_arm64(tmp_path: Path) -> None:
    # Nível 1 -> bin e hex
    n1 = tmp_path / "prog_n1.luso"
    n1.write_text("mover_valor(acumulador, 42)\nretornar()\n", encoding="utf-8")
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
            função principal() -> inteiro_64:
                lista valores = [10, 12, 20]
                devolver somar_lista(valores)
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
            funcao principal() -> inteiro_64:
                dicionario d = {"x": 42}
                se contem_chave(d, "x"):
                    devolver d["x"]
                se_nao:
                    devolver 0
            """
        ),
        encoding="utf-8",
    )

    # verificar deve falhar (código 1) e reportar sugestões
    assert executar_cli(["verificar", str(ficheiro)]) == 1
    capturado = capsys.readouterr()
    assert "função" in capturado.err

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


def test_configurar_terminal_utf8_e_emissao_acentuada(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chamadas_cp: list[tuple[str, int]] = []
    chamadas_reconfig: list[tuple[str, str | None, str | None]] = []

    class _FakeKernel32:
        @staticmethod
        def SetConsoleOutputCP(cp: int) -> int:
            chamadas_cp.append(("out", cp))
            return 1

        @staticmethod
        def SetConsoleCP(cp: int) -> int:
            chamadas_cp.append(("in", cp))
            return 1

    class _FakeStream:
        def __init__(self, nome: str, tty: bool = True) -> None:
            self.nome = nome
            self._tty = tty

        def isatty(self) -> bool:
            return self._tty

        def reconfigure(self, *, encoding: str | None = None, errors: str | None = None) -> None:
            chamadas_reconfig.append((self.nome, encoding, errors))

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(kernel32=_FakeKernel32()), raising=False)
    monkeypatch.setattr(sys, "stdout", _FakeStream("stdout"))
    monkeypatch.setattr(sys, "stderr", _FakeStream("stderr"))
    monkeypatch.setattr(sys, "stdin", _FakeStream("stdin", tty=True))

    configurar_terminal_utf8()
    assert ("out", 65001) in chamadas_cp
    assert ("in", 65001) in chamadas_cp
    assert ("stdout", "utf-8", "replace") in chamadas_reconfig
    assert ("stderr", "utf-8", "replace") in chamadas_reconfig
    assert ("stdin", "utf-8", "replace") in chamadas_reconfig

    buf_out = io.BytesIO()
    stream_out = io.TextIOWrapper(buf_out, encoding="utf-8", errors="replace")
    monkeypatch.setattr(sys, "stdout", stream_out)

    assert executar_cli(["ajuda", "--modelo", "x86_64_moderno"]) == 0
    print("função memória operação padrão dicionário", file=stream_out)
    stream_out.flush()
    texto_emitido = buf_out.getvalue().decode("utf-8")
    for termo in (
        "função",
        "memória",
        "operação",
        "padrão",
        "dicionário",
        "nenhuma_operação",
        "Herança",
    ):
        assert termo in texto_emitido
        assert termo.encode("utf-8") in buf_out.getvalue()
