"""Tradutor do Nível 3 para código-fonte Nível 2 com contagem automática de referências.

Este módulo transforma a árvore sintática abstrata de alto nível (já
validada pelo verificador de tipos) em código estruturado Nível 2. Para isso:
- converte tipos dinâmicos (``texto``, ``lista``, ``dicionário``) e
  ``estrutura`` em ponteiros geridos na memória dinâmica;
- gera construtores, destrutores específicos e a rotina central
  ``__arc_libertar`` respeitando campos fortes e campos com referência fraca
  (``fraco``);
- insere retenções (``__arc_reter``) e libertações (``__arc_libertar``) em
  declarações, atribuições, saídas de bloco, ``quebrar``, ``continuar`` e
  ``devolver``;
- inclui a biblioteca de execução de coleções, decimais e entrada e
  saída adequada ao sistema operativo alvo.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import cast

from lusocodigo.nucleo.erros import ErroLexico, ErroLusoCodigo, ErroSintatico, ErroTipo
from lusocodigo.nucleo.modulos import resolver_importacoes, resolver_importacoes_com_origem
from lusocodigo.nucleo.nivel2 import compilar_nivel2
from lusocodigo.nucleo.nivel3.arvore_n3 import (
    Atribuicao,
    AtribuicaoCampo,
    AtribuicaoIndice,
    BlocoMaquina,
    ChamadaFuncao,
    DeclaracaoFuncao,
    DeclaracaoVariavel,
    Expressao,
    Instrucao,
    InstrucaoContinuar,
    InstrucaoDevolver,
    InstrucaoEnquanto,
    InstrucaoExpressao,
    InstrucaoLibertarMemoria,
    InstrucaoParaCadaColecao,
    InstrucaoParaCadaIntervalo,
    InstrucaoQuebrar,
    InstrucaoSe,
)
from lusocodigo.nucleo.nivel3.execucao_n3 import (
    _RUNTIME_ARC_E_STDLIB_N2 as _RUNTIME_ARC_E_STDLIB_N2,
    _RUNTIME_DECIMAL_N2 as _RUNTIME_DECIMAL_N2,
    _RUNTIME_IO_LINUX_ARM64_N2 as _RUNTIME_IO_LINUX_ARM64_N2,
    _RUNTIME_IO_LINUX_RISCV64_N2 as _RUNTIME_IO_LINUX_RISCV64_N2,
    _RUNTIME_IO_LINUX_X86_64_N2 as _RUNTIME_IO_LINUX_X86_64_N2,
    _RUNTIME_IO_MACHO_N2 as _RUNTIME_IO_MACHO_N2,
    _RUNTIME_IO_WEB_N2 as _RUNTIME_IO_WEB_N2,
    _RUNTIME_IO_WINDOWS_PE_N2 as _RUNTIME_IO_WINDOWS_PE_N2,
)
from lusocodigo.nucleo.nivel3.sintatico_n3 import analisar_nivel3
from lusocodigo.nucleo.nivel3.sistema import obter_execucao_sistema as obter_execucao_sistema
from lusocodigo.nucleo.nivel3.tradutor_n3_arc import _mapear_tipo_n2, _programa_usa_funcoes
from lusocodigo.nucleo.nivel3.tradutor_n3_expressoes import _TradutorExpressoesNivel3
from lusocodigo.nucleo.nivel3.verificador_n3 import eh_tipo_lista, verificar_tipos_nivel3
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario
from lusocodigo.nucleo.tabela import TabelaArquitetura

_FUNCOES_IO_N3: frozenset[str] = frozenset({"escrever", "escrever_linha", "ler_linha"})
_FUNCOES_JANELA_N3: frozenset[str] = frozenset(
    {
        "sistema_criar_janela",
        "sistema_janela_ativa",
        "sistema_limpar_janela",
        "sistema_desenhar_retângulo",
        "sistema_mostrar_janela",
        "sistema_tecla_premida",
        "sistema_esperar_milissegundos",
        "sistema_tocar_som",
        "sistema_guardar_valor",
        "sistema_ler_valor",
    }
)


class _TradutorNivel3(_TradutorExpressoesNivel3):
    """Gera código Nível 2 equivalente para um programa Nível 3 com gestão automática de memória."""

    def traduzir(self, incluir_runtime: bool = True) -> str:
        """Produz o código-fonte completo em Nível 2 (biblioteca de execução, fábricas, estruturas e funções)."""
        partes: list[str] = []
        if incluir_runtime:
            partes.extend([_RUNTIME_ARC_E_STDLIB_N2])
            if self.alvo_so != "linux_riscv64":
                partes.append(_RUNTIME_DECIMAL_N2)
            partes.append(self._gerar_arc_libertar())
            if _programa_usa_funcoes(self.programa, _FUNCOES_IO_N3):
                partes.append(self._runtime_io_para_so())
            if _programa_usa_funcoes(self.programa, _FUNCOES_JANELA_N3):
                rt_jan = self._runtime_janela_para_so()
                if rt_jan:
                    partes.append(rt_jan)
        else:
            fontes_rt = [_RUNTIME_ARC_E_STDLIB_N2]
            if self.alvo_so != "linux_riscv64":
                fontes_rt.append(_RUNTIME_DECIMAL_N2)
            if _programa_usa_funcoes(self.programa, _FUNCOES_IO_N3):
                fontes_rt.append(self._runtime_io_para_so())
            if _programa_usa_funcoes(self.programa, _FUNCOES_JANELA_N3):
                rt_jan = self._runtime_janela_para_so()
                if rt_jan:
                    fontes_rt.append(rt_jan)
            ext_decls = ["externo função __arc_libertar(ponteiro obj) devolve vazio"]
            for bloco_rt in fontes_rt:
                for m in re.finditer(r"^função\s+(__\w+(?:\([^)]*\))?\s+devolve\s+\w+):", bloco_rt, re.MULTILINE):
                    ext_decls.append(f"externo função {m.group(1)}")
            partes.append("\n".join(ext_decls))

        for idx_est, est in enumerate(self.programa.estruturas):
            self.fabricas.append(self._gerar_destrutor_estrutura(est, idx_est))
            if len(est.campos) <= 4:
                self.fabricas.append(self._gerar_construtor_estrutura(est, idx_est))

        for fn in self.programa.funcoes:
            self.linhas_funcoes.append(self._traduzir_funcao(fn))

        partes.extend(self.fabricas)
        partes.extend(self.linhas_funcoes)
        return "\n\n".join(partes) + "\n"

    def _traduzir_funcao(self, fn: DeclaracaoFuncao) -> str:
        """Traduz uma função Nível 3, retendo parâmetros dinâmicos à entrada e libertando-os à saída."""
        params_n2 = ", ".join(
            f"{_mapear_tipo_n2(p.tipo, self.info)} {p.nome}" for p in fn.parametros
        )
        ret_n2 = _mapear_tipo_n2(fn.tipo_retorno, self.info)
        sig_params = f"({params_n2})" if params_n2 else ""
        if fn.eh_externa:
            return f"externo função {fn.nome}{sig_params} devolve {ret_n2}"
        linhas: list[str] = [f"função {fn.nome}{sig_params} devolve {ret_n2}:"]

        escopos_arc: list[list[str]] = [[]]
        escopos_tipos: list[dict[str, str]] = [{}]
        for p in fn.parametros:
            escopos_tipos[0][p.nome] = p.tipo
            if self.info.eh_tipo_arc(p.tipo):
                linhas.append(f"    __arc_reter({p.nome})")
                escopos_arc[0].append(p.nome)

        terminou_com_devolver = self._traduzir_bloco(
            fn.corpo,
            linhas,
            indent=1,
            escopos_arc=escopos_arc,
            escopos_tipos=escopos_tipos,
            tipo_retorno=fn.tipo_retorno,
        )
        if not terminou_com_devolver:
            self._emitir_libertacoes(escopos_arc[0], linhas, indent=1)
        return "\n".join(linhas)

    def _traduzir_bloco(
        self,
        instrucoes: tuple[Instrucao, ...],
        linhas: list[str],
        indent: int,
        escopos_arc: list[list[str]],
        escopos_tipos: list[dict[str, str]],
        tipo_retorno: str,
    ) -> bool:
        """Traduz um bloco de instruções e indica se termina garantidamente por salto/retorno."""
        terminou = False
        for inst in instrucoes:
            terminou = self._traduzir_instrucao(
                inst, linhas, indent, escopos_arc, escopos_tipos, tipo_retorno
            )
        return terminou

    def _traduzir_instrucao(
        self,
        inst: Instrucao,
        linhas: list[str],
        indent: int,
        escopos_arc: list[list[str]],
        escopos_tipos: list[dict[str, str]],
        tipo_retorno: str,
    ) -> bool:
        """Traduz uma instrução Nível 3 inserindo retenções e libertações de memória necessárias."""
        pref = "    " * indent
        temps_arc: list[str] = []

        if isinstance(inst, DeclaracaoVariavel):
            tipo_n2 = _mapear_tipo_n2(inst.tipo, self.info)
            if self.info.eh_tipo_arc(inst.tipo):
                expr_str = self._traduzir_expr_com_posse(inst.valor, linhas, indent, temps_arc)
                linhas.append(f"{pref}{tipo_n2} {inst.nome} = {expr_str}")
                self._emitir_libertacoes(temps_arc, linhas, indent)
                escopos_arc[-1].append(inst.nome)
            else:
                expr_str = self._traduzir_expr(inst.valor, linhas, indent, temps_arc)
                linhas.append(f"{pref}{tipo_n2} {inst.nome} = {expr_str}")
                self._emitir_libertacoes(temps_arc, linhas, indent)
            escopos_tipos[-1][inst.nome] = inst.tipo
            return False

        if isinstance(inst, Atribuicao):
            tipo_var = self._procurar_tipo_var(inst.nome, escopos_tipos)
            if self.info.eh_tipo_arc(tipo_var):
                expr_str = self._traduzir_expr_com_posse(inst.valor, linhas, indent, temps_arc)
                novo_tmp = self._novo_id("novo")
                linhas.append(f"{pref}ponteiro {novo_tmp} = {expr_str}")
                self._emitir_libertacoes(temps_arc, linhas, indent)
                linhas.append(f"{pref}__arc_libertar({inst.nome})")
                linhas.append(f"{pref}{inst.nome} = {novo_tmp}")
            else:
                expr_str = self._traduzir_expr(inst.valor, linhas, indent, temps_arc)
                linhas.append(f"{pref}{inst.nome} = {expr_str}")
                self._emitir_libertacoes(temps_arc, linhas, indent)
            return False

        if isinstance(inst, AtribuicaoIndice):
            self._traduzir_atribuicao_indice(inst, linhas, indent, escopos_tipos, temps_arc)
            return False

        if isinstance(inst, AtribuicaoCampo):
            self._traduzir_atribuicao_campo(inst, linhas, indent, escopos_tipos, temps_arc)
            return False

        if isinstance(inst, InstrucaoSe):
            return self._traduzir_instrucao_se(inst, linhas, indent, escopos_arc, escopos_tipos, tipo_retorno, temps_arc)

        if isinstance(inst, InstrucaoEnquanto):
            self._traduzir_instrucao_enquanto(inst, linhas, indent, escopos_arc, escopos_tipos, tipo_retorno, temps_arc)
            return False

        if isinstance(inst, InstrucaoParaCadaIntervalo):
            self._traduzir_instrucao_para_intervalo(inst, linhas, indent, escopos_arc, escopos_tipos, tipo_retorno, temps_arc)
            return False

        if isinstance(inst, InstrucaoParaCadaColecao):
            self._traduzir_instrucao_para_colecao(inst, linhas, indent, escopos_arc, escopos_tipos, tipo_retorno, temps_arc)
            return False

        if isinstance(inst, InstrucaoQuebrar):
            prof_ciclo, _, _ = self._pilha_ciclos_n3[-1]
            for esc in reversed(escopos_arc[prof_ciclo:]):
                self._emitir_libertacoes(esc, linhas, indent)
            linhas.append(f"{pref}quebrar")
            return True

        if isinstance(inst, InstrucaoContinuar):
            prof_ciclo, tipo_ciclo, extra_ciclo = self._pilha_ciclos_n3[-1]
            for esc in reversed(escopos_arc[prof_ciclo:]):
                self._emitir_libertacoes(esc, linhas, indent)
            if tipo_ciclo == "enquanto":
                cond_var, cond_expr_obj = cast(tuple[str, Expressao], extra_ciclo)
                temps_reav_c: list[str] = []
                cond_next_c = self._traduzir_expr(cond_expr_obj, linhas, indent, temps_reav_c)
                linhas.append(f"{pref}{cond_var} = {cond_next_c}")
                self._emitir_libertacoes(temps_reav_c, linhas, indent)
            elif tipo_ciclo == "para_colecao":
                idx_var = str(extra_ciclo)
                linhas.append(f"{pref}{idx_var} = {idx_var} + 1")
            linhas.append(f"{pref}continuar")
            return True

        if isinstance(inst, InstrucaoDevolver):
            if inst.valor is None:
                self._emitir_libertacoes_todos_escopos(escopos_arc, linhas, indent)
                linhas.append(f"{pref}devolver")
                return True
            ret_n2 = _mapear_tipo_n2(tipo_retorno, self.info)
            ret_tmp = self._novo_id("ret")
            if self.info.eh_tipo_arc(tipo_retorno):
                val_str = self._traduzir_expr_com_posse(inst.valor, linhas, indent, temps_arc)
                linhas.append(f"{pref}ponteiro {ret_tmp} = {val_str}")
            else:
                val_str = self._traduzir_expr(inst.valor, linhas, indent, temps_arc)
                linhas.append(f"{pref}{ret_n2} {ret_tmp} = {val_str}")
            self._emitir_libertacoes(temps_arc, linhas, indent)
            self._emitir_libertacoes_todos_escopos(escopos_arc, linhas, indent)
            linhas.append(f"{pref}devolver {ret_tmp}")
            return True

        if isinstance(inst, InstrucaoLibertarMemoria):
            ptr_str = self._traduzir_expr(inst.ponteiro, linhas, indent, temps_arc)
            linhas.append(f"{pref}libertar_memória({ptr_str})")
            self._emitir_libertacoes(temps_arc, linhas, indent)
            return False

        if isinstance(inst, InstrucaoExpressao):
            expr_str = self._traduzir_expr(inst.expressao, linhas, indent, temps_arc)
            if isinstance(inst.expressao, ChamadaFuncao) and self._tipo_expr(inst.expressao) == "vazio":
                linhas.append(f"{pref}{expr_str}")
            else:
                desc_tmp = self._novo_id("desc")
                t_n2 = _mapear_tipo_n2(self._tipo_expr(inst.expressao), self.info)
                linhas.append(f"{pref}{t_n2} {desc_tmp} = {expr_str}")
            self._emitir_libertacoes(temps_arc, linhas, indent)
            return False

        if isinstance(inst, BlocoMaquina):
            if inst.arquitetura_alvo is not None:
                linhas.append(f"{pref}montador_início {inst.arquitetura_alvo}:")
            else:
                linhas.append(f"{pref}montador_início:")
            for l_asm in inst.codigo_montagem.splitlines():
                linhas.append(f"{pref}    {l_asm.strip()}")
            linhas.append(f"{pref}montador_fim")
            return False

        return False

    def _traduzir_atribuicao_indice(
        self,
        inst: AtribuicaoIndice,
        linhas: list[str],
        indent: int,
        escopos_tipos: list[dict[str, str]],
        temps_arc: list[str],
    ) -> None:
        pref = "    " * indent
        temps_alvo: list[str] = []
        if isinstance(inst.alvo, str):
            tipo_alvo = self._procurar_tipo_var(inst.alvo, escopos_tipos)
            alvo_nome = inst.alvo
        else:
            tipo_alvo = self._tipo_expr(inst.alvo)
            alvo_str = self._traduzir_expr(inst.alvo, linhas, indent, temps_alvo)
            alvo_nome = self._novo_id("alvo")
            linhas.append(f"{pref}ponteiro {alvo_nome} = {alvo_str}")
        val_str = self._traduzir_expr(inst.valor, linhas, indent, temps_arc)
        if eh_tipo_lista(tipo_alvo):
            idx_str = self._traduzir_expr(inst.indice, linhas, indent, temps_arc)
            fn_def = "__lista_arc_definir" if self._eh_lista_arc(tipo_alvo) else "__lista_definir"
            linhas.append(f"{pref}{fn_def}({alvo_nome}, {idx_str}, {val_str})")
        elif tipo_alvo == "dicionário":
            t_chave = self._tipo_expr(inst.indice)
            chave_str = self._traduzir_expr(inst.indice, linhas, indent, temps_arc)
            fn_ins = "__dic_inserir_texto" if t_chave == "texto" else "__dic_inserir_int"
            linhas.append(f"{pref}{fn_ins}({alvo_nome}, {chave_str}, {val_str})")
        else:
            idx_str = self._traduzir_expr(inst.indice, linhas, indent, temps_arc)
            linhas.append(f"{pref}{alvo_nome}[{idx_str}] = {val_str}")
        self._emitir_libertacoes(temps_arc, linhas, indent)
        self._emitir_libertacoes(temps_alvo, linhas, indent)

    def _traduzir_atribuicao_campo(
        self,
        inst: AtribuicaoCampo,
        linhas: list[str],
        indent: int,
        escopos_tipos: list[dict[str, str]],
        temps_arc: list[str],
    ) -> None:
        pref = "    " * indent
        temps_alvo_c: list[str] = []
        if isinstance(inst.alvo, str):
            tipo_alvo = self._procurar_tipo_var(inst.alvo, escopos_tipos)
            alvo_nome = inst.alvo
        else:
            tipo_alvo = self._tipo_expr(inst.alvo)
            alvo_str = self._traduzir_expr(inst.alvo, linhas, indent, temps_alvo_c)
            alvo_nome = self._novo_id("alvo")
            linhas.append(f"{pref}ponteiro {alvo_nome} = {alvo_str}")
        est = self.info.estruturas[tipo_alvo]
        idx_campo = next(i for i, c in enumerate(est.campos) if c.nome == inst.campo)
        campo_def = est.campos[idx_campo]
        if self.info.eh_tipo_arc(campo_def.tipo) and not campo_def.fraco:
            val_str = self._traduzir_expr_com_posse(inst.valor, linhas, indent, temps_arc)
            novo_tmp = self._novo_id("campo")
            linhas.append(f"{pref}ponteiro {novo_tmp} = {val_str}")
            self._emitir_libertacoes(temps_arc, linhas, indent)
            linhas.append(f"{pref}se {alvo_nome} diferente 0:")
            linhas.append(f"{pref}    __arc_libertar(__ler_ponteiro({alvo_nome}, {2 + idx_campo}))")
            linhas.append(f"{pref}    {alvo_nome}[{2 + idx_campo}] = {novo_tmp}")
            linhas.append(f"{pref}se_não:")
            linhas.append(f"{pref}    __arc_libertar({novo_tmp})")
        elif self.info.eh_tipo_arc(campo_def.tipo) and campo_def.fraco:
            val_str = self._traduzir_expr(inst.valor, linhas, indent, temps_arc)
            novo_tmp = self._novo_id("campo_fraco")
            linhas.append(f"{pref}ponteiro {novo_tmp} = __arc_reter_fraco({val_str})")
            self._emitir_libertacoes(temps_arc, linhas, indent)
            linhas.append(f"{pref}se {alvo_nome} diferente 0:")
            linhas.append(f"{pref}    __arc_libertar_fraco(__ler_ponteiro({alvo_nome}, {2 + idx_campo}))")
            linhas.append(f"{pref}    {alvo_nome}[{2 + idx_campo}] = {novo_tmp}")
            linhas.append(f"{pref}se_não:")
            linhas.append(f"{pref}    __arc_libertar_fraco({novo_tmp})")
        else:
            val_str = self._traduzir_expr(inst.valor, linhas, indent, temps_arc)
            linhas.append(f"{pref}se {alvo_nome} diferente 0:")
            linhas.append(f"{pref}    {alvo_nome}[{2 + idx_campo}] = {val_str}")
            self._emitir_libertacoes(temps_arc, linhas, indent)
        self._emitir_libertacoes(temps_alvo_c, linhas, indent)

    def _traduzir_instrucao_se(
        self,
        inst: InstrucaoSe,
        linhas: list[str],
        indent: int,
        escopos_arc: list[list[str]],
        escopos_tipos: list[dict[str, str]],
        tipo_retorno: str,
        temps_arc: list[str],
    ) -> bool:
        pref = "    " * indent
        cond_str = self._traduzir_expr(inst.condicao, linhas, indent, temps_arc)
        cond_tmp = self._novo_id("cond")
        linhas.append(f"{pref}inteiro_64 {cond_tmp} = {cond_str}")
        self._emitir_libertacoes(temps_arc, linhas, indent)
        linhas.append(f"{pref}se {cond_tmp}:")

        escopos_arc.append([])
        escopos_tipos.append({})
        ret_entao = self._traduzir_bloco(
            inst.bloco_entao, linhas, indent + 1, escopos_arc, escopos_tipos, tipo_retorno
        )
        if not ret_entao:
            self._emitir_libertacoes(escopos_arc[-1], linhas, indent + 1)
        escopos_arc.pop()
        escopos_tipos.pop()

        if inst.bloco_senao:
            linhas.append(f"{pref}se_não:")
            escopos_arc.append([])
            escopos_tipos.append({})
            ret_senao = self._traduzir_bloco(
                inst.bloco_senao, linhas, indent + 1, escopos_arc, escopos_tipos, tipo_retorno
            )
            if not ret_senao:
                self._emitir_libertacoes(escopos_arc[-1], linhas, indent + 1)
            escopos_arc.pop()
            escopos_tipos.pop()
            return ret_entao and ret_senao
        return False

    def _traduzir_instrucao_enquanto(
        self,
        inst: InstrucaoEnquanto,
        linhas: list[str],
        indent: int,
        escopos_arc: list[list[str]],
        escopos_tipos: list[dict[str, str]],
        tipo_retorno: str,
        temps_arc: list[str],
    ) -> None:
        pref = "    " * indent
        cond_var = self._novo_id("enq_cond")
        cond_init = self._traduzir_expr(inst.condicao, linhas, indent, temps_arc)
        linhas.append(f"{pref}inteiro_64 {cond_var} = {cond_init}")
        self._emitir_libertacoes(temps_arc, linhas, indent)
        linhas.append(f"{pref}enquanto {cond_var}:")

        escopos_arc.append([])
        escopos_tipos.append({})
        self._pilha_ciclos_n3.append((len(escopos_arc) - 1, "enquanto", (cond_var, inst.condicao)))
        try:
            ret_corpo = self._traduzir_bloco(
                inst.corpo, linhas, indent + 1, escopos_arc, escopos_tipos, tipo_retorno
            )
        finally:
            self._pilha_ciclos_n3.pop()
        if not ret_corpo:
            self._emitir_libertacoes(escopos_arc[-1], linhas, indent + 1)
            temps_reav: list[str] = []
            cond_next = self._traduzir_expr(inst.condicao, linhas, indent + 1, temps_reav)
            linhas.append(f"{'    ' * (indent + 1)}{cond_var} = {cond_next}")
            self._emitir_libertacoes(temps_reav, linhas, indent + 1)
        escopos_arc.pop()
        escopos_tipos.pop()

    def _traduzir_instrucao_para_intervalo(
        self,
        inst: InstrucaoParaCadaIntervalo,
        linhas: list[str],
        indent: int,
        escopos_arc: list[list[str]],
        escopos_tipos: list[dict[str, str]],
        tipo_retorno: str,
        temps_arc: list[str],
    ) -> None:
        pref = "    " * indent
        ini_str = self._traduzir_expr(inst.inicio, linhas, indent, temps_arc)
        fim_str = self._traduzir_expr(inst.fim, linhas, indent, temps_arc)
        ini_tmp = self._novo_id("para_ini")
        fim_tmp = self._novo_id("para_fim")
        linhas.append(f"{pref}inteiro_64 {ini_tmp} = {ini_str}")
        linhas.append(f"{pref}inteiro_64 {fim_tmp} = {fim_str}")
        self._emitir_libertacoes(temps_arc, linhas, indent)
        linhas.append(f"{pref}para_cada {inst.tipo_variavel} {inst.nome_variavel} de {ini_tmp} até {fim_tmp}:")
        escopos_arc.append([])
        escopos_tipos.append({inst.nome_variavel: inst.tipo_variavel})
        self._pilha_ciclos_n3.append((len(escopos_arc) - 1, "para_intervalo", None))
        try:
            ret_corpo = self._traduzir_bloco(
                inst.corpo, linhas, indent + 1, escopos_arc, escopos_tipos, tipo_retorno
            )
        finally:
            self._pilha_ciclos_n3.pop()
        if not ret_corpo:
            self._emitir_libertacoes(escopos_arc[-1], linhas, indent + 1)
        escopos_arc.pop()
        escopos_tipos.pop()

    def _traduzir_instrucao_para_colecao(
        self,
        inst: InstrucaoParaCadaColecao,
        linhas: list[str],
        indent: int,
        escopos_arc: list[list[str]],
        escopos_tipos: list[dict[str, str]],
        tipo_retorno: str,
        temps_arc: list[str],
    ) -> None:
        pref = "    " * indent
        col_expr = self._traduzir_expr(inst.colecao, linhas, indent, temps_arc)
        col_tmp = self._novo_id("col")
        t_col = self._tipo_expr(inst.colecao)
        linhas.append(f"{pref}ponteiro {col_tmp} = {col_expr}")
        idx_var = self._novo_id("idx")
        comp_var = self._novo_id("comp")
        linhas.append(f"{pref}inteiro_64 {idx_var} = 0")
        linhas.append(f"{pref}inteiro_64 {comp_var} = __comprimento({col_tmp})")
        escopos_arc.append(list(temps_arc))
        linhas.append(f"{pref}enquanto {idx_var} menor_que {comp_var}:")
        if self._eh_lista_arc(t_col):
            fn_obter = "__lista_arc_obter"
        elif eh_tipo_lista(t_col):
            fn_obter = "__lista_obter"
        else:
            fn_obter = "__caractere_em"
        tipo_var_n2 = _mapear_tipo_n2(inst.tipo_variavel, self.info)
        if self.info.eh_tipo_arc(inst.tipo_variavel):
            linhas.append(
                f"{'    ' * (indent + 1)}{tipo_var_n2} {inst.nome_variavel} = __arc_reter({fn_obter}({col_tmp}, {idx_var}))"
            )
            escopos_arc.append([inst.nome_variavel])
        else:
            linhas.append(
                f"{'    ' * (indent + 1)}{tipo_var_n2} {inst.nome_variavel} = {fn_obter}({col_tmp}, {idx_var})"
            )
            escopos_arc.append([])
        escopos_tipos.append({inst.nome_variavel: inst.tipo_variavel})
        self._pilha_ciclos_n3.append((len(escopos_arc) - 1, "para_colecao", idx_var))
        try:
            ret_corpo = self._traduzir_bloco(
                inst.corpo, linhas, indent + 1, escopos_arc, escopos_tipos, tipo_retorno
            )
        finally:
            self._pilha_ciclos_n3.pop()
        if not ret_corpo:
            self._emitir_libertacoes(escopos_arc[-1], linhas, indent + 1)
            linhas.append(f"{'    ' * (indent + 1)}{idx_var} = {idx_var} + 1")
        escopos_arc.pop()
        escopos_tipos.pop()
        self._emitir_libertacoes(escopos_arc.pop(), linhas, indent)


def traduzir_nivel3_para_nivel2(
    codigo_fonte: str,
    alvo_so: str = "windows_pe",
    diretorio_base: Path | None = None,
    emitir_arranque: bool = True,
) -> str:
    """Traduz um programa Nível 3 para código-fonte Nível 2 com contagem automática de referências."""
    codigo_resolvido = resolver_importacoes(codigo_fonte, diretorio_base=diretorio_base)
    programa = analisar_nivel3(codigo_resolvido)
    info = verificar_tipos_nivel3(programa, exigir_principal=emitir_arranque)
    return _TradutorNivel3(programa, info, alvo_so=alvo_so).traduzir(incluir_runtime=emitir_arranque)


def _resolver_so_padrao_n3(tabela: TabelaArquitetura, alvo_so: str | None) -> str:
    """Deduz o sistema operativo padrão a partir da tabela de arquitetura quando não é indicado."""
    if alvo_so is not None:
        return alvo_so
    id_arq = tabela.metadados.identificador
    if id_arq == "arm64":
        return "linux_arm64"
    if id_arq == "riscv64":
        return "linux_riscv64"
    return "windows_pe"


def compilar_nivel3(
    codigo_fonte: str,
    tabela: TabelaArquitetura,
    endereco_base: int = 0,
    alvo_so: str | None = None,
    diretorio_base: Path | None = None,
    emitir_arranque: bool = True,
    otimizar: bool = True,
) -> ResultadoBinario:
    """Compila código Nível 3 através do Nível 2 até binário para múltiplas arquiteturas."""
    so_resolvido = _resolver_so_padrao_n3(tabela, alvo_so)
    codigo_n2 = traduzir_nivel3_para_nivel2(
        codigo_fonte,
        alvo_so=so_resolvido,
        diretorio_base=diretorio_base,
        emitir_arranque=emitir_arranque,
    )
    return compilar_nivel2(
        codigo_n2,
        tabela,
        endereco_base=endereco_base,
        alvo_so=so_resolvido,
        emitir_arranque=emitir_arranque,
        otimizar=otimizar,
    )


def compilar_ficheiro_nivel3(
    caminho: Path,
    tabela: TabelaArquitetura,
    endereco_base: int = 0,
    alvo_so: str | None = None,
    emitir_arranque: bool = True,
    otimizar: bool = True,
) -> ResultadoBinario:
    """Lê um ficheiro ``.luso`` Nível 3 em formato universal e compila-o para binário."""
    if caminho.suffix.lower() != ".luso":
        raise ErroLusoCodigo(
            f"Extensão de ficheiro inválida '{caminho.suffix}'. "
            "Os ficheiros LusoCódigo devem usar a extensão '.luso'."
        )
    if not caminho.is_file():
        raise ErroLusoCodigo(f"Ficheiro fonte não encontrado: {caminho}")
    caminho_res = caminho.resolve()
    codigo_orig = caminho.read_text(encoding="utf-8")
    codigo_resolvido, mapa_origem = resolver_importacoes_com_origem(
        codigo_orig,
        diretorio_base=caminho.parent,
        caminho_principal=caminho_res,
    )
    so_resolvido = _resolver_so_padrao_n3(tabela, alvo_so)
    try:
        programa = analisar_nivel3(codigo_resolvido)
        info = verificar_tipos_nivel3(programa, exigir_principal=emitir_arranque)
        codigo_n2 = _TradutorNivel3(programa, info, alvo_so=so_resolvido).traduzir(
            incluir_runtime=emitir_arranque
        )
    except (ErroLexico, ErroSintatico, ErroTipo) as erro:
        linha_err = getattr(erro, "linha", None)
        if isinstance(linha_err, int):
            orig_path, orig_linha = mapa_origem.mapear(linha_err)
            if orig_path is not None and orig_path != caminho_res:
                raise type(erro)(
                    f"[{orig_path.name}:{orig_linha}] {erro}",
                    linha=orig_linha,
                ) from erro
        raise
    return compilar_nivel2(
        codigo_n2,
        tabela,
        endereco_base=endereco_base,
        alvo_so=so_resolvido,
        emitir_arranque=emitir_arranque,
        otimizar=otimizar,
    )
