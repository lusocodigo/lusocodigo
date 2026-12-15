"""Montador da linguagem LusoCódigo (.luso) com rigor ortográfico estrito e perfis de processador.

Este módulo implementa a ponte entre o código-fonte de baixo nível e a
representação intermédia ou código de máquina direto, integrando a cadeia
pedagógica de conversão direta bidirecional (`1 ↔ 0.4 ↔ 0.3 ↔ 0.2 ↔ 0.1`):
- **Nível 1 (Linguagem de Montagem Multi-Arquitetura / Portátil)**: permite
  registos universais (`acumulador`, `contador`, …), registos de extensões,
  ordem uniforme com destino no fim (`origem → destino`) sem parênteses,
  separadores por preposição oficial ou vírgula e síntese automática de
  instruções indisponíveis (via `sintese_nivel1.py`), aceitando ainda blocos
  explícitos `montagem ... fim montagem` ou `nativo ... fim nativo` onde vigora
  temporariamente o rigor estrito de 1-para-1;
- **Nível 0.4 (Linguagem de Montagem Luso — Ordem Uniforme)**: correspondência
  estrita 1-para-1 com a arquitetura e o modelo escolhidos em `.arquitetura` e
  `.modelo` (sem registos universais nem síntese oculta), com ordem uniforme de
  operandos com o destino sempre no fim (`origem → destino` e
  `esquerda, direita → destino`) e separadores neutros por vírgula ou preposição;
- **Nível 0.3 (Linguagem de Montagem Clássica de Processador)**: correspondência
  estrita 1-para-1 com a arquitetura e o modelo escolhidos em `.arquitetura` e
  `.modelo`, usando exclusivamente vírgulas (`,`) e a ordem nativa dos operandos
  da arquitetura (incluindo `origem, destino` em `guardar_memória` no ARM64 e
  RISC-V), sem registos universais nem síntese oculta;
- **Nível 0.2 (Hexadecimal Direto)**: tradução direta, octeto a octeto, do
  Nível 0.3 para dígitos hexadecimais literais (pares `0-9`, `A-F`), utilizável
  tanto como vista pedagógica quanto como entrada direta para verificação ou
  conversão para cima e para baixo;
- **Nível 0.1 (Binário Direto e Visual)**: conversão direta para dígitos binários
  literais (`0` e `1`, agrupados em octetos de oito dígitos; com opção de
  visualização gráfica em texto `█`/`░` no tradutor e no Raio-X), igualmente
  utilizável como entrada direta para verificação ou conversão.
"""

from __future__ import annotations

import functools
import json
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nucleo.erros import ErroCodificacao, ErroLusoCodigo, ErroSintatico
from nucleo.lexico import TipoToken, Token, analisar_lexico
from nucleo.representacao_intermedia import (
    DefinicaoEtiqueta,
    DiretivaDados,
    DiretivaOrigem,
    InstrucaoMontagem,
    ItemPrograma,
    Operando,
    OperandoEtiqueta,
    OperandoImediato,
    OperandoMemoriaBaseDeslocamento,
    OperandoMemoriaDireta,
    OperandoMemoriaIndexada,
    OperandoMemoriaIndireta,
    OperandoRegisto,
    ResultadoBinario,
)
from nucleo.motor_binario import MotorBinario
from nucleo.tabela import (
    TabelaArquitetura,
    _ler_json_tabela,
    _mesclar_fragmento_dados,
    _resolver_caminho_extensao,
    carregar_tabela_arquivo,
    carregar_tabela_dados,
)

from nucleo.perfis import (
    NIVEIS_SUPORTADOS as NIVEIS_SUPORTADOS,
    _DIR_PERFIS_PADRAO as _DIR_PERFIS_PADRAO,
    _DIR_TABELAS_PADRAO as _DIR_TABELAS_PADRAO,
    _RAIZ_PROJETO as _RAIZ_PROJETO,
    DiretivasCabecalho as DiretivasCabecalho,
    PerfilCPUResolvido as PerfilCPUResolvido,
    _carregar_dados_base_sem_extensoes as _carregar_dados_base_sem_extensoes,
    _identificador_extensao_modulo as _identificador_extensao_modulo,
    _limpar_argumento_diretiva as _limpar_argumento_diretiva,
    _modulo_requerido_instrucao as _modulo_requerido_instrucao,
    _obter_metadados_arquitetura as _obter_metadados_arquitetura,
    _unir_ordenado as _unir_ordenado,
    carregar_tabela_para_perfil as carregar_tabela_para_perfil,
    extrair_diretivas_cabecalho as extrair_diretivas_cabecalho,
    resolver_perfil_cpu as resolver_perfil_cpu,
)
from nucleo.sintese_nivel1 import (
    _REGISTOS_ESCALARES_SINTESE as _REGISTOS_ESCALARES_SINTESE,
    _adaptar_operando_sintese as _adaptar_operando_sintese,
    _emitir_instrucao_adaptada as _emitir_instrucao_adaptada,
    _indice_registo_vetor as _indice_registo_vetor,
    _instrucao_nativa_disponivel as _instrucao_nativa_disponivel,
    _largura_esperada_instrucao as _largura_esperada_instrucao,
    _mapear_registo_sintese as _mapear_registo_sintese,
    _sintetizar_instrucao_nivel1 as _sintetizar_instrucao_nivel1,
)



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
        # Nos Níveis 0.3 e 0.4 (1-para-1 com o processador), o programador deve nomear
        # explicitamente o registo físico (específico) do chip sem abstrações implícitas.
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

    # Operandos entre parênteses retos `[...]` representam acessos à memória e podem assumir
    # quatro formas: direta `[0x1000]`, indireta `[base]`, base+deslocamento `[base +/- N]`
    # ou indexada `[base + índice * escala +/- N]`.
    if tok.tipo == TipoToken.ABRE_COLCHETE:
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

        if tok_seg.tipo in {TipoToken.MAIS, TipoToken.MENOS}:
            sinal = 1 if tok_seg.tipo == TipoToken.MAIS else -1
            pos += 1
            tok_terc = tokens[pos]
            if tok_terc.tipo == TipoToken.INTEIRO:
                valor = sinal * _converter_inteiro(
                    tok_terc.texto, tok_terc.linha, tok_terc.coluna
                )
                pos += 1
                tok_fecha = tokens[pos]
                if tok_fecha.tipo != TipoToken.FECHA_COLCHETE:
                    raise ErroSintatico(
                        "Esperado ']' a fechar operando de memória.",
                        linha=tok_fecha.linha,
                        coluna=tok_fecha.coluna,
                    )
                return (
                    OperandoMemoriaBaseDeslocamento(registo_base=tok_reg.texto, deslocamento=valor),
                    pos + 1,
                )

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

        raise ErroSintatico(
            "Esperado ']', '+' ou '-' no operando de memória.",
            linha=tok_seg.linha,
            coluna=tok_seg.coluna,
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

    # Um identificador fora de parênteses retos corresponde a um registo conhecido
    # ou, caso contrário, a uma referência simbólica para uma etiqueta.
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





def _resolver_contexto_montagem(
    codigo_fonte: str,
    tabela: TabelaArquitetura | None,
    perfil: PerfilCPUResolvido | None,
    diretorio_perfis: Path | None,
    diretorio_tabelas: Path | None,
) -> tuple[DiretivasCabecalho, str, TabelaArquitetura, PerfilCPUResolvido | None]:
    """Lê diretivas do cabeçalho e resolve a tabela de arquitetura e o perfil do processador."""
    cabecalho, codigo_limpo = extrair_diretivas_cabecalho(codigo_fonte)
    dir_tabs = diretorio_tabelas or _DIR_TABELAS_PADRAO

    perfil_ativo = perfil
    if perfil_ativo is None and cabecalho.modelo is not None:
        perfil_ativo = resolver_perfil_cpu(cabecalho.modelo, diretorio_perfis=diretorio_perfis)

    if cabecalho.arquitetura is not None and perfil_ativo is not None:
        if cabecalho.arquitetura != perfil_ativo.arquitetura:
            raise ErroCodificacao(
                f"Diretiva '.arquitetura {cabecalho.arquitetura}' incompatível com o modelo "
                f"'{perfil_ativo.modelo}' ({perfil_ativo.arquitetura}).",
                linha=cabecalho.linha_arquitetura,
            )

    if cabecalho.nivel in {"0.3", "0.4"}:
        rotulo_cab = "Nível 0.3 (Nativo Literal)" if cabecalho.nivel == "0.3" else "Nível 0.4 (Luso Literal)"
        if cabecalho.arquitetura is None and perfil_ativo is None:
            raise ErroCodificacao(
                f"O {rotulo_cab} exige a diretiva '.arquitetura'.",
                linha=cabecalho.linha_nivel,
            )
        if perfil_ativo is None:
            raise ErroCodificacao(
                f"O {rotulo_cab} exige a diretiva '.modelo'.",
                linha=cabecalho.linha_nivel,
            )

    tabela_efetiva = tabela
    if tabela_efetiva is None:
        if perfil_ativo is not None:
            tabela_efetiva = carregar_tabela_para_perfil(
                perfil_ativo,
                tabela_base=None,
                diretorio_tabelas=dir_tabs,
            )
        elif cabecalho.arquitetura is not None:
            tabela_efetiva = carregar_tabela_arquivo(dir_tabs / f"{cabecalho.arquitetura}.json")
        elif cabecalho.nivel in {"0.1", "0.2"} and (dir_tabs / "x86_64.json").is_file():
            tabela_efetiva = carregar_tabela_arquivo(dir_tabs / "x86_64.json")
        else:
            raise ErroCodificacao(
                "Tabela de arquitetura não fornecida e diretivas '.arquitetura'/'.modelo' ausentes."
            )
    else:
        if (
            cabecalho.arquitetura is not None
            and cabecalho.arquitetura != tabela_efetiva.metadados.identificador
        ):
            raise ErroCodificacao(
                f"Diretiva '.arquitetura {cabecalho.arquitetura}' incompatível com a tabela "
                f"'{tabela_efetiva.metadados.identificador}'.",
                linha=cabecalho.linha_arquitetura,
            )
        if perfil_ativo is not None:
            tabela_efetiva = carregar_tabela_para_perfil(
                perfil_ativo,
                tabela_base=tabela_efetiva,
                diretorio_tabelas=dir_tabs,
            )

    return cabecalho, codigo_limpo, tabela_efetiva, perfil_ativo


def analisar_montagem(
    codigo_fonte: str,
    tabela: TabelaArquitetura,
    perfil: PerfilCPUResolvido | None = None,
    diretorio_perfis: Path | None = None,
    diretorio_tabelas: Path | None = None,
) -> list[ItemPrograma]:
    """Analisa código de linguagem de montagem LusoCódigo (Níveis 0.x/1) e devolve itens de representação intermédia validados."""
    cabecalho, codigo_limpo, tabela_efetiva, perfil_ativo = _resolver_contexto_montagem(
        codigo_fonte=codigo_fonte,
        tabela=tabela,
        perfil=perfil,
        diretorio_perfis=diretorio_perfis,
        diretorio_tabelas=diretorio_tabelas,
    )
    dir_tabs = str((diretorio_tabelas or _DIR_TABELAS_PADRAO).resolve())
    instrucoes_meta, registos_extra = _obter_metadados_arquitetura(
        tabela_efetiva.metadados.identificador,
        dir_tabs,
    )
    nivel_efetivo = cabecalho.nivel or "1"

    tokens = analisar_lexico(codigo_limpo)
    itens: list[ItemPrograma] = []
    pilha_blocos: list[tuple[str, int]] = []
    pos = 0

    while tokens[pos].tipo != TipoToken.FIM_FICHEIRO:
        if tokens[pos].tipo == TipoToken.NOVA_LINHA:
            pos += 1
            continue

        tok_atual = tokens[pos]
        if tok_atual.tipo != TipoToken.IDENTIFICADOR:
            raise ErroSintatico(
                f"Esperada instrução ou etiqueta, encontrado '{tok_atual.texto}'.",
                linha=tok_atual.linha,
                coluna=tok_atual.coluna,
            )

        # Definição de etiqueta simbólica (`nome:`), podendo ser seguida de uma instrução na mesma linha.
        if tokens[pos + 1].tipo == TipoToken.DOIS_PONTOS:
            itens.append(DefinicaoEtiqueta(nome=tok_atual.texto, linha=tok_atual.linha))
            pos += 2
            if tokens[pos].tipo in {TipoToken.NOVA_LINHA, TipoToken.FIM_FICHEIRO}:
                continue
            tok_atual = tokens[pos]
            if tok_atual.tipo != TipoToken.IDENTIFICADOR:
                raise ErroSintatico(
                    f"Esperada instrução após etiqueta, encontrado '{tok_atual.texto}'.",
                    linha=tok_atual.linha,
                    coluna=tok_atual.coluna,
                )

        # Os blocos `montagem`/`nativo` forçam temporariamente o modo literal de Nível 0.3
        # dentro de um programa de Nível 1, permitindo misturar código portátil e código nativo exato.
        mnemonica = tok_atual.texto
        if mnemonica in {"montagem", "nativo"}:
            if tokens[pos + 1].tipo not in {TipoToken.NOVA_LINHA, TipoToken.FIM_FICHEIRO}:
                tok_err = tokens[pos + 1]
                raise ErroSintatico(
                    f"Esperado fim de linha após abertura de bloco '{mnemonica}', encontrado '{tok_err.texto}'.",
                    linha=tok_err.linha,
                    coluna=tok_err.coluna,
                )
            pilha_blocos.append((mnemonica, tok_atual.linha))
            pos += 1
            if tokens[pos].tipo == TipoToken.NOVA_LINHA:
                pos += 1
            continue

        if mnemonica == "fim":
            tok_alvo = tokens[pos + 1]
            if tok_alvo.tipo != TipoToken.IDENTIFICADOR or tok_alvo.texto not in {"montagem", "nativo"}:
                raise ErroSintatico(
                    f"Esperado 'montagem' ou 'nativo' após 'fim', encontrado '{tok_alvo.texto}'.",
                    linha=tok_alvo.linha,
                    coluna=tok_alvo.coluna,
                )
            if not pilha_blocos:
                raise ErroSintatico(
                    f"Fecho de bloco 'fim {tok_alvo.texto}' sem bloco correspondente aberto.",
                    linha=tok_atual.linha,
                    coluna=tok_atual.coluna,
                )
            tipo_aberto, linha_aberto = pilha_blocos[-1]
            if tipo_aberto != tok_alvo.texto:
                raise ErroSintatico(
                    f"Esperado 'fim {tipo_aberto}' para fechar o bloco da linha {linha_aberto}, "
                    f"encontrado 'fim {tok_alvo.texto}'.",
                    linha=tok_atual.linha,
                    coluna=tok_atual.coluna,
                )
            if tokens[pos + 2].tipo not in {TipoToken.NOVA_LINHA, TipoToken.FIM_FICHEIRO}:
                tok_err = tokens[pos + 2]
                raise ErroSintatico(
                    f"Esperado fim de linha após 'fim {tok_alvo.texto}', encontrado '{tok_err.texto}'.",
                    linha=tok_err.linha,
                    coluna=tok_err.coluna,
                )
            pilha_blocos.pop()
            pos += 2
            if tokens[pos].tipo == TipoToken.NOVA_LINHA:
                pos += 1
            continue

        # Dentro de um bloco `montagem` ou `nativo` vigora sempre o rigor literal 1-para-1
        # (preservando o Nível 0.4 caso o ficheiro já esteja em 0.4, ou impondo 0.3 dentro de Nível 1).
        nivel_corrente = (
            nivel_efetivo
            if (pilha_blocos and nivel_efetivo in {"0.3", "0.4"})
            else ("0.3" if pilha_blocos else nivel_efetivo)
        )
        # Diretivas de programação direta no equipamento físico: `origem` fixa o endereço atual
        # e `octetos`/`palavras` emitem dados literais diretamente no fluxo binário.
        if mnemonica in {"origem", "octetos", "palavras"}:
            pos += 1
            if tokens[pos].tipo == TipoToken.ABRE_PARENTESE:
                exemplo = "origem 0x100" if mnemonica == "origem" else f"{mnemonica} 0x90"
                raise ErroSintatico(
                    f"Sintaxe com parênteses não é permitida em diretivas (encontrado '{mnemonica}('). "
                    f"Escreva sem parênteses, por exemplo: '{exemplo}'.",
                    linha=tokens[pos].linha,
                    coluna=tokens[pos].coluna,
                )
            if mnemonica == "origem":
                tok_addr = tokens[pos]
                if tok_addr.tipo != TipoToken.INTEIRO:
                    raise ErroSintatico(
                        "Diretiva 'origem' espera um endereço inteiro.",
                        linha=tok_addr.linha,
                        coluna=tok_addr.coluna,
                    )
                endereco = _converter_inteiro(tok_addr.texto, tok_addr.linha, tok_addr.coluna)
                pos += 1
                if tokens[pos].tipo not in {TipoToken.NOVA_LINHA, TipoToken.FIM_FICHEIRO}:
                    raise ErroSintatico("Esperado fim de linha após origem.", linha=tokens[pos].linha, coluna=tokens[pos].coluna)
                itens.append(DiretivaOrigem(endereco=endereco, linha=tok_atual.linha))
                if tokens[pos].tipo == TipoToken.NOVA_LINHA:
                    pos += 1
                continue

            buf_dados = bytearray()
            endian_dados = "little" if tabela_efetiva.ordem_bytes.dados == "little_endian" else "big"
            while True:
                tok_val = tokens[pos]
                if tok_val.tipo == TipoToken.TEXTO and mnemonica == "octetos":
                    buf_dados.extend(tok_val.texto.encode("utf-8"))
                    pos += 1
                elif tok_val.tipo in {TipoToken.INTEIRO, TipoToken.MENOS, TipoToken.MAIS}:
                    sinal = 1
                    if tok_val.tipo in {TipoToken.MENOS, TipoToken.MAIS}:
                        sinal = -1 if tok_val.tipo == TipoToken.MENOS else 1
                        pos += 1
                        tok_val = tokens[pos]
                    if tok_val.tipo != TipoToken.INTEIRO:
                        raise ErroSintatico(
                            f"Esperado inteiro em '{mnemonica}'.",
                            linha=tok_val.linha,
                            coluna=tok_val.coluna,
                        )
                    valor_d = sinal * _converter_inteiro(tok_val.texto, tok_val.linha, tok_val.coluna)
                    pos += 1
                    if mnemonica == "octetos":
                        if not (-128 <= valor_d <= 255):
                            raise ErroCodificacao(
                                f"Valor {valor_d} fora do intervalo de 1 byte.",
                                linha=tok_val.linha,
                            )
                        buf_dados.extend(valor_d.to_bytes(1, byteorder="little", signed=valor_d < 0))
                    else:
                        if not (-32768 <= valor_d <= 65535):
                            raise ErroCodificacao(
                                f"Valor {valor_d} fora do intervalo de palavra de 16 bits.",
                                linha=tok_val.linha,
                            )
                        buf_dados.extend(
                            valor_d.to_bytes(
                                2,
                                byteorder="little" if endian_dados == "little" else "big",
                                signed=valor_d < 0,
                            )
                        )
                else:
                    raise ErroSintatico(
                        f"Operando inválido '{tok_val.texto}' em '{mnemonica}'.",
                        linha=tok_val.linha,
                        coluna=tok_val.coluna,
                    )
                if tokens[pos].tipo == TipoToken.VIRGULA:
                    pos += 1
                    continue
                break
            if tokens[pos].tipo not in {TipoToken.NOVA_LINHA, TipoToken.FIM_FICHEIRO}:
                raise ErroSintatico(f"Esperado fim de linha após {mnemonica}.", linha=tokens[pos].linha, coluna=tokens[pos].coluna)
            itens.append(DiretivaDados(dados=bytes(buf_dados), linha=tok_atual.linha))
            if tokens[pos].tipo == TipoToken.NOVA_LINHA:
                pos += 1
            continue

        tem_meta_portatil = (
            mnemonica in instrucoes_meta
            and (
                "portatil" in instrucoes_meta[mnemonica]
                or "nativo" in instrucoes_meta[mnemonica]
            )
        )
        if mnemonica not in tabela_efetiva.instrucoes and not (
            nivel_corrente == "1" and tem_meta_portatil
        ):
            sugestao = _sugerir_acentuacao(mnemonica, tabela_efetiva.instrucoes.keys())
            if sugestao is not None:
                raise ErroCodificacao(
                    f"Instrução '{mnemonica}' escrita sem rigor ortográfico. "
                    f"Use exatamente '{sugestao}'.",
                    linha=tok_atual.linha,
                )
            # Nos Níveis 0.3 e 0.4, produz um diagnóstico específico se a instrução exigir síntese ou extensão.
            if nivel_corrente in {"0.3", "0.4"}:
                _validar_instrucao_nivel_03(
                    mnemonica=mnemonica,
                    linha=tok_atual.linha,
                    tabela=tabela_efetiva,
                    perfil=perfil_ativo,
                    instrucoes_meta=instrucoes_meta,
                    nivel_erro=nivel_corrente,
                )
            raise ErroCodificacao(
                f"Instrução desconhecida '{mnemonica}' para a arquitetura "
                f"'{tabela_efetiva.metadados.identificador}'.",
                linha=tok_atual.linha,
            )

        pos += 1
        operandos: list[Operando] = []
        regs_extras_op = registos_extra if nivel_corrente == "1" else frozenset()
        rejeitar_univ_op = nivel_corrente in {"0.3", "0.4"}
        aceita_preposicoes = nivel_corrente in {"0.4", "1"}

        def _eh_separador_preposicao(indice_tok: int) -> bool:
            tok_sep = tokens[indice_tok]
            if tok_sep.tipo != TipoToken.IDENTIFICADOR:
                return False
            if tok_sep.texto not in PREPOSICOES_SEPARADORAS_NIVEL_04:
                return False
            prox = tokens[indice_tok + 1]
            return prox.tipo not in {
                TipoToken.NOVA_LINHA,
                TipoToken.FIM_FICHEIRO,
                TipoToken.VIRGULA,
            }

        # Modelo único sem parênteses nos Níveis 0.3, 0.4 e 1.
        # Nos Níveis 0.4 e 1, além da vírgula (','), preposições oficiais em minúsculas funcionam como separador neutro.
        # No Nível 0.3 (Clássico), apenas a vírgula (',') é aceite.
        if tokens[pos].tipo == TipoToken.ABRE_PARENTESE:
            tok_par = tokens[pos]
            if nivel_corrente == "0.3":
                raise ErroSintatico(
                    f"Sintaxe com parênteses não é permitida no Nível 0.3 (encontrado '{mnemonica}('). "
                    f"Escreva os operandos sem parênteses e separados por vírgula, por exemplo: '{mnemonica} registo_acumulador_64, 0'.",
                    linha=tok_par.linha,
                    coluna=tok_par.coluna,
                )
            raise ErroSintatico(
                f"Sintaxe com parênteses não é permitida no Nível {nivel_corrente} (encontrado '{mnemonica}('). "
                f"Escreva os operandos sem parênteses, por exemplo: '{mnemonica} 0 para acumulador'.",
                linha=tok_par.linha,
                coluna=tok_par.coluna,
            )
        if tokens[pos].tipo not in {TipoToken.NOVA_LINHA, TipoToken.FIM_FICHEIRO}:
            while True:
                operando, pos = _analisar_operando(
                    tokens,
                    pos,
                    tabela_efetiva,
                    registos_extra=regs_extras_op,
                    rejeitar_universais=rejeitar_univ_op,
                    nivel_erro=nivel_corrente,
                )
                operandos.append(operando)
                if tokens[pos].tipo == TipoToken.VIRGULA:
                    pos += 1
                    continue
                if aceita_preposicoes and _eh_separador_preposicao(pos):
                    pos += 1
                    continue
                break

        if tokens[pos].tipo not in {TipoToken.NOVA_LINHA, TipoToken.FIM_FICHEIRO}:
            tok_err = tokens[pos]
            if nivel_corrente == "0.3" and _eh_separador_preposicao(pos):
                raise ErroSintatico(
                    f"Preposição '{tok_err.texto}' não é permitida no Nível 0.3; "
                    "use ',' no Nível 0.3 ou passe para o Nível 0.4 ou 1.",
                    linha=tok_err.linha,
                    coluna=tok_err.coluna,
                )
            if (
                nivel_corrente in {"0.4", "1"}
                and tok_err.tipo == TipoToken.IDENTIFICADOR
                and tok_err.texto.lower() in PREPOSICOES_SEPARADORAS_NIVEL_04
                and tok_err.texto != tok_err.texto.lower()
            ):
                raise ErroSintatico(
                    f"Preposição '{tok_err.texto}' deve ser escrita em minúsculas ('{tok_err.texto.lower()}').",
                    linha=tok_err.linha,
                    coluna=tok_err.coluna,
                )
            raise ErroSintatico(
                f"Esperado fim de linha ou ',', encontrado '{tok_err.texto}'.",
                linha=tok_err.linha,
                coluna=tok_err.coluna,
            )

        # Normaliza a ordem dos operandos do Nível 0.3 (nativa) ou Níveis 0.4/1 (destino no fim)
        # para a ordem canónica interna esperada pelo motor binário.
        operandos_canonicos = _reordenar_operandos_para_canonica(
            mnemonica=mnemonica,
            operandos=operandos,
            tabela=tabela_efetiva,
            nivel=nivel_corrente,
            instrucoes_meta=instrucoes_meta,
        )

        # Distinção fundamental entre Níveis 0.3/0.4 (1-para-1 literal) e Nível 1 (síntese portátil):
        # nos Níveis 0.3 e 0.4 validamos que a instrução existe no equipamento físico do perfil;
        # no Nível 1, se faltar nativamente, recorremos a `_sintetizar_instrucao_nivel1`.
        if nivel_corrente in {"0.3", "0.4"}:
            _validar_instrucao_nivel_03(
                mnemonica=mnemonica,
                linha=tok_atual.linha,
                tabela=tabela_efetiva,
                perfil=perfil_ativo,
                instrucoes_meta=instrucoes_meta,
                nivel_erro=nivel_corrente,
            )
            itens.append(
                InstrucaoMontagem(
                    mnemonica=mnemonica,
                    operandos=operandos_canonicos,
                    linha=tok_atual.linha,
                )
            )
        elif nivel_corrente == "1" and not _instrucao_nativa_disponivel(
            mnemonica, tabela_efetiva, perfil_ativo, instrucoes_meta
        ):
            meta_mnem = instrucoes_meta.get(mnemonica, {})
            nativo_meta = meta_mnem.get("nativo")
            portatil_meta = meta_mnem.get("portatil")
            tem_seq = isinstance(portatil_meta, dict) and bool(
                portatil_meta.get("sequencia_equivalente")
            )
            if (
                isinstance(nativo_meta, dict)
                and nativo_meta.get("suportado") is False
                and mnemonica in tabela_efetiva.instrucoes
                and not tem_seq
            ):
                itens.append(
                    InstrucaoMontagem(
                        mnemonica=mnemonica,
                        operandos=operandos_canonicos,
                        linha=tok_atual.linha,
                    )
                )
            else:
                itens.extend(
                    _sintetizar_instrucao_nivel1(
                        mnemonica=mnemonica,
                        operandos=operandos_canonicos,
                        linha=tok_atual.linha,
                        tabela=tabela_efetiva,
                        perfil=perfil_ativo,
                        instrucoes_meta=instrucoes_meta,
                    )
                )
        else:
            itens.append(
                InstrucaoMontagem(
                    mnemonica=mnemonica,
                    operandos=operandos_canonicos,
                    linha=tok_atual.linha,
                )
            )
        if tokens[pos].tipo == TipoToken.NOVA_LINHA:
            pos += 1

    if pilha_blocos:
        tipo_aberto, linha_aberto = pilha_blocos[-1]
        raise ErroSintatico(
            f"Bloco '{tipo_aberto}' aberto na linha {linha_aberto} não foi fechado com 'fim {tipo_aberto}'.",
            linha=linha_aberto,
            coluna=1,
        )

    return itens


def _remover_comentario_linha_bruta(linha: str) -> str:
    """Remove comentários `;` ou `//` numa linha bruta dos Níveis 0.1 (binário) e 0.2 (hexadecimal)."""
    pos_pv = linha.find(";")
    pos_barras = linha.find("//")
    cortes = [p for p in (pos_pv, pos_barras) if p != -1]
    if cortes:
        return linha[: min(cortes)]
    return linha


def _montar_nivel_01_ou_02(
    codigo_limpo: str,
    nivel: str,
    tabela_efetiva: TabelaArquitetura,
    endereco_base: int,
    simbolos_globais: tuple[str, ...],
) -> ResultadoBinario:
    """Converte entrada literal de Nível 0.1 (binário) ou Nível 0.2 (hexadecimal) em octetos.

    Estes dois níveis permitem tanto a escrita direta de bits/hexadecimal como a
    posterior verificação contra o Nível 0.3 (`verificar_contra_nivel03` ou
    `lusocodigo verificar <f> contra <f03>`) e a conversão bidirecional para
    `0.1`, `0.2`, `0.3` ou `1` (`converter_para_nivel`).
    """
    digitos: list[str] = []
    ultima_linha = 1
    validos = {"0", "1"} if nivel == "0.1" else set("0123456789abcdefABCDEF")

    for num_linha, linha in enumerate(codigo_limpo.splitlines(), start=1):
        sem_coment = _remover_comentario_linha_bruta(linha)
        for ch in sem_coment:
            if ch.isspace():
                continue
            if ch not in validos:
                desc = (
                    "apenas bits '0' e '1'"
                    if nivel == "0.1"
                    else "apenas dígitos hexadecimais (0-9, A-F)"
                )
                raise ErroCodificacao(
                    f"Caractere inválido '{ch}' no Nível {nivel} ({desc} são permitidos).",
                    linha=num_linha,
                )
            digitos.append(ch)
            ultima_linha = num_linha

    junto = "".join(digitos)
    if nivel == "0.1":
        if len(junto) % 8 != 0:
            raise ErroCodificacao(
                f"Quantidade total de bits ({len(junto)}) no Nível 0.1 deve ser múltipla de 8.",
                linha=ultima_linha,
            )
        codigo_bytes = bytes(int(junto[i : i + 8], 2) for i in range(0, len(junto), 8))
    else:
        if len(junto) % 2 != 0:
            raise ErroCodificacao(
                f"Quantidade de dígitos hexadecimais ({len(junto)}) no Nível 0.2 deve ser par.",
                linha=ultima_linha,
            )
        codigo_bytes = bytes.fromhex(junto)

    return ResultadoBinario(
        codigo=codigo_bytes,
        simbolos={},
        tabela=tabela_efetiva,
        endereco_base=endereco_base,
        simbolos_globais=list(simbolos_globais),
    )


def montar_codigo_fonte(
    codigo_fonte: str,
    tabela: TabelaArquitetura | None = None,
    endereco_base: int = 0,
    perfil: PerfilCPUResolvido | None = None,
    diretorio_perfis: Path | None = None,
    diretorio_tabelas: Path | None = None,
) -> ResultadoBinario:
    """Compila código-fonte LusoCódigo diretamente para octetos de código de máquina."""
    cabecalho, codigo_limpo, tabela_efetiva, perfil_ativo = _resolver_contexto_montagem(
        codigo_fonte=codigo_fonte,
        tabela=tabela,
        perfil=perfil,
        diretorio_perfis=diretorio_perfis,
        diretorio_tabelas=diretorio_tabelas,
    )
    if cabecalho.nivel in {"0.1", "0.2"}:
        return _montar_nivel_01_ou_02(
            codigo_limpo=codigo_limpo,
            nivel=cabecalho.nivel,
            tabela_efetiva=tabela_efetiva,
            endereco_base=endereco_base,
            simbolos_globais=cabecalho.simbolos_globais,
        )
    itens = analisar_montagem(
        codigo_fonte,
        tabela_efetiva,
        perfil=perfil_ativo,
        diretorio_perfis=diretorio_perfis,
        diretorio_tabelas=diretorio_tabelas,
    )
    motor = MotorBinario(tabela_efetiva)
    return motor.codificar_programa(
        itens,
        endereco_base=endereco_base,
        simbolos_globais=cabecalho.simbolos_globais,
    )


def montar_ficheiro(
    caminho: Path,
    tabela: TabelaArquitetura | None = None,
    endereco_base: int = 0,
    perfil: PerfilCPUResolvido | None = None,
    diretorio_perfis: Path | None = None,
    diretorio_tabelas: Path | None = None,
) -> ResultadoBinario:
    """Lê um ficheiro `.luso` em codificação universal de 8 bits e compila-o para octetos."""
    if caminho.suffix.lower() != ".luso":
        raise ErroLusoCodigo(
            f"Extensão de ficheiro inválida '{caminho.suffix}'. "
            "Os ficheiros LusoCódigo devem usar a extensão '.luso'."
        )
    if not caminho.is_file():
        raise ErroLusoCodigo(f"Ficheiro fonte não encontrado: {caminho}")
    codigo = caminho.read_text(encoding="utf-8")
    return montar_codigo_fonte(
        codigo,
        tabela,
        endereco_base=endereco_base,
        perfil=perfil,
        diretorio_perfis=diretorio_perfis,
        diretorio_tabelas=diretorio_tabelas,
    )
