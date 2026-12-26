"""Submódulo de sistema operativo para Linux (janela gráfica 2D X11 e áudio)."""

from __future__ import annotations

from lusocodigo.nucleo.nivel3.sistema.linux.armazenamento import CODIGO_ARMAZENAMENTO_LINUX
from lusocodigo.nucleo.nivel3.sistema.linux.audio import CODIGO_AUDIO_LINUX
from lusocodigo.nucleo.nivel3.sistema.linux.janela import CODIGO_JANELA_LINUX

CODIGO_LINUX = f"{CODIGO_JANELA_LINUX}\n\n{CODIGO_AUDIO_LINUX}\n\n{CODIGO_ARMAZENAMENTO_LINUX}"
