"""Testes determinísticos de robustez (*fuzzing*) para analisadores, resolvedor de módulos e servidor de editor."""

from __future__ import annotations

import random

import pytest

from lusocodigo.ferramentas.servidor_editor import ServidorLSP
from lusocodigo.nucleo.desmontador import DesmontadorBinario
from lusocodigo.nucleo.erros import ErroLusoCodigo
from lusocodigo.nucleo.modulos import resolver_importacoes
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.nivel2 import compilar_nivel2
from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
from lusocodigo.nucleo.nivel3 import compilar_nivel3, traduzir_nivel3_para_nivel2
from lusocodigo.nucleo.nivel3.sintatico_n3 import analisar_nivel3
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo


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


def test_robustez_compilacao_n2_e_n3_entradas_mutadas(
    tabela_x86_64: TabelaArquitetura,
) -> None:
    rng = random.Random(202612)
    modelos_n3 = [
        "função principal devolve inteiro_64:\n    lista[texto] xs = []\n    devolver 0\n",
        "estrutura A:\n    fraco A p\nfunção principal devolve inteiro_64:\n    devolver 0\n",
    ]
    for trecho in _gerar_entradas_aleatorias(semente=777, quantidade=25) + modelos_n3:
        mutado = trecho
        if trecho:
            pos = rng.randrange(len(trecho))
            mutado = trecho[:pos] + rng.choice(["[", "]", ":", "\n    ", "0", ""]) + trecho[pos + 1 :]
        for candidato in (trecho, mutado):
            try:
                traduzir_nivel3_para_nivel2(candidato)
            except ErroLusoCodigo:
                pass
            try:
                compilar_nivel2(candidato, tabela_x86_64)
            except ErroLusoCodigo:
                pass
            try:
                compilar_nivel3(candidato, tabela_x86_64)
            except ErroLusoCodigo:
                pass


@pytest.mark.parametrize(
    "arquitetura",
    ["x86_64", "arm64", "riscv64", "avr", "z80", "mos6502"],
)
def test_robustez_desmontador_octetos_aleatorios_seis_arquiteturas(arquitetura: str) -> None:
    tabela = carregar_tabela_arquivo(obter_diretorio_tabelas() / f"{arquitetura}.json")
    desmontador = DesmontadorBinario(tabela)
    rng = random.Random(hash(arquitetura) & 0xFFFFFFFF)
    for tamanho in (0, 1, 2, 3, 4, 8, 16, 32, 64):
        dados = bytes(rng.randrange(256) for _ in range(tamanho))
        try:
            insts = desmontador.desmontar(dados)
            assert isinstance(insts, list)
        except ErroLusoCodigo:
            pass
