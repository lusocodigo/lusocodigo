"""Pacote modular de chamadas ao sistema operativo por plataforma (Windows, Linux, macOS e Web)."""

from __future__ import annotations

from functools import lru_cache

from lusocodigo.nucleo.recursos import obter_diretorio_recurso

_MODULOS_SISTEMA: dict[str, tuple[str, tuple[str, ...]]] = {
    "windows_pe": ("windows", ("audio.luso", "janela.luso", "armazenamento.luso")),
    "linux_elf": ("linux", ("janela.luso", "audio.luso", "armazenamento.luso")),
    "macho": ("macos", ("janela.luso", "audio.luso", "armazenamento.luso")),
    "web": ("web", ("janela.luso", "audio.luso", "armazenamento.luso")),
}


@lru_cache(maxsize=8)
def obter_execucao_sistema(alvo_so: str) -> str:
    """Devolve o módulo de execução em Nível 2 correspondente ao sistema operativo de destino."""
    pasta, ficheiros = _MODULOS_SISTEMA.get(alvo_so, _MODULOS_SISTEMA["linux_elf"])
    raiz = obter_diretorio_recurso("nucleo/nivel3/sistema") / pasta
    partes = [(raiz / nome).read_text(encoding="utf-8").strip() for nome in ficheiros]
    return "\n\n".join(partes)
