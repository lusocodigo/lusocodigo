"""Configuração automática da codificação universal de texto para terminais."""

from __future__ import annotations

import ctypes
import sys
from typing import Any


def configurar_terminal_utf8() -> None:
    """Garante codificação universal de texto na consola e nos fluxos padrão.

    Em ambientes Windows (PowerShell 5.1 ou consola clássica), altera a página
    de código ativa para 65001 através da biblioteca do sistema `kernel32` antes
    de reconfigurar a saída padrão, a saída de erros e a entrada interativa do
    interpretador Python. Isto evita que palavras acentuadas (por exemplo,
    `função`, `memória` ou `operação`) apareçam corrompidas no terminal.
    """
    # Passo 1: no Windows, configurar a página de código da consola para codificação universal de texto (65001).
    if sys.platform == "win32":
        try:
            kernel32 = getattr(ctypes, "windll", None)
            if kernel32 is not None:
                kernel32.kernel32.SetConsoleOutputCP(65001)
                kernel32.kernel32.SetConsoleCP(65001)
        except Exception:
            pass

    # Passo 2: reconfigurar os fluxos de saída e de erro do Python para codificação universal de texto.
    for fluxo in (sys.stdout, sys.stderr):
        reconfigurar: Any = getattr(fluxo, "reconfigure", None)
        if callable(reconfigurar):
            try:
                reconfigurar(encoding="utf-8", errors="replace")
            except Exception:
                pass

    # Passo 3: reconfigurar a entrada padrão apenas se estiver ligada a um terminal interativo.
    reconfigurar_entrada: Any = getattr(sys.stdin, "reconfigure", None)
    if callable(reconfigurar_entrada):
        try:
            if getattr(sys.stdin, "isatty", lambda: False)():
                reconfigurar_entrada(encoding="utf-8", errors="replace")
        except Exception:
            pass
