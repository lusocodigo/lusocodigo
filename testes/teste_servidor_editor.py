"""Testes do motor ortográfico e do servidor LSP (JSON-RPC 3.17) do LusoCódigo."""

from __future__ import annotations

import io
import textwrap

from lusocodigo.ferramentas.dicionario_ortografico import VocabularioLusoCodigo
from lusocodigo.ferramentas.servidor_editor import (
    ServidorLSP,
    escrever_mensagem_lsp,
    executar_servidor_stdio,
    ler_mensagem_lsp,
)
from lusocodigo.nucleo.recursos import obter_versao_pacote


def test_vocabulario_corrige_palavras_todos_os_niveis_preservando_strings_e_comentarios() -> None:
    vocab = VocabularioLusoCodigo()
    codigo_errado = textwrap.dedent(
        """
        ; Comentario com FUNCAO e DICIONARIO não deve ser alterado
        funcao principal devolve inteiro_64:
            texto msg = "funcao e dicionario em texto literal"
            dicionario d = {"a": 10}
            inteiro_64 numero = 5
            se contem_chave(d, "a") e nao (numero maior_que 10):
                devolver maximo(numero, 42)
            se_nao:
                devolver minimo(1, 2)
        """
    )
    corrigido = vocab.corrigir_texto_completo(codigo_errado)
    assert "função principal devolve inteiro_64:" in corrigido
    assert "dicionário d =" in corrigido
    assert 'contém_chave(d, "a") e não (numero maior_que 10)' in corrigido
    assert "máximo(numero, 42)" in corrigido
    assert "se_não:" in corrigido
    assert "mínimo(1, 2)" in corrigido
    # Variável normal, string literal e comentário mantidos intactos
    assert "inteiro_64 numero = 5" in corrigido
    assert '"funcao e dicionario em texto literal"' in corrigido
    assert "; Comentario com FUNCAO e DICIONARIO" in corrigido


def test_vocabulario_completamento_accent_insensitive() -> None:
    vocab = VocabularioLusoCodigo()
    assert "alocar_memória" in [e.termo for e in vocab.completar_prefixo("alocar")]
    assert "dicionário" in [e.termo for e in vocab.completar_prefixo("dicio")]
    assert "nenhuma_operação" in [e.termo for e in vocab.completar_prefixo("nenhuma_op")]
    assert "contém_chave" in [e.termo for e in vocab.completar_prefixo("contem")]


def test_servidor_lsp_ciclo_completo_diagnosticos_completion_codeaction_hover_formatting() -> None:
    servidor = ServidorLSP()
    uri = "file:///teste/exemplo.luso"

    # 1. initialize
    res_init = servidor.processar_mensagem({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert len(res_init) == 1
    assert res_init[0]["result"]["capabilities"]["codeActionProvider"] is True
    assert res_init[0]["result"]["capabilities"]["documentFormattingProvider"] is True

    # 2. didOpen com erros ortográficos
    texto = "funcao principal devolve inteiro_64:\n    se 1:\n        devolver 42\n    se_nao:\n        devolver 0\n"
    res_open = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {"textDocument": {"uri": uri, "languageId": "lusocodigo", "version": 1, "text": texto}},
        }
    )
    assert res_open[0]["method"] == "textDocument/publishDiagnostics"
    diags = res_open[0]["params"]["diagnostics"]
    assert len(diags) == 2
    assert "função" in diags[0]["message"]
    assert "se_não" in diags[1]["message"]

    # 3. codeAction (Quick Fix para funcao -> função e Fix All)
    res_ca = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "textDocument/codeAction",
            "params": {
                "textDocument": {"uri": uri},
                "range": {"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 6}},
            },
        }
    )
    acoes = res_ca[0]["result"]
    assert acoes[0]["title"] == "Corrigir para 'função'"
    assert acoes[0]["edit"]["changes"][uri][0]["newText"] == "função"
    assert any(a["title"] == "Corrigir toda a acentuação do documento" for a in acoes)

    # 4. formatting
    res_fmt = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "textDocument/formatting",
            "params": {"textDocument": {"uri": uri}},
        }
    )
    assert len(res_fmt[0]["result"]) == 2

    # 5. hover sobre funcao
    res_hover = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "textDocument/hover",
            "params": {"textDocument": {"uri": uri}, "position": {"line": 0, "character": 2}},
        }
    )
    hover_md = res_hover[0]["result"]["contents"]["value"]
    assert "função" in hover_md
    assert "Aviso ortográfico" in hover_md

    # 6. completion com prefixo parcial sem acento ("alocar")
    servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didChange",
            "params": {
                "textDocument": {"uri": uri, "version": 2},
                "contentChanges": [{"text": "    alocar"}],
            },
        }
    )
    res_comp = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "textDocument/completion",
            "params": {"textDocument": {"uri": uri}, "position": {"line": 0, "character": 10}},
        }
    )
    itens = res_comp[0]["result"]
    alocar_item = next(i for i in itens if i["label"] == "alocar_memória")
    assert alocar_item["textEdit"]["newText"] == "alocar_memória"
    assert alocar_item["textEdit"]["range"]["start"]["character"] == 4


def test_transporte_stdio_content_length_utf8() -> None:
    entrada = io.BytesIO()
    saida = io.BytesIO()

    escrever_mensagem_lsp(entrada, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    escrever_mensagem_lsp(
        entrada,
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": "file:///a.luso",
                    "languageId": "lusocodigo",
                    "version": 1,
                    "text": "função principal devolve inteiro_64:\n    devolver 42\n",
                }
            },
        },
    )
    escrever_mensagem_lsp(entrada, {"jsonrpc": "2.0", "id": 2, "method": "shutdown"})
    entrada.seek(0)

    codigo = executar_servidor_stdio(entrada=entrada, saida=saida)
    assert codigo == 0

    saida.seek(0)
    m1 = ler_mensagem_lsp(saida)
    m2 = ler_mensagem_lsp(saida)
    m3 = ler_mensagem_lsp(saida)
    assert m1 is not None and m1["id"] == 1
    assert m1["result"]["serverInfo"]["version"] == obter_versao_pacote()
    assert m2 is not None and m2["params"]["diagnostics"] == []
    assert m3 is not None and m3["id"] == 2
