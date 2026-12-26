"""Rotinas WebAssembly de armazenamento local (`localStorage`) em Nível 2 para navegador."""

from __future__ import annotations

CODIGO_ARMAZENAMENTO_WEB = """
externo função __web_armazenamento_guardar(inteiro_64 chave, inteiro_64 valor) devolve vazio
externo função __web_armazenamento_ler(inteiro_64 chave, inteiro_64 padrao) devolve inteiro_64

função __armazenamento_guardar(inteiro_64 chave, inteiro_64 valor) devolve vazio:
    __web_armazenamento_guardar(chave, valor)

função __armazenamento_ler(inteiro_64 chave, inteiro_64 padrao) devolve inteiro_64:
    devolver __web_armazenamento_ler(chave, padrao)
""".strip()
