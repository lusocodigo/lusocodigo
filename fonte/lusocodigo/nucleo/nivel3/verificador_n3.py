"""Verificador estático de tipos e análise semântica para o Nível 3.

A análise semântica é a terceira fase do compilador: percorre a árvore
sintática abstrata antes de gerar código executável para garantir que o
programa faz sentido do ponto de vista dos tipos e das regras da linguagem.

Em particular, este verificador assegura:
- validade das declarações de ``estrutura`` e restrição do modificador
  ``fraco`` apenas a tipos geridos por contagem automática de referências;
- declaração prévia, unicidade no mesmo bloco e compatibilidade de tipos em
  variáveis, atribuições, parâmetros e valores devolvidos;
- limites numéricos de literais inteiros conforme a largura do tipo destino;
- utilização correta de ``quebrar``/``continuar`` apenas dentro de ciclos;
- assinatura e tipos de argumentos das funções da biblioteca padrão.

O resultado é o registo ``InfoTiposN3``, que associa a cada expressão o seu
tipo inferido para orientar a tradução para o Nível 2.
"""

from __future__ import annotations

from dataclasses import dataclass

from lusocodigo.nucleo.erros import ErroTipo
from lusocodigo.nucleo.nivel3.arvore_n3 import (
    TIPOS_DINAMICOS_N3,
    TIPOS_INTEIROS_N3,
    TIPOS_PRIMITIVOS_N3,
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

# Nomes reservados das funções embutidas na biblioteca padrão do Nível 3.
FUNCOES_PADRAO_N3: frozenset[str] = frozenset(
    {
        "comprimento",
        "comprimento_octetos",
        "adicionar",
        "remover_último",
        "somar_lista",
        "contém_chave",
        "caractere_em",
        "concatenar",
        "textos_iguais",
        "contagem_referências",
        "máximo",
        "mínimo",
        "valor_absoluto",
        "escrever",
        "escrever_linha",
        "ler_linha",
        "inteiro_para_texto",
        "decimal_para_texto",
        "para_decimal",
        "para_inteiro",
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


@dataclass(frozen=True)
class InfoTiposN3:
    """Metadados de tipos inferidos usados pelo tradutor de Nível 3 para Nível 2.

    Guarda o catálogo de estruturas e funções do programa, bem como o mapa
    ``tipos_expressoes`` (indexado por ``id(expr)``), essencial para decidir que
    expressões precisam de contagem automática de referências.
    """

    estruturas: dict[str, DeclaracaoEstrutura]
    funcoes: dict[str, DeclaracaoFuncao]
    tipos_expressoes: dict[int, str]

    def eh_tipo_arc(self, tipo: str) -> bool:
        """Indica se o tipo é gerido na memória dinâmica por contagem automática de referências."""
        return tipo in TIPOS_DINAMICOS_N3 or tipo in self.estruturas or eh_tipo_lista(tipo)


def eh_tipo_lista(tipo: str) -> bool:
    """Indica se ``tipo`` representa ``lista`` ou ``lista[Elemento]``."""
    return tipo == "lista" or (tipo.startswith("lista[") and tipo.endswith("]"))


def tipo_elemento_lista(tipo: str) -> str:
    """Devolve o tipo dos elementos de uma lista (``inteiro_64`` por omissão para ``lista``)."""
    if tipo == "lista":
        return "inteiro_64"
    if tipo.startswith("lista[") and tipo.endswith("]"):
        return tipo[6:-1]
    return "inteiro_64"


def _eh_inteiro(tipo: str) -> bool:
    """Verifica se o tipo pertence à família de inteiros, caracteres ou booleanos."""
    return tipo in TIPOS_INTEIROS_N3


# Intervalos numéricos permitidos para literais inteiros consoante a largura em dígitos binários.
_LIMITES_INTEIRO_N3: dict[str, tuple[int, int]] = {
    "inteiro_8": (-128, 127),
    "inteiro_16": (-32768, 32767),
    "inteiro_32": (-2147483648, 2147483647),
    "inteiro_64": (-9223372036854775808, 9223372036854775807),
    "caractere": (0, 255),
    "booleano": (0, 1),
}


def _validar_literal_no_tipo_n3(expr: Expressao, tipo_destino: str, linha: int) -> None:
    """Garante que um literal inteiro cabe nos limites do tipo inteiro ou booleano de destino."""
    if isinstance(expr, LiteralInteiro) and tipo_destino in _LIMITES_INTEIRO_N3:
        minimo, maximo = _LIMITES_INTEIRO_N3[tipo_destino]
        if not (minimo <= expr.valor <= maximo):
            raise ErroTipo(
                f"Literal {expr.valor} fora do intervalo de {tipo_destino} ({minimo}..{maximo}).",
                linha=linha,
            )


def _compativel(destino: str, origem: str, expr_origem: Expressao | None = None) -> bool:
    """Determina se um valor do tipo ``origem`` pode ser atribuído ao tipo ``destino``.

    Aceita igualdade exata de tipos, o literal ``0`` como ponteiro nulo e
    conversões implícitas entre tipos da família inteira.
    """
    if destino == origem:
        return True
    if eh_tipo_lista(destino) and isinstance(expr_origem, LiteralLista) and len(expr_origem.elementos) == 0:
        return True
    if destino == "ponteiro" and isinstance(expr_origem, LiteralInteiro) and expr_origem.valor == 0:
        return True
    if _eh_inteiro(destino) and _eh_inteiro(origem):
        return True
    return False


class _VerificadorTiposN3:
    """Percorre a árvore sintática abstrata aplicando as regras semânticas do Nível 3."""

    def __init__(self, programa: ProgramaN3, exigir_principal: bool = True) -> None:
        self.programa = programa
        self.exigir_principal = exigir_principal
        self.estruturas: dict[str, DeclaracaoEstrutura] = {}
        self.funcoes: dict[str, DeclaracaoFuncao] = {}
        self.tipos_expressoes: dict[int, str] = {}
        self._profundidade_ciclo = 0

    def _bloco_garante_retorno(self, instrucoes: tuple[Instrucao, ...]) -> bool:
        """Verifica se todos os caminhos de execução do bloco terminam com ``devolver``."""
        for inst in instrucoes:
            if isinstance(inst, InstrucaoDevolver):
                return True
            if isinstance(inst, InstrucaoSe) and inst.bloco_senao:
                if self._bloco_garante_retorno(inst.bloco_entao) and self._bloco_garante_retorno(inst.bloco_senao):
                    return True
        return False

    def _bloco_tem_montador(self, instrucoes: tuple[Instrucao, ...]) -> bool:
        """Indica se o bloco contém código de máquina embutido que pode devolver um valor manualmente."""
        for inst in instrucoes:
            if isinstance(inst, BlocoMaquina):
                return True
            if isinstance(inst, InstrucaoSe):
                if self._bloco_tem_montador(inst.bloco_entao) or self._bloco_tem_montador(inst.bloco_senao):
                    return True
            elif isinstance(inst, (InstrucaoEnquanto, InstrucaoParaCadaIntervalo, InstrucaoParaCadaColecao)):
                if self._bloco_tem_montador(inst.corpo):
                    return True
        return False

    def _registar_tipo(self, expr: Expressao, tipo: str) -> str:
        """Associa o tipo inferido à instância exata da expressão na árvore e devolve-o."""
        self.tipos_expressoes[id(expr)] = tipo
        return tipo

    def _tipo_existe(self, tipo: str) -> bool:
        """Verifica se o nome corresponde a um tipo primitivo, dinâmico, ``lista[Tipo]`` ou estrutura."""
        if eh_tipo_lista(tipo):
            if tipo == "lista":
                return True
            tipo_elem = tipo_elemento_lista(tipo)
            return tipo_elem != "vazio" and self._tipo_existe(tipo_elem)
        return tipo in TIPOS_PRIMITIVOS_N3 or tipo in TIPOS_DINAMICOS_N3 or tipo in self.estruturas

    def verificar(self) -> InfoTiposN3:
        """Executa a verificação semântica completa em quatro passagens ordenadas."""
        # 1.ª passagem: registar todas as estruturas e garantir campos sem nomes repetidos.
        for est in self.programa.estruturas:
            if est.nome in self.estruturas:
                raise ErroTipo(f"Estrutura '{est.nome}' declarada mais do que uma vez.", linha=est.linha)
            nomes_campos: set[str] = set()
            for campo in est.campos:
                if campo.nome in nomes_campos:
                    raise ErroTipo(f"Campo duplicado '{campo.nome}' na estrutura '{est.nome}'.", linha=campo.linha)
                nomes_campos.add(campo.nome)
            self.estruturas[est.nome] = est

        # 2.ª passagem: validar os tipos dos campos (permitindo referências mútuas entre estruturas).
        for est in self.estruturas.values():
            for campo in est.campos:
                if not self._tipo_existe(campo.tipo) or campo.tipo == "vazio":
                    raise ErroTipo(f"Tipo inválido '{campo.tipo}' no campo '{campo.nome}'.", linha=campo.linha)
                if (
                    campo.fraco
                    and campo.tipo not in TIPOS_DINAMICOS_N3
                    and campo.tipo not in self.estruturas
                    and not eh_tipo_lista(campo.tipo)
                ):
                    raise ErroTipo(
                        "Modificador 'fraco' só é válido para tipos de referência "
                        "(estruturas, texto, lista, dicionário).",
                        linha=campo.linha,
                    )

        # 3.ª passagem: registar assinaturas de todas as funções e exigir 'principal' se aplicável.
        for fn in self.programa.funcoes:
            if fn.nome in self.funcoes or fn.nome in self.estruturas or fn.nome in FUNCOES_PADRAO_N3:
                raise ErroTipo(f"Nome de função inválido ou duplicado '{fn.nome}'.", linha=fn.linha)
            if not self._tipo_existe(fn.tipo_retorno):
                raise ErroTipo(f"Tipo de retorno desconhecido '{fn.tipo_retorno}'.", linha=fn.linha)
            self.funcoes[fn.nome] = fn

        if self.exigir_principal:
            if "principal" not in self.funcoes or self.funcoes["principal"].eh_externa:
                raise ErroTipo("O programa Nível 3 deve definir a função 'principal'.")

        # 4.ª passagem: verificar o corpo de cada função usando as tabelas já preenchidas.
        for fn in self.programa.funcoes:
            self._verificar_funcao(fn)

        return InfoTiposN3(
            estruturas=self.estruturas,
            funcoes=self.funcoes,
            tipos_expressoes=self.tipos_expressoes,
        )

    def _verificar_funcao(self, fn: DeclaracaoFuncao) -> None:
        """Cria o escopo inicial com os parâmetros e valida o corpo e o retorno da função."""
        escopos: list[dict[str, str]] = [{}]
        for param in fn.parametros:
            if not self._tipo_existe(param.tipo) or param.tipo == "vazio":
                raise ErroTipo(f"Tipo de parâmetro inválido '{param.tipo}'.", linha=param.linha)
            if param.nome in escopos[0]:
                raise ErroTipo(f"Parâmetro duplicado '{param.nome}'.", linha=param.linha)
            escopos[0][param.nome] = param.tipo
        if fn.eh_externa:
            return
        self._verificar_bloco(fn.corpo, escopos, fn.tipo_retorno)
        if (
            fn.tipo_retorno != "vazio"
            and not self._bloco_garante_retorno(fn.corpo)
            and not self._bloco_tem_montador(fn.corpo)
        ):
            raise ErroTipo(
                f"Função '{fn.nome}' com retorno {fn.tipo_retorno} pode terminar sem instrução 'devolver'.",
                linha=fn.linha,
            )

    def _procurar_variavel(self, nome: str, escopos: list[dict[str, str]], linha: int) -> str:
        """Procura uma variável do escopo mais interno para o mais externo."""
        for escopo in reversed(escopos):
            if nome in escopo:
                return escopo[nome]
        raise ErroTipo(f"Variável '{nome}' utilizada antes da declaração.", linha=linha)

    def _especializar_lista_vazia(self, expr: Expressao, tipo_alvo: str) -> None:
        """Associa o tipo explícito ``lista[T]`` a um literal ``[]`` vazio quando o contexto o exige."""
        if eh_tipo_lista(tipo_alvo) and isinstance(expr, LiteralLista) and not expr.elementos:
            self.tipos_expressoes[id(expr)] = tipo_alvo

    def _verificar_bloco(
        self,
        instrucoes: tuple[Instrucao, ...],
        escopos: list[dict[str, str]],
        tipo_retorno: str,
    ) -> None:
        """Verifica sequencialmente todas as instruções de um bloco indentado."""
        for inst in instrucoes:
            self._verificar_instrucao(inst, escopos, tipo_retorno)

    def _verificar_instrucao(
        self,
        inst: Instrucao,
        escopos: list[dict[str, str]],
        tipo_retorno: str,
    ) -> None:
        """Valida uma instrução individual, atualizando a tabela de símbolos do escopo corrente."""
        if isinstance(inst, DeclaracaoVariavel):
            if not self._tipo_existe(inst.tipo) or inst.tipo == "vazio":
                raise ErroTipo(f"Tipo desconhecido '{inst.tipo}'.", linha=inst.linha)
            if inst.nome in escopos[-1]:
                raise ErroTipo(f"Variável '{inst.nome}' já declarada neste bloco.", linha=inst.linha)
            t_expr = self._inferir_expressao(inst.valor, escopos)
            if not _compativel(inst.tipo, t_expr, inst.valor):
                raise ErroTipo(
                    f"Incompatibilidade de tipos: variável '{inst.nome}' ({inst.tipo}) vs {t_expr}.",
                    linha=inst.linha,
                )
            _validar_literal_no_tipo_n3(inst.valor, inst.tipo, inst.linha)
            self._especializar_lista_vazia(inst.valor, inst.tipo)
            escopos[-1][inst.nome] = inst.tipo
            return

        if isinstance(inst, Atribuicao):
            t_var = self._procurar_variavel(inst.nome, escopos, inst.linha)
            t_expr = self._inferir_expressao(inst.valor, escopos)
            if not _compativel(t_var, t_expr, inst.valor):
                raise ErroTipo(
                    f"Não é possível atribuir {t_expr} à variável '{inst.nome}' ({t_var}).",
                    linha=inst.linha,
                )
            _validar_literal_no_tipo_n3(inst.valor, t_var, inst.linha)
            self._especializar_lista_vazia(inst.valor, t_var)
            return

        if isinstance(inst, AtribuicaoIndice):
            t_alvo = (
                self._procurar_variavel(inst.alvo, escopos, inst.linha)
                if isinstance(inst.alvo, str)
                else self._inferir_expressao(inst.alvo, escopos)
            )
            t_idx = self._inferir_expressao(inst.indice, escopos)
            t_val = self._inferir_expressao(inst.valor, escopos)
            if eh_tipo_lista(t_alvo):
                if not _eh_inteiro(t_idx):
                    raise ErroTipo("Índice de lista deve ser inteiro.", linha=inst.linha)
                t_elem = tipo_elemento_lista(t_alvo)
                if not _compativel(t_elem, t_val, inst.valor):
                    raise ErroTipo(
                        f"Valor atribuído à lista ({t_elem}) incompatível com {t_val}.",
                        linha=inst.linha,
                    )
                self._especializar_lista_vazia(inst.valor, t_elem)
                return
            if t_alvo == "ponteiro":
                if not _eh_inteiro(t_idx):
                    raise ErroTipo("Índice de lista/ponteiro deve ser inteiro.", linha=inst.linha)
                if not _eh_inteiro(t_val):
                    raise ErroTipo("Valor atribuído a lista/ponteiro deve ser inteiro.", linha=inst.linha)
                return
            if t_alvo == "dicionário":
                if not (_eh_inteiro(t_idx) or t_idx == "texto"):
                    raise ErroTipo("Chave de dicionário deve ser inteira ou 'texto'.", linha=inst.linha)
                if not _eh_inteiro(t_val):
                    raise ErroTipo("Valor atribuído a dicionário deve ser inteiro.", linha=inst.linha)
                return
            raise ErroTipo(f"Tipo '{t_alvo}' não suporta atribuição indexada.", linha=inst.linha)

        if isinstance(inst, AtribuicaoCampo):
            t_alvo = (
                self._procurar_variavel(inst.alvo, escopos, inst.linha)
                if isinstance(inst.alvo, str)
                else self._inferir_expressao(inst.alvo, escopos)
            )
            if t_alvo not in self.estruturas:
                raise ErroTipo(f"Acesso a campo '.{inst.campo}' requer uma 'estrutura', encontrado {t_alvo}.", linha=inst.linha)
            est = self.estruturas[t_alvo]
            campo_def = next((c for c in est.campos if c.nome == inst.campo), None)
            if campo_def is None:
                raise ErroTipo(f"Estrutura '{est.nome}' não possui campo '{inst.campo}'.", linha=inst.linha)
            t_val = self._inferir_expressao(inst.valor, escopos)
            # Campos marcados com 'fraco' podem receber 0 para quebrar ciclos de referências.
            nulo_fraco = campo_def.fraco and isinstance(inst.valor, LiteralInteiro) and inst.valor.valor == 0
            if not nulo_fraco and not _compativel(campo_def.tipo, t_val, inst.valor):
                raise ErroTipo(
                    f"Campo '{est.nome}.{inst.campo}' espera {campo_def.tipo}, recebeu {t_val}.",
                    linha=inst.linha,
                )
            _validar_literal_no_tipo_n3(inst.valor, campo_def.tipo, inst.linha)
            self._especializar_lista_vazia(inst.valor, campo_def.tipo)
            return

        if isinstance(inst, InstrucaoSe):
            t_cond = self._inferir_expressao(inst.condicao, escopos)
            if not _eh_inteiro(t_cond):
                raise ErroTipo("A condição de 'se' deve ser inteira/booleana.", linha=inst.linha)
            escopos.append({})
            self._verificar_bloco(inst.bloco_entao, escopos, tipo_retorno)
            escopos.pop()
            if inst.bloco_senao:
                escopos.append({})
                self._verificar_bloco(inst.bloco_senao, escopos, tipo_retorno)
                escopos.pop()
            return

        if isinstance(inst, InstrucaoEnquanto):
            t_cond = self._inferir_expressao(inst.condicao, escopos)
            if not _eh_inteiro(t_cond):
                raise ErroTipo("A condição de 'enquanto' deve ser inteira/booleana.", linha=inst.linha)
            escopos.append({})
            self._profundidade_ciclo += 1
            try:
                self._verificar_bloco(inst.corpo, escopos, tipo_retorno)
            finally:
                self._profundidade_ciclo -= 1
                escopos.pop()
            return

        if isinstance(inst, InstrucaoParaCadaIntervalo):
            if not _eh_inteiro(inst.tipo_variavel) or inst.tipo_variavel == "booleano":
                raise ErroTipo(
                    "Variável de ciclo em intervalo deve ser inteira (não 'booleano').",
                    linha=inst.linha,
                )
            t_ini = self._inferir_expressao(inst.inicio, escopos)
            t_fim = self._inferir_expressao(inst.fim, escopos)
            if not _eh_inteiro(t_ini) or not _eh_inteiro(t_fim):
                raise ErroTipo("Limites de 'para_cada' devem ser inteiros.", linha=inst.linha)
            escopos.append({inst.nome_variavel: inst.tipo_variavel})
            self._profundidade_ciclo += 1
            try:
                self._verificar_bloco(inst.corpo, escopos, tipo_retorno)
            finally:
                self._profundidade_ciclo -= 1
                escopos.pop()
            return

        if isinstance(inst, InstrucaoParaCadaColecao):
            t_col = self._inferir_expressao(inst.colecao, escopos)
            if eh_tipo_lista(t_col):
                t_elem = tipo_elemento_lista(t_col)
                if not self._tipo_existe(inst.tipo_variavel) or not _compativel(inst.tipo_variavel, t_elem, inst.colecao):
                    raise ErroTipo(
                        f"Variável '{inst.nome_variavel}' ({inst.tipo_variavel}) incompatível com elementos de '{t_col}' ({t_elem}).",
                        linha=inst.linha,
                    )
            elif t_col == "texto":
                if not _eh_inteiro(inst.tipo_variavel):
                    raise ErroTipo("Variável de iteração sobre 'texto' deve ser inteira/caractere.", linha=inst.linha)
            else:
                raise ErroTipo(
                    f"'para_cada' sobre coleção requer lista ou texto, encontrado {t_col}.",
                    linha=inst.linha,
                )
            escopos.append({inst.nome_variavel: inst.tipo_variavel})
            self._profundidade_ciclo += 1
            try:
                self._verificar_bloco(inst.corpo, escopos, tipo_retorno)
            finally:
                self._profundidade_ciclo -= 1
                escopos.pop()
            return

        if isinstance(inst, InstrucaoQuebrar):
            if self._profundidade_ciclo <= 0:
                raise ErroTipo("Instrução 'quebrar' só pode ser usada dentro de um ciclo.", linha=inst.linha)
            return

        if isinstance(inst, InstrucaoContinuar):
            if self._profundidade_ciclo <= 0:
                raise ErroTipo("Instrução 'continuar' só pode ser usada dentro de um ciclo.", linha=inst.linha)
            return

        if isinstance(inst, InstrucaoDevolver):
            if tipo_retorno == "vazio":
                if inst.valor is not None:
                    raise ErroTipo("Função 'vazio' não pode devolver valor.", linha=inst.linha)
                return
            if inst.valor is None:
                raise ErroTipo(f"Função com retorno {tipo_retorno} deve devolver valor.", linha=inst.linha)
            t_val = self._inferir_expressao(inst.valor, escopos)
            if not _compativel(tipo_retorno, t_val, inst.valor):
                raise ErroTipo(f"Tipo de retorno inválido: esperado {tipo_retorno}, encontrado {t_val}.", linha=inst.linha)
            _validar_literal_no_tipo_n3(inst.valor, tipo_retorno, inst.linha)
            self._especializar_lista_vazia(inst.valor, tipo_retorno)
            return

        if isinstance(inst, InstrucaoLibertarMemoria):
            t_ptr = self._inferir_expressao(inst.ponteiro, escopos)
            if t_ptr != "ponteiro":
                raise ErroTipo(f"'libertar_memória' espera 'ponteiro', encontrado {t_ptr}.", linha=inst.linha)
            return

        if isinstance(inst, InstrucaoExpressao):
            self._inferir_expressao(inst.expressao, escopos)
            return

        if isinstance(inst, BlocoMaquina):
            return

    def _inferir_expressao(self, expr: Expressao, escopos: list[dict[str, str]]) -> str:
        """Determina, valida e regista o tipo resultante de uma expressão."""
        if isinstance(expr, LiteralInteiro):
            return self._registar_tipo(expr, "inteiro_64")
        if isinstance(expr, LiteralDecimal):
            return self._registar_tipo(expr, "decimal")
        if isinstance(expr, LiteralCaractere):
            if not (0 <= expr.codigo <= 255):
                raise ErroTipo(
                    f"Código de caractere {expr.codigo} fora do intervalo 0..255.",
                    linha=expr.linha,
                )
            return self._registar_tipo(expr, "caractere")
        if isinstance(expr, LiteralBooleano):
            return self._registar_tipo(expr, "booleano")
        if isinstance(expr, LiteralTexto):
            return self._registar_tipo(expr, "texto")
        if isinstance(expr, LiteralLista):
            if not expr.elementos:
                return self._registar_tipo(expr, "lista")
            t_primeiro = self._inferir_expressao(expr.elementos[0], escopos)
            for elem in expr.elementos[1:]:
                t_el = self._inferir_expressao(elem, escopos)
                if not _compativel(t_primeiro, t_el, elem):
                    raise ErroTipo(
                        f"Elementos incompatíveis em literal 'lista': esperado {t_primeiro}, encontrado {t_el}.",
                        linha=expr.linha,
                    )
            if _eh_inteiro(t_primeiro):
                return self._registar_tipo(expr, "lista")
            return self._registar_tipo(expr, f"lista[{t_primeiro}]")
        if isinstance(expr, LiteralDicionario):
            for chave, valor in expr.pares:
                tc = self._inferir_expressao(chave, escopos)
                tv = self._inferir_expressao(valor, escopos)
                if not (_eh_inteiro(tc) or tc == "texto"):
                    raise ErroTipo("Chaves de 'dicionário' devem ser inteiras ou 'texto'.", linha=expr.linha)
                if not _eh_inteiro(tv):
                    raise ErroTipo("Valores de 'dicionário' devem ser inteiros.", linha=expr.linha)
            return self._registar_tipo(expr, "dicionário")
        if isinstance(expr, ReferenciaVariavel):
            return self._registar_tipo(expr, self._procurar_variavel(expr.nome, escopos, expr.linha))

        if isinstance(expr, AlocarMemoria):
            if not _eh_inteiro(self._inferir_expressao(expr.tamanho, escopos)):
                raise ErroTipo("'alocar_memória' espera tamanho inteiro.", linha=expr.linha)
            return self._registar_tipo(expr, "ponteiro")

        if isinstance(expr, AcessoIndice):
            t_alvo = self._inferir_expressao(expr.alvo, escopos)
            t_idx = self._inferir_expressao(expr.indice, escopos)
            if eh_tipo_lista(t_alvo):
                if not _eh_inteiro(t_idx):
                    raise ErroTipo("Índice de lista deve ser inteiro.", linha=expr.linha)
                return self._registar_tipo(expr, tipo_elemento_lista(t_alvo))
            if t_alvo == "ponteiro":
                if not _eh_inteiro(t_idx):
                    raise ErroTipo("Índice de lista/ponteiro deve ser inteiro.", linha=expr.linha)
                return self._registar_tipo(expr, "inteiro_64")
            if t_alvo == "texto":
                if not _eh_inteiro(t_idx):
                    raise ErroTipo("Índice de 'texto' deve ser inteiro.", linha=expr.linha)
                return self._registar_tipo(expr, "caractere")
            if t_alvo == "dicionário":
                if not (_eh_inteiro(t_idx) or t_idx == "texto"):
                    raise ErroTipo("Chave de 'dicionário' deve ser inteira ou 'texto'.", linha=expr.linha)
                return self._registar_tipo(expr, "inteiro_64")
            raise ErroTipo(f"Tipo '{t_alvo}' não suporta indexação.", linha=expr.linha)

        if isinstance(expr, AcessoCampo):
            t_alvo = self._inferir_expressao(expr.alvo, escopos)
            if t_alvo not in self.estruturas:
                raise ErroTipo(f"Acesso a campo '.{expr.campo}' requer 'estrutura', encontrado {t_alvo}.", linha=expr.linha)
            est = self.estruturas[t_alvo]
            campo_def = next((c for c in est.campos if c.nome == expr.campo), None)
            if campo_def is None:
                raise ErroTipo(f"Estrutura '{est.nome}' não possui campo '{expr.campo}'.", linha=expr.linha)
            return self._registar_tipo(expr, campo_def.tipo)

        if isinstance(expr, ExpressaoUnaria):
            t_op = self._inferir_expressao(expr.operando, escopos)
            if expr.operador == "-" and t_op == "decimal":
                return self._registar_tipo(expr, "decimal")
            if not _eh_inteiro(t_op):
                raise ErroTipo(f"Operador unário '{expr.operador}' requer operando inteiro.", linha=expr.linha)
            return self._registar_tipo(expr, "inteiro_64")

        if isinstance(expr, ExpressaoBinaria):
            t_esq = self._inferir_expressao(expr.esquerda, escopos)
            t_dir = self._inferir_expressao(expr.direita, escopos)
            if expr.operador == "+" and t_esq == "texto" and t_dir == "texto":
                return self._registar_tipo(expr, "texto")
            if expr.operador in {"igual", "diferente"} and t_esq == "texto" and t_dir == "texto":
                return self._registar_tipo(expr, "inteiro_64")
            # Permite comparar ponteiros ou estruturas com o valor nulo (0).
            eh_ptr_esq = t_esq == "ponteiro" or t_esq in self.estruturas
            eh_ptr_dir = t_dir == "ponteiro" or t_dir in self.estruturas
            if expr.operador in {"igual", "diferente"} and (
                (t_esq == "ponteiro" and t_dir == "ponteiro")
                or (eh_ptr_esq and isinstance(expr.direita, LiteralInteiro) and expr.direita.valor == 0)
                or (eh_ptr_dir and isinstance(expr.esquerda, LiteralInteiro) and expr.esquerda.valor == 0)
            ):
                return self._registar_tipo(expr, "inteiro_64")
            if t_esq == "decimal" and t_dir == "decimal":
                if expr.operador in {"+", "-", "*", "/"}:
                    return self._registar_tipo(expr, "decimal")
                if expr.operador in {"igual", "diferente", "menor_que", "menor_ou_igual", "maior_que", "maior_ou_igual"}:
                    return self._registar_tipo(expr, "inteiro_64")
                raise ErroTipo(f"Operador '{expr.operador}' não é suportado para 'decimal'.", linha=expr.linha)
            if t_esq == "decimal" or t_dir == "decimal":
                raise ErroTipo(
                    f"Não é possível misturar {t_esq} e {t_dir} com '{expr.operador}'. "
                    "Use para_decimal(...) ou para_inteiro(...).",
                    linha=expr.linha,
                )
            if _eh_inteiro(t_esq) and _eh_inteiro(t_dir):
                return self._registar_tipo(expr, "inteiro_64")
            raise ErroTipo(
                f"Operador '{expr.operador}' incompatível com tipos {t_esq} e {t_dir}.",
                linha=expr.linha,
            )

        if isinstance(expr, ChamadaFuncao):
            if expr.nome in FUNCOES_PADRAO_N3:
                return self._registar_tipo(expr, self._verificar_chamada_padrao(expr, escopos))
            # Construção de uma instância de estrutura usando o seu nome como construtor.
            if expr.nome in self.estruturas:
                est = self.estruturas[expr.nome]
                if len(expr.argumentos) != len(est.campos):
                    raise ErroTipo(
                        f"Estrutura '{est.nome}' espera {len(est.campos)} campo(s), recebeu {len(expr.argumentos)}.",
                        linha=expr.linha,
                    )
                for arg, campo in zip(expr.argumentos, est.campos):
                    t_arg = self._inferir_expressao(arg, escopos)
                    nulo_fraco = campo.fraco and isinstance(arg, LiteralInteiro) and arg.valor == 0
                    if not nulo_fraco and not _compativel(campo.tipo, t_arg, arg):
                        raise ErroTipo(
                            f"Campo '{est.nome}.{campo.nome}' espera {campo.tipo}, recebeu {t_arg}.",
                            linha=expr.linha,
                        )
                    _validar_literal_no_tipo_n3(arg, campo.tipo, expr.linha)
                    self._especializar_lista_vazia(arg, campo.tipo)
                return self._registar_tipo(expr, est.nome)
            if expr.nome not in self.funcoes:
                raise ErroTipo(f"Função não declarada '{expr.nome}'.", linha=expr.linha)
            alvo = self.funcoes[expr.nome]
            if len(expr.argumentos) != len(alvo.parametros):
                raise ErroTipo(
                    f"Função '{expr.nome}' espera {len(alvo.parametros)} argumento(s), recebeu {len(expr.argumentos)}.",
                    linha=expr.linha,
                )
            for arg, param in zip(expr.argumentos, alvo.parametros):
                t_arg = self._inferir_expressao(arg, escopos)
                if not _compativel(param.tipo, t_arg, arg):
                    raise ErroTipo(
                        f"Argumento '{param.nome}' de '{expr.nome}' espera {param.tipo}, recebeu {t_arg}.",
                        linha=expr.linha,
                    )
                _validar_literal_no_tipo_n3(arg, param.tipo, expr.linha)
                self._especializar_lista_vazia(arg, param.tipo)
            return self._registar_tipo(expr, alvo.tipo_retorno)

        raise ErroTipo("Expressão desconhecida na verificação de tipos Nível 3.")

    def _verificar_chamada_padrao(self, expr: ChamadaFuncao, escopos: list[dict[str, str]]) -> str:
        """Valida o número e os tipos dos argumentos das funções da biblioteca padrão."""
        args_t = [self._inferir_expressao(a, escopos) for a in expr.argumentos]
        nome = expr.nome

        if nome == "comprimento":
            if len(args_t) != 1 or not (args_t[0] in TIPOS_DINAMICOS_N3 or eh_tipo_lista(args_t[0])):
                raise ErroTipo("comprimento() espera 1 argumento (texto, lista ou dicionário).", linha=expr.linha)
            return "inteiro_64"

        if nome == "comprimento_octetos":
            if len(args_t) != 1 or args_t[0] != "texto":
                raise ErroTipo("comprimento_octetos() espera 1 argumento (texto).", linha=expr.linha)
            return "inteiro_64"

        if nome == "adicionar":
            if len(args_t) != 2 or not eh_tipo_lista(args_t[0]):
                raise ErroTipo("adicionar() espera (lista, elemento).", linha=expr.linha)
            t_elem = tipo_elemento_lista(args_t[0])
            if not _compativel(t_elem, args_t[1], expr.argumentos[1]):
                raise ErroTipo(f"adicionar() espera elemento compatível com {t_elem}, recebeu {args_t[1]}.", linha=expr.linha)
            self._especializar_lista_vazia(expr.argumentos[1], t_elem)
            return "vazio"

        if nome == "remover_último":
            if len(args_t) != 1 or not eh_tipo_lista(args_t[0]):
                raise ErroTipo("remover_último() espera (lista).", linha=expr.linha)
            return tipo_elemento_lista(args_t[0])

        if nome == "somar_lista":
            if len(args_t) != 1 or not (eh_tipo_lista(args_t[0]) and _eh_inteiro(tipo_elemento_lista(args_t[0]))):
                raise ErroTipo("somar_lista() espera (lista de inteiros).", linha=expr.linha)
            return "inteiro_64"

        if nome == "contém_chave":
            if len(args_t) != 2 or args_t[0] != "dicionário" or not (_eh_inteiro(args_t[1]) or args_t[1] == "texto"):
                raise ErroTipo("contém_chave() espera (dicionário, inteiro | texto).", linha=expr.linha)
            return "inteiro_64"

        if nome == "caractere_em":
            if len(args_t) != 2 or args_t[0] != "texto" or not _eh_inteiro(args_t[1]):
                raise ErroTipo("caractere_em() espera (texto, inteiro).", linha=expr.linha)
            return "caractere"

        if nome == "concatenar":
            if len(args_t) != 2 or args_t[0] != "texto" or args_t[1] != "texto":
                raise ErroTipo("concatenar() espera (texto, texto).", linha=expr.linha)
            return "texto"

        if nome == "textos_iguais":
            if len(args_t) != 2 or args_t[0] != "texto" or args_t[1] != "texto":
                raise ErroTipo("textos_iguais() espera (texto, texto).", linha=expr.linha)
            return "inteiro_64"

        if nome == "contagem_referências":
            if len(args_t) != 1 or not (args_t[0] in TIPOS_DINAMICOS_N3 or args_t[0] in self.estruturas or eh_tipo_lista(args_t[0])):
                raise ErroTipo("contagem_referências() espera um objeto gerido por ARC.", linha=expr.linha)
            return "inteiro_64"

        if nome in {"máximo", "mínimo"}:
            if len(args_t) != 2 or not (_eh_inteiro(args_t[0]) and _eh_inteiro(args_t[1])):
                raise ErroTipo(f"{nome}() espera 2 argumentos inteiros.", linha=expr.linha)
            return "inteiro_64"

        if nome == "para_decimal":
            if len(args_t) != 1 or not _eh_inteiro(args_t[0]):
                raise ErroTipo("para_decimal() espera 1 argumento inteiro.", linha=expr.linha)
            return "decimal"

        if nome == "para_inteiro":
            if len(args_t) != 1 or args_t[0] != "decimal":
                raise ErroTipo("para_inteiro() espera 1 argumento decimal.", linha=expr.linha)
            return "inteiro_64"

        if nome == "valor_absoluto":
            if len(args_t) != 1 or not _eh_inteiro(args_t[0]):
                raise ErroTipo("valor_absoluto() espera 1 argumento inteiro.", linha=expr.linha)
            return "inteiro_64"

        if nome in {"escrever", "escrever_linha"}:
            if len(args_t) != 1 or args_t[0] != "texto":
                raise ErroTipo(f"{nome}() espera 1 argumento texto.", linha=expr.linha)
            return "vazio"

        if nome == "ler_linha":
            if args_t:
                raise ErroTipo("ler_linha() não aceita argumentos.", linha=expr.linha)
            return "texto"

        if nome == "inteiro_para_texto":
            if len(args_t) != 1 or not _eh_inteiro(args_t[0]):
                raise ErroTipo("inteiro_para_texto() espera 1 argumento inteiro.", linha=expr.linha)
            return "texto"

        if nome == "decimal_para_texto":
            if len(args_t) != 1 or args_t[0] != "decimal":
                raise ErroTipo("decimal_para_texto() espera 1 argumento decimal.", linha=expr.linha)
            return "texto"

        if nome == "sistema_criar_janela":
            if len(args_t) != 4 or args_t[0] != "texto" or not (_eh_inteiro(args_t[1]) and _eh_inteiro(args_t[2]) and _eh_inteiro(args_t[3])):
                raise ErroTipo("sistema_criar_janela() espera (texto, inteiro, inteiro, inteiro).", linha=expr.linha)
            return "ponteiro"

        if nome == "sistema_janela_ativa":
            if len(args_t) != 1 or args_t[0] != "ponteiro":
                raise ErroTipo("sistema_janela_ativa() espera 1 argumento ponteiro.", linha=expr.linha)
            return "booleano"

        if nome == "sistema_limpar_janela":
            if len(args_t) != 2 or args_t[0] != "ponteiro" or not _eh_inteiro(args_t[1]):
                raise ErroTipo("sistema_limpar_janela() espera (ponteiro, inteiro).", linha=expr.linha)
            return "vazio"

        if nome == "sistema_desenhar_retângulo":
            if len(args_t) != 6 or args_t[0] != "ponteiro" or not all(_eh_inteiro(t) for t in args_t[1:]):
                raise ErroTipo("sistema_desenhar_retângulo() espera (ponteiro, inteiro, inteiro, inteiro, inteiro, inteiro).", linha=expr.linha)
            return "vazio"

        if nome == "sistema_mostrar_janela":
            if len(args_t) != 1 or args_t[0] != "ponteiro":
                raise ErroTipo("sistema_mostrar_janela() espera 1 argumento ponteiro.", linha=expr.linha)
            return "vazio"

        if nome == "sistema_tecla_premida":
            if len(args_t) != 1 or not _eh_inteiro(args_t[0]):
                raise ErroTipo("sistema_tecla_premida() espera 1 argumento inteiro.", linha=expr.linha)
            return "booleano"

        if nome == "sistema_esperar_milissegundos":
            if len(args_t) != 1 or not _eh_inteiro(args_t[0]):
                raise ErroTipo("sistema_esperar_milissegundos() espera 1 argumento inteiro.", linha=expr.linha)
            return "vazio"

        if nome == "sistema_tocar_som":
            if len(args_t) != 2 or not (_eh_inteiro(args_t[0]) and _eh_inteiro(args_t[1])):
                raise ErroTipo("sistema_tocar_som() espera (inteiro, inteiro).", linha=expr.linha)
            return "vazio"

        if nome == "sistema_guardar_valor":
            if len(args_t) != 2 or not (_eh_inteiro(args_t[0]) and _eh_inteiro(args_t[1])):
                raise ErroTipo("sistema_guardar_valor() espera (inteiro, inteiro).", linha=expr.linha)
            return "vazio"

        if nome == "sistema_ler_valor":
            if len(args_t) != 2 or not (_eh_inteiro(args_t[0]) and _eh_inteiro(args_t[1])):
                raise ErroTipo("sistema_ler_valor() espera (inteiro, inteiro).", linha=expr.linha)
            return "inteiro_64"

        raise ErroTipo(f"Função padrão desconhecida '{nome}'.", linha=expr.linha)


def verificar_tipos_nivel3(programa: ProgramaN3, exigir_principal: bool = True) -> InfoTiposN3:
    """Valida tipos estáticos, estruturas e biblioteca padrão do Nível 3."""
    return _VerificadorTiposN3(programa, exigir_principal=exigir_principal).verificar()
