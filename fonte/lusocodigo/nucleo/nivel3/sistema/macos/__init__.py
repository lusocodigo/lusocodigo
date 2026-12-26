"""Submódulo de sistema operativo para macOS (janela gráfica 2D AppKit e áudio)."""

from __future__ import annotations

from lusocodigo.nucleo.nivel3.sistema.macos.armazenamento import CODIGO_ARMAZENAMENTO_MACOS
from lusocodigo.nucleo.nivel3.sistema.macos.audio import CODIGO_AUDIO_MACOS
from lusocodigo.nucleo.nivel3.sistema.macos.janela import CODIGO_JANELA_MACOS

CODIGO_MACOS = f"{CODIGO_JANELA_MACOS}\n\n{CODIGO_AUDIO_MACOS}\n\n{CODIGO_ARMAZENAMENTO_MACOS}"
