"""Tradução de expressões e chamadas do Nível 3 para Nível 2."""

from __future__ import annotations

from lusocodigo.nucleo.nivel3.arvore_n3 import (
    AcessoCampo,
    AcessoIndice,
    AlocarMemoria,
    ChamadaFuncao,
    Expressao,
    ExpressaoBinaria,
    ExpressaoUnaria,
    LiteralBooleano,
    LiteralCaractere,
    LiteralDecimal,
    LiteralDicionario,
    LiteralInteiro,
    LiteralLista,
    LiteralTexto,
    ReferenciaVariavel,
)
from lusocodigo.nucleo.nivel3.tradutor_n3_arc import _BaseTradutorNivel3, _mapear_tipo_n2
from lusocodigo.nucleo.nivel3.verificador_n3 import eh_tipo_lista

_MAPA_CHAMADAS_DIRETAS_N3: dict[str, str] = {
    "comprimento": "__comprimento",
    "comprimento_octetos": "__comprimento_octetos",
    "somar_lista": "__lista_somar",
    "caractere_em": "__caractere_em",
    "concatenar": "__concatenar",
    "textos_iguais": "__textos_iguais",
    "contagem_referências": "__contagem_referencias",
    "máximo": "__maximo",
    "mínimo": "__minimo",
    "valor_absoluto": "__valor_absoluto",
    "escrever": "__escrever",
    "escrever_linha": "__escrever_linha",
    "ler_linha": "__ler_linha",
    "inteiro_para_texto": "__inteiro_para_texto",
    "decimal_para_texto": "__decimal_para_texto",
    "para_decimal": "para_decimal",
    "para_inteiro": "para_inteiro",
    "sistema_criar_janela": "__janela_criar",
    "sistema_janela_ativa": "__janela_ativa",
    "sistema_limpar_janela": "__janela_limpar",
    "sistema_desenhar_retângulo": "__janela_retangulo",
    "sistema_mostrar_janela": "__janela_apresentar",
    "sistema_tecla_premida": "__tecla_premida",
    "sistema_esperar_milissegundos": "__esperar_milissegundos",
    "sistema_tocar_som": "__som_tocar",
    "sistema_guardar_valor": "__armazenamento_guardar",
    "sistema_ler_valor": "__armazenamento_ler",
}


class _TradutorExpressoesNivel3(_BaseTradutorNivel3):
    """Traduz expressões e chamadas de função Nível 3 mantendo posse por contagem automática de referências."""

    def _traduzir_expr_com_posse(
        self,
        expr: Expressao,
        linhas: list[str],
        indent: int,
        temps_arc: list[str],
    ) -> str:
        """Traduz uma expressão gerida por contagem automática de referências garantindo que o resultado devolvido tem posse própria."""
        codigo = self._traduzir_expr(expr, linhas, indent, temps_arc, suprimir_temp_posse=True)
        if not self._eh_expr_arc_posse(expr):
            return f"__arc_reter({codigo})"
        return codigo

    def _traduzir_expr(
        self,
        expr: Expressao,
        linhas: list[str],
        indent: int,
        temps_arc: list[str],
        suprimir_temp_posse: bool = False,
    ) -> str:
        """Traduz uma expressão Nível 3 e regista temporários dinâmicos para libertação posterior."""
        pref = "    " * indent

        if isinstance(expr, LiteralInteiro):
            return str(expr.valor)
        if isinstance(expr, LiteralDecimal):
            return str(expr.valor)
        if isinstance(expr, LiteralCaractere):
            return str(expr.codigo)
        if isinstance(expr, LiteralBooleano):
            return "verdadeiro" if expr.valor else "falso"
        if isinstance(expr, ReferenciaVariavel):
            return expr.nome

        if isinstance(expr, LiteralTexto):
            fn_lit = self._obter_fabrica_texto(expr.valor)
            chamada = f"{fn_lit}()"
            if suprimir_temp_posse:
                return chamada
            tmp = self._novo_id("tmp_arc")
            linhas.append(f"{pref}ponteiro {tmp} = {chamada}")
            temps_arc.append(tmp)
            return tmp

        if isinstance(expr, LiteralLista):
            cap = max(8, len(expr.elementos) * 2)
            tmp_lst = self._novo_id("lst")
            eh_arc = self._eh_lista_arc(self._tipo_expr(expr))
            fn_nova = "__lista_arc_nova" if eh_arc else "__lista_nova"
            fn_add = "__lista_arc_adicionar" if eh_arc else "__lista_adicionar"
            linhas.append(f"{pref}ponteiro {tmp_lst} = {fn_nova}({cap})")
            for elem in expr.elementos:
                el_str = self._traduzir_expr(elem, linhas, indent, temps_arc)
                linhas.append(f"{pref}{fn_add}({tmp_lst}, {el_str})")
            if not suprimir_temp_posse:
                temps_arc.append(tmp_lst)
            return tmp_lst

        if isinstance(expr, LiteralDicionario):
            cap = max(8, len(expr.pares) * 2)
            tmp_dic = self._novo_id("dic")
            linhas.append(f"{pref}ponteiro {tmp_dic} = __dic_novo({cap})")
            for k_expr, v_expr in expr.pares:
                t_k = self._tipo_expr(k_expr)
                k_str = self._traduzir_expr(k_expr, linhas, indent, temps_arc)
                v_str = self._traduzir_expr(v_expr, linhas, indent, temps_arc)
                fn_ins = "__dic_inserir_texto" if t_k == "texto" else "__dic_inserir_int"
                linhas.append(f"{pref}{fn_ins}({tmp_dic}, {k_str}, {v_str})")
            if not suprimir_temp_posse:
                temps_arc.append(tmp_dic)
            return tmp_dic

        if isinstance(expr, AlocarMemoria):
            tam_str = self._traduzir_expr(expr.tamanho, linhas, indent, temps_arc)
            return f"alocar_memória({tam_str})"

        if isinstance(expr, AcessoIndice):
            return self._traduzir_acesso_indice(expr, linhas, indent, temps_arc)

        if isinstance(expr, AcessoCampo):
            return self._traduzir_acesso_campo(expr, linhas, indent, temps_arc)

        if isinstance(expr, ExpressaoUnaria):
            op_str = self._traduzir_expr(expr.operando, linhas, indent, temps_arc)
            if expr.operador == "não":
                return f"(não {op_str})"
            if expr.operador == "inverter_bits":
                return f"(inverter_bits {op_str})"
            return f"(-{op_str})"

        if isinstance(expr, ExpressaoBinaria):
            return self._traduzir_expr_binaria(expr, linhas, indent, temps_arc, suprimir_temp_posse)

        if isinstance(expr, ChamadaFuncao):
            chamada = self._traduzir_chamada(expr, linhas, indent, temps_arc)
            t_ret = self._tipo_expr(expr)
            if self.info.eh_tipo_arc(t_ret) and not suprimir_temp_posse:
                tmp = self._novo_id("tmp_arc")
                linhas.append(f"{pref}ponteiro {tmp} = {chamada}")
                temps_arc.append(tmp)
                return tmp
            return chamada

        raise ValueError(f"Expressão não suportada no tradutor Nível 3: {expr}")

    def _traduzir_acesso_indice(
        self,
        expr: AcessoIndice,
        linhas: list[str],
        indent: int,
        temps_arc: list[str],
    ) -> str:
        pref = "    " * indent
        t_alvo = self._tipo_expr(expr.alvo)
        alvo_str = self._traduzir_expr(expr.alvo, linhas, indent, temps_arc)
        if eh_tipo_lista(t_alvo):
            idx_str = self._traduzir_expr(expr.indice, linhas, indent, temps_arc)
            fn_obt = "__lista_arc_obter" if self._eh_lista_arc(t_alvo) else "__lista_obter"
            return f"{fn_obt}({alvo_str}, {idx_str})"
        if t_alvo == "texto":
            idx_str = self._traduzir_expr(expr.indice, linhas, indent, temps_arc)
            return f"__caractere_em({alvo_str}, {idx_str})"
        if t_alvo == "dicionário":
            t_chave = self._tipo_expr(expr.indice)
            chave_str = self._traduzir_expr(expr.indice, linhas, indent, temps_arc)
            fn_obt = "__dic_obter_texto" if t_chave == "texto" else "__dic_obter_int"
            return f"{fn_obt}({alvo_str}, {chave_str})"
        if not alvo_str.isidentifier():
            tmp_base = self._novo_id("tmp")
            linhas.append(f"{pref}ponteiro {tmp_base} = {alvo_str}")
            alvo_str = tmp_base
        idx_str = self._traduzir_expr(expr.indice, linhas, indent, temps_arc)
        return f"{alvo_str}[{idx_str}]"

    def _traduzir_acesso_campo(
        self,
        expr: AcessoCampo,
        linhas: list[str],
        indent: int,
        temps_arc: list[str],
    ) -> str:
        pref = "    " * indent
        t_alvo = self._tipo_expr(expr.alvo)
        est = self.info.estruturas[t_alvo]
        idx_campo = next(i for i, c in enumerate(est.campos) if c.nome == expr.campo)
        campo_def = est.campos[idx_campo]
        alvo_str = self._traduzir_expr(expr.alvo, linhas, indent, temps_arc)
        tmp_base = alvo_str if alvo_str.isidentifier() else self._novo_id("tmp")
        if not alvo_str.isidentifier():
            linhas.append(f"{pref}ponteiro {tmp_base} = {alvo_str}")
        if self.info.eh_tipo_arc(campo_def.tipo) or campo_def.tipo == "ponteiro":
            leitura = f"__ler_ponteiro({tmp_base}, {2 + idx_campo})"
            if campo_def.fraco:
                leitura = f"__arc_ler_fraco({leitura})"
        elif campo_def.tipo == "decimal":
            leitura = f"__ler_decimal({tmp_base}, {2 + idx_campo})"
        else:
            leitura = f"{tmp_base}[{2 + idx_campo}]"

        if isinstance(expr.alvo, AcessoCampo):
            res_tmp = self._novo_id("campo_val")
            tipo_n2 = _mapear_tipo_n2(campo_def.tipo, self.info)
            valor_nulo = "0.0" if campo_def.tipo == "decimal" else "0"
            linhas.append(f"{pref}{tipo_n2} {res_tmp} = {valor_nulo}")
            linhas.append(f"{pref}se {tmp_base} diferente 0:")
            linhas.append(f"{pref}    {res_tmp} = {leitura}")
            return res_tmp
        return leitura

    def _traduzir_expr_binaria(
        self,
        expr: ExpressaoBinaria,
        linhas: list[str],
        indent: int,
        temps_arc: list[str],
        suprimir_temp_posse: bool,
    ) -> str:
        pref = "    " * indent
        if expr.operador in {"e", "ou"}:
            res_bool = self._novo_id("bool_cc")
            temps_esq: list[str] = []
            esq_s = self._traduzir_expr(expr.esquerda, linhas, indent, temps_esq)
            if expr.operador == "e":
                linhas.append(f"{pref}inteiro_64 {res_bool} = 0")
                linhas.append(f"{pref}se {esq_s}:")
            else:
                linhas.append(f"{pref}inteiro_64 {res_bool} = 1")
                linhas.append(f"{pref}se não {esq_s}:")
            temps_dir: list[str] = []
            dir_s = self._traduzir_expr(expr.direita, linhas, indent + 1, temps_dir)
            linhas.append(f"{pref}    se {dir_s}:")
            linhas.append(f"{pref}        {res_bool} = 1")
            linhas.append(f"{pref}    se_não:")
            linhas.append(f"{pref}        {res_bool} = 0")
            self._emitir_libertacoes(temps_dir, linhas, indent + 1)
            self._emitir_libertacoes(temps_esq, linhas, indent)
            return res_bool

        t_esq = self._tipo_expr(expr.esquerda)
        t_dir = self._tipo_expr(expr.direita)
        if expr.operador == "+" and t_esq == "texto" and t_dir == "texto":
            esq_s = self._traduzir_expr(expr.esquerda, linhas, indent, temps_arc)
            dir_s = self._traduzir_expr(expr.direita, linhas, indent, temps_arc)
            chamada = f"__concatenar({esq_s}, {dir_s})"
            if suprimir_temp_posse:
                return chamada
            tmp = self._novo_id("tmp_arc")
            linhas.append(f"{pref}ponteiro {tmp} = {chamada}")
            temps_arc.append(tmp)
            return tmp

        if expr.operador in {"igual", "diferente"} and t_esq == "texto" and t_dir == "texto":
            esq_s = self._traduzir_expr(expr.esquerda, linhas, indent, temps_arc)
            dir_s = self._traduzir_expr(expr.direita, linhas, indent, temps_arc)
            if expr.operador == "igual":
                return f"__textos_iguais({esq_s}, {dir_s})"
            return f"(não __textos_iguais({esq_s}, {dir_s}))"

        esq_s = self._traduzir_expr(expr.esquerda, linhas, indent, temps_arc)
        dir_s = self._traduzir_expr(expr.direita, linhas, indent, temps_arc)
        return f"({esq_s} {expr.operador} {dir_s})"

    def _traduzir_chamada(
        self,
        expr: ChamadaFuncao,
        linhas: list[str],
        indent: int,
        temps_arc: list[str],
    ) -> str:
        """Traduz chamadas à biblioteca padrão, construtores de estruturas ou funções do utilizador."""
        nome = expr.nome
        if nome == "adicionar":
            t_lst = self._tipo_expr(expr.argumentos[0])
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            fn_add = "__lista_arc_adicionar" if self._eh_lista_arc(t_lst) else "__lista_adicionar"
            return f"{fn_add}({a0}, {a1})"
        if nome == "remover_último":
            t_lst = self._tipo_expr(expr.argumentos[0])
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            fn_rem = "__lista_arc_remover_ultimo" if self._eh_lista_arc(t_lst) else "__lista_remover_ultimo"
            return f"{fn_rem}({a0})"
        if nome == "contém_chave":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            t_k = self._tipo_expr(expr.argumentos[1])
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            fn_cont = "__dic_contem_texto" if t_k == "texto" else "__dic_contem_int"
            return f"{fn_cont}({a0}, {a1})"

        args_s_lista = [self._traduzir_expr(a, linhas, indent, temps_arc) for a in expr.argumentos]
        fn_direta = _MAPA_CHAMADAS_DIRETAS_N3.get(nome)
        if fn_direta is not None:
            return f"{fn_direta}({', '.join(args_s_lista)})"

        if nome in self.info.estruturas:
            est = self.info.estruturas[nome]
            if len(est.campos) <= 4:
                return f"__criar_{nome}({', '.join(args_s_lista)})"
            idx_est = next(i for i, e in enumerate(self.programa.estruturas) if e.nome == nome)
            tmp_obj = self._novo_id("obj")
            pref = "    " * indent
            total_slots = 2 + len(est.campos)
            linhas.append(f"{pref}ponteiro {tmp_obj} = alocar_memória({total_slots * 8})")
            linhas.append(f"{pref}se {tmp_obj} diferente 0:")
            linhas.append(f"{pref}    {tmp_obj}[0] = 1")
            linhas.append(f"{pref}    {tmp_obj}[1] = {100 + idx_est}")
            for idx_c, (campo, arg_s) in enumerate(zip(est.campos, args_s_lista)):
                if self.info.eh_tipo_arc(campo.tipo):
                    if campo.fraco:
                        linhas.append(f"{pref}    {tmp_obj}[{2 + idx_c}] = __arc_reter_fraco({arg_s})")
                    else:
                        linhas.append(f"{pref}    {tmp_obj}[{2 + idx_c}] = __arc_reter({arg_s})")
                else:
                    linhas.append(f"{pref}    {tmp_obj}[{2 + idx_c}] = {arg_s}")
            return tmp_obj
        return f"{nome}({', '.join(args_s_lista)})"
