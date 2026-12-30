"""Infraestrutura de contagem automática de referências (ARC) e fábricas do tradutor Nível 3."""

from __future__ import annotations

from lusocodigo.nucleo.nivel3.arvore_n3 import (
    AcessoCampo,
    AcessoIndice,
    AlocarMemoria,
    Atribuicao,
    AtribuicaoCampo,
    AtribuicaoIndice,
    ChamadaFuncao,
    DeclaracaoEstrutura,
    DeclaracaoVariavel,
    Expressao,
    ExpressaoBinaria,
    ExpressaoUnaria,
    Instrucao,
    InstrucaoDevolver,
    InstrucaoEnquanto,
    InstrucaoExpressao,
    InstrucaoLibertarMemoria,
    InstrucaoParaCadaColecao,
    InstrucaoParaCadaIntervalo,
    InstrucaoSe,
    LiteralDicionario,
    LiteralLista,
    ProgramaN3,
    ReferenciaVariavel,
)
from lusocodigo.nucleo.nivel3.execucao_n3 import (
    _RUNTIME_IO_LINUX_ARM64_N2,
    _RUNTIME_IO_LINUX_RISCV64_N2,
    _RUNTIME_IO_LINUX_X86_64_N2,
    _RUNTIME_IO_MACHO_N2,
    _RUNTIME_IO_WEB_N2,
    _RUNTIME_IO_WINDOWS_PE_N2,
)
from lusocodigo.nucleo.nivel3.sistema import obter_execucao_sistema
from lusocodigo.nucleo.nivel3.verificador_n3 import (
    InfoTiposN3,
    eh_tipo_lista,
    tipo_elemento_lista,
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


class _BaseTradutorNivel3:
    """Camada base com estado de tradução, gestão por contagem automática de referências, destrutores e fábricas de texto."""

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
        """Indica se a expressão produz uma nova referência com posse própria (contagem inicial igual a 1)."""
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

    def _eh_lista_arc(self, tipo: str) -> bool:
        return eh_tipo_lista(tipo) and self.info.eh_tipo_arc(tipo_elemento_lista(tipo))

    def _gerar_arc_libertar(self) -> str:
        """Gera a rotina central ``__arc_libertar`` que decrementa referências e destrói objetos a zero."""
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
        """Gera a função construtora da estrutura com cabeçalho de contagem automática de referências."""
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
        """Cria (ou reutiliza) uma fábrica em Nível 2 que aloca um literal ``texto`` gerido por contagem automática de referências."""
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
