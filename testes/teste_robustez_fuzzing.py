"""Testes determinísticos de robustez (*fuzzing*) para analisadores, resolvedor de módulos e servidor de editor."""

from __future__ import annotations

import random

import pytest

from lusocodigo.ferramentas.servidor_editor import ServidorLSP
from lusocodigo.nucleo.erros import ErroLusoCodigo
from lusocodigo.nucleo.modulos import resolver_importacoes
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
from lusocodigo.nucleo.nivel3.sintatico_n3 import analisar_nivel3
from lusocodigo.nucleo.tabela import TabelaArquitetura


def _gerar_entradas_aleatorias(semente: int = 2026, quantidade: int = 40) -> list[str]:
    rng = random.Random(semente)
    fragmentos = [
        ".nível 1",
        ".nível 2",
        ".nível 3",
        ".arquitetura x86_64",
        "função",
        "estrutura",
        "lista[texto]",
        "fraco",
        "devolve",
        "devolver",
        "se",
        "se_não:",
        "enquanto",
        "importar",
        "mover_valor",
        "para",
        "acumulador",
        ":",
        "[",
        "]",
        "(",
        ")",
        "\"",
        ";",
        "\n",
        "    ",
        "1234567890123456789012345",
        "../segredo",
        "\x00",
    ]
    entradas: list[str] = ["", "\n\n", "   \t  ", "; só comentário"]
    for _ in range(quantidade):
        n = rng.randint(1, 14)
        entradas.append(" ".join(rng.choice(fragmentos) for _ in range(n)))
    return entradas


@pytest.mark.parametrize("trecho", _gerar_entradas_aleatorias())
def test_robustez_analisadores_n2_n3_e_montador(
    trecho: str,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    for fn in (analisar_nivel2, analisar_nivel3, resolver_importacoes):
        try:
            fn(trecho)
        except ErroLusoCodigo:
            pass

    try:
        montar_codigo_fonte(trecho, tabela_x86_64)
    except ErroLusoCodigo:
        pass


def test_robustez_servidor_editor_entradas_corrompidas() -> None:
    servidor = ServidorLSP()
    uri = "file:///teste_robustez.luso"
    for idx, trecho in enumerate(_gerar_entradas_aleatorias(semente=99, quantidade=20)):
        servidor.processar_mensagem(
            {
                "jsonrpc": "2.0",
                "method": "textDocument/didOpen" if idx == 0 else "textDocument/didChange",
                "params": {
                    "textDocument": {
                        "uri": uri,
                        "version": idx + 1,
                        **({"text": trecho} if idx == 0 else {}),
                    },
                    "contentChanges": [{"text": trecho}],
                },
            }
        )
        res = servidor.processar_mensagem(
            {
                "jsonrpc": "2.0",
                "id": idx + 1,
                "method": "textDocument/completion",
                "params": {"textDocument": {"uri": uri}, "position": {"line": 0, "character": 0}},
            }
        )
        assert res and res[0]["id"] == idx + 1
