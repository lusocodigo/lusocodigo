"""Otimizador da árvore sintática abstrata, representação intermédia de três
endereços (TAC) e alocador de registos por varrimento linear do Nível 2.

Inclui duas frentes complementares:
1. Otimização sobre a árvore sintática abstrata: dobragem de constantes
   em tempo de compilação, simplificação de identidades algébricas seguras,
   eliminação de ramos condicionais sempre falsos/verdadeiros e eliminação de
   código morto (DCE) após `devolver`, `quebrar` ou `continuar`.
2. Baixamento para representação intermédia de três endereços (TAC) e
   alocação de registos físicos por varrimento linear sobre os
   intervalos de vida das variáveis.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from lusocodigo.nucleo.nivel2.arvore_n2 import (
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

_MIN_I64 = -(1 << 63)
_MAX_I64 = (1 << 63) - 1


@dataclass(frozen=True)
class EstatisticasOtimizacao:
    """Contadores das transformações aplicadas pelo otimizador."""

    constantes_dobradas: int = 0
    ramos_eliminados: int = 0
    instrucoes_mortas_eliminadas: int = 0


@dataclass(frozen=True)
class InstrucaoIR:
    """Instrução da representação intermédia de três endereços (TAC)."""

    op: str
    destino: str | None = None
    arg1: str | None = None
    arg2: str | None = None
    extra: tuple[str, ...] = ()


@dataclass(frozen=True)
class FuncaoIR:
    """Representação em três endereços de uma função do Nível 2."""

    nome: str
    parametros: tuple[str, ...]
    instrucoes: tuple[InstrucaoIR, ...]


def _valor_int_constante(expr: Expressao) -> int | None:
    if isinstance(expr, LiteralInteiro):
        return expr.valor
    if isinstance(expr, LiteralBooleano):
        return 1 if expr.valor else 0
    if isinstance(expr, LiteralCaractere):
        return expr.codigo
    return None


def _dobrar_expressao(expr: Expressao, stats: list[int]) -> Expressao:
    """Avalia subexpressões constantes em tempo de compilação (dobragem de constantes)."""
    if isinstance(expr, ExpressaoUnaria):
        op_otim = _dobrar_expressao(expr.operando, stats)
        v_int = _valor_int_constante(op_otim)
        if v_int is not None:
            if expr.operador == "-" and _MIN_I64 < v_int <= _MAX_I64:
                stats[0] += 1
                return LiteralInteiro(valor=-v_int, linha=expr.linha)
            if expr.operador == "inverter_bits":
                stats[0] += 1
                return LiteralInteiro(valor=~v_int, linha=expr.linha)
            if expr.operador == "não":
                stats[0] += 1
                return LiteralInteiro(valor=0 if v_int else 1, linha=expr.linha)
        if isinstance(op_otim, LiteralDecimal) and expr.operador == "-":
            stats[0] += 1
            return LiteralDecimal(valor=-op_otim.valor, linha=expr.linha)
        return replace(expr, operando=op_otim)

    if isinstance(expr, ExpressaoBinaria):
        esq = _dobrar_expressao(expr.esquerda, stats)
        dir_ = _dobrar_expressao(expr.direita, stats)
        op = expr.operador
        ve = _valor_int_constante(esq)
        vd = _valor_int_constante(dir_)

        if ve is not None and vd is not None:
            res: int | None = None
            if op == "+":
                res = ve + vd
            elif op == "-":
                res = ve - vd
            elif op == "*":
                res = ve * vd
            elif op == "/" and vd != 0:
                # Divisão inteira com truncamento em direção a zero (semântica igual ao hardware)
                q = abs(ve) // abs(vd)
                res = -q if (ve < 0) ^ (vd < 0) else q
            elif op == "resto" and vd != 0:
                q = abs(ve) // abs(vd)
                res_div = -q if (ve < 0) ^ (vd < 0) else q
                res = ve - res_div * vd
            elif op == "e_bit":
                res = ve & vd
            elif op == "ou_bit":
                res = ve | vd
            elif op == "ou_exclusivo_bit":
                res = ve ^ vd
            elif op == "deslocar_esquerda" and 0 <= vd < 64:
                res = ve << vd
            elif op == "deslocar_direita" and 0 <= vd < 64:
                res = ve >> vd
            elif op == "igual":
                res = 1 if ve == vd else 0
            elif op == "diferente":
                res = 1 if ve != vd else 0
            elif op == "menor_que":
                res = 1 if ve < vd else 0
            elif op == "menor_ou_igual":
                res = 1 if ve <= vd else 0
            elif op == "maior_que":
                res = 1 if ve > vd else 0
            elif op == "maior_ou_igual":
                res = 1 if ve >= vd else 0
            elif op == "e":
                res = 1 if (ve != 0 and vd != 0) else 0
            elif op == "ou":
                res = 1 if (ve != 0 or vd != 0) else 0
            if res is not None and _MIN_I64 <= res <= _MAX_I64:
                stats[0] += 1
                return LiteralInteiro(valor=res, linha=expr.linha)

        # Identidades algébricas inteiras seguras: só aplica quando o outro lado é
        # uma variável simples (sem chamadas ou efeitos secundários a preservar)
        if vd is not None and isinstance(esq, ReferenciaVariavel):
            if (op in {"+", "-"} and vd == 0) or (op in {"*", "/"} and vd == 1):
                stats[0] += 1
                return esq
            if op == "*" and vd == 0:
                stats[0] += 1
                return LiteralInteiro(valor=0, linha=expr.linha)
        if ve is not None and isinstance(dir_, ReferenciaVariavel):
            if op == "+" and ve == 0:
                stats[0] += 1
                return dir_
            if op == "*" and ve == 1:
                stats[0] += 1
                return dir_
            if op == "*" and ve == 0:
                stats[0] += 1
                return LiteralInteiro(valor=0, linha=expr.linha)

        return replace(expr, esquerda=esq, direita=dir_)

    if isinstance(expr, ChamadaFuncao):
        args_otim = tuple(_dobrar_expressao(a, stats) for a in expr.argumentos)
        return replace(expr, argumentos=args_otim)

    if isinstance(expr, AlocarMemoria):
        return replace(expr, tamanho=_dobrar_expressao(expr.tamanho, stats))

    if isinstance(expr, AcessoIndice):
        return replace(expr, indice=_dobrar_expressao(expr.indice, stats))

    return expr


def _bloco_garante_retorno_ast(insts: tuple[Instrucao, ...]) -> bool:
    for inst in insts:
        if isinstance(inst, InstrucaoDevolver):
            return True
        if isinstance(inst, InstrucaoSe) and inst.bloco_senao:
            if _bloco_garante_retorno_ast(inst.bloco_entao) and _bloco_garante_retorno_ast(inst.bloco_senao):
                return True
    return False


def _otimizar_bloco(
    insts: tuple[Instrucao, ...],
    stats: list[int],
) -> tuple[Instrucao, ...]:
    """Elimina ramos mortos e instruções inalcançáveis dentro de um bloco.

    `stats` acumula [constantes_dobradas, ramos_eliminados, instrucoes_mortas].
    """
    saida: list[Instrucao] = []
    inalcancavel = False
    nomes_pai: set[str] = {
        inst.nome for inst in insts if isinstance(inst, DeclaracaoVariavel)
    }

    for inst in insts:
        if inalcancavel:
            stats[2] += 1
            continue

        if isinstance(inst, DeclaracaoVariavel):
            saida.append(replace(inst, valor=_dobrar_expressao(inst.valor, stats)))
        elif isinstance(inst, Atribuicao):
            saida.append(replace(inst, valor=_dobrar_expressao(inst.valor, stats)))
        elif isinstance(inst, AtribuicaoIndice):
            saida.append(
                replace(
                    inst,
                    indice=_dobrar_expressao(inst.indice, stats),
                    valor=_dobrar_expressao(inst.valor, stats),
                )
            )
        elif isinstance(inst, InstrucaoSe):
            cond = _dobrar_expressao(inst.condicao, stats)
            entao = _otimizar_bloco(inst.bloco_entao, stats)
            senao = _otimizar_bloco(inst.bloco_senao, stats)
            v_cond = _valor_int_constante(cond)
            if v_cond is not None:
                ramo_vivo = entao if v_cond != 0 else senao
                nomes_ramo = {i.nome for i in ramo_vivo if isinstance(i, DeclaracaoVariavel)}
                # Só desfaz o bloco 'se' quando as declarações vivas não colidem com nomes no escopo pai
                if nomes_pai & nomes_ramo:
                    ambos_retornam = _bloco_garante_retorno_ast(entao) and _bloco_garante_retorno_ast(senao)
                    if v_cond != 0:
                        nova_senao = senao if ambos_retornam else ()
                        if senao and not nova_senao:
                            stats[1] += 1
                        saida.append(replace(inst, condicao=cond, bloco_entao=entao, bloco_senao=nova_senao))
                    else:
                        nova_entao = entao if ambos_retornam else ()
                        if entao and not nova_entao:
                            stats[1] += 1
                        saida.append(replace(inst, condicao=cond, bloco_entao=nova_entao, bloco_senao=senao))
                else:
                    stats[1] += 1
                    nomes_pai.update(nomes_ramo)
                    for item_vivo in ramo_vivo:
                        saida.append(item_vivo)
                        if isinstance(item_vivo, (InstrucaoDevolver, InstrucaoQuebrar, InstrucaoContinuar)):
                            inalcancavel = True
                            break
            else:
                saida.append(replace(inst, condicao=cond, bloco_entao=entao, bloco_senao=senao))
        elif isinstance(inst, InstrucaoEnquanto):
            cond = _dobrar_expressao(inst.condicao, stats)
            v_cond = _valor_int_constante(cond)
            if v_cond == 0:
                stats[1] += 1
                continue
            corpo = _otimizar_bloco(inst.corpo, stats)
            saida.append(replace(inst, condicao=cond, corpo=corpo))
        elif isinstance(inst, InstrucaoParaCada):
            ini = _dobrar_expressao(inst.inicio, stats)
            fim = _dobrar_expressao(inst.fim, stats)
            corpo = _otimizar_bloco(inst.corpo, stats)
            saida.append(replace(inst, inicio=ini, fim=fim, corpo=corpo))
        elif isinstance(inst, InstrucaoDevolver):
            val_dev = _dobrar_expressao(inst.valor, stats) if inst.valor is not None else None
            saida.append(replace(inst, valor=val_dev))
            inalcancavel = True
        elif isinstance(inst, (InstrucaoQuebrar, InstrucaoContinuar)):
            saida.append(inst)
            inalcancavel = True
        elif isinstance(inst, InstrucaoLibertarMemoria):
            saida.append(replace(inst, ponteiro=_dobrar_expressao(inst.ponteiro, stats)))
        elif isinstance(inst, InstrucaoExpressao):
            saida.append(replace(inst, expressao=_dobrar_expressao(inst.expressao, stats)))
        else:
            saida.append(inst)

    return tuple(saida)


def otimizar_programa_n2(programa: Programa) -> tuple[Programa, EstatisticasOtimizacao]:
    """Aplica dobragem de constantes, eliminação de ramos mortos e eliminação de código morto (DCE) na árvore sintática abstrata."""
    stats = [0, 0, 0]
    funcoes_otim: list[DeclaracaoFuncao] = []
    for fn in programa.funcoes:
        if fn.eh_externa:
            funcoes_otim.append(fn)
        else:
            corpo_otim = _otimizar_bloco(fn.corpo, stats)
            funcoes_otim.append(replace(fn, corpo=corpo_otim))
    return (
        Programa(funcoes=tuple(funcoes_otim)),
        EstatisticasOtimizacao(
            constantes_dobradas=stats[0],
            ramos_eliminados=stats[1],
            instrucoes_mortas_eliminadas=stats[2],
        ),
    )


class _ConstrutorIR:
    """Converte a árvore sintática abstrata para instruções de três endereços (TAC)."""
    def __init__(self) -> None:
        self._tmp_id = 0
        self._etq_id = 0
        self._insts: list[InstrucaoIR] = []
        self._pilha_ciclos: list[tuple[str, str]] = []

    def _novo_tmp(self) -> str:
        self._tmp_id += 1
        return f"%t{self._tmp_id}"

    def _nova_etq(self, pref: str) -> str:
        self._etq_id += 1
        return f"__ir_L_{pref}_{self._etq_id}"

    def _emitir_expr(self, expr: Expressao) -> str:
        if isinstance(expr, LiteralInteiro):
            t = self._novo_tmp()
            self._insts.append(InstrucaoIR("CONST", destino=t, arg1=str(expr.valor)))
            return t
        if isinstance(expr, LiteralDecimal):
            t = self._novo_tmp()
            self._insts.append(InstrucaoIR("CONST_DEC", destino=t, arg1=str(expr.valor)))
            return t
        if isinstance(expr, LiteralCaractere):
            t = self._novo_tmp()
            self._insts.append(InstrucaoIR("CONST", destino=t, arg1=str(expr.codigo)))
            return t
        if isinstance(expr, LiteralBooleano):
            t = self._novo_tmp()
            self._insts.append(InstrucaoIR("CONST", destino=t, arg1="1" if expr.valor else "0"))
            return t
        if isinstance(expr, ReferenciaVariavel):
            return expr.nome
        if isinstance(expr, ExpressaoUnaria):
            a = self._emitir_expr(expr.operando)
            t = self._novo_tmp()
            self._insts.append(InstrucaoIR(f"UN_{expr.operador}", destino=t, arg1=a))
            return t
        if isinstance(expr, ExpressaoBinaria):
            a = self._emitir_expr(expr.esquerda)
            b = self._emitir_expr(expr.direita)
            t = self._novo_tmp()
            self._insts.append(InstrucaoIR(f"BIN_{expr.operador}", destino=t, arg1=a, arg2=b))
            return t
        if isinstance(expr, ChamadaFuncao):
            args = tuple(self._emitir_expr(a) for a in expr.argumentos)
            t = self._novo_tmp()
            self._insts.append(InstrucaoIR("CHAMAR", destino=t, arg1=expr.nome, extra=args))
            return t
        if isinstance(expr, AlocarMemoria):
            a = self._emitir_expr(expr.tamanho)
            t = self._novo_tmp()
            self._insts.append(InstrucaoIR("ALOCAR", destino=t, arg1=a))
            return t
        if isinstance(expr, AcessoIndice):
            idx = self._emitir_expr(expr.indice)
            t = self._novo_tmp()
            self._insts.append(InstrucaoIR("CARREGAR_IDX", destino=t, arg1=expr.alvo, arg2=idx))
            return t
        return self._novo_tmp()

    def _emitir_bloco(self, insts: tuple[Instrucao, ...]) -> None:
        for inst in insts:
            if isinstance(inst, DeclaracaoVariavel):
                v = self._emitir_expr(inst.valor)
                self._insts.append(InstrucaoIR("MOVER", destino=inst.nome, arg1=v))
            elif isinstance(inst, Atribuicao):
                v = self._emitir_expr(inst.valor)
                self._insts.append(InstrucaoIR("MOVER", destino=inst.nome, arg1=v))
            elif isinstance(inst, AtribuicaoIndice):
                idx = self._emitir_expr(inst.indice)
                v = self._emitir_expr(inst.valor)
                self._insts.append(InstrucaoIR("GUARDAR_IDX", destino=inst.alvo, arg1=idx, arg2=v))
            elif isinstance(inst, InstrucaoSe):
                c = self._emitir_expr(inst.condicao)
                l_senao = self._nova_etq("senao")
                l_fim = self._nova_etq("fimse")
                self._insts.append(InstrucaoIR("SALTAR_SE_ZERO", arg1=c, arg2=l_senao))
                self._emitir_bloco(inst.bloco_entao)
                self._insts.append(InstrucaoIR("SALTAR", arg1=l_fim))
                self._insts.append(InstrucaoIR("ETIQUETA", arg1=l_senao))
                self._emitir_bloco(inst.bloco_senao)
                self._insts.append(InstrucaoIR("ETIQUETA", arg1=l_fim))
            elif isinstance(inst, InstrucaoEnquanto):
                l_ini = self._nova_etq("enq_ini")
                l_fim = self._nova_etq("enq_fim")
                self._insts.append(InstrucaoIR("ETIQUETA", arg1=l_ini))
                c = self._emitir_expr(inst.condicao)
                self._insts.append(InstrucaoIR("SALTAR_SE_ZERO", arg1=c, arg2=l_fim))
                self._pilha_ciclos.append((l_ini, l_fim))
                try:
                    self._emitir_bloco(inst.corpo)
                finally:
                    self._pilha_ciclos.pop()
                self._insts.append(InstrucaoIR("SALTAR", arg1=l_ini))
                self._insts.append(InstrucaoIR("ETIQUETA", arg1=l_fim))
            elif isinstance(inst, InstrucaoParaCada):
                v_ini = self._emitir_expr(inst.inicio)
                self._insts.append(InstrucaoIR("MOVER", destino=inst.nome_variavel, arg1=v_ini))
                v_fim = self._emitir_expr(inst.fim)
                l_ini = self._nova_etq("para_ini")
                l_passo = self._nova_etq("para_passo")
                l_fim = self._nova_etq("para_fim")
                self._insts.append(InstrucaoIR("ETIQUETA", arg1=l_ini))
                t_cmp = self._novo_tmp()
                self._insts.append(InstrucaoIR("BIN_<=", destino=t_cmp, arg1=inst.nome_variavel, arg2=v_fim))
                self._insts.append(InstrucaoIR("SALTAR_SE_ZERO", arg1=t_cmp, arg2=l_fim))
                self._pilha_ciclos.append((l_passo, l_fim))
                try:
                    self._emitir_bloco(inst.corpo)
                finally:
                    self._pilha_ciclos.pop()
                self._insts.append(InstrucaoIR("ETIQUETA", arg1=l_passo))
                t_inc = self._novo_tmp()
                self._insts.append(InstrucaoIR("BIN_+", destino=t_inc, arg1=inst.nome_variavel, arg2="1"))
                self._insts.append(InstrucaoIR("MOVER", destino=inst.nome_variavel, arg1=t_inc))
                self._insts.append(InstrucaoIR("SALTAR", arg1=l_ini))
                self._insts.append(InstrucaoIR("ETIQUETA", arg1=l_fim))
            elif isinstance(inst, InstrucaoQuebrar):
                if self._pilha_ciclos:
                    self._insts.append(InstrucaoIR("SALTAR", arg1=self._pilha_ciclos[-1][1]))
            elif isinstance(inst, InstrucaoContinuar):
                if self._pilha_ciclos:
                    self._insts.append(InstrucaoIR("SALTAR", arg1=self._pilha_ciclos[-1][0]))
            elif isinstance(inst, InstrucaoDevolver):
                v_dev = self._emitir_expr(inst.valor) if inst.valor is not None else None
                self._insts.append(InstrucaoIR("DEVOLVER", arg1=v_dev))
            elif isinstance(inst, InstrucaoLibertarMemoria):
                v = self._emitir_expr(inst.ponteiro)
                self._insts.append(InstrucaoIR("LIBERTAR", arg1=v))
            elif isinstance(inst, InstrucaoExpressao):
                self._emitir_expr(inst.expressao)
            elif isinstance(inst, BlocoMaquina):
                self._insts.append(InstrucaoIR("ASM", extra=(inst.codigo_montagem,)))

    def construir(self, fn: DeclaracaoFuncao) -> FuncaoIR:
        self._insts = []
        self._emitir_bloco(fn.corpo)
        return FuncaoIR(
            nome=fn.nome,
            parametros=tuple(p.nome for p in fn.parametros),
            instrucoes=tuple(self._insts),
        )


def construir_ir_tres_enderecos(programa: Programa) -> list[FuncaoIR]:
    """Converte todas as funções definidas de um programa Nível 2 para representação intermédia de três endereços (TAC)."""
    return [_ConstrutorIR().construir(fn) for fn in programa.funcoes if not fn.eh_externa]


def alocar_registos_linear_scan(
    fn: FuncaoIR,
    registos_fisicos: Sequence[str],
    ignorar_temporarios: bool = False,
) -> tuple[dict[str, str], set[str]]:
    """Alocador de registos por varrimento linear (Poletto e Sarkar).

    Calcula o intervalo de vida `[início, fim]` de cada variável na representação
    intermédia, estende-o ao longo de ciclos e atribui registos físicos por
    ordem crescente de início, despejando para memória (spill) quando os registos
    se esgotam.
    """
    intervalos: dict[str, list[int]] = {}

    def _tocar(nome: str | None, pos: int) -> None:
        if not nome or nome.startswith("__ir_L_") or nome.lstrip("-").isdigit():
            return
        if ignorar_temporarios and nome.startswith("%t"):
            return
        if nome not in intervalos:
            intervalos[nome] = [pos, pos]
        else:
            intervalos[nome][1] = pos

    for p in fn.parametros:
        _tocar(p, 0)

    etq_pos: dict[str, int] = {}
    backedges: list[tuple[int, int]] = []
    for idx, inst in enumerate(fn.instrucoes, start=1):
        if inst.op == "ETIQUETA" and inst.arg1:
            etq_pos[inst.arg1] = idx
            continue
        if inst.op == "SALTAR" and inst.arg1:
            if inst.arg1 in etq_pos:
                backedges.append((etq_pos[inst.arg1], idx))
            continue
        if inst.op == "ASM":
            continue
        if inst.op not in {"CHAMAR", "CONST", "CONST_DEC"}:
            _tocar(inst.arg1, idx)
        if inst.op != "SALTAR_SE_ZERO":
            _tocar(inst.arg2, idx)
        for ex in inst.extra:
            _tocar(ex, idx)
        _tocar(inst.destino, idx)

    # Estende intervalos de vida através de arestas de retorno (backedges) de ciclos (ponto fixo para ciclos aninhados)
    alterado = True
    while alterado:
        alterado = False
        for loop_ini, loop_fim in backedges:
            for _nome, iv in intervalos.items():
                if iv[0] <= loop_ini and iv[1] >= loop_ini and iv[1] < loop_fim:
                    iv[1] = loop_fim
                    alterado = True

    ordenados = sorted(intervalos.items(), key=lambda kv: (kv[1][0], kv[1][1], kv[0]))
    ativos: list[tuple[str, int, str]] = []  # (variável, fim do intervalo, registo físico)
    livres = list(registos_fisicos)
    mapa_regs: dict[str, str] = {}
    spills: set[str] = set()

    for var, (ini, fim) in ordenados:
        ainda_ativos: list[tuple[str, int, str]] = []
        for a_var, a_fim, a_reg in ativos:
            if a_fim < ini:
                livres.append(a_reg)
            else:
                ainda_ativos.append((a_var, a_fim, a_reg))
        ativos = ainda_ativos

        if livres:
            reg = livres.pop(0)
            mapa_regs[var] = reg
            ativos.append((var, fim, reg))
        else:
            # Despejo para memória (spill) do intervalo ativo que termina mais tarde
            ativos.sort(key=lambda item: item[1])
            if ativos and ativos[-1][1] > fim:
                vitima_var, _v_fim, vitima_reg = ativos.pop()
                del mapa_regs[vitima_var]
                spills.add(vitima_var)
                mapa_regs[var] = vitima_reg
                ativos.append((var, fim, vitima_reg))
            else:
                spills.add(var)

    return mapa_regs, spills
