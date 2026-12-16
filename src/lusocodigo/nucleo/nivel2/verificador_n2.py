"""Verificador de tipos estáticos para a camada estruturada Nível 2.

A verificação estática de tipos analisa o programa antes da geração de código
para garantir segurança sem executar o programa:
- valida assinaturas de funções e a existência de `principal` (quando exigida);
- gere uma pilha de escopos lexicais (`escopos`) para visibilidade de variáveis;
- confirma compatibilidade de tipos, limites numéricos de literais e uso de
  `quebrar`/`continuar` apenas no interior de ciclos;
- verifica se funções com retorno não `vazio` devolvem um valor em todos os ramos;
- regista o tipo inferido de cada expressão por identidade do nó (`id(expr)`).
"""

from __future__ import annotations

from lusocodigo.nucleo.erros import ErroTipo
from lusocodigo.nucleo.nivel2.arvore_n2 import (
    TIPOS_INTEIROS,
    AcessoIndice,
    AlocarMemoria,
    Atribuicao,
    AtribuicaoIndice,
    BlocoMaquina,
    ChamadaFuncao,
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
    InstrucaoParaCada,
    InstrucaoQuebrar,
    InstrucaoSe,
    LiteralBooleano,
    LiteralCaractere,
    LiteralDecimal,
    LiteralInteiro,
    Programa,
    ReferenciaVariavel,
)

# Intervalos válidos para literais atribuídos a cada tipo inteiro com sinal ou escala
_LIMITES_INTEIRO: dict[str, tuple[int, int]] = {
    "inteiro_8": (-128, 127),
    "inteiro_16": (-32768, 32767),
    "inteiro_32": (-2147483648, 2147483647),
    "inteiro_64": (-9223372036854775808, 9223372036854775807),
    "caractere": (0, 255),
    "booleano": (0, 1),
}


def _eh_inteiro(tipo: str) -> bool:
    return tipo in TIPOS_INTEIROS


def _eh_ponteiro_nulo(expr: Expressao) -> bool:
    return isinstance(expr, LiteralInteiro) and expr.valor == 0


def _compativel(destino: str, origem: str, expr_origem: Expressao | None = None) -> bool:
    """Verifica se `origem` pode ser convertida implicitamente para `destino`.

    Permite o literal inteiro `0` como ponteiro nulo e conversões entre tipos inteiros.
    """
    if destino == origem:
        return True
    if destino == "ponteiro" and expr_origem is not None and _eh_ponteiro_nulo(expr_origem):
        return True
    if _eh_inteiro(destino) and _eh_inteiro(origem):
        return True
    return False


def _validar_literal_no_tipo(expr: Expressao, tipo_destino: str, linha: int) -> None:
    """Garante que um literal inteiro cabe nos limites do tipo de destino."""
    if isinstance(expr, LiteralInteiro) and tipo_destino in _LIMITES_INTEIRO:
        minimo, maximo = _LIMITES_INTEIRO[tipo_destino]
        if not (minimo <= expr.valor <= maximo):
            raise ErroTipo(
                f"Literal {expr.valor} fora do intervalo de {tipo_destino} "
                f"({minimo}..{maximo}).",
                linha=linha,
            )


class _VerificadorTiposN2:
    """Percorre funções, blocos e expressões validando tipos e regras semânticas."""

    def __init__(self, programa: Programa, exigir_principal: bool = True) -> None:
        self.programa = programa
        self.exigir_principal = exigir_principal
        self.funcoes: dict[str, DeclaracaoFuncao] = {}
        self.tipos_expressoes: dict[int, str] = {}
        self._profundidade_ciclo = 0

    def _bloco_garante_retorno(self, instrucoes: tuple[Instrucao, ...]) -> bool:
        """Indica se todos os caminhos de execução do bloco terminam com `devolver`."""
        for inst in instrucoes:
            if isinstance(inst, InstrucaoDevolver):
                return True
            if isinstance(inst, InstrucaoSe) and inst.bloco_senao:
                if self._bloco_garante_retorno(inst.bloco_entao) and self._bloco_garante_retorno(inst.bloco_senao):
                    return True
        return False

    def _bloco_tem_montador(self, instrucoes: tuple[Instrucao, ...]) -> bool:
        """Deteta blocos embutidos em linguagem de montagem que podem tratar o retorno."""
        for inst in instrucoes:
            if isinstance(inst, BlocoMaquina):
                return True
            if isinstance(inst, InstrucaoSe):
                if self._bloco_tem_montador(inst.bloco_entao) or self._bloco_tem_montador(inst.bloco_senao):
                    return True
            elif isinstance(inst, (InstrucaoEnquanto, InstrucaoParaCada)):
                if self._bloco_tem_montador(inst.corpo):
                    return True
        return False

    def _registar(self, expr: Expressao, tipo: str) -> str:
        """Associa o tipo inferido à instância do nó de expressão para uso na geração de código."""
        self.tipos_expressoes[id(expr)] = tipo
        return tipo

    def verificar(self) -> dict[int, str]:
        """Regista todas as funções e valida cada corpo, devolvendo o mapa de tipos."""
        for fn in self.programa.funcoes:
            if fn.nome in self.funcoes:
                raise ErroTipo(f"Função '{fn.nome}' declarada mais do que uma vez.", linha=fn.linha)
            self.funcoes[fn.nome] = fn

        if self.exigir_principal:
            if "principal" not in self.funcoes or self.funcoes["principal"].eh_externa:
                raise ErroTipo("O programa Nível 2 deve definir a função 'principal'.")

        for fn in self.programa.funcoes:
            self._verificar_funcao(fn)
        return self.tipos_expressoes

    def _verificar_funcao(self, fn: DeclaracaoFuncao) -> None:
        escopos: list[dict[str, str]] = [{}]
        for param in fn.parametros:
            if param.tipo == "vazio":
                raise ErroTipo("Parâmetro não pode ter tipo 'vazio'.", linha=param.linha)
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

    def _verificar_bloco(
        self,
        instrucoes: tuple[Instrucao, ...],
        escopos: list[dict[str, str]],
        tipo_retorno: str,
    ) -> None:
        for inst in instrucoes:
            self._verificar_instrucao(inst, escopos, tipo_retorno)

    def _verificar_instrucao(
        self,
        inst: Instrucao,
        escopos: list[dict[str, str]],
        tipo_retorno: str,
    ) -> None:
        if isinstance(inst, DeclaracaoVariavel):
            if inst.nome in escopos[-1]:
                raise ErroTipo(
                    f"Variável '{inst.nome}' já declarada neste bloco.",
                    linha=inst.linha,
                )
            tipo_expr = self._inferir_expressao(inst.valor, escopos)
            if not _compativel(inst.tipo, tipo_expr, inst.valor):
                raise ErroTipo(
                    f"Incompatibilidade de tipos ao inicializar '{inst.nome}' ({inst.tipo}) "
                    f"com expressão de tipo {tipo_expr}.",
                    linha=inst.linha,
                )
            _validar_literal_no_tipo(inst.valor, inst.tipo, inst.linha)
            escopos[-1][inst.nome] = inst.tipo
            return

        if isinstance(inst, Atribuicao):
            tipo_var = self._procurar_variavel(inst.nome, escopos, inst.linha)
            tipo_expr = self._inferir_expressao(inst.valor, escopos)
            if not _compativel(tipo_var, tipo_expr, inst.valor):
                raise ErroTipo(
                    f"Não é possível atribuir {tipo_expr} à variável '{inst.nome}' ({tipo_var}).",
                    linha=inst.linha,
                )
            _validar_literal_no_tipo(inst.valor, tipo_var, inst.linha)
            return

        if isinstance(inst, AtribuicaoIndice):
            tipo_alvo = self._procurar_variavel(inst.alvo, escopos, inst.linha)
            if tipo_alvo != "ponteiro":
                raise ErroTipo(
                    f"Indexação '{inst.alvo}[...]' requer tipo 'ponteiro', encontrado {tipo_alvo}.",
                    linha=inst.linha,
                )
            tipo_idx = self._inferir_expressao(inst.indice, escopos)
            if not _eh_inteiro(tipo_idx):
                raise ErroTipo("O índice de ponteiro deve ser inteiro.", linha=inst.linha)
            tipo_val = self._inferir_expressao(inst.valor, escopos)
            if not (_eh_inteiro(tipo_val) or tipo_val in {"ponteiro", "decimal"}):
                raise ErroTipo(
                    "A escrita indexada em ponteiro espera valor inteiro, decimal ou ponteiro.",
                    linha=inst.linha,
                )
            return

        if isinstance(inst, InstrucaoSe):
            tipo_cond = self._inferir_expressao(inst.condicao, escopos)
            if not _eh_inteiro(tipo_cond):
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
            tipo_cond = self._inferir_expressao(inst.condicao, escopos)
            if not _eh_inteiro(tipo_cond):
                raise ErroTipo("A condição de 'enquanto' deve ser inteira/booleana.", linha=inst.linha)
            escopos.append({})
            self._profundidade_ciclo += 1
            try:
                self._verificar_bloco(inst.corpo, escopos, tipo_retorno)
            finally:
                self._profundidade_ciclo -= 1
                escopos.pop()
            return

        if isinstance(inst, InstrucaoParaCada):
            if not _eh_inteiro(inst.tipo_variavel) or inst.tipo_variavel == "booleano":
                raise ErroTipo(
                    "A variável de ciclo 'para_cada' deve ter tipo inteiro (não 'booleano').",
                    linha=inst.linha,
                )
            t_ini = self._inferir_expressao(inst.inicio, escopos)
            t_fim = self._inferir_expressao(inst.fim, escopos)
            if not _eh_inteiro(t_ini) or not _eh_inteiro(t_fim):
                raise ErroTipo("Os limites de 'para_cada' devem ser inteiros.", linha=inst.linha)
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
                raise ErroTipo(f"Função com retorno {tipo_retorno} deve devolver um valor.", linha=inst.linha)
            t_val = self._inferir_expressao(inst.valor, escopos)
            if not _compativel(tipo_retorno, t_val, inst.valor):
                raise ErroTipo(
                    f"Tipo de retorno inválido: esperado {tipo_retorno}, encontrado {t_val}.",
                    linha=inst.linha,
                )
            _validar_literal_no_tipo(inst.valor, tipo_retorno, inst.linha)
            return

        if isinstance(inst, InstrucaoLibertarMemoria):
            t_ptr = self._inferir_expressao(inst.ponteiro, escopos)
            if t_ptr != "ponteiro":
                raise ErroTipo(
                    f"'libertar_memória' espera 'ponteiro', encontrado {t_ptr}.",
                    linha=inst.linha,
                )
            return

        if isinstance(inst, InstrucaoExpressao):
            self._inferir_expressao(inst.expressao, escopos)
            return

        if isinstance(inst, BlocoMaquina):
            return

    def _inferir_expressao(self, expr: Expressao, escopos: list[dict[str, str]]) -> str:
        """Infere e valida recursivamente o tipo de uma expressão."""
        if isinstance(expr, LiteralInteiro):
            return self._registar(expr, "inteiro_64")
        if isinstance(expr, LiteralDecimal):
            return self._registar(expr, "decimal")
        if isinstance(expr, LiteralCaractere):
            if not (0 <= expr.codigo <= 255):
                raise ErroTipo(
                    f"Código de caractere {expr.codigo} fora do intervalo 0..255.",
                    linha=expr.linha,
                )
            return self._registar(expr, "caractere")
        if isinstance(expr, LiteralBooleano):
            return self._registar(expr, "booleano")
        if isinstance(expr, ReferenciaVariavel):
            return self._registar(expr, self._procurar_variavel(expr.nome, escopos, expr.linha))

        if isinstance(expr, AlocarMemoria):
            t_tam = self._inferir_expressao(expr.tamanho, escopos)
            if not _eh_inteiro(t_tam):
                raise ErroTipo("'alocar_memória' espera tamanho inteiro.", linha=expr.linha)
            return self._registar(expr, "ponteiro")

        if isinstance(expr, AcessoIndice):
            t_alvo = self._procurar_variavel(expr.alvo, escopos, expr.linha)
            if t_alvo != "ponteiro":
                raise ErroTipo(
                    f"Indexação '{expr.alvo}[...]' requer 'ponteiro', encontrado {t_alvo}.",
                    linha=expr.linha,
                )
            t_idx = self._inferir_expressao(expr.indice, escopos)
            if not _eh_inteiro(t_idx):
                raise ErroTipo("Índice de ponteiro deve ser inteiro.", linha=expr.linha)
            return self._registar(expr, "inteiro_64")

        if isinstance(expr, ExpressaoUnaria):
            t_op = self._inferir_expressao(expr.operando, escopos)
            if expr.operador == "-" and t_op == "decimal":
                return self._registar(expr, "decimal")
            if not _eh_inteiro(t_op):
                raise ErroTipo(
                    f"Operador unário '{expr.operador}' requer operando inteiro.",
                    linha=expr.linha,
                )
            return self._registar(expr, "inteiro_64")

        if isinstance(expr, ExpressaoBinaria):
            t_esq = self._inferir_expressao(expr.esquerda, escopos)
            t_dir = self._inferir_expressao(expr.direita, escopos)
            if t_esq == "decimal" and t_dir == "decimal":
                if expr.operador in {"+", "-", "*", "/"}:
                    return self._registar(expr, "decimal")
                if expr.operador in {"igual", "diferente", "menor_que", "menor_ou_igual", "maior_que", "maior_ou_igual"}:
                    return self._registar(expr, "inteiro_64")
                raise ErroTipo(
                    f"Operador '{expr.operador}' não é suportado para valores 'decimal'.",
                    linha=expr.linha,
                )
            if t_esq == "decimal" or t_dir == "decimal":
                raise ErroTipo(
                    f"Não é possível misturar {t_esq} e {t_dir} com '{expr.operador}'. "
                    "Use para_decimal(...) ou para_inteiro(...).",
                    linha=expr.linha,
                )
            if expr.operador in {"igual", "diferente"} and (
                (t_esq == "ponteiro" and t_dir == "ponteiro")
                or (t_esq == "ponteiro" and _eh_ponteiro_nulo(expr.direita))
                or (t_dir == "ponteiro" and _eh_ponteiro_nulo(expr.esquerda))
            ):
                return self._registar(expr, "inteiro_64")
            if not (_eh_inteiro(t_esq) and _eh_inteiro(t_dir)):
                raise ErroTipo(
                    f"Operador '{expr.operador}' incompatível com tipos {t_esq} e {t_dir}.",
                    linha=expr.linha,
                )
            return self._registar(expr, "inteiro_64")

        if isinstance(expr, ChamadaFuncao):
            if expr.nome == "para_decimal":
                if len(expr.argumentos) != 1 or not _eh_inteiro(
                    self._inferir_expressao(expr.argumentos[0], escopos)
                ):
                    raise ErroTipo("para_decimal() espera 1 argumento inteiro.", linha=expr.linha)
                return self._registar(expr, "decimal")
            if expr.nome == "para_inteiro":
                if len(expr.argumentos) != 1 or self._inferir_expressao(expr.argumentos[0], escopos) != "decimal":
                    raise ErroTipo("para_inteiro() espera 1 argumento 'decimal'.", linha=expr.linha)
                return self._registar(expr, "inteiro_64")

            if expr.nome not in self.funcoes:
                raise ErroTipo(f"Função não declarada '{expr.nome}'.", linha=expr.linha)
            alvo = self.funcoes[expr.nome]
            if len(expr.argumentos) != len(alvo.parametros):
                raise ErroTipo(
                    f"Função '{expr.nome}' espera {len(alvo.parametros)} argumento(s), "
                    f"recebeu {len(expr.argumentos)}.",
                    linha=expr.linha,
                )
            for arg, param in zip(expr.argumentos, alvo.parametros):
                t_arg = self._inferir_expressao(arg, escopos)
                if not _compativel(param.tipo, t_arg, arg):
                    raise ErroTipo(
                        f"Argumento '{param.nome}' de '{expr.nome}' espera {param.tipo}, "
                        f"recebeu {t_arg}.",
                        linha=expr.linha,
                    )
                _validar_literal_no_tipo(arg, param.tipo, expr.linha)
            return self._registar(expr, alvo.tipo_retorno)

        raise ErroTipo("Expressão desconhecida na verificação de tipos.")


def verificar_tipos(programa: Programa, exigir_principal: bool = True) -> dict[int, str]:
    """Valida a tipagem estática e os escopos de um programa do Nível 2."""
    return _VerificadorTiposN2(programa, exigir_principal=exigir_principal).verificar()
