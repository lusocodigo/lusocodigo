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
from typing import cast

from lusocodigo.nucleo.erros import ErroLexico, ErroLusoCodigo, ErroSintatico, ErroTipo
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario
from lusocodigo.nucleo.modulos import resolver_importacoes, resolver_importacoes_com_origem
from lusocodigo.nucleo.nivel2 import compilar_nivel2
from lusocodigo.nucleo.nivel3.arvore_n3 import (
    AcessoCampo,
    AcessoIndice,
    AlocarMemoria,
    Atribuicao,
    AtribuicaoCampo,
    AtribuicaoIndice,
    BlocoMaquina,
    ChamadaFuncao,
    DeclaracaoEstrutura,
    DeclaracaoFuncao,
    DeclaracaoVariavel,
    Expressao,
    ExpressaoBinaria,
    ExpressaoUnaria,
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
    LiteralBooleano,
    LiteralCaractere,
    LiteralDecimal,
    LiteralDicionario,
    LiteralInteiro,
    LiteralLista,
    LiteralTexto,
    ProgramaN3,
    ReferenciaVariavel,
)
from lusocodigo.nucleo.nivel3.sintatico_n3 import analisar_nivel3
from lusocodigo.nucleo.nivel3.verificador_n3 import (
    InfoTiposN3,
    eh_tipo_lista,
    tipo_elemento_lista,
    verificar_tipos_nivel3,
)
from lusocodigo.nucleo.tabela import TabelaArquitetura

from lusocodigo.nucleo.nivel3.sistema import obter_execucao_sistema as obter_execucao_sistema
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


def _programa_usa_funcoes(programa: ProgramaN3, nomes: frozenset[str]) -> bool:
    """Deteta se o programa chama alguma das funções padrão indicadas em ``nomes``."""
    def _expr_usa(e: Expressao) -> bool:
        if isinstance(e, ChamadaFuncao):
            if e.nome in nomes:
                return True
            return any(_expr_usa(a) for a in e.argumentos)
        if isinstance(e, ExpressaoUnaria):
            return _expr_usa(e.operando)
        if isinstance(e, ExpressaoBinaria):
            return _expr_usa(e.esquerda) or _expr_usa(e.direita)
        if isinstance(e, AlocarMemoria):
            return _expr_usa(e.tamanho)
        if isinstance(e, AcessoIndice):
            return _expr_usa(e.alvo) or _expr_usa(e.indice)
        if isinstance(e, AcessoCampo):
            return _expr_usa(e.alvo)
        if isinstance(e, LiteralLista):
            return any(_expr_usa(el) for el in e.elementos)
        if isinstance(e, LiteralDicionario):
            return any(_expr_usa(k) or _expr_usa(v) for k, v in e.pares)
        return False

    def _bloco_usa(insts: tuple[Instrucao, ...]) -> bool:
        for i in insts:
            if isinstance(i, DeclaracaoVariavel) and _expr_usa(i.valor):
                return True
            if isinstance(i, Atribuicao) and _expr_usa(i.valor):
                return True
            if isinstance(i, AtribuicaoIndice) and (
                (not isinstance(i.alvo, str) and _expr_usa(i.alvo))
                or _expr_usa(i.indice)
                or _expr_usa(i.valor)
            ):
                return True
            if isinstance(i, AtribuicaoCampo) and (
                (not isinstance(i.alvo, str) and _expr_usa(i.alvo))
                or _expr_usa(i.valor)
            ):
                return True
            if isinstance(i, InstrucaoDevolver) and i.valor is not None and _expr_usa(i.valor):
                return True
            if isinstance(i, InstrucaoLibertarMemoria) and _expr_usa(i.ponteiro):
                return True
            if isinstance(i, InstrucaoExpressao) and _expr_usa(i.expressao):
                return True
            if isinstance(i, InstrucaoSe) and (
                _expr_usa(i.condicao) or _bloco_usa(i.bloco_entao) or _bloco_usa(i.bloco_senao)
            ):
                return True
            if isinstance(i, InstrucaoEnquanto) and (_expr_usa(i.condicao) or _bloco_usa(i.corpo)):
                return True
            if isinstance(i, InstrucaoParaCadaIntervalo) and (
                _expr_usa(i.inicio) or _expr_usa(i.fim) or _bloco_usa(i.corpo)
            ):
                return True
            if isinstance(i, InstrucaoParaCadaColecao) and (
                _expr_usa(i.colecao) or _bloco_usa(i.corpo)
            ):
                return True
        return False

    return any(_bloco_usa(fn.corpo) for fn in programa.funcoes)


def _mapear_tipo_n2(tipo_n3: str, info: InfoTiposN3) -> str:
    """Traduz tipos do Nível 3 para Nível 2: tipos dinâmicos e estruturas passam a ``ponteiro``."""
    if info.eh_tipo_arc(tipo_n3):
        return "ponteiro"
    return tipo_n3


class _TradutorNivel3:
    """Gera código Nível 2 equivalente para um programa Nível 3 com gestão automática de memória."""

    def __init__(self, programa: ProgramaN3, info: InfoTiposN3, alvo_so: str = "windows_pe") -> None:
        self.programa = programa
        self.info = info
        self.alvo_so = alvo_so
        self.fabricas: list[str] = []
        self.linhas_funcoes: list[str] = []
        self._contador = 0
        self._textos_internados: dict[str, str] = {}
        self._pilha_ciclos_n3: list[tuple[int, str, object]] = []

    def _novo_id(self, prefixo: str) -> str:
        """Gera um nome único para variáveis auxiliares e fábricas internas."""
        self._contador += 1
        return f"__{prefixo}_{self._contador}"

    def _tipo_expr(self, expr: Expressao) -> str:
        """Consulta o tipo previamente inferido pelo verificador estático."""
        return self.info.tipos_expressoes[id(expr)]

    def _eh_expr_arc_posse(self, expr: Expressao) -> bool:
        """Indica se a expressão produz uma nova referência com posse própria (contagem inicial igual a 1).

        Literais alocados de novo, concatenações e chamadas devolvem uma posse
        nova; já ler uma variável, campo ou índice devolve apenas um empréstimo
        que exige ``__arc_reter`` quando guardado noutro local forte.
        """
        t = self._tipo_expr(expr)
        if not self.info.eh_tipo_arc(t):
            return False
        return not isinstance(expr, (ReferenciaVariavel, AcessoCampo, AcessoIndice))

    def _runtime_io_para_so(self) -> str:
        """Seleciona o código Nível 2 de entrada e saída específico do sistema operativo alvo."""
        if self.alvo_so == "web":
            return _RUNTIME_IO_WEB_N2
        if self.alvo_so == "linux_arm64":
            return _RUNTIME_IO_LINUX_ARM64_N2
        if self.alvo_so == "linux_riscv64":
            return _RUNTIME_IO_LINUX_RISCV64_N2
        if self.alvo_so == "linux_x86_64":
            return _RUNTIME_IO_LINUX_X86_64_N2
        if self.alvo_so == "macho":
            return _RUNTIME_IO_MACHO_N2
        return _RUNTIME_IO_WINDOWS_PE_N2

    def _runtime_janela_para_so(self) -> str:
        """Seleciona o código Nível 2 de janela 2D específico do sistema operativo alvo."""
        return obter_execucao_sistema(self.alvo_so)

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
            # Sem código de arranque (por exemplo, bibliotecas), declara apenas assinaturas externas.
            import re as _re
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
                for m in _re.finditer(r"^função\s+(__\w+(?:\([^)]*\))?\s+devolve\s+\w+):", bloco_rt, _re.MULTILINE):
                    ext_decls.append(f"externo função {m.group(1)}")
            partes.append("\n".join(ext_decls))

        # Estruturas com até 4 campos recebem função construtora dedicada; maiores são alocadas em linha.
        for idx_est, est in enumerate(self.programa.estruturas):
            self.fabricas.append(self._gerar_destrutor_estrutura(est, idx_est))
            if len(est.campos) <= 4:
                self.fabricas.append(self._gerar_construtor_estrutura(est, idx_est))

        for fn in self.programa.funcoes:
            self.linhas_funcoes.append(self._traduzir_funcao(fn))

        partes.extend(self.fabricas)
        partes.extend(self.linhas_funcoes)
        return "\n\n".join(partes) + "\n"

    def _eh_lista_arc(self, tipo: str) -> bool:
        return eh_tipo_lista(tipo) and self.info.eh_tipo_arc(tipo_elemento_lista(tipo))

    def _gerar_arc_libertar(self) -> str:
        """Gera a rotina central ``__arc_libertar`` que decrementa referências e destrói objetos a zero.

        Quando ``obj[0]`` atinge zero, incrementa temporariamente a contagem fraca para evitar
        libertação dupla em auto-referências, destrói os campos fortes/fracos conforme a etiqueta
        em ``obj[1] & 0xFFFFFFFF`` e liberta o bloco apenas quando não restarem referências fracas.
        """
        linhas = [
            "função __arc_libertar(ponteiro obj) devolve vazio:",
            "    se obj diferente 0:",
            "        obj[0] = obj[0] - 1",
            "        se obj[0] igual 0:",
            "            inteiro_64 passo = 1 deslocar_esquerda 32",
            "            inteiro_64 mascara_tipo = passo - 1",
            "            inteiro_64 tipo_obj = obj[1] e_bit mascara_tipo",
            "            obj[1] = obj[1] + passo",
            "            se tipo_obj igual 2:",
            "                libertar_memória(__ler_ponteiro(obj, 4))",
            "            se tipo_obj igual 3:",
            "                __dic_destruir_entradas(obj)",
            "            se tipo_obj igual 4:",
            "                inteiro_64 comp_lst = obj[2]",
            "                ponteiro dados_lst = __ler_ponteiro(obj, 4)",
            "                inteiro_64 i_lst = 0",
            "                enquanto i_lst menor_que comp_lst:",
            "                    __arc_libertar(__ler_ponteiro(dados_lst, i_lst))",
            "                    i_lst = i_lst + 1",
            "                libertar_memória(dados_lst)",
        ]
        for idx_est, est in enumerate(self.programa.estruturas):
            linhas.append(f"            se tipo_obj igual {100 + idx_est}:")
            linhas.append(f"                __destruir_{est.nome}(obj)")
        linhas.append("            __arc_libertar_fraco(obj)")
        return "\n".join(linhas)

    def _gerar_destrutor_estrutura(self, est: DeclaracaoEstrutura, idx_est: int) -> str:
        """Gera o destrutor da estrutura, libertando campos fortes e decrementando referências ``fraco``."""
        linhas = [f"função __destruir_{est.nome}(ponteiro obj) devolve vazio:"]
        tem_arc = False
        for idx, campo in enumerate(est.campos):
            if self.info.eh_tipo_arc(campo.tipo):
                tem_arc = True
                if campo.fraco:
                    linhas.append(f"    __arc_libertar_fraco(__ler_ponteiro(obj, {2 + idx}))")
                else:
                    linhas.append(f"    __arc_libertar(__ler_ponteiro(obj, {2 + idx}))")
        if not tem_arc:
            linhas.append("    devolver")
        return "\n".join(linhas)

    def _gerar_construtor_estrutura(self, est: DeclaracaoEstrutura, idx_est: int) -> str:
        """Gera a função construtora da estrutura com cabeçalho de contagem automática de referências.

        Aloca ``(2 + número de campos) * 8`` octetos: posição 0 guarda contagem forte 1,
        posição 1 guarda a etiqueta ``100 + idx_est`` e as seguintes os campos
        (retendo campos fortes, registando referências ``fraco`` e copiando primitivos).
        """
        params = ", ".join(
            f"{_mapear_tipo_n2(c.tipo, self.info)} {c.nome}" for c in est.campos
        )
        sig_params = f"({params})" if params else ""
        linhas = [f"função __criar_{est.nome}{sig_params} devolve ponteiro:"]
        total_slots = 2 + len(est.campos)
        linhas.append(f"    ponteiro __obj = alocar_memória({total_slots * 8})")
        linhas.append("    se __obj igual 0:")
        linhas.append("        devolver 0")
        linhas.append("    __obj[0] = 1")
        linhas.append(f"    __obj[1] = {100 + idx_est}")
        for idx, campo in enumerate(est.campos):
            if self.info.eh_tipo_arc(campo.tipo):
                if campo.fraco:
                    linhas.append(f"    __obj[{2 + idx}] = __arc_reter_fraco({campo.nome})")
                else:
                    linhas.append(f"    __obj[{2 + idx}] = __arc_reter({campo.nome})")
            else:
                linhas.append(f"    __obj[{2 + idx}] = {campo.nome}")
        linhas.append("    devolver __obj")
        return "\n".join(linhas)

    def _obter_fabrica_texto(self, texto: str) -> str:
        """Cria (ou reutiliza) uma fábrica em Nível 2 que aloca um literal ``texto`` gerido por contagem automática de referências.

        Cada ``texto`` tem cabeçalho de 24 octetos (contagem, etiqueta ``1`` e
        comprimento em octetos) seguido da codificação em formato universal empacotada em palavras de 64 dígitos binários de ordem menor primeiro.
        """
        if texto in self._textos_internados:
            return self._textos_internados[texto]
        nome_fn = self._novo_id("lit_texto")
        self._textos_internados[texto] = nome_fn
        dados_bytes = texto.encode("utf-8")
        total_bytes = 24 + len(dados_bytes)
        linhas = [
            f"função {nome_fn} devolve ponteiro:",
            f"    ponteiro __t = alocar_memória({total_bytes})",
            "    se __t igual 0:",
            "        devolver 0",
            "    __t[0] = 1",
            "    __t[1] = 1",
            f"    __t[2] = {len(dados_bytes)}",
        ]
        for pos in range(0, len(dados_bytes), 8):
            bloco = dados_bytes[pos : pos + 8].ljust(8, b"\x00")
            palavra = int.from_bytes(bloco, "little", signed=True)
            linhas.append(f"    __t[{3 + pos // 8}] = {palavra}")
        linhas.append("    devolver __t")
        self.fabricas.append("\n".join(linhas))
        return nome_fn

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

    def _emitir_libertacoes(self, nomes_arc: list[str], linhas: list[str], indent: int) -> None:
        """Emite chamadas ``__arc_libertar`` pela ordem inversa à da criação."""
        pref = "    " * indent
        for nome in reversed(nomes_arc):
            linhas.append(f"{pref}__arc_libertar({nome})")

    def _emitir_libertacoes_todos_escopos(
        self,
        escopos_arc: list[list[str]],
        linhas: list[str],
        indent: int,
    ) -> None:
        """Liberta todas as variáveis dinâmicas ativas desde o bloco interno até à raiz da função."""
        for escopo in reversed(escopos_arc):
            self._emitir_libertacoes(escopo, linhas, indent)

    def _procurar_tipo_var(self, nome: str, escopos_tipos: list[dict[str, str]]) -> str:
        """Obtém o tipo Nível 3 de uma variável nos escopos ativos da função."""
        for esc in reversed(escopos_tipos):
            if nome in esc:
                return esc[nome]
        raise KeyError(nome)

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
                # Avalia e retém o novo valor antes de libertar o antigo para evitar uso após libertação.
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
            return False

        if isinstance(inst, AtribuicaoCampo):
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
                # Campos fortes transferem posse e libertam o valor anterior; protege contra alvo nulo.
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
                # Campos 'fraco' incrementam a contagem fraca do novo alvo e libertam a fraca anterior.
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
            return False

        if isinstance(inst, InstrucaoSe):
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

        if isinstance(inst, InstrucaoEnquanto):
            # Avalia a condição antes de entrar e no fim de cada iteração para libertar temporários geridos por contagem automática de referências.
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
            return False

        if isinstance(inst, InstrucaoParaCadaIntervalo):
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
            return False

        if isinstance(inst, InstrucaoParaCadaColecao):
            # Converte a iteração sobre lista ou texto num ciclo indexado de 0 até ao comprimento.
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
            return False

        if isinstance(inst, InstrucaoQuebrar):
            # Antes de sair do ciclo, liberta apenas os escopos criados dentro do ciclo.
            prof_ciclo, _, _ = self._pilha_ciclos_n3[-1]
            for esc in reversed(escopos_arc[prof_ciclo:]):
                self._emitir_libertacoes(esc, linhas, indent)
            linhas.append(f"{pref}quebrar")
            return True

        if isinstance(inst, InstrucaoContinuar):
            # Limpa escopos da iteração atual e atualiza a condição ou índice antes de saltar.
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
                idx_var = extra_ciclo  # type: ignore[assignment]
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
                # Garante posse própria do valor devolvido antes de libertar as variáveis locais da função.
                val_str = self._traduzir_expr_com_posse(inst.valor, linhas, indent, temps_arc)
                linhas.append(f"{pref}ponteiro {ret_tmp} = {val_str}")
                self._emitir_libertacoes(temps_arc, linhas, indent)
                self._emitir_libertacoes_todos_escopos(escopos_arc, linhas, indent)
                linhas.append(f"{pref}devolver {ret_tmp}")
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
            t_lista = self._tipo_expr(expr)
            eh_arc = self._eh_lista_arc(t_lista)
            fn_nova = "__lista_arc_nova" if eh_arc else "__lista_nova"
            fn_add = "__lista_arc_adicionar" if eh_arc else "__lista_adicionar"
            linhas.append(f"{pref}ponteiro {tmp_lst} = {fn_nova}({cap})")
            for elem in expr.elementos:
                el_str = self._traduzir_expr(elem, linhas, indent, temps_arc)
                linhas.append(f"{pref}{fn_add}({tmp_lst}, {el_str})")
            if suprimir_temp_posse:
                return tmp_lst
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
            if suprimir_temp_posse:
                return tmp_dic
            temps_arc.append(tmp_dic)
            return tmp_dic

        if isinstance(expr, AlocarMemoria):
            tam_str = self._traduzir_expr(expr.tamanho, linhas, indent, temps_arc)
            return f"alocar_memória({tam_str})"

        if isinstance(expr, AcessoIndice):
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

        if isinstance(expr, AcessoCampo):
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

        if isinstance(expr, ExpressaoUnaria):
            op_str = self._traduzir_expr(expr.operando, linhas, indent, temps_arc)
            if expr.operador == "não":
                return f"(não {op_str})"
            if expr.operador == "inverter_bits":
                return f"(inverter_bits {op_str})"
            return f"(-{op_str})"

        if isinstance(expr, ExpressaoBinaria):
            if expr.operador in {"e", "ou"}:
                # Avaliação em curto-circuito: o lado direito só corre se necessário.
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

    def _traduzir_chamada(
        self,
        expr: ChamadaFuncao,
        linhas: list[str],
        indent: int,
        temps_arc: list[str],
    ) -> str:
        """Traduz chamadas à biblioteca padrão, construtores de estruturas ou funções do utilizador."""
        nome = expr.nome
        if nome == "comprimento":
            arg_s = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__comprimento({arg_s})"
        if nome == "comprimento_octetos":
            arg_s = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__comprimento_octetos({arg_s})"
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
        if nome == "somar_lista":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__lista_somar({a0})"
        if nome == "contém_chave":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            t_k = self._tipo_expr(expr.argumentos[1])
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            fn_cont = "__dic_contem_texto" if t_k == "texto" else "__dic_contem_int"
            return f"{fn_cont}({a0}, {a1})"
        if nome == "caractere_em":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            return f"__caractere_em({a0}, {a1})"
        if nome == "concatenar":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            return f"__concatenar({a0}, {a1})"
        if nome == "textos_iguais":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            return f"__textos_iguais({a0}, {a1})"
        if nome == "contagem_referências":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__contagem_referencias({a0})"
        if nome == "máximo":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            return f"__maximo({a0}, {a1})"
        if nome == "mínimo":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            return f"__minimo({a0}, {a1})"
        if nome == "valor_absoluto":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__valor_absoluto({a0})"
        if nome == "escrever":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__escrever({a0})"
        if nome == "escrever_linha":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__escrever_linha({a0})"
        if nome == "ler_linha":
            return "__ler_linha()"
        if nome == "inteiro_para_texto":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__inteiro_para_texto({a0})"
        if nome == "decimal_para_texto":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__decimal_para_texto({a0})"
        if nome == "para_decimal":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"para_decimal({a0})"
        if nome == "para_inteiro":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"para_inteiro({a0})"
        if nome == "sistema_criar_janela":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            a2 = self._traduzir_expr(expr.argumentos[2], linhas, indent, temps_arc)
            a3 = self._traduzir_expr(expr.argumentos[3], linhas, indent, temps_arc)
            return f"__janela_criar({a0}, {a1}, {a2}, {a3})"
        if nome == "sistema_janela_ativa":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__janela_ativa({a0})"
        if nome == "sistema_limpar_janela":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            return f"__janela_limpar({a0}, {a1})"
        if nome == "sistema_desenhar_retângulo":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            a2 = self._traduzir_expr(expr.argumentos[2], linhas, indent, temps_arc)
            a3 = self._traduzir_expr(expr.argumentos[3], linhas, indent, temps_arc)
            a4 = self._traduzir_expr(expr.argumentos[4], linhas, indent, temps_arc)
            a5 = self._traduzir_expr(expr.argumentos[5], linhas, indent, temps_arc)
            return f"__janela_retangulo({a0}, {a1}, {a2}, {a3}, {a4}, {a5})"
        if nome == "sistema_mostrar_janela":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__janela_apresentar({a0})"
        if nome == "sistema_tecla_premida":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__tecla_premida({a0})"
        if nome == "sistema_esperar_milissegundos":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            return f"__esperar_milissegundos({a0})"
        if nome == "sistema_tocar_som":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            return f"__som_tocar({a0}, {a1})"
        if nome == "sistema_guardar_valor":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            return f"__armazenamento_guardar({a0}, {a1})"
        if nome == "sistema_ler_valor":
            a0 = self._traduzir_expr(expr.argumentos[0], linhas, indent, temps_arc)
            a1 = self._traduzir_expr(expr.argumentos[1], linhas, indent, temps_arc)
            return f"__armazenamento_ler({a0}, {a1})"

        args_s_lista = [self._traduzir_expr(a, linhas, indent, temps_arc) for a in expr.argumentos]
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
