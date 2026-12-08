"""Síntese portátil de instruções para o Nível 1 do montador LusoCódigo."""

from __future__ import annotations

from typing import Any

from nucleo.erros import ErroCodificacao
from nucleo.modelo_ir import InstrucaoMontagem, Operando, OperandoRegisto
from nucleo.perfis import PerfilCPUResolvido, _modulo_requerido_instrucao
from nucleo.tabela import TabelaArquitetura

_REGISTOS_ESCALARES_SINTESE: tuple[str, ...] = (
    "ACUMULADOR",
    "CONTADOR",
    "DADOS",
    "BASE",
    "REGISTO_R8_64",
    "REGISTO_R9_64",
    "REGISTO_R10_64",
    "REGISTO_R11_64",
    "REGISTO_R12_64",
    "REGISTO_R13_64",
    "REGISTO_R14_64",
    "REGISTO_R15_64",
)


def _instrucao_nativa_disponivel(
    mnemonica: str,
    tabela: TabelaArquitetura,
    perfil: PerfilCPUResolvido | None,
    instrucoes_meta: dict[str, dict[str, Any]],
) -> bool:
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
    if nome_reg.startswith(("REGISTO_XMM", "REGISTO_YMM")):
        resto = nome_reg[len("REGISTO_XMM") :]
        digitos = ""
        for ch in resto:
            if ch.isdigit():
                digitos += ch
            else:
                break
        if digitos:
            return int(digitos)
    return None


def _mapear_registo_sintese(
    nome_reg: str,
    largura_alvo: int | None,
    tabela: TabelaArquitetura,
) -> str:
    idx_vec = _indice_registo_vetor(nome_reg)
    if idx_vec is None:
        return nome_reg

    if largura_alvo == 128:
        cand = f"REGISTO_XMM{idx_vec}_128"
        if tabela.existe_registo(cand):
            return cand
        return nome_reg

    disponiveis = [r for r in _REGISTOS_ESCALARES_SINTESE if tabela.existe_registo(r)]
    if disponiveis:
        return disponiveis[idx_vec % len(disponiveis)]
    return nome_reg


def _largura_esperada_instrucao(mnem_alvo: str, tabela: TabelaArquitetura) -> int | None:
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
    if isinstance(operando, OperandoRegisto):
        return OperandoRegisto(nome=_mapear_registo_sintese(operando.nome, largura_alvo, tabela))
    return operando


def _emitir_instrucao_adaptada(
    mnem_alvo: str,
    operandos: tuple[Operando, ...],
    linha: int,
    tabela: TabelaArquitetura,
) -> list[InstrucaoMontagem]:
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

    if len(adaptados) == 3 and 2 in contagens_validas:
        dst, esq, dir_op = adaptados
        geradas: list[InstrucaoMontagem] = []
        if dst != esq:
            mnem_mov = "MOVER_VETOR_128" if largura_alvo == 128 else "MOVER_REGISTO"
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
        mnem_passo = str(item_seq)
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
