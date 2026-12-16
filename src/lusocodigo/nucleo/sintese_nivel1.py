"""Síntese portátil de instruções para o Nível 1 do montador LusoCódigo.

Enquanto os Níveis 0.3 e 0.4 garantem correspondência estrita de 1-para-1
com os circuitos físicos do processador — recusando qualquer instrução ausente
no perfil ativo —, o Nível 1 oferece portabilidade através da síntese automática:
quando uma instrução não existe nativamente no modelo de processador escolhido,
o compilador consulta a sua receita `portatil.sequencia_equivalente` na tabela da
arquitetura e expande-a numa sequência equivalente de instruções nativas,
adaptando também registos vetoriais e formas de 3 operandos para 2 operandos.
"""

from __future__ import annotations

from typing import Any

from lusocodigo.nucleo.erros import ErroCodificacao
from lusocodigo.nucleo.representacao_intermedia import InstrucaoMontagem, Operando, OperandoRegisto
from lusocodigo.nucleo.perfis import PerfilCPUResolvido, _modulo_requerido_instrucao
from lusocodigo.nucleo.tabela import TabelaArquitetura

_REGISTOS_ESCALARES_SINTESE: tuple[str, ...] = (
    "acumulador",
    "contador",
    "dados",
    "base",
    "registo_geral_8_64",
    "registo_geral_9_64",
    "registo_geral_10_64",
    "registo_geral_11_64",
    "registo_geral_12_64",
    "registo_geral_13_64",
    "registo_geral_14_64",
    "registo_geral_15_64",
)


def _instrucao_nativa_disponivel(
    mnemonica: str,
    tabela: TabelaArquitetura,
    perfil: PerfilCPUResolvido | None,
    instrucoes_meta: dict[str, dict[str, Any]],
) -> bool:
    """Verifica se uma instrução existe nativamente no circuito do perfil ativo."""
    meta = instrucoes_meta.get(mnemonica, {})
    nativo = meta.get("nativo")
    if isinstance(nativo, dict) and nativo.get("suportado") is False:
        return False
    if perfil is not None:
        if mnemonica in perfil.circuitos_desativados:
            return False
        modulo_req = _modulo_requerido_instrucao(mnemonica, instrucoes_meta)
        if modulo_req is not None:
            if modulo_req in perfil.circuitos_desativados:
                return False
            if (
                modulo_req not in perfil.modulos_ativos
                and mnemonica not in perfil.circuitos_extra
            ):
                return False
    return mnemonica in tabela.instrucoes


def _indice_registo_vetor(nome_reg: str) -> int | None:
    """Extrai o índice numérico de um registo vetorial (por exemplo, `registo_vetor_0_128` -> `0`)."""
    for prefixo in ("registo_vetor_largo_", "registo_vetor_"):
        if nome_reg.startswith(prefixo):
            resto = nome_reg[len(prefixo) :]
            digitos = ""
            for ch in resto:
                if ch.isdigit():
                    digitos += ch
                else:
                    break
            if digitos:
                return int(digitos)
            return None
    return None


def _mapear_registo_sintese(
    nome_reg: str,
    largura_alvo: int | None,
    tabela: TabelaArquitetura,
) -> str:
    """Adapta um registo vetorial largo para um registo de 128 dígitos binários ou escalar equivalente durante a síntese."""
    idx_vec = _indice_registo_vetor(nome_reg)
    if idx_vec is None:
        return nome_reg

    # Se a instrução nativa de destino trabalhar a 128 dígitos binários, rebaixa o registo vetorial largo.
    if largura_alvo == 128:
        cand = f"registo_vetor_{idx_vec}_128"
        if tabela.existe_registo(cand):
            return cand
        return nome_reg

    # Caso o processador não possua extensão vetorial ativa, projeta o índice num registo escalar.
    disponiveis = [r for r in _REGISTOS_ESCALARES_SINTESE if tabela.existe_registo(r)]
    if disponiveis:
        return disponiveis[idx_vec % len(disponiveis)]
    return nome_reg


def _largura_esperada_instrucao(mnem_alvo: str, tabela: TabelaArquitetura) -> int | None:
    """Consulta a largura em dígitos binários esperada no primeiro operando da instrução alvo."""
    if mnem_alvo not in tabela.instrucoes:
        return None
    for var in tabela.instrucoes[mnem_alvo].variantes:
        if var.operandos and var.operandos[0].largura_bits is not None:
            return var.operandos[0].largura_bits
    return None


def _adaptar_operando_sintese(
    operando: Operando,
    largura_alvo: int | None,
    tabela: TabelaArquitetura,
) -> Operando:
    """Adapta um operando de registo para a largura exigida pela instrução sintetizada."""
    if isinstance(operando, OperandoRegisto):
        return OperandoRegisto(nome=_mapear_registo_sintese(operando.nome, largura_alvo, tabela))
    return operando


def _emitir_instrucao_adaptada(
    mnem_alvo: str,
    operandos: tuple[Operando, ...],
    linha: int,
    tabela: TabelaArquitetura,
) -> list[InstrucaoMontagem]:
    """Emite uma instrução nativa ajustando aridade (3 para 2 operandos) e registos quando necessário."""
    if mnem_alvo not in tabela.instrucoes:
        return [InstrucaoMontagem(mnemonica=mnem_alvo, operandos=operandos, linha=linha)]

    definicao = tabela.instrucoes[mnem_alvo]
    contagens_validas = {len(v.operandos) for v in definicao.variantes}
    largura_alvo = _largura_esperada_instrucao(mnem_alvo, tabela)
    adaptados = tuple(_adaptar_operando_sintese(op, largura_alvo, tabela) for op in operandos)

    if len(adaptados) in contagens_validas:
        return [InstrucaoMontagem(mnemonica=mnem_alvo, operandos=adaptados, linha=linha)]

    if 0 in contagens_validas:
        return [InstrucaoMontagem(mnemonica=mnem_alvo, operandos=(), linha=linha)]

    # Em arquiteturas de dois operandos (como x86-64), uma operação de três operandos
    # `op(dst, esq, dir)` é traduzida em `mover(dst, esq)` seguido de `op(dst, dir)`.
    if len(adaptados) == 3 and 2 in contagens_validas:
        dst, esq, dir_op = adaptados
        geradas: list[InstrucaoMontagem] = []
        if dst != esq:
            mnem_mov = "mover_vetor_128" if largura_alvo == 128 else "mover_registo"
            if mnem_mov in tabela.instrucoes:
                geradas.append(
                    InstrucaoMontagem(mnemonica=mnem_mov, operandos=(dst, esq), linha=linha)
                )
        geradas.append(InstrucaoMontagem(mnemonica=mnem_alvo, operandos=(dst, dir_op), linha=linha))
        return geradas

    return [InstrucaoMontagem(mnemonica=mnem_alvo, operandos=adaptados, linha=linha)]


def _sintetizar_instrucao_nivel1(
    mnemonica: str,
    operandos: tuple[Operando, ...],
    linha: int,
    tabela: TabelaArquitetura,
    perfil: PerfilCPUResolvido | None,
    instrucoes_meta: dict[str, dict[str, Any]],
    _visitados: frozenset[str] = frozenset(),
) -> list[InstrucaoMontagem]:
    """Expande recursivamente uma instrução indisponível no equipamento físico (hardware) na sua sequência equivalente."""
    # Previne recursão infinita caso as tabelas definam receitas circulares.
    if mnemonica in _visitados:
        raise ErroCodificacao(
            f"Ciclo de síntese portátil detetado para a instrução '{mnemonica}'.",
            linha=linha,
        )

    meta = instrucoes_meta.get(mnemonica, {})
    portatil = meta.get("portatil")
    sequencia = portatil.get("sequencia_equivalente") if isinstance(portatil, dict) else None
    if not isinstance(sequencia, list) or not sequencia:
        raise ErroCodificacao(
            f"Instrução '{mnemonica}' indisponível no perfil ativo e sem sequência de síntese "
            "no bloco 'portatil'.",
            linha=linha,
        )

    resultado: list[InstrucaoMontagem] = []
    novos_visitados = _visitados | {mnemonica}
    for item_seq in sequencia:
        mnem_bruto = str(item_seq)
        mnem_passo = (
            mnem_bruto
            if (mnem_bruto in instrucoes_meta or mnem_bruto in tabela.instrucoes)
            else mnem_bruto.lower()
        )
        if _instrucao_nativa_disponivel(mnem_passo, tabela, perfil, instrucoes_meta):
            resultado.extend(_emitir_instrucao_adaptada(mnem_passo, operandos, linha, tabela))
        else:
            sub = _sintetizar_instrucao_nivel1(
                mnemonica=mnem_passo,
                operandos=operandos,
                linha=linha,
                tabela=tabela,
                perfil=perfil,
                instrucoes_meta=instrucoes_meta,
                _visitados=novos_visitados,
            )
            resultado.extend(sub)
    return resultado
