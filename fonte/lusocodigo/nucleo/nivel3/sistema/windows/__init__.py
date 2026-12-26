"""Submódulo de sistema operativo para Windows (janela gráfica 2D e áudio)."""

from __future__ import annotations

from lusocodigo.nucleo.nivel3.sistema.windows.armazenamento import CODIGO_ARMAZENAMENTO_WINDOWS
from lusocodigo.nucleo.nivel3.sistema.windows.audio import CODIGO_AUDIO_WINDOWS
from lusocodigo.nucleo.nivel3.sistema.windows.janela import CODIGO_JANELA_WINDOWS

CODIGO_WINDOWS = f"{CODIGO_AUDIO_WINDOWS}\n\n{CODIGO_JANELA_WINDOWS}\n\n{CODIGO_ARMAZENAMENTO_WINDOWS}"
