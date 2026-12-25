"""Rotinas WebAssembly de áudio (Web Audio API) em Nível 2 para navegador."""

from __future__ import annotations

CODIGO_AUDIO_WEB = """
externo função __web_som_tocar(inteiro_64 freq_hz, inteiro_64 dur_ms) devolve vazio

função __som_tocar(inteiro_64 freq_hz, inteiro_64 dur_ms) devolve vazio:
    __web_som_tocar(freq_hz, dur_ms)
""".strip()
