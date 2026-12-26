"""Submódulo de sistema operativo para navegador WebAssembly (janela e áudio)."""

from __future__ import annotations

from lusocodigo.nucleo.nivel3.sistema.web.armazenamento import CODIGO_ARMAZENAMENTO_WEB
from lusocodigo.nucleo.nivel3.sistema.web.audio import CODIGO_AUDIO_WEB
from lusocodigo.nucleo.nivel3.sistema.web.janela import CODIGO_JANELA_WEB

CODIGO_WEB = f"{CODIGO_JANELA_WEB}\n\n{CODIGO_AUDIO_WEB}\n\n{CODIGO_ARMAZENAMENTO_WEB}"
