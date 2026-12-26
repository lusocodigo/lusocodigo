"""Rotinas de armazenamento local de sessão em Nível 2 para Windows."""

from __future__ import annotations

CODIGO_ARMAZENAMENTO_WINDOWS = """
função __armazenamento_guardar(inteiro_64 chave, inteiro_64 valor) devolve vazio:
    devolver

função __armazenamento_ler(inteiro_64 chave, inteiro_64 padrao) devolve inteiro_64:
    devolver padrao
""".strip()
