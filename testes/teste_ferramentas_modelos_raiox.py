"""Testes focados para `ajuda --modelo`, filtragem LSP por `.modelo`/`.nível 0.3` e Raio-X bidirecional."""

from __future__ import annotations

from pathlib import Path

import pytest

from ferramentas.linha_comandos import executar_cli
from ferramentas.servidor_editor import ServidorLSP
from ferramentas.raio_x import inspecionar_ascendente, inspecionar_descendente
from nucleo.tabela import carregar_tabela_arquivo

_DIR_TABELAS = Path(__file__).resolve().parent.parent / "tabelas_arquitetura"


def test_cli_ajuda_modelos_listagem_e_comparacao(capsys: pytest.CaptureFixture[str]) -> None:
    assert executar_cli(["ajuda"]) == 0
    saida_lista = capsys.readouterr().out
    assert "MODELOS DE PROCESSADOR DISPONÍVEIS" in saida_lista
    assert "arm64_generico: arquitetura arm64" in saida_lista
    assert "x86_64_generico: arquitetura x86_64" in saida_lista
    assert "x86_64_moderno: arquitetura x86_64 (herda de x86_64_generico)" in saida_lista

    assert executar_cli(["ajuda", "--modelo", "x86_64_moderno"]) == 0
    saida_moderno = capsys.readouterr().out
    assert "AJUDA DO MODELO DE PROCESSADOR: x86_64_moderno" in saida_moderno
    assert "Herança              : x86_64_generico" in saida_moderno
    assert "vetores_256" in saida_moderno
    assert "mover_vetor_256" in saida_moderno

    assert executar_cli(["ajuda", "--modelo", "x86_64_generico"]) == 0
    saida_generico = capsys.readouterr().out
    assert "AJUDA DO MODELO DE PROCESSADOR: x86_64_generico" in saida_generico
    assert "Herança              : (nenhuma)" in saida_generico
    assert "vetores_256" not in saida_generico
    assert "mover_vetor_256" not in saida_generico


def test_lsp_autocompletar_e_diagnosticos_filtrados_por_modelo_e_nivel_03() -> None:
    servidor = ServidorLSP()
    servidor.processar_mensagem({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

    # 1. Modelo x86_64_moderno inclui mover_vetor_256 no autocompletar e aceita-a na validação do modelo
    uri_moderno = "file:///teste/moderno.luso"
    texto_moderno_valido = ".modelo x86_64_moderno\n.nível 0.3\nmover_vetor_256(registo_vetor_largo_0_256, registo_vetor_largo_1_256)\n"
    res_open_mod = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {"textDocument": {"uri": uri_moderno, "languageId": "lusocodigo", "version": 1, "text": texto_moderno_valido}},
        }
    )
    assert not any(
        d["code"] in ("instrucao_ausente_modelo", "instrucao_desativada_modelo", "modelo_desconhecido")
        for d in res_open_mod[0]["params"]["diagnostics"]
    )

    servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didChange",
            "params": {
                "textDocument": {"uri": uri_moderno, "version": 2},
                "contentChanges": [{"text": ".modelo x86_64_moderno\n.nível 0.3\nmover_vetor"}],
            },
        }
    )
    res_comp_mod = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "textDocument/completion",
            "params": {"textDocument": {"uri": uri_moderno}, "position": {"line": 2, "character": 11}},
        }
    )
    labels_mod = {item["label"] for item in res_comp_mod[0]["result"]}
    assert "mover_vetor_256" in labels_mod

    # 2. Modelo x86_64_generico omite mover_vetor_256 no autocompletar e diagnostica-a no nível 0.3
    uri_generico = "file:///teste/generico.luso"
    texto_generico = ".modelo x86_64_generico\n.nível 0.3\nmover_vetor"
    servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {"textDocument": {"uri": uri_generico, "languageId": "lusocodigo", "version": 1, "text": texto_generico}},
        }
    )
    res_comp_gen = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "textDocument/completion",
            "params": {"textDocument": {"uri": uri_generico}, "position": {"line": 2, "character": 11}},
        }
    )
    labels_gen = {item["label"] for item in res_comp_gen[0]["result"]}
    assert "mover_vetor_256" not in labels_gen

    res_chg_gen = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didChange",
            "params": {
                "textDocument": {"uri": uri_generico, "version": 2},
                "contentChanges": [{"text": ".modelo x86_64_generico\n.nível 0.3\nmover_vetor_256(registo_vetor_largo_0_256, registo_vetor_largo_1_256)\n"}],
            },
        }
    )
    diags_gen = res_chg_gen[0]["params"]["diagnostics"]
    assert any(d["code"] == "instrucao_ausente_modelo" and "x86_64_generico" in d["message"] for d in diags_gen)

    # 3. Modelo desconhecido gera diagnóstico explícito
    uri_inv = "file:///teste/invalido.luso"
    res_inv = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": uri_inv,
                    "languageId": "lusocodigo",
                    "version": 1,
                    "text": ".modelo cpu_inexistente\n.nível 0.3\nretornar\n",
                }
            },
        }
    )
    diags_inv = res_inv[0]["params"]["diagnostics"]
    assert any(d["code"] == "modelo_desconhecido" for d in diags_inv)


def test_raio_x_inspecao_bidirecional_descendente_e_ascendente() -> None:
    tabela_x64 = carregar_tabela_arquivo(_DIR_TABELAS / "x86_64.json")

    # Descendente: Nível 3 -> 0.3 -> 0.2 -> 0.1
    codigo_n3 = (
        "função principal() -> inteiro_64:\n"
        "    texto msg = inteiro_para_texto(20 + 22)\n"
        "    escrever_linha(msg)\n"
        "    devolver 42\n"
    )
    rel_desc = inspecionar_descendente(codigo_n3, tabela_x64)
    assert "RAIO-X PEDAGÓGICO LUSOCÓDIGO" in rel_desc
    assert "Nível       : 3" in rel_desc
    assert "Camada Intermédia Nível 2" in rel_desc
    assert "Correspondência Descendente (Nível 0.3 -> Nível 0.2 -> Nível 0.1)" in rel_desc
    assert "0.1:" in rel_desc

    # Ascendente a partir de bytes: 0.1 -> 0.2 -> 0.3 literal
    dados_bin = bytes.fromhex("48 C7 C0 2A 00 00 00 C3")
    rel_asc_bytes = inspecionar_ascendente(dados_bin, tabela_x64)
    assert "=== RAIO-X ASCENDENTE (NÍVEL 0.1 -> NÍVEL 0.3) ===" in rel_asc_bytes
    assert "0.2: 48 C7 C0 2A 00 00 00 | 0.3: mover_valor" in rel_asc_bytes
    assert "--- Reconstrução Literal Nível 0.3 ---" in rel_asc_bytes
    assert ".arquitetura x86_64" in rel_asc_bytes
    assert ".nível 0.3" in rel_asc_bytes
    assert "retornar" in rel_asc_bytes

    # Ascendente a partir de cadeia de bits ('0'/'1')
    cadeia_bits = " ".join(f"{b:08b}" for b in dados_bin)
    rel_asc_bits = inspecionar_ascendente(cadeia_bits, tabela_x64)
    assert "0.2: 48 C7 C0 2A 00 00 00 | 0.3: mover_valor" in rel_asc_bits
    assert "retornar" in rel_asc_bits


def test_cli_ajuda_modelo_categoria_e_instrucao(capsys: pytest.CaptureFixture[str]) -> None:
    assert executar_cli(["ajuda", "--modelo", "x86_64_moderno", "--categoria", "vetor"]) == 0
    saida_cat = capsys.readouterr().out
    assert "AJUDA DO MODELO DE PROCESSADOR: x86_64_moderno" in saida_cat
    assert "Instruções disponíveis na categoria 'vetor'" in saida_cat
    assert "mover_vetor_256" in saida_cat

    assert executar_cli(["ajuda", "--modelo", "x86_64_moderno", "--instrucao", "mover_vetor_256"]) == 0
    saida_inst = capsys.readouterr().out
    assert "Instrução            : mover_vetor_256 (ativa neste modelo)" in saida_inst
    assert "Categoria            : vetor" in saida_inst
    assert "ymm_ymm" in saida_inst


def test_cli_comparar_modelos_classico_e_moderno(capsys: pytest.CaptureFixture[str]) -> None:
    assert executar_cli(["comparar", "--modelos", "x86_64_classico", "x86_64_moderno"]) == 0
    saida = capsys.readouterr().out
    assert "COMPARAÇÃO DE MODELOS DE PROCESSADOR: x86_64_classico vs x86_64_moderno" in saida
    assert "Exclusivos de x86_64_moderno: cifra_bloco, vetores_256" in saida
    assert "mover_vetor_256" in saida
    assert "Circuitos Desativados" in saida


def test_cli_inspecionar_nivel3_e_desmontar_arquitetura(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ficheiro_luso = tmp_path / "prog_n3.luso"
    ficheiro_luso.write_text(
        "função principal() -> inteiro_64:\n"
        "    texto msg = inteiro_para_texto(20 + 22)\n"
        "    escrever_linha(msg)\n"
        "    devolver 42\n",
        encoding="utf-8",
    )
    assert executar_cli(["inspecionar", str(ficheiro_luso), "--arquitetura", "x86_64"]) == 0
    saida_insp = capsys.readouterr().out
    assert "RAIO-X PEDAGÓGICO LUSOCÓDIGO" in saida_insp
    assert "Nível       : 3" in saida_insp
    assert "Camada Intermédia Nível 2" in saida_insp
    assert "Correspondência Descendente (Nível 0.3 -> Nível 0.2 -> Nível 0.1)" in saida_insp
    assert "0.1:" in saida_insp

    ficheiro_bin = tmp_path / "prog.bin"
    ficheiro_bin.write_bytes(bytes.fromhex("48 C7 C0 2A 00 00 00 C3"))
    assert executar_cli(["desmontar", str(ficheiro_bin), "--arquitetura", "x86_64"]) == 0
    saida_desm = capsys.readouterr().out
    assert "=== RAIO-X ASCENDENTE (NÍVEL 0.1 -> NÍVEL 0.3) ===" in saida_desm
    assert "0.1: 01001000 11000111 11000000 00101010 00000000 00000000 00000000 | 0.2: 48 C7 C0 2A 00 00 00 | 0.3: mover_valor" in saida_desm
    assert "--- Reconstrução Equivalente Nível 1 (0.1 -> 0.2 -> 0.3 -> 1) ---" in saida_desm
    assert ".nível 1" in saida_desm


def test_lsp_hover_filtrado_por_modelo_e_sem_falso_positivo_mover_vetor_256() -> None:
    servidor = ServidorLSP()
    servidor.processar_mensagem({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

    # 1. Em x86_64_moderno: mover_vetor_256 é válida sem diagnósticos e possui hover detalhado
    uri_mod = "file:///teste/hover_moderno.luso"
    res_mod = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": uri_mod,
                    "languageId": "lusocodigo",
                    "version": 1,
                    "text": ".modelo x86_64_moderno\n.nível 0.3\nmover_vetor_256(registo_vetor_largo_0_256, registo_vetor_largo_1_256)\n",
                }
            },
        }
    )
    assert res_mod[0]["params"]["diagnostics"] == []

    hover_mod = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "textDocument/hover",
            "params": {"textDocument": {"uri": uri_mod}, "position": {"line": 2, "character": 2}},
        }
    )
    conteudo_mod = hover_mod[0]["result"]["contents"]["value"]
    assert "mover_vetor_256" in conteudo_mod
    assert "modelo `x86_64_moderno`" in conteudo_mod

    # 2. Em x86_64_generico: instrução nativa tem hover, mas mover_vetor_256 (ausente) devolve None
    uri_gen = "file:///teste/hover_generico.luso"
    servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": uri_gen,
                    "languageId": "lusocodigo",
                    "version": 1,
                    "text": ".modelo x86_64_generico\n.nível 0.3\nretornar\nmover_vetor_256(registo_vetor_largo_0_256, registo_vetor_largo_1_256)\n",
                }
            },
        }
    )
    hover_gen_nativa = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "textDocument/hover",
            "params": {"textDocument": {"uri": uri_gen}, "position": {"line": 2, "character": 2}},
        }
    )
    assert "modelo `x86_64_generico`" in hover_gen_nativa[0]["result"]["contents"]["value"]

    hover_gen_ausente = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "textDocument/hover",
            "params": {"textDocument": {"uri": uri_gen}, "position": {"line": 3, "character": 2}},
        }
    )
    assert hover_gen_ausente[0]["result"] is None

    # 3. Em x86_64_classico: mover_vetor_256 está desativada no modelo e o hover assinala o aviso
    uri_p4 = "file:///teste/hover_classico.luso"
    servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": uri_p4,
                    "languageId": "lusocodigo",
                    "version": 1,
                    "text": ".modelo x86_64_classico\n.nível 0.3\nmover_vetor_256(registo_vetor_largo_0_256, registo_vetor_largo_1_256)\n",
                }
            },
        }
    )
    hover_p4_desativada = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "textDocument/hover",
            "params": {"textDocument": {"uri": uri_p4}, "position": {"line": 2, "character": 2}},
        }
    )
    conteudo_p4 = hover_p4_desativada[0]["result"]["contents"]["value"]
    assert "desativada no modelo `x86_64_classico`" in conteudo_p4

