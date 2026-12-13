"""Servidor de editor segundo o protocolo de servidor de linguagem para LusoCódigo (`.luso`).

Para compreender o seu funcionamento de forma simples:
- O editor de código inicia este servidor e comunica através dos fluxos padrão de entrada
  e saída usando mensagens em formato de chamada de procedimento remoto em
  notação de objetos.
- Sempre que um ficheiro `.luso` é aberto ou alterado (`didOpen` / `didChange`), o servidor
  guarda o texto em memória, analisa a ortografia, os estrangeirismos e a compilação, e
  devolve os diagnósticos (`publishDiagnostics`).
- Quando o utilizador pede sugestões (`completion`), correções rápidas (`codeAction`),
  formatação (`formatting`), documentação ao pairar o cursor (`hover`), lista de símbolos
  (`documentSymbol`) ou salto para a definição (`definition`), o servidor consulta o
  dicionário ortográfico e o perfil de processador do documento atual.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import unquote, urlparse

from ferramentas.dicionario_ortografico import (
    DiagnosticoLuso,
    VocabularioLusoCodigo,
    detetar_nivel_codigo,
    remover_diacriticos,
)
from nucleo.erros import ErroLusoCodigo
from nucleo.montador import (
    _DIR_TABELAS_PADRAO,
    DiretivasCabecalho,
    PerfilCPUResolvido,
    _modulo_requerido_instrucao,
    _obter_metadados_arquitetura,
    carregar_tabela_para_perfil,
    extrair_diretivas_cabecalho,
    resolver_perfil_cpu,
)
from nucleo.nivel2.lexico_n2 import PALAVRAS_CHAVE_N2
from nucleo.recursos import obter_diretorio_perfis, obter_versao_pacote
from nucleo.tabela import DefinicaoInstrucao, TabelaArquitetura

from ferramentas.protocolo_editor import (
    _CARACTERES_ID as _CARACTERES_ID,
    _DIRETIVAS_MONTAGEM_LSP as _DIRETIVAS_MONTAGEM_LSP,
    _MAPA_COMPLETION_KIND as _MAPA_COMPLETION_KIND,
    _PADRAO_ESTRUTURA_LSP as _PADRAO_ESTRUTURA_LSP,
    _PADRAO_ETIQUETA_LSP as _PADRAO_ETIQUETA_LSP,
    _PADRAO_FUNCAO_LSP as _PADRAO_FUNCAO_LSP,
    _PADRAO_MNEMONICA_LSP as _PADRAO_MNEMONICA_LSP,
    _PALAVRAS_CABECALHO as _PALAVRAS_CABECALHO,
    _PALAVRAS_SECCAO_DADOS as _PALAVRAS_SECCAO_DADOS,
    _col_py_para_utf16 as _col_py_para_utf16,
    _col_utf16_para_py as _col_utf16_para_py,
    _diagnostico_para_lsp as _diagnostico_para_lsp,
    _diretorio_de_uri as _diretorio_de_uri,
    _extrair_palavra_em_posicao as _extrair_palavra_em_posicao,
    _extrair_simbolos_documento as _extrair_simbolos_documento,
    _intervalos_sobrepoem as _intervalos_sobrepoem,
    escrever_mensagem_lsp as escrever_mensagem_lsp,
    ler_mensagem_lsp as ler_mensagem_lsp,
)

_DIR_PERFIS_PROCESSADOR = obter_diretorio_perfis()
_PALAVRAS_CHAVE_N2_NORM = {
    remover_diacriticos(p).casefold() for p in PALAVRAS_CHAVE_N2
} | {"montagem", "nativo", "fim", "montador_inicio", "montador_fim"}
_PALAVRAS_SECCAO_DADOS_NORM = {
    remover_diacriticos(p).casefold() for p in _PALAVRAS_SECCAO_DADOS
}


class ServidorLSP:
    """Motor de eventos do protocolo de servidor de linguagem para autocompletar, correção e diagnósticos."""

    def __init__(
        self,
        vocabulario: VocabularioLusoCodigo | None = None,
        arquitetura_alvo: str = "x86_64",
    ) -> None:
        """Inicializa o servidor com o dicionário ortográfico e uma arquitetura por omissão."""
        self.vocabulario = vocabulario or VocabularioLusoCodigo()
        self.arquitetura_alvo = arquitetura_alvo
        self.documentos: dict[str, str] = {}
        self.diagnosticos_por_uri: dict[str, list[DiagnosticoLuso]] = {}
        self.aguardando_exit = False
        self.encerrado = False

    def processar_mensagem(self, mensagem: dict[str, Any]) -> list[dict[str, Any]]:
        """Processa uma mensagem de chamada remota e devolve as respostas ou notificações."""
        metodo = mensagem.get("method")
        req_id = mensagem.get("id")
        params: dict[str, Any] = mensagem.get("params") or {}

        # Ciclo de vida da sessão entre o editor e o servidor.
        if metodo == "initialize":
            init_opts = params.get("initializationOptions") or {}
            if isinstance(init_opts, dict) and init_opts.get("arquitetura_alvo"):
                self.arquitetura_alvo = str(init_opts["arquitetura_alvo"])
            return [
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "capabilities": {
                            "textDocumentSync": 1,
                            "completionProvider": {"resolveProvider": False},
                            "codeActionProvider": True,
                            "hoverProvider": True,
                            "documentFormattingProvider": True,
                            "documentSymbolProvider": True,
                            "definitionProvider": True,
                        },
                        "serverInfo": {"name": "lusocodigo-editor", "version": obter_versao_pacote()},
                    },
                }
            ]

        if metodo == "initialized":
            return []

        if metodo == "shutdown":
            self.aguardando_exit = True
            return [{"jsonrpc": "2.0", "id": req_id, "result": None}]

        if metodo == "exit":
            self.encerrado = True
            return []

        # Sincronização do conteúdo dos documentos abertos no editor.
        if metodo == "textDocument/didOpen":
            doc = params["textDocument"]
            uri = str(doc["uri"])
            texto = str(doc["text"])
            self.documentos[uri] = texto
            return [self._gerar_publicacao_diagnosticos(uri, texto)]

        if metodo == "textDocument/didChange":
            uri = str(params["textDocument"]["uri"])
            alteracoes = params.get("contentChanges", [])
            if alteracoes:
                texto = str(alteracoes[-1]["text"])
                self.documentos[uri] = texto
                return [self._gerar_publicacao_diagnosticos(uri, texto)]
            return []

        if metodo == "textDocument/didClose":
            uri = str(params["textDocument"]["uri"])
            self.documentos.pop(uri, None)
            self.diagnosticos_por_uri.pop(uri, None)
            return [
                {
                    "jsonrpc": "2.0",
                    "method": "textDocument/publishDiagnostics",
                    "params": {"uri": uri, "diagnostics": []},
                }
            ]

        # Sugestões de autocompletar sensíveis ao nível da linguagem e ao modelo de processador.
        if metodo == "textDocument/completion":
            uri = str(params["textDocument"]["uri"])
            pos = params["position"]
            linha = int(pos["line"])
            caractere = int(pos["character"])
            texto = self.documentos.get(uri, "")
            linhas = texto.splitlines()
            conteudo_linha = linhas[linha] if 0 <= linha < len(linhas) else ""
            c = _col_utf16_para_py(conteudo_linha, caractere)
            ini = c
            while ini > 0 and conteudo_linha[ini - 1] in _CARACTERES_ID:
                ini -= 1
            ini_u16 = _col_py_para_utf16(conteudo_linha, ini)
            c_u16 = _col_py_para_utf16(conteudo_linha, c)
            prefixo = conteudo_linha[ini:c]

            itens = []
            vistos: set[str] = set()
            pref_norm = remover_diacriticos(prefixo).casefold()
            for nome_s, kind_s, _, _, _ in _extrair_simbolos_documento(texto):
                if nome_s in vistos:
                    continue
                if not pref_norm or remover_diacriticos(nome_s).casefold().startswith(pref_norm):
                    vistos.add(nome_s)
                    itens.append(
                        {
                            "label": nome_s,
                            "kind": 3 if kind_s == 12 else (22 if kind_s == 23 else 6),
                            "detail": "[simbolo_documento] Símbolo definido no documento atual.",
                            "textEdit": {
                                "range": {
                                    "start": {"line": linha, "character": ini_u16},
                                    "end": {"line": linha, "character": c_u16},
                                },
                                "newText": nome_s,
                            },
                        }
                    )
            diretivas, perfil, tabela, _ = self._resolver_contexto_documento(texto)
            nivel_explicito = (diretivas.nivel or "").strip() or None
            nivel_detetado = detetar_nivel_codigo(texto)
            somente_montagem = nivel_explicito in {"0.1", "0.2", "0.3", "0.4", "1"}
            somente_n2 = nivel_explicito == "2" or (nivel_explicito is None and nivel_detetado == 2)
            eh_nivel_03 = nivel_explicito in {"0.3", "0.4"}

            arq_meta = (
                perfil.arquitetura
                if perfil is not None
                else (tabela.metadados.identificador if tabela is not None else self.arquitetura_alvo)
            )
            instrucoes_meta, _ = _obter_metadados_arquitetura(
                arq_meta, str(_DIR_TABELAS_PADRAO.resolve())
            )
            meta_por_norm = {
                remover_diacriticos(k).casefold(): (k, v) for k, v in instrucoes_meta.items()
            }

            desativadas_norm: set[str] = (
                {remover_diacriticos(m).casefold() for m in perfil.circuitos_desativados}
                if perfil is not None
                else set()
            )
            instrucoes_tabela_norm: set[str] | None = (
                {remover_diacriticos(m).casefold() for m in tabela.instrucoes}
                if (tabela is not None and (perfil is not None or diretivas.arquitetura is not None))
                else None
            )
            registos_tabela: set[str] | None = None
            if tabela is not None:
                registos_tabela = set(tabela.registos_especificos.keys())
                if not eh_nivel_03:
                    registos_tabela.update(
                        r for r, alvo in tabela.registos_universais.items() if alvo is not None
                    )

            def _instrucao_permitida_completion(mnem_orig: str, termo_norm: str) -> bool:
                if termo_norm in desativadas_norm:
                    return False
                if instrucoes_tabela_norm is not None and termo_norm not in instrucoes_tabela_norm:
                    return False
                meta_par = meta_por_norm.get(termo_norm)
                if meta_par is not None:
                    nome_meta, meta = meta_par
                    nativo = meta.get("nativo")
                    if eh_nivel_03 and isinstance(nativo, dict) and nativo.get("suportado") is False:
                        return False
                    if perfil is not None:
                        mod_req = _modulo_requerido_instrucao(nome_meta, instrucoes_meta)
                        if mod_req is not None and (
                            mod_req in perfil.circuitos_desativados
                            or (
                                mod_req not in perfil.modulos_ativos
                                and nome_meta not in perfil.circuitos_extra
                            )
                        ):
                            return False
                return True

            for entrada in self.vocabulario.completar_prefixo(prefixo):
                if entrada.termo in vistos:
                    continue
                if somente_montagem:
                    if entrada.categoria in {"palavra_chave", "tipo", "funcao_padrao"}:
                        if entrada.termo != "externo":
                            continue
                elif somente_n2:
                    if entrada.categoria == "funcao_padrao":
                        continue
                    if (
                        entrada.categoria in {"palavra_chave", "tipo"}
                        and remover_diacriticos(entrada.termo).casefold() not in _PALAVRAS_CHAVE_N2_NORM
                    ):
                        continue

                if entrada.categoria == "registo":
                    if registos_tabela is not None and entrada.termo not in registos_tabela:
                        continue
                elif entrada.categoria == "instrucao":
                    termo_norm = remover_diacriticos(entrada.termo).casefold()
                    if not _instrucao_permitida_completion(entrada.termo, termo_norm):
                        continue

                vistos.add(entrada.termo)
                itens.append(
                    {
                        "label": entrada.termo,
                        "kind": _MAPA_COMPLETION_KIND.get(entrada.categoria, 1),
                        "detail": f"[{entrada.categoria}] {entrada.descricao}",
                        "textEdit": {
                            "range": {
                                "start": {"line": linha, "character": ini_u16},
                                "end": {"line": linha, "character": c_u16},
                            },
                            "newText": entrada.termo,
                        },
                    }
                )

            if somente_montagem:
                for dir_mont in _DIRETIVAS_MONTAGEM_LSP:
                    if dir_mont in vistos:
                        continue
                    if not pref_norm or remover_diacriticos(dir_mont).casefold().startswith(pref_norm):
                        vistos.add(dir_mont)
                        itens.append(
                            {
                                "label": dir_mont,
                                "kind": _MAPA_COMPLETION_KIND["palavra_chave"],
                                "detail": "[diretiva_montagem] Diretiva de montagem Nível 0.3/1.",
                                "textEdit": {
                                    "range": {
                                        "start": {"line": linha, "character": ini_u16},
                                        "end": {"line": linha, "character": c_u16},
                                    },
                                    "newText": dir_mont,
                                },
                            }
                        )

            if tabela is not None:
                for reg_esp, def_reg in sorted(tabela.registos_especificos.items(), key=lambda kv: kv[0]):
                    if reg_esp in vistos:
                        continue
                    reg_norm = remover_diacriticos(reg_esp).casefold()
                    if not pref_norm or reg_norm.startswith(pref_norm):
                        vistos.add(reg_esp)
                        desc_r = def_reg.descricao or f"Registo específico de {tabela.metadados.identificador}."
                        itens.append(
                            {
                                "label": reg_esp,
                                "kind": _MAPA_COMPLETION_KIND["registo"],
                                "detail": f"[registo] {desc_r}",
                                "textEdit": {
                                    "range": {
                                        "start": {"line": linha, "character": ini_u16},
                                        "end": {"line": linha, "character": c_u16},
                                    },
                                    "newText": reg_esp,
                                },
                            }
                        )
                if not eh_nivel_03:
                    for reg_univ, alvo in sorted(tabela.registos_universais.items(), key=lambda kv: kv[0]):
                        if alvo is None or reg_univ in vistos:
                            continue
                        reg_norm = remover_diacriticos(reg_univ).casefold()
                        if not pref_norm or reg_norm.startswith(pref_norm):
                            vistos.add(reg_univ)
                            itens.append(
                                {
                                    "label": reg_univ,
                                    "kind": _MAPA_COMPLETION_KIND["registo"],
                                    "detail": f"[registo] Registo universal (mapeado para {alvo}).",
                                    "textEdit": {
                                        "range": {
                                            "start": {"line": linha, "character": ini_u16},
                                            "end": {"line": linha, "character": c_u16},
                                        },
                                        "newText": reg_univ,
                                    },
                                }
                            )

            if tabela is not None and perfil is not None:
                for mnem, def_inst_comp in sorted(tabela.instrucoes.items(), key=lambda kv: kv[0]):
                    if mnem in vistos:
                        continue
                    mnem_norm = remover_diacriticos(mnem).casefold()
                    if not _instrucao_permitida_completion(mnem, mnem_norm):
                        continue
                    if not pref_norm or mnem_norm.startswith(pref_norm):
                        vistos.add(mnem)
                        itens.append(
                            {
                                "label": mnem,
                                "kind": _MAPA_COMPLETION_KIND["instrucao"],
                                "detail": f"[instrucao] {def_inst_comp.descricao}",
                                "textEdit": {
                                    "range": {
                                        "start": {"line": linha, "character": ini_u16},
                                        "end": {"line": linha, "character": c_u16},
                                    },
                                    "newText": mnem,
                                },
                            }
                        )
            return [{"jsonrpc": "2.0", "id": req_id, "result": itens}]

        # Ações rápidas para corrigir acentuação numa linha ou em todo o documento.
        if metodo == "textDocument/codeAction":
            uri = str(params["textDocument"]["uri"])
            r = params["range"]
            r_ini = (int(r["start"]["line"]), int(r["start"]["character"]))
            r_fim = (int(r["end"]["line"]), int(r["end"]["character"]))
            acoes: list[dict[str, Any]] = []

            texto_doc = self.documentos.get(uri, "")
            linhas_doc = texto_doc.splitlines()
            diags = self.diagnosticos_por_uri.get(uri, [])
            edicoes_todas: list[dict[str, Any]] = []
            for diag in diags:
                if diag.codigo == "acentuacao" and diag.sugestao is not None:
                    ln_txt = linhas_doc[diag.linha] if 0 <= diag.linha < len(linhas_doc) else ""
                    c_ini_u16 = _col_py_para_utf16(ln_txt, diag.col_inicio) if ln_txt else diag.col_inicio
                    c_fim_u16 = _col_py_para_utf16(ln_txt, diag.col_fim) if ln_txt else diag.col_fim
                    edicao = {
                        "range": {
                            "start": {"line": diag.linha, "character": c_ini_u16},
                            "end": {"line": diag.linha, "character": c_fim_u16},
                        },
                        "newText": diag.sugestao,
                    }
                    edicoes_todas.append(edicao)
                    if _intervalos_sobrepoem(
                        (diag.linha, c_ini_u16),
                        (diag.linha, c_fim_u16),
                        r_ini,
                        r_fim,
                    ):
                        acoes.append(
                            {
                                "title": f"Corrigir para '{diag.sugestao}'",
                                "kind": "quickfix",
                                "isPreferred": True,
                                "diagnostics": [_diagnostico_para_lsp(diag, linhas_doc)],
                                "edit": {"changes": {uri: [edicao]}},
                            }
                        )

            if len(edicoes_todas) > 1:
                acoes.append(
                    {
                        "title": "Corrigir toda a acentuação do documento",
                        "kind": "source.fixAll",
                        "edit": {"changes": {uri: edicoes_todas}},
                    }
                )
            return [{"jsonrpc": "2.0", "id": req_id, "result": acoes}]

        # Formatação ortográfica automática do ficheiro inteiro.
        if metodo == "textDocument/formatting":
            uri = str(params["textDocument"]["uri"])
            texto = self.documentos.get(uri, "")
            linhas_doc = texto.splitlines()
            erros = self.vocabulario.encontrar_erros_acentuacao(texto)
            edicoes = []
            for d in erros:
                if d.sugestao is None:
                    continue
                ln_txt = linhas_doc[d.linha] if 0 <= d.linha < len(linhas_doc) else ""
                edicoes.append(
                    {
                        "range": {
                            "start": {"line": d.linha, "character": _col_py_para_utf16(ln_txt, d.col_inicio) if ln_txt else d.col_inicio},
                            "end": {"line": d.linha, "character": _col_py_para_utf16(ln_txt, d.col_fim) if ln_txt else d.col_fim},
                        },
                        "newText": d.sugestao,
                    }
                )
            return [{"jsonrpc": "2.0", "id": req_id, "result": edicoes}]

        # Documentação contextual apresentada ao pairar o cursor sobre um identificador.
        if metodo == "textDocument/hover":
            uri = str(params["textDocument"]["uri"])
            pos = params["position"]
            texto = self.documentos.get(uri, "")
            palavra, ini, fim = _extrair_palavra_em_posicao(
                texto, int(pos["line"]), int(pos["character"])
            )
            if not palavra:
                return [{"jsonrpc": "2.0", "id": req_id, "result": None}]

            sugestao = self.vocabulario.corrigir_palavra(
                palavra,
                nivel=detetar_nivel_codigo(texto),
            )
            termo_lookup = sugestao or palavra
            entrada_opt = self.vocabulario.obter_entrada(termo_lookup)
            diretivas, perfil, tabela, _ = self._resolver_contexto_documento(texto)

            termo_norm = remover_diacriticos(termo_lookup).casefold()
            def_inst: DefinicaoInstrucao | None = None
            if tabela is not None:
                def_inst = next(
                    (
                        d
                        for mnem, d in tabela.instrucoes.items()
                        if remover_diacriticos(mnem).casefold() == termo_norm
                    ),
                    None,
                )

            desativadas_norm = (
                {remover_diacriticos(m).casefold() for m in perfil.circuitos_desativados}
                if perfil is not None
                else set()
            )
            eh_instrucao = (
                (entrada_opt is not None and entrada_opt.categoria == "instrucao")
                or def_inst is not None
                or termo_norm in desativadas_norm
            )

            if entrada_opt is None and not eh_instrucao:
                return [{"jsonrpc": "2.0", "id": req_id, "result": None}]

            aviso = (
                f"\n\n**Aviso ortográfico:** escreva `{sugestao}` em vez de `{palavra}`."
                if sugestao
                else ""
            )

            if perfil is not None and eh_instrucao:
                if termo_norm in desativadas_norm:
                    conteudo_md = (
                        f"**`{termo_lookup}`** (*instrução — desativada no modelo `{perfil.modelo}`*)\n\n"
                        f"**Aviso de modelo:** o circuito da instrução `{termo_lookup}` está desativado "
                        f"no modelo de processador `{perfil.modelo}`.{aviso}"
                    )
                elif def_inst is not None:
                    tabela_base = self.vocabulario.tabelas.get(perfil.arquitetura)
                    em_base = (
                        tabela_base is not None
                        and any(
                            remover_diacriticos(m).casefold() == termo_norm
                            for m in tabela_base.instrucoes
                        )
                    )
                    origem_modulo = (
                        f"núcleo base ({perfil.arquitetura})"
                        if em_base
                        else f"módulo adicional ({', '.join(perfil.modulos_ativos) or 'extensão'})"
                    )
                    variantes_txt = ", ".join(v.identificador for v in def_inst.variantes[:4])
                    if len(def_inst.variantes) > 4:
                        variantes_txt += ", ..."
                    conteudo_md = (
                        f"**`{def_inst.mnemonica}`** (*instrução — {def_inst.categoria}*)\n\n"
                        f"{def_inst.descricao}\n\n"
                        f"- **Forma portátil:** `{def_inst.mnemonica}`\n"
                        f"- **Codificação nativa ({perfil.arquitetura}):** {variantes_txt or 'padrão'}\n"
                        f"- **Módulo / Perfil:** {origem_modulo} · modelo `{perfil.modelo}`{aviso}"
                    )
                else:
                    return [{"jsonrpc": "2.0", "id": req_id, "result": None}]
            elif entrada_opt is not None:
                conteudo_md = f"**`{entrada_opt.termo}`** (*{entrada_opt.categoria}*)\n\n{entrada_opt.descricao}{aviso}"
            elif def_inst is not None:
                conteudo_md = (
                    f"**`{def_inst.mnemonica}`** (*instrução — {def_inst.categoria}*)\n\n"
                    f"{def_inst.descricao}{aviso}"
                )
            else:
                return [{"jsonrpc": "2.0", "id": req_id, "result": None}]

            return [
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "contents": {"kind": "markdown", "value": conteudo_md},
                        "range": {
                            "start": {"line": int(pos["line"]), "character": ini},
                            "end": {"line": int(pos["line"]), "character": fim},
                        },
                    },
                }
            ]

        # Índice de símbolos do documento (funções, estruturas e etiquetas).
        if metodo == "textDocument/documentSymbol":
            uri = str(params["textDocument"]["uri"])
            texto = self.documentos.get(uri, "")
            linhas_doc = texto.splitlines()
            simbolos_doc = []
            for nome_s, kind_s, ln_s, c_ini, c_fim in _extrair_simbolos_documento(texto):
                ln_txt = linhas_doc[ln_s] if 0 <= ln_s < len(linhas_doc) else ""
                u_ini = _col_py_para_utf16(ln_txt, c_ini) if ln_txt else c_ini
                u_fim = _col_py_para_utf16(ln_txt, c_fim) if ln_txt else c_fim
                simbolos_doc.append(
                    {
                        "name": nome_s,
                        "kind": kind_s,
                        "range": {
                            "start": {"line": ln_s, "character": u_ini},
                            "end": {"line": ln_s, "character": u_fim},
                        },
                        "selectionRange": {
                            "start": {"line": ln_s, "character": u_ini},
                            "end": {"line": ln_s, "character": u_fim},
                        },
                    }
                )
            return [{"jsonrpc": "2.0", "id": req_id, "result": simbolos_doc}]

        # Navegação para a definição local ou em módulos importados.
        if metodo == "textDocument/definition":
            uri = str(params["textDocument"]["uri"])
            pos = params["position"]
            texto = self.documentos.get(uri, "")
            palavra, _, _ = _extrair_palavra_em_posicao(
                texto, int(pos["line"]), int(pos["character"])
            )
            if not palavra:
                return [{"jsonrpc": "2.0", "id": req_id, "result": None}]
            linhas_doc = texto.splitlines()
            for nome_s, _, ln_s, c_ini, c_fim in _extrair_simbolos_documento(texto):
                if nome_s == palavra:
                    ln_txt = linhas_doc[ln_s] if 0 <= ln_s < len(linhas_doc) else ""
                    return [
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "result": {
                                "uri": uri,
                                "range": {
                                    "start": {"line": ln_s, "character": _col_py_para_utf16(ln_txt, c_ini)},
                                    "end": {"line": ln_s, "character": _col_py_para_utf16(ln_txt, c_fim)},
                                },
                            },
                        }
                    ]
            dir_base = _diretorio_de_uri(uri)
            if dir_base is not None:
                alvo_nome = palavra.split("__", 1)[-1] if "__" in palavra else palavra
                for linha_imp in linhas_doc:
                    m_imp = re.match(r'^\s*(?:importar|IMPORTAR)\s+"([^"]+)"', linha_imp)
                    if not m_imp:
                        continue
                    c_mod = Path(m_imp.group(1))
                    if not c_mod.suffix:
                        c_mod = c_mod.with_suffix(".luso")
                    if not c_mod.is_absolute():
                        c_mod = (dir_base / c_mod).resolve()
                    if not c_mod.is_file():
                        continue
                    txt_mod = c_mod.read_text(encoding="utf-8")
                    linhas_mod = txt_mod.splitlines()
                    for nome_s, _, ln_s, c_ini, c_fim in _extrair_simbolos_documento(txt_mod):
                        if nome_s in {palavra, alvo_nome}:
                            ln_txt = linhas_mod[ln_s] if 0 <= ln_s < len(linhas_mod) else ""
                            return [
                                {
                                    "jsonrpc": "2.0",
                                    "id": req_id,
                                    "result": {
                                        "uri": c_mod.as_uri(),
                                        "range": {
                                            "start": {"line": ln_s, "character": _col_py_para_utf16(ln_txt, c_ini)},
                                            "end": {"line": ln_s, "character": _col_py_para_utf16(ln_txt, c_fim)},
                                        },
                                    },
                                }
                            ]
            return [{"jsonrpc": "2.0", "id": req_id, "result": None}]

        if req_id is not None:
            return [
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Método não suportado: {metodo}"},
                }
            ]
        return []

    def _resolver_contexto_documento(
        self,
        texto: str,
    ) -> tuple[DiretivasCabecalho, PerfilCPUResolvido | None, TabelaArquitetura | None, str | None]:
        """Lê `.nível`, `.arquitetura` e `.modelo` do documento para carregar a tabela e o perfil ativos."""
        try:
            res_dir = extrair_diretivas_cabecalho(texto)
            diretivas = res_dir[0] if isinstance(res_dir, tuple) else res_dir
        except ErroLusoCodigo:
            tabela_fallback: TabelaArquitetura | None = self.vocabulario.tabelas.get(
                self.arquitetura_alvo
            )
            return DiretivasCabecalho(), None, tabela_fallback, None
        if diretivas.modelo:
            try:
                perfil = resolver_perfil_cpu(
                    diretivas.modelo, diretorio_perfis=_DIR_PERFIS_PROCESSADOR
                )
                tabela = carregar_tabela_para_perfil(perfil)
                return diretivas, perfil, tabela, None
            except (ErroLusoCodigo, FileNotFoundError, OSError) as erro:
                return diretivas, None, None, str(erro)
        arq = diretivas.arquitetura or self.arquitetura_alvo
        tabela_arq: TabelaArquitetura | None = self.vocabulario.tabelas.get(arq)
        return diretivas, None, tabela_arq, None

    def _validar_instrucoes_nivel_03(
        self,
        texto: str,
        diretivas: DiretivasCabecalho,
        perfil: PerfilCPUResolvido | None,
        tabela: TabelaArquitetura | None,
        erro_modelo: str | None,
    ) -> list[DiagnosticoLuso]:
        """Valida, nos Níveis 0.3 e 0.4, se as instruções existem e estão ativas no modelo de processador."""
        diags: list[DiagnosticoLuso] = []
        linhas = texto.splitlines()

        if erro_modelo is not None:
            linha_modelo = 0
            col_ini, col_fim = 0, 1
            for idx, ln in enumerate(linhas):
                if ".modelo" in remover_diacriticos(ln).casefold():
                    linha_modelo = idx
                    col_ini = 0
                    col_fim = max(1, len(ln))
                    break
            diags.append(
                DiagnosticoLuso(
                    linha=linha_modelo,
                    col_inicio=col_ini,
                    col_fim=col_fim,
                    mensagem=f"Modelo de processador inválido: {erro_modelo}",
                    codigo="modelo_desconhecido",
                    severidade=1,
                )
            )
            return diags

        nivel_str = (diretivas.nivel or "").strip()
        if nivel_str not in {"0.3", "0.4"} or tabela is None:
            return diags

        desativadas_norm = (
            {remover_diacriticos(m).casefold() for m in perfil.circuitos_desativados}
            if perfil is not None
            else set()
        )
        instrucoes_norm = {remover_diacriticos(m).casefold() for m in tabela.instrucoes}
        arq_meta = perfil.arquitetura if perfil is not None else tabela.metadados.identificador
        instrucoes_meta, _ = _obter_metadados_arquitetura(
            arq_meta, str(_DIR_TABELAS_PADRAO.resolve())
        )
        meta_por_norm = {
            remover_diacriticos(k).casefold(): (k, v) for k, v in instrucoes_meta.items()
        }

        for idx_linha, linha_bruta in enumerate(linhas):
            sem_coment = re.split(r"(;|#|//)", linha_bruta, maxsplit=1)[0]
            limpa = sem_coment.strip()
            if not limpa or limpa.startswith("."):
                continue
            m_etq = _PADRAO_ETIQUETA_LSP.match(sem_coment)
            offset_col = m_etq.end() if m_etq else 0
            texto_apos_etq = sem_coment[offset_col:]
            if not texto_apos_etq.strip():
                continue
            m_mnem = _PADRAO_MNEMONICA_LSP.match(texto_apos_etq)
            if not m_mnem:
                continue
            mnem = m_mnem.group(1)
            col_ini_mnem = offset_col + m_mnem.start(1)
            col_fim_mnem = offset_col + m_mnem.end(1)
            mnem_norm = remover_diacriticos(mnem).casefold()
            if mnem_norm in _PALAVRAS_SECCAO_DADOS_NORM:
                continue

            meta_par = meta_por_norm.get(mnem_norm)
            nativo_suportado_false = False
            mod_req: str | None = None
            nome_meta = mnem
            if meta_par is not None:
                nome_meta, meta = meta_par
                nativo = meta.get("nativo")
                if isinstance(nativo, dict) and nativo.get("suportado") is False:
                    nativo_suportado_false = True
                mod_req = _modulo_requerido_instrucao(nome_meta, instrucoes_meta)

            if mnem_norm in desativadas_norm and perfil is not None:
                diags.append(
                    DiagnosticoLuso(
                        linha=idx_linha,
                        col_inicio=col_ini_mnem,
                        col_fim=col_fim_mnem,
                        mensagem=(
                            f"A instrução '{mnem}' está desativada no modelo de processador "
                            f"'{perfil.modelo}'."
                        ),
                        codigo="instrucao_desativada_modelo",
                        severidade=1,
                    )
                )
            elif nativo_suportado_false:
                diags.append(
                    DiagnosticoLuso(
                        linha=idx_linha,
                        col_inicio=col_ini_mnem,
                        col_fim=col_fim_mnem,
                        mensagem=(
                            f"A instrução '{mnem}' não é suportada nativamente no Nível 0.3 "
                            "(exige síntese portátil)."
                        ),
                        codigo="instrucao_ausente_modelo",
                        severidade=1,
                    )
                )
            elif (
                perfil is not None
                and mod_req is not None
                and (
                    mod_req in perfil.circuitos_desativados
                    or (
                        mod_req not in perfil.modulos_ativos
                        and nome_meta not in perfil.circuitos_extra
                    )
                )
            ):
                cod_err = (
                    "instrucao_desativada_modelo"
                    if mod_req in perfil.circuitos_desativados
                    else "instrucao_ausente_modelo"
                )
                diags.append(
                    DiagnosticoLuso(
                        linha=idx_linha,
                        col_inicio=col_ini_mnem,
                        col_fim=col_fim_mnem,
                        mensagem=(
                            f"A instrução '{mnem}' requer o módulo '{mod_req}', que não está ativo "
                            f"no modelo de processador '{perfil.modelo}'."
                        ),
                        codigo=cod_err,
                        severidade=1,
                    )
                )
            elif mnem_norm not in instrucoes_norm:
                msg = (
                    f"A instrução '{mnem}' não está disponível no modelo de processador "
                    f"'{perfil.modelo}' (arquitetura '{perfil.arquitetura}')."
                    if perfil is not None
                    else f"A instrução '{mnem}' não está disponível na arquitetura '{tabela.metadados.identificador}'."
                )
                diags.append(
                    DiagnosticoLuso(
                        linha=idx_linha,
                        col_inicio=col_ini_mnem,
                        col_fim=col_fim_mnem,
                        mensagem=msg,
                        codigo="instrucao_ausente_modelo",
                        severidade=1,
                    )
                )
        return diags

    def _gerar_publicacao_diagnosticos(self, uri: str, texto: str) -> dict[str, Any]:
        """Analisa o documento atual e constrói a notificação `publishDiagnostics` para o editor."""
        diretivas, perfil, tabela, erro_modelo = self._resolver_contexto_documento(texto)
        alvo = (perfil.arquitetura if perfil is not None else None) or diretivas.arquitetura or self.arquitetura_alvo
        tabela_anterior = self.vocabulario.tabelas.get(alvo)
        trocou_tabela = False
        if perfil is not None and tabela is not None:
            self.vocabulario.tabelas[alvo] = tabela
            trocou_tabela = True
        try:
            diags = self.vocabulario.analisar_documento(
                texto,
                nivel=diretivas.nivel or "auto",
                identificador_alvo=alvo,
                diretorio_base=_diretorio_de_uri(uri),
                perfil=perfil,
            )
        finally:
            if trocou_tabela:
                if tabela_anterior is not None:
                    self.vocabulario.tabelas[alvo] = tabela_anterior
                else:
                    self.vocabulario.tabelas.pop(alvo, None)
        diags_n03 = self._validar_instrucoes_nivel_03(texto, diretivas, perfil, tabela, erro_modelo)
        if diags_n03:
            linhas_n03 = {d.linha for d in diags_n03}
            diags = [
                d for d in diags if not (d.codigo == "compilador" and d.linha in linhas_n03)
            ]
            diags.extend(diags_n03)
        self.diagnosticos_por_uri[uri] = diags
        linhas_doc = texto.splitlines()
        return {
            "jsonrpc": "2.0",
            "method": "textDocument/publishDiagnostics",
            "params": {
                "uri": uri,
                "diagnostics": [_diagnostico_para_lsp(d, linhas_doc) for d in diags],
            },
        }


def executar_servidor_stdio(
    entrada: BinaryIO | None = None,
    saida: BinaryIO | None = None,
) -> int:
    """Executa o ciclo principal do servidor de editor sobre entrada e saída padrão."""
    in_stream = entrada or sys.stdin.buffer
    out_stream = saida or sys.stdout.buffer
    servidor = ServidorLSP()

    while not servidor.encerrado:
        try:
            mensagem = ler_mensagem_lsp(in_stream)
        except (ValueError, UnicodeDecodeError) as erro:
            escrever_mensagem_lsp(
                out_stream,
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Erro de análise JSON-RPC: {erro}"},
                },
            )
            continue

        if mensagem is None:
            break

        if not isinstance(mensagem, dict):
            escrever_mensagem_lsp(
                out_stream,
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": "Pedido JSON-RPC inválido."},
                },
            )
            continue

        req_id = mensagem.get("id")
        try:
            respostas = servidor.processar_mensagem(mensagem)
        except (KeyError, TypeError, ValueError, IndexError) as erro:
            escrever_mensagem_lsp(
                out_stream,
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": f"Parâmetros inválidos: {erro}"},
                },
            )
            continue
        except Exception as erro:
            escrever_mensagem_lsp(
                out_stream,
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32603, "message": f"Erro interno do servidor: {erro}"},
                },
            )
            continue

        for resposta in respostas:
            escrever_mensagem_lsp(out_stream, resposta)
    return 0


def main() -> int:
    """Ponto de entrada do executável do servidor de editor (`lusocodigo-editor`)."""
    return executar_servidor_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
