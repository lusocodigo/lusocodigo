"""Análise de operandos, validação ortográfica de registos e reordenação canónica do montador."""

from __future__ import annotations

from collections.abc import Iterable
import unicodedata
from typing import Any

from lusocodigo.nucleo.erros import ErroCodificacao, ErroSintatico
from lusocodigo.nucleo.lexico import TipoToken, Token
from lusocodigo.nucleo.perfis import (
    PerfilCPUResolvido,
    _modulo_requerido_instrucao,
)
from lusocodigo.nucleo.representacao_intermedia import (
    Operando,
    OperandoEtiqueta,
    OperandoImediato,
    OperandoMemoriaBaseDeslocamento,
    OperandoMemoriaDireta,
    OperandoMemoriaIndexada,
    OperandoMemoriaIndireta,
    OperandoRegisto,
)
from lusocodigo.nucleo.tabela import TabelaArquitetura

# Preposições oficiais em minúsculas aceites como separadores neutros de operandos nos Níveis 0.4 e 1.
PREPOSICOES_SEPARADORAS_NIVEL_04: frozenset[str] = frozenset(
    {
        "para",
        "em",
        "de",
        "com",
        "por",
        "a",
        "sobre",
        "no",
        "na",
        "do",
        "da",
        "ao",
    }
)


def _tipo_operando_compativel(op: Operando, tipo_esperado: str) -> bool:
    """Verifica se a natureza sintática do operando corresponde ao tipo esperado numa variante."""
    if tipo_esperado == "registo":
        return isinstance(op, OperandoRegisto)
    if tipo_esperado == "imediato":
        return isinstance(op, OperandoImediato)
    if tipo_esperado == "etiqueta":
        return isinstance(op, (OperandoEtiqueta, OperandoImediato))
    if tipo_esperado == "memoria_indireta":
        return isinstance(op, OperandoMemoriaIndireta)
    if tipo_esperado == "memoria_base_deslocamento":
        return isinstance(op, OperandoMemoriaBaseDeslocamento)
    if tipo_esperado == "memoria_indexada":
        return isinstance(op, OperandoMemoriaIndexada)
    if tipo_esperado == "memoria_direta":
        return isinstance(op, OperandoMemoriaDireta)
    return False


def _reordenar_operandos_para_canonica(
    mnemonica: str,
    operandos: list[Operando],
    tabela: TabelaArquitetura,
    nivel: str,
    instrucoes_meta: dict[str, dict[str, Any]] | None = None,
) -> tuple[Operando, ...]:
    """Permuta operandos da ordem do Nível 0.3 (nativa) ou 0.4/1 (destino no fim) para a ordem canónica."""
    if nivel not in {"0.3", "0.4", "1"} or len(operandos) < 2:
        return tuple(operandos)

    if mnemonica not in tabela.instrucoes:
        if nivel == "1" and instrucoes_meta and mnemonica in instrucoes_meta:
            vars_meta = instrucoes_meta[mnemonica].get("variantes")
            if isinstance(vars_meta, list):
                for var_m in vars_meta:
                    ops_m = var_m.get("operandos") if isinstance(var_m, dict) else None
                    if not isinstance(ops_m, list) or len(ops_m) != len(operandos):
                        continue
                    nomes = tuple(str(o.get("nome", "")) for o in ops_m if isinstance(o, dict))
                    if len(nomes) != len(operandos):
                        continue
                    if len(nomes) == 2:
                        destinos_possiveis = {"destino", "memoria", "endereco", "porta"}
                        origens_possiveis = {
                            "origem",
                            "valor",
                            "memoria",
                            "endereco",
                            "porta",
                            "contagem",
                            "divisor",
                            "ponteiro_z",
                        }
                        if nomes[0] in destinos_possiveis and nomes[1] in origens_possiveis and nomes[1] != "destino":
                            return (operandos[1], operandos[0])
                    elif len(nomes) == 3 and nomes[0] == "destino":
                        return (operandos[2], operandos[0], operandos[1])
        return tuple(operandos)

    def_inst = tabela.instrucoes[mnemonica]
    candidatos_mesmo_tam = [v for v in def_inst.variantes if len(v.operandos) == len(operandos)]
    if not candidatos_mesmo_tam:
        return tuple(operandos)

    primeira_permutada: tuple[Operando, ...] | None = None
    for var in candidatos_mesmo_tam:
        ordem_nivel = tabela.obter_ordem_operandos_nivel(def_inst, var, nivel)
        ordem_canonica = tuple(o.nome for o in var.operandos)
        if ordem_nivel == ordem_canonica:
            reordenados = tuple(operandos)
        else:
            por_nome = dict(zip(ordem_nivel, operandos))
            reordenados = tuple(por_nome[nome] for nome in ordem_canonica)
        if primeira_permutada is None:
            primeira_permutada = reordenados
        if all(
            _tipo_operando_compativel(op, def_op.tipo)
            for op, def_op in zip(reordenados, var.operandos)
        ):
            return reordenados

    return primeira_permutada if primeira_permutada is not None else tuple(operandos)


def _remover_diacriticos(texto: str) -> str:
    """Remove acentos e cedilhas apenas para gerar sugestões em mensagens de erro."""
    normalizado = unicodedata.normalize("NFD", texto)
    return "".join(ch for ch in normalizado if unicodedata.category(ch) != "Mn")


def _sugerir_acentuacao(termo: str, candidatos: Iterable[str]) -> str | None:
    """Procura um candidato equivalente sem acentuação caso falte rigor ortográfico."""
    termo_sem_acento = _remover_diacriticos(termo).upper()
    for candidato in candidatos:
        if candidato != termo and _remover_diacriticos(candidato).upper() == termo_sem_acento:
            return candidato
    return None


def _converter_inteiro(texto: str, linha: int, coluna: int) -> int:
    """Converte um literal inteiro hexadecimal (`0x`), binário (`0b`) ou decimal para `int`."""
    limpo = texto.replace("_", "")
    try:
        if limpo.lower().startswith("0x"):
            return int(limpo, 16)
        if limpo.lower().startswith("0b"):
            return int(limpo, 2)
        return int(limpo, 10)
    except ValueError as erro:
        raise ErroSintatico(
            f"Literal inteiro inválido '{texto}'.",
            linha=linha,
            coluna=coluna,
        ) from erro


def _todos_registos_conhecidos(tabela: TabelaArquitetura) -> list[str]:
    """Lista todos os nomes de registos (universais e específicos) definidos na tabela."""
    return list(tabela.registos_universais.keys()) + list(tabela.registos_especificos.keys())


def _validar_nome_registo_ou_sugerir(
    nome: str,
    tabela: TabelaArquitetura,
    linha: int,
    rejeitar_universais: bool = False,
    nivel_erro: str = "0.3",
) -> None:
    """Valida a ortografia de um registo e proíbe registos universais abstratos nos Níveis 0.3 e 0.4."""
    if tabela.existe_registo(nome):
        if (
            rejeitar_universais
            and nome in tabela.registos_universais
            and nome not in tabela.registos_especificos
        ):
            sugestao_esp = tabela.registos_universais[nome]
            dica = f" Use '{sugestao_esp}'." if sugestao_esp else ""
            rotulo = "Nível 0.3 (Nativo Literal)" if nivel_erro == "0.3" else f"Nível {nivel_erro} (Luso Literal)"
            raise ErroCodificacao(
                f"Registo universal abstrato '{nome}' é proibido no {rotulo}.{dica}",
                linha=linha,
            )
        return
    sugestao = _sugerir_acentuacao(nome, _todos_registos_conhecidos(tabela))
    if sugestao is not None:
        raise ErroCodificacao(
            f"Registo '{nome}' escrito sem rigor ortográfico. Use exatamente '{sugestao}'.",
            linha=linha,
        )


def _analisar_operando_memoria(
    tokens: list[Token],
    pos: int,
    tabela: TabelaArquitetura,
    rejeitar_universais: bool,
    nivel_erro: str,
) -> tuple[Operando, int]:
    """Analisa operandos entre parênteses retos `[...]` (direta, indireta, base+deslocamento ou indexada)."""
    pos += 1
    tok_primeiro = tokens[pos]
    if tok_primeiro.tipo == TipoToken.INTEIRO:
        endereco = _converter_inteiro(
            tok_primeiro.texto, tok_primeiro.linha, tok_primeiro.coluna
        )
        pos += 1
        tok_fecha = tokens[pos]
        if tok_fecha.tipo != TipoToken.FECHA_COLCHETE:
            raise ErroSintatico(
                "Esperado ']' a fechar operando de memória direta.",
                linha=tok_fecha.linha,
                coluna=tok_fecha.coluna,
            )
        return OperandoMemoriaDireta(endereco=endereco), pos + 1

    tok_reg = tok_primeiro
    if tok_reg.tipo != TipoToken.IDENTIFICADOR:
        raise ErroSintatico(
            "Esperado nome de registo base ou endereço após '['.",
            linha=tok_reg.linha,
            coluna=tok_reg.coluna,
        )
    _validar_nome_registo_ou_sugerir(
        tok_reg.texto, tabela, tok_reg.linha, rejeitar_universais=rejeitar_universais, nivel_erro=nivel_erro
    )
    if not tabela.existe_registo(tok_reg.texto):
        raise ErroCodificacao(
            f"Registo base desconhecido '{tok_reg.texto}' em operando de memória.",
            linha=tok_reg.linha,
        )
    pos += 1
    tok_seg = tokens[pos]
    if tok_seg.tipo == TipoToken.FECHA_COLCHETE:
        return OperandoMemoriaIndireta(registo_base=tok_reg.texto), pos + 1

    if tok_seg.tipo not in {TipoToken.MAIS, TipoToken.MENOS}:
        raise ErroSintatico(
            "Esperado ']', '+' ou '-' no operando de memória.",
            linha=tok_seg.linha,
            coluna=tok_seg.coluna,
        )

    sinal = 1 if tok_seg.tipo == TipoToken.MAIS else -1
    pos += 1
    tok_terc = tokens[pos]
    if tok_terc.tipo == TipoToken.INTEIRO:
        valor = sinal * _converter_inteiro(tok_terc.texto, tok_terc.linha, tok_terc.coluna)
        pos += 1
        tok_fecha = tokens[pos]
        if tok_fecha.tipo != TipoToken.FECHA_COLCHETE:
            raise ErroSintatico(
                "Esperado ']' a fechar operando de memória.",
                linha=tok_fecha.linha,
                coluna=tok_fecha.coluna,
            )
        return OperandoMemoriaBaseDeslocamento(registo_base=tok_reg.texto, deslocamento=valor), pos + 1

    if tok_seg.tipo == TipoToken.MAIS and tok_terc.tipo == TipoToken.IDENTIFICADOR:
        _validar_nome_registo_ou_sugerir(
            tok_terc.texto, tabela, tok_terc.linha, rejeitar_universais=rejeitar_universais, nivel_erro=nivel_erro
        )
        if not tabela.existe_registo(tok_terc.texto):
            raise ErroCodificacao(
                f"Registo índice desconhecido '{tok_terc.texto}' em operando de memória.",
                linha=tok_terc.linha,
            )
        pos += 1
        escala = 1
        if tokens[pos].tipo == TipoToken.ASTERISCO:
            pos += 1
            tok_esc = tokens[pos]
            if tok_esc.tipo != TipoToken.INTEIRO:
                raise ErroSintatico(
                    "Esperada escala inteira (1, 2, 4 ou 8) após '*'.",
                    linha=tok_esc.linha,
                    coluna=tok_esc.coluna,
                )
            escala = _converter_inteiro(tok_esc.texto, tok_esc.linha, tok_esc.coluna)
            if escala not in {1, 2, 4, 8}:
                raise ErroSintatico(
                    f"Escala inválida '{escala}' em operando de memória (use 1, 2, 4 ou 8).",
                    linha=tok_esc.linha,
                    coluna=tok_esc.coluna,
                )
            pos += 1

        deslocamento = 0
        if tokens[pos].tipo in {TipoToken.MAIS, TipoToken.MENOS}:
            sinal_disp = 1 if tokens[pos].tipo == TipoToken.MAIS else -1
            pos += 1
            tok_disp = tokens[pos]
            if tok_disp.tipo != TipoToken.INTEIRO:
                raise ErroSintatico(
                    "Esperado deslocamento inteiro após '+' ou '-' em operando de memória.",
                    linha=tok_disp.linha,
                    coluna=tok_disp.coluna,
                )
            deslocamento = sinal_disp * _converter_inteiro(
                tok_disp.texto, tok_disp.linha, tok_disp.coluna
            )
            pos += 1

        tok_fecha = tokens[pos]
        if tok_fecha.tipo != TipoToken.FECHA_COLCHETE:
            raise ErroSintatico(
                "Esperado ']' a fechar operando de memória indexada.",
                linha=tok_fecha.linha,
                coluna=tok_fecha.coluna,
            )
        return (
            OperandoMemoriaIndexada(
                registo_base=tok_reg.texto,
                registo_indice=tok_terc.texto,
                escala=escala,
                deslocamento=deslocamento,
            ),
            pos + 1,
        )

    raise ErroSintatico(
        "Esperado deslocamento inteiro ou registo índice após '+'/'-' em operando de memória.",
        linha=tok_terc.linha,
        coluna=tok_terc.coluna,
    )


def _analisar_operando(
    tokens: list[Token],
    pos: int,
    tabela: TabelaArquitetura,
    registos_extra: frozenset[str] = frozenset(),
    rejeitar_universais: bool = False,
    nivel_erro: str = "0.3",
) -> tuple[Operando, int]:
    """Analisa um operando individual (memória, imediato, registo ou etiqueta) a partir da posição atual."""
    tok = tokens[pos]
    if tok.tipo == TipoToken.ABRE_COLCHETE:
        return _analisar_operando_memoria(
            tokens, pos, tabela, rejeitar_universais=rejeitar_universais, nivel_erro=nivel_erro
        )

    if tok.tipo in {TipoToken.MAIS, TipoToken.MENOS}:
        sinal = 1 if tok.tipo == TipoToken.MAIS else -1
        pos += 1
        tok_num = tokens[pos]
        if tok_num.tipo != TipoToken.INTEIRO:
            raise ErroSintatico(
                "Esperado número inteiro após sinal.",
                linha=tok_num.linha,
                coluna=tok_num.coluna,
            )
        valor = sinal * _converter_inteiro(tok_num.texto, tok_num.linha, tok_num.coluna)
        return OperandoImediato(valor=valor), pos + 1

    if tok.tipo == TipoToken.INTEIRO:
        valor = _converter_inteiro(tok.texto, tok.linha, tok.coluna)
        return OperandoImediato(valor=valor), pos + 1

    if tok.tipo == TipoToken.IDENTIFICADOR:
        _validar_nome_registo_ou_sugerir(
            tok.texto, tabela, tok.linha, rejeitar_universais=rejeitar_universais, nivel_erro=nivel_erro
        )
        if tabela.existe_registo(tok.texto) or tok.texto in registos_extra:
            return OperandoRegisto(nome=tok.texto), pos + 1
        return OperandoEtiqueta(nome=tok.texto), pos + 1

    raise ErroSintatico(
        f"Operando inesperado '{tok.texto}'.",
        linha=tok.linha,
        coluna=tok.coluna,
    )


def _validar_instrucao_nivel_03(
    mnemonica: str,
    linha: int,
    tabela: TabelaArquitetura,
    perfil: PerfilCPUResolvido | None,
    instrucoes_meta: dict[str, dict[str, Any]],
    nivel_erro: str = "0.3",
) -> None:
    """Garante que a instrução existe literalmente no silício do perfil ativo (sem síntese oculta)."""
    rotulo = "Nível 0.3 (Nativo Literal)" if nivel_erro == "0.3" else f"Nível {nivel_erro} (Luso Literal)"
    if perfil is not None and mnemonica in perfil.circuitos_desativados:
        raise ErroCodificacao(
            f"Instrução '{mnemonica}' está desativada no perfil '{perfil.modelo}' e é proibida "
            f"no {rotulo}.",
            linha=linha,
        )

    meta = instrucoes_meta.get(mnemonica, {})
    nativo = meta.get("nativo")
    portatil = meta.get("portatil")
    modulo_req = _modulo_requerido_instrucao(mnemonica, instrucoes_meta)

    if isinstance(nativo, dict) and nativo.get("suportado") is False:
        raise ErroCodificacao(
            f"Instrução '{mnemonica}' não é suportada nativamente no metal no {rotulo}.",
            linha=linha,
        )

    if (
        perfil is not None
        and modulo_req is not None
        and (
            modulo_req in perfil.circuitos_desativados
            or (
                modulo_req not in perfil.modulos_ativos
                and mnemonica not in perfil.circuitos_extra
            )
        )
    ):
        raise ErroCodificacao(
            f"Instrução '{mnemonica}' requer o módulo '{modulo_req}', ausente ou desativado no "
            f"perfil '{perfil.modelo}' (o Nível {nivel_erro} proíbe síntese oculta).",
            linha=linha,
        )

    if nativo is None and portatil is not None:
        raise ErroCodificacao(
            f"Instrução '{mnemonica}' exige síntese portátil, proibida no {rotulo}.",
            linha=linha,
        )

    if mnemonica not in tabela.instrucoes:
        alvo_desc = f"o perfil '{perfil.modelo}'" if perfil is not None else f"a arquitetura '{tabela.metadados.identificador}'"
        raise ErroCodificacao(
            f"Instrução '{mnemonica}' ausente no metal para {alvo_desc} "
            f"(o Nível {nivel_erro} proíbe síntese oculta).",
            linha=linha,
        )
