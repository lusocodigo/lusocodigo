"""Verificador estático de tipos para o Nível 3 (estruturas, coleções e biblioteca padrão)."""

from __future__ import annotations

from dataclasses import dataclass

from nucleo.erros import ErroTipo
from nucleo.nivel3.ast_n3 import (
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

FUNCOES_PADRAO_N3: frozenset[str] = frozenset(
    {
        "comprimento",
        "comprimento_bytes",
        "adicionar",
        "remover_último",
        "remover_ultimo",
        "somar_lista",
        "contém_chave",
        "caractere_em",
        "concatenar",
        "textos_iguais",
        "contagem_referências",
        "contagem_referencias",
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
    }
)


@dataclass(frozen=True)
class InfoTiposN3:
    """Metadados de tipos inferidos utilizados pelo tradutor ARC Nível 3 → Nível 2."""

    estruturas: dict[str, DeclaracaoEstrutura]
    funcoes: dict[str, DeclaracaoFuncao]
    tipos_expressoes: dict[int, str]

    def eh_tipo_arc(self, tipo: str) -> bool:
        return tipo in TIPOS_DINAMICOS_N3 or tipo in self.estruturas


def _eh_inteiro(tipo: str) -> bool:
    return tipo in TIPOS_INTEIROS_N3


_LIMITES_INTEIRO_N3: dict[str, tuple[int, int]] = {
    "INTEIRO_8": (-128, 127),
    "INTEIRO_16": (-32768, 32767),
    "INTEIRO_32": (-2147483648, 2147483647),
    "INTEIRO_64": (-9223372036854775808, 9223372036854775807),
    "CARACTERE": (0, 255),
    "BOOLEANO": (0, 1),
}


def _validar_literal_no_tipo_n3(expr: Expressao, tipo_destino: str, linha: int) -> None:
    if isinstance(expr, LiteralInteiro) and tipo_destino in _LIMITES_INTEIRO_N3:
        minimo, maximo = _LIMITES_INTEIRO_N3[tipo_destino]
        if not (minimo <= expr.valor <= maximo):
            raise ErroTipo(
                f"Literal {expr.valor} fora do intervalo de {tipo_destino} ({minimo}..{maximo}).",
                linha=linha,
            )


def _compativel(destino: str, origem: str, expr_origem: Expressao | None = None) -> bool:
    if destino == origem:
        return True
    if destino == "PONTEIRO" and isinstance(expr_origem, LiteralInteiro) and expr_origem.valor == 0:
        return True
    if _eh_inteiro(destino) and _eh_inteiro(origem):
        return True
    return False


class _VerificadorTiposN3:
    def __init__(self, programa: ProgramaN3, exigir_principal: bool = True) -> None:
        self.programa = programa
        self.exigir_principal = exigir_principal
        self.estruturas: dict[str, DeclaracaoEstrutura] = {}
        self.funcoes: dict[str, DeclaracaoFuncao] = {}
        self.tipos_expressoes: dict[int, str] = {}
        self._profundidade_ciclo = 0

    def _bloco_garante_retorno(self, instrucoes: tuple[Instrucao, ...]) -> bool:
        for inst in instrucoes:
            if isinstance(inst, InstrucaoDevolver):
                return True
            if isinstance(inst, InstrucaoSe) and inst.bloco_senao:
                if self._bloco_garante_retorno(inst.bloco_entao) and self._bloco_garante_retorno(inst.bloco_senao):
                    return True
        return False

    def _bloco_tem_montador(self, instrucoes: tuple[Instrucao, ...]) -> bool:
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
        self.tipos_expressoes[id(expr)] = tipo
        return tipo

    def _tipo_existe(self, tipo: str) -> bool:
        return tipo in TIPOS_PRIMITIVOS_N3 or tipo in TIPOS_DINAMICOS_N3 or tipo in self.estruturas

    def verificar(self) -> InfoTiposN3:
        for est in self.programa.estruturas:
            if est.nome in self.estruturas:
                raise ErroTipo(f"Estrutura '{est.nome}' declarada mais do que uma vez.", linha=est.linha)
            nomes_campos: set[str] = set()
            for campo in est.campos:
                if campo.nome in nomes_campos:
                    raise ErroTipo(f"Campo duplicado '{campo.nome}' na estrutura '{est.nome}'.", linha=campo.linha)
                nomes_campos.add(campo.nome)
            self.estruturas[est.nome] = est

        for est in self.estruturas.values():
            for campo in est.campos:
                if not self._tipo_existe(campo.tipo) or campo.tipo == "VAZIO":
                    raise ErroTipo(f"Tipo inválido '{campo.tipo}' no campo '{campo.nome}'.", linha=campo.linha)
                if campo.fraco and campo.tipo not in TIPOS_DINAMICOS_N3 and campo.tipo not in self.estruturas:
                    raise ErroTipo(
                        "Modificador 'FRACO' só é válido para tipos de referência "
                        "(estruturas, TEXTO, LISTA, DICIONÁRIO).",
                        linha=campo.linha,
                    )

        for fn in self.programa.funcoes:
            if fn.nome in self.funcoes or fn.nome in self.estruturas or fn.nome in FUNCOES_PADRAO_N3:
                raise ErroTipo(f"Nome de função inválido ou duplicado '{fn.nome}'.", linha=fn.linha)
            if not self._tipo_existe(fn.tipo_retorno):
                raise ErroTipo(f"Tipo de retorno desconhecido '{fn.tipo_retorno}'.", linha=fn.linha)
            self.funcoes[fn.nome] = fn

        if self.exigir_principal:
            if "principal" not in self.funcoes or self.funcoes["principal"].eh_externa:
                raise ErroTipo("O programa Nível 3 deve definir a função 'principal'.")

        for fn in self.programa.funcoes:
            self._verificar_funcao(fn)

        return InfoTiposN3(
            estruturas=self.estruturas,
            funcoes=self.funcoes,
            tipos_expressoes=self.tipos_expressoes,
        )

    def _verificar_funcao(self, fn: DeclaracaoFuncao) -> None:
        escopos: list[dict[str, str]] = [{}]
        for param in fn.parametros:
            if not self._tipo_existe(param.tipo) or param.tipo == "VAZIO":
                raise ErroTipo(f"Tipo de parâmetro inválido '{param.tipo}'.", linha=param.linha)
            if param.nome in escopos[0]:
                raise ErroTipo(f"Parâmetro duplicado '{param.nome}'.", linha=param.linha)
            escopos[0][param.nome] = param.tipo
        if fn.eh_externa:
            return
        self._verificar_bloco(fn.corpo, escopos, fn.tipo_retorno)
        if (
            fn.tipo_retorno != "VAZIO"
            and not self._bloco_garante_retorno(fn.corpo)
            and not self._bloco_tem_montador(fn.corpo)
        ):
            raise ErroTipo(
                f"Função '{fn.nome}' com retorno {fn.tipo_retorno} pode terminar sem instrução 'DEVOLVER'.",
                linha=fn.linha,
            )

    def _procurar_variavel(self, nome: str, escopos: list[dict[str, str]], linha: int) -> str:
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
            if not self._tipo_existe(inst.tipo) or inst.tipo == "VAZIO":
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
            return

        if isinstance(inst, AtribuicaoIndice):
            t_alvo = (
                self._procurar_variavel(inst.alvo, escopos, inst.linha)
                if isinstance(inst.alvo, str)
                else self._inferir_expressao(inst.alvo, escopos)
            )
            t_idx = self._inferir_expressao(inst.indice, escopos)
            t_val = self._inferir_expressao(inst.valor, escopos)
            if t_alvo in {"PONTEIRO", "LISTA"}:
                if not _eh_inteiro(t_idx):
                    raise ErroTipo("Índice de lista/ponteiro deve ser inteiro.", linha=inst.linha)
                if not _eh_inteiro(t_val):
                    raise ErroTipo("Valor atribuído a lista/ponteiro deve ser inteiro.", linha=inst.linha)
                return
            if t_alvo == "DICIONÁRIO":
                if not (_eh_inteiro(t_idx) or t_idx == "TEXTO"):
                    raise ErroTipo("Chave de dicionário deve ser inteira ou TEXTO.", linha=inst.linha)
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
                raise ErroTipo(f"Acesso a campo '.{inst.campo}' requer uma ESTRUTURA, encontrado {t_alvo}.", linha=inst.linha)
            est = self.estruturas[t_alvo]
            campo_def = next((c for c in est.campos if c.nome == inst.campo), None)
            if campo_def is None:
                raise ErroTipo(f"Estrutura '{est.nome}' não possui campo '{inst.campo}'.", linha=inst.linha)
            t_val = self._inferir_expressao(inst.valor, escopos)
            nulo_fraco = campo_def.fraco and isinstance(inst.valor, LiteralInteiro) and inst.valor.valor == 0
            if not nulo_fraco and not _compativel(campo_def.tipo, t_val, inst.valor):
                raise ErroTipo(
                    f"Campo '{est.nome}.{inst.campo}' espera {campo_def.tipo}, recebeu {t_val}.",
                    linha=inst.linha,
                )
            _validar_literal_no_tipo_n3(inst.valor, campo_def.tipo, inst.linha)
            return

        if isinstance(inst, InstrucaoSe):
            t_cond = self._inferir_expressao(inst.condicao, escopos)
            if not _eh_inteiro(t_cond):
                raise ErroTipo("A condição de 'SE' deve ser inteira/booleana.", linha=inst.linha)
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
                raise ErroTipo("A condição de 'ENQUANTO' deve ser inteira/booleana.", linha=inst.linha)
            escopos.append({})
            self._profundidade_ciclo += 1
            try:
                self._verificar_bloco(inst.corpo, escopos, tipo_retorno)
            finally:
                self._profundidade_ciclo -= 1
                escopos.pop()
            return

        if isinstance(inst, InstrucaoParaCadaIntervalo):
            if not _eh_inteiro(inst.tipo_variavel) or inst.tipo_variavel == "BOOLEANO":
                raise ErroTipo(
                    "Variável de ciclo em intervalo deve ser inteira (não BOOLEANO).",
                    linha=inst.linha,
                )
            t_ini = self._inferir_expressao(inst.inicio, escopos)
            t_fim = self._inferir_expressao(inst.fim, escopos)
            if not _eh_inteiro(t_ini) or not _eh_inteiro(t_fim):
                raise ErroTipo("Limites de 'PARA_CADA' devem ser inteiros.", linha=inst.linha)
            escopos.append({inst.nome_variavel: inst.tipo_variavel})
            self._profundidade_ciclo += 1
            try:
                self._verificar_bloco(inst.corpo, escopos, tipo_retorno)
            finally:
                self._profundidade_ciclo -= 1
                escopos.pop()
            return

        if isinstance(inst, InstrucaoParaCadaColecao):
            if not _eh_inteiro(inst.tipo_variavel):
                raise ErroTipo("Variável de iteração sobre LISTA/TEXTO deve ser inteira/CARACTERE.", linha=inst.linha)
            t_col = self._inferir_expressao(inst.colecao, escopos)
            if t_col not in {"LISTA", "TEXTO"}:
                raise ErroTipo(
                    f"'PARA_CADA' sobre coleção requer LISTA ou TEXTO, encontrado {t_col}.",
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
                raise ErroTipo("Instrução 'QUEBRAR' só pode ser usada dentro de um ciclo.", linha=inst.linha)
            return

        if isinstance(inst, InstrucaoContinuar):
            if self._profundidade_ciclo <= 0:
                raise ErroTipo("Instrução 'CONTINUAR' só pode ser usada dentro de um ciclo.", linha=inst.linha)
            return

        if isinstance(inst, InstrucaoDevolver):
            if tipo_retorno == "VAZIO":
                if inst.valor is not None:
                    raise ErroTipo("Função VAZIO não pode devolver valor.", linha=inst.linha)
                return
            if inst.valor is None:
                raise ErroTipo(f"Função com retorno {tipo_retorno} deve devolver valor.", linha=inst.linha)
            t_val = self._inferir_expressao(inst.valor, escopos)
            if not _compativel(tipo_retorno, t_val, inst.valor):
                raise ErroTipo(f"Tipo de retorno inválido: esperado {tipo_retorno}, encontrado {t_val}.", linha=inst.linha)
            _validar_literal_no_tipo_n3(inst.valor, tipo_retorno, inst.linha)
            return

        if isinstance(inst, InstrucaoLibertarMemoria):
            t_ptr = self._inferir_expressao(inst.ponteiro, escopos)
            if t_ptr != "PONTEIRO":
                raise ErroTipo(f"LIBERTAR_MEMÓRIA espera PONTEIRO, encontrado {t_ptr}.", linha=inst.linha)
            return

        if isinstance(inst, InstrucaoExpressao):
            self._inferir_expressao(inst.expressao, escopos)
            return

        if isinstance(inst, BlocoMaquina):
            return

    def _inferir_expressao(self, expr: Expressao, escopos: list[dict[str, str]]) -> str:
        if isinstance(expr, LiteralInteiro):
            return self._registar_tipo(expr, "INTEIRO_64")
        if isinstance(expr, LiteralDecimal):
            return self._registar_tipo(expr, "DECIMAL")
        if isinstance(expr, LiteralCaractere):
            if not (0 <= expr.codigo <= 255):
                raise ErroTipo(
                    f"Código de caractere {expr.codigo} fora do intervalo 0..255.",
                    linha=expr.linha,
                )
            return self._registar_tipo(expr, "CARACTERE")
        if isinstance(expr, LiteralBooleano):
            return self._registar_tipo(expr, "BOOLEANO")
        if isinstance(expr, LiteralTexto):
            return self._registar_tipo(expr, "TEXTO")
        if isinstance(expr, LiteralLista):
            for elem in expr.elementos:
                if not _eh_inteiro(self._inferir_expressao(elem, escopos)):
                    raise ErroTipo("Elementos de literal LISTA devem ser inteiros.", linha=expr.linha)
            return self._registar_tipo(expr, "LISTA")
        if isinstance(expr, LiteralDicionario):
            for chave, valor in expr.pares:
                tc = self._inferir_expressao(chave, escopos)
                tv = self._inferir_expressao(valor, escopos)
                if not (_eh_inteiro(tc) or tc == "TEXTO"):
                    raise ErroTipo("Chaves de DICIONÁRIO devem ser inteiras ou TEXTO.", linha=expr.linha)
                if not _eh_inteiro(tv):
                    raise ErroTipo("Valores de DICIONÁRIO devem ser inteiros.", linha=expr.linha)
            return self._registar_tipo(expr, "DICIONÁRIO")
        if isinstance(expr, ReferenciaVariavel):
            return self._registar_tipo(expr, self._procurar_variavel(expr.nome, escopos, expr.linha))

        if isinstance(expr, AlocarMemoria):
            if not _eh_inteiro(self._inferir_expressao(expr.tamanho, escopos)):
                raise ErroTipo("ALOCAR_MEMÓRIA espera tamanho inteiro.", linha=expr.linha)
            return self._registar_tipo(expr, "PONTEIRO")

        if isinstance(expr, AcessoIndice):
            t_alvo = self._inferir_expressao(expr.alvo, escopos)
            t_idx = self._inferir_expressao(expr.indice, escopos)
            if t_alvo in {"PONTEIRO", "LISTA"}:
                if not _eh_inteiro(t_idx):
                    raise ErroTipo("Índice de lista/ponteiro deve ser inteiro.", linha=expr.linha)
                return self._registar_tipo(expr, "INTEIRO_64")
            if t_alvo == "TEXTO":
                if not _eh_inteiro(t_idx):
                    raise ErroTipo("Índice de TEXTO deve ser inteiro.", linha=expr.linha)
                return self._registar_tipo(expr, "CARACTERE")
            if t_alvo == "DICIONÁRIO":
                if not (_eh_inteiro(t_idx) or t_idx == "TEXTO"):
                    raise ErroTipo("Chave de DICIONÁRIO deve ser inteira ou TEXTO.", linha=expr.linha)
                return self._registar_tipo(expr, "INTEIRO_64")
            raise ErroTipo(f"Tipo '{t_alvo}' não suporta indexação.", linha=expr.linha)

        if isinstance(expr, AcessoCampo):
            t_alvo = self._inferir_expressao(expr.alvo, escopos)
            if t_alvo not in self.estruturas:
                raise ErroTipo(f"Acesso a campo '.{expr.campo}' requer ESTRUTURA, encontrado {t_alvo}.", linha=expr.linha)
            est = self.estruturas[t_alvo]
            campo_def = next((c for c in est.campos if c.nome == expr.campo), None)
            if campo_def is None:
                raise ErroTipo(f"Estrutura '{est.nome}' não possui campo '{expr.campo}'.", linha=expr.linha)
            return self._registar_tipo(expr, campo_def.tipo)

        if isinstance(expr, ExpressaoUnaria):
            t_op = self._inferir_expressao(expr.operando, escopos)
            if expr.operador == "-" and t_op == "DECIMAL":
                return self._registar_tipo(expr, "DECIMAL")
            if not _eh_inteiro(t_op):
                raise ErroTipo(f"Operador unário '{expr.operador}' requer operando inteiro.", linha=expr.linha)
            return self._registar_tipo(expr, "INTEIRO_64")

        if isinstance(expr, ExpressaoBinaria):
            t_esq = self._inferir_expressao(expr.esquerda, escopos)
            t_dir = self._inferir_expressao(expr.direita, escopos)
            if expr.operador == "+" and t_esq == "TEXTO" and t_dir == "TEXTO":
                return self._registar_tipo(expr, "TEXTO")
            if expr.operador in {"==", "!="} and t_esq == "TEXTO" and t_dir == "TEXTO":
                return self._registar_tipo(expr, "INTEIRO_64")
            eh_ptr_esq = t_esq == "PONTEIRO" or t_esq in self.estruturas
            eh_ptr_dir = t_dir == "PONTEIRO" or t_dir in self.estruturas
            if expr.operador in {"==", "!="} and (
                (t_esq == "PONTEIRO" and t_dir == "PONTEIRO")
                or (eh_ptr_esq and isinstance(expr.direita, LiteralInteiro) and expr.direita.valor == 0)
                or (eh_ptr_dir and isinstance(expr.esquerda, LiteralInteiro) and expr.esquerda.valor == 0)
            ):
                return self._registar_tipo(expr, "INTEIRO_64")
            if t_esq == "DECIMAL" and t_dir == "DECIMAL":
                if expr.operador in {"+", "-", "*", "/"}:
                    return self._registar_tipo(expr, "DECIMAL")
                if expr.operador in {"==", "!=", "<", "<=", ">", ">="}:
                    return self._registar_tipo(expr, "INTEIRO_64")
                raise ErroTipo(f"Operador '{expr.operador}' não é suportado para DECIMAL.", linha=expr.linha)
            if t_esq == "DECIMAL" or t_dir == "DECIMAL":
                raise ErroTipo(
                    f"Não é possível misturar {t_esq} e {t_dir} com '{expr.operador}'. "
                    "Use para_decimal(...) ou para_inteiro(...).",
                    linha=expr.linha,
                )
            if _eh_inteiro(t_esq) and _eh_inteiro(t_dir):
                return self._registar_tipo(expr, "INTEIRO_64")
            raise ErroTipo(
                f"Operador '{expr.operador}' incompatível com tipos {t_esq} e {t_dir}.",
                linha=expr.linha,
            )

        if isinstance(expr, ChamadaFuncao):
            if expr.nome in FUNCOES_PADRAO_N3:
                return self._registar_tipo(expr, self._verificar_chamada_padrao(expr, escopos))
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
            return self._registar_tipo(expr, alvo.tipo_retorno)

        raise ErroTipo("Expressão desconhecida na verificação de tipos Nível 3.")

    def _verificar_chamada_padrao(self, expr: ChamadaFuncao, escopos: list[dict[str, str]]) -> str:
        args_t = [self._inferir_expressao(a, escopos) for a in expr.argumentos]
        nome = expr.nome

        if nome == "comprimento":
            if len(args_t) != 1 or args_t[0] not in TIPOS_DINAMICOS_N3:
                raise ErroTipo("comprimento() espera 1 argumento (TEXTO, LISTA ou DICIONÁRIO).", linha=expr.linha)
            return "INTEIRO_64"

        if nome == "comprimento_bytes":
            if len(args_t) != 1 or args_t[0] != "TEXTO":
                raise ErroTipo("comprimento_bytes() espera 1 argumento (TEXTO).", linha=expr.linha)
            return "INTEIRO_64"

        if nome == "adicionar":
            if len(args_t) != 2 or args_t[0] != "LISTA" or not _eh_inteiro(args_t[1]):
                raise ErroTipo("adicionar() espera (LISTA, inteiro).", linha=expr.linha)
            return "VAZIO"

        if nome in {"remover_último", "remover_ultimo"}:
            if len(args_t) != 1 or args_t[0] != "LISTA":
                raise ErroTipo(f"{nome}() espera (LISTA).", linha=expr.linha)
            return "INTEIRO_64"

        if nome == "somar_lista":
            if len(args_t) != 1 or args_t[0] != "LISTA":
                raise ErroTipo("somar_lista() espera (LISTA).", linha=expr.linha)
            return "INTEIRO_64"

        if nome == "contém_chave":
            if len(args_t) != 2 or args_t[0] != "DICIONÁRIO" or not (_eh_inteiro(args_t[1]) or args_t[1] == "TEXTO"):
                raise ErroTipo("contém_chave() espera (DICIONÁRIO, inteiro | TEXTO).", linha=expr.linha)
            return "INTEIRO_64"

        if nome == "caractere_em":
            if len(args_t) != 2 or args_t[0] != "TEXTO" or not _eh_inteiro(args_t[1]):
                raise ErroTipo("caractere_em() espera (TEXTO, inteiro).", linha=expr.linha)
            return "CARACTERE"

        if nome == "concatenar":
            if len(args_t) != 2 or args_t[0] != "TEXTO" or args_t[1] != "TEXTO":
                raise ErroTipo("concatenar() espera (TEXTO, TEXTO).", linha=expr.linha)
            return "TEXTO"

        if nome == "textos_iguais":
            if len(args_t) != 2 or args_t[0] != "TEXTO" or args_t[1] != "TEXTO":
                raise ErroTipo("textos_iguais() espera (TEXTO, TEXTO).", linha=expr.linha)
            return "INTEIRO_64"

        if nome in {"contagem_referências", "contagem_referencias"}:
            if len(args_t) != 1 or not (args_t[0] in TIPOS_DINAMICOS_N3 or args_t[0] in self.estruturas):
                raise ErroTipo(f"{nome}() espera um objeto gerido por ARC.", linha=expr.linha)
            return "INTEIRO_64"

        if nome in {"máximo", "mínimo"}:
            if len(args_t) != 2 or not (_eh_inteiro(args_t[0]) and _eh_inteiro(args_t[1])):
                raise ErroTipo(f"{nome}() espera 2 argumentos inteiros.", linha=expr.linha)
            return "INTEIRO_64"

        if nome == "para_decimal":
            if len(args_t) != 1 or not _eh_inteiro(args_t[0]):
                raise ErroTipo("para_decimal() espera 1 argumento inteiro.", linha=expr.linha)
            return "DECIMAL"

        if nome == "para_inteiro":
            if len(args_t) != 1 or args_t[0] != "DECIMAL":
                raise ErroTipo("para_inteiro() espera 1 argumento DECIMAL.", linha=expr.linha)
            return "INTEIRO_64"

        if nome == "valor_absoluto":
            if len(args_t) != 1 or not _eh_inteiro(args_t[0]):
                raise ErroTipo("valor_absoluto() espera 1 argumento inteiro.", linha=expr.linha)
            return "INTEIRO_64"

        if nome in {"escrever", "escrever_linha"}:
            if len(args_t) != 1 or args_t[0] != "TEXTO":
                raise ErroTipo(f"{nome}() espera 1 argumento TEXTO.", linha=expr.linha)
            return "VAZIO"

        if nome == "ler_linha":
            if args_t:
                raise ErroTipo("ler_linha() não aceita argumentos.", linha=expr.linha)
            return "TEXTO"

        if nome == "inteiro_para_texto":
            if len(args_t) != 1 or not _eh_inteiro(args_t[0]):
                raise ErroTipo("inteiro_para_texto() espera 1 argumento inteiro.", linha=expr.linha)
            return "TEXTO"

        if nome == "decimal_para_texto":
            if len(args_t) != 1 or args_t[0] != "DECIMAL":
                raise ErroTipo("decimal_para_texto() espera 1 argumento DECIMAL.", linha=expr.linha)
            return "TEXTO"

        raise ErroTipo(f"Função padrão desconhecida '{nome}'.", linha=expr.linha)


def verificar_tipos_nivel3(programa: ProgramaN3, exigir_principal: bool = True) -> InfoTiposN3:
    """Valida tipos estáticos, estruturas e biblioteca padrão do Nível 3."""
    return _VerificadorTiposN3(programa, exigir_principal=exigir_principal).verificar()
