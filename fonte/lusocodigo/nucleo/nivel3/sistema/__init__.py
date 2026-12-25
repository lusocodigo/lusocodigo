"""Pacote modular de chamadas ao sistema operativo por plataforma (Windows, Linux, macOS e Web)."""

from __future__ import annotations

from lusocodigo.nucleo.nivel3.sistema.linux import CODIGO_LINUX
from lusocodigo.nucleo.nivel3.sistema.macos import CODIGO_MACOS
from lusocodigo.nucleo.nivel3.sistema.web import CODIGO_WEB
from lusocodigo.nucleo.nivel3.sistema.windows import CODIGO_WINDOWS

_MAPA_SISTEMAS: dict[str, str] = {
    "windows_pe": CODIGO_WINDOWS,
    "linux_elf": CODIGO_LINUX,
    "macho": CODIGO_MACOS,
    "web": CODIGO_WEB,
}


def obter_execucao_sistema(alvo_so: str) -> str:
    """Devolve o módulo de execução em Nível 2 correspondente ao sistema operativo de destino."""
    return _MAPA_SISTEMAS.get(alvo_so, CODIGO_LINUX)
