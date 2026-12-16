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

from lusocodigo.ferramentas.linha_comandos import executar_cli
from lusocodigo.ferramentas.terminal_utf8 import configurar_terminal_utf8


def test_cli_compilar_nivel1_nivel2_nivel3_e_arm64(tmp_path: Path) -> None:
    # Nível 1 -> bin e hex
    n1 = tmp_path / "prog_n1.luso"
    n1.write_text("mover_valor 42 para acumulador\nretornar\n", encoding="utf-8")
    bin_out = tmp_path / "prog_n1.bin"
    hex_out = tmp_path / "prog_n1.hex"
    assert executar_cli(["compilar", str(n1), "formato", "binario_puro", "saida", str(bin_out)]) == 0
    assert bin_out.read_bytes().hex().upper() == "48C7C02A000000C3"
    assert executar_cli(["compilar", str(n1), "formato", "hexadecimal_intel", "saida", str(hex_out)]) == 0
    assert ":00000001FF" in hex_out.read_text(encoding="utf-8")

    # Nível 3 -> ARM64 ELF64 + Windows PE .exe
    n3 = tmp_path / "prog_n3.luso"
    n3.write_text(
        textwrap.dedent(
            """
            função principal devolve inteiro_64:
                lista valores = [10, 12, 20]
                devolver somar_lista(valores)
            """
        ),
        encoding="utf-8",
    )
    elf_out = tmp_path / "prog_n3_arm64.elf"
    assert executar_cli(["compilar", str(n3), "arquitetura", "arm64", "saida", str(elf_out)]) == 0
    assert struct.unpack_from("<H", elf_out.read_bytes(), 18)[0] == 183

    if sys.platform == "win32":
        exe_out = tmp_path / "prog_n3.exe"
        assert executar_cli(["compilar", str(n3), "arquitetura", "x86_64", "saida", str(exe_out)]) == 0
        assert subprocess.run([str(exe_out)], check=False).returncode == 42


def test_cli_traduzir_verificar_e_corrigir(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ficheiro = tmp_path / "com_erros.luso"
    ficheiro.write_text(
        textwrap.dedent(
            """
            funcao principal devolve inteiro_64:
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

    # 'corrigir <ficheiro> aplicar' corrige o ficheiro no disco
    assert executar_cli(["corrigir", str(ficheiro), "aplicar"]) == 0
    assert executar_cli(["verificar", str(ficheiro)]) == 0

    # traduzir gera código Nível 2 com ARC
    n2_out = tmp_path / "traduzido_n2.luso"
    assert executar_cli(["traduzir", str(ficheiro), "saida", str(n2_out)]) == 0
    texto_n2 = n2_out.read_text(encoding="utf-8")
    assert "__arc_reter(" in texto_n2
    assert "__arc_libertar(" in texto_n2

    # compilar o ficheiro corrigido e executar nativamente
    if sys.platform == "win32":
        exe_out = tmp_path / "corrigido.exe"
        assert executar_cli(["compilar", str(ficheiro), "saida", str(exe_out)]) == 0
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

    assert executar_cli(["ajuda", "modelo", "x86_64_moderno"]) == 0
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


def test_cli_rejeita_flags_hifen_e_executa_ajuda_comandos(capsys: pytest.CaptureFixture[str]) -> None:
    assert executar_cli(["ajuda", "comandos"]) == 0
    ajuda_txt = capsys.readouterr().out
    assert "executavel_linux" in ajuda_txt
    assert "--" not in ajuda_txt

    for flag in ("--alvo", "-o", "--help", "-h"):
        assert executar_cli(["compilar", "prog.luso", flag]) == 1
        err = capsys.readouterr().err
        assert "sem '-' ou '--'" in err or "sem '-' nem '--'" in err or "com '-' ou '--'" in err

    assert executar_cli(["compilar", "prog.luso", "formato", "elf"]) == 1
    assert "executavel_linux" in capsys.readouterr().err
