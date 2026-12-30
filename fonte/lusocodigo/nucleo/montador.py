"""Montador da linguagem LusoCódigo (.luso) com rigor ortográfico estrito e perfis de processador.

Este módulo implementa a ponte entre o código-fonte de baixo nível e a
representação intermédia ou código de máquina direto, integrando a cadeia
pedagógica de conversão direta bidirecional (`1 ↔ 0.4 ↔ 0.3 ↔ 0.2 ↔ 0.1`):
- **Nível 1 (Linguagem de Montagem Multi-Arquitetura / Portátil)**: permite
  registos universais (`acumulador`, `contador`, …), registos de extensões,
  ordem uniforme com destino no fim (`origem → destino`) sem parênteses,
  separadores por preposição oficial ou vírgula e síntese automática de
  instruções indisponíveis (via `sintese_nivel1.py`), aceitando ainda blocos
  explícitos `montagem ... fim montagem` onde vigora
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

from pathlib import Path
from typing import Any

from lusocodigo.nucleo.erros import ErroCodificacao, ErroLusoCodigo, ErroSintatico
from lusocodigo.nucleo.lexico import TipoToken, Token, analisar_lexico
from lusocodigo.nucleo.montador_operandos import (
    PREPOSICOES_SEPARADORAS_NIVEL_04 as PREPOSICOES_SEPARADORAS_NIVEL_04,
    _analisar_operando as _analisar_operando,
    _converter_inteiro as _converter_inteiro,
    _remover_diacriticos as _remover_diacriticos,
    _reordenar_operandos_para_canonica as _reordenar_operandos_para_canonica,
    _sugerir_acentuacao as _sugerir_acentuacao,
    _tipo_operando_compativel as _tipo_operando_compativel,
    _todos_registos_conhecidos as _todos_registos_conhecidos,
    _validar_instrucao_nivel_03 as _validar_instrucao_nivel_03,
    _validar_nome_registo_ou_sugerir as _validar_nome_registo_ou_sugerir,
)
from lusocodigo.nucleo.motor_binario import MotorBinario
from lusocodigo.nucleo.perfis import (
    _DIR_TABELAS_PADRAO as _DIR_TABELAS_PADRAO,
    DiretivasCabecalho as DiretivasCabecalho,
    PerfilCPUResolvido as PerfilCPUResolvido,
    _modulo_requerido_instrucao as _modulo_requerido_instrucao,
    _obter_metadados_arquitetura as _obter_metadados_arquitetura,
    carregar_tabela_para_perfil as carregar_tabela_para_perfil,
    extrair_diretivas_cabecalho as extrair_diretivas_cabecalho,
    resolver_perfil_cpu as resolver_perfil_cpu,
)
from lusocodigo.nucleo.representacao_intermedia import (
    DefinicaoEtiqueta,
    DiretivaDados,
    DiretivaOrigem,
    InstrucaoMontagem,
    ItemPrograma,
    Operando,
    ResultadoBinario,
)
from lusocodigo.nucleo.sintese_nivel1 import (
    _instrucao_nativa_disponivel as _instrucao_nativa_disponivel,
    _sintetizar_instrucao_nivel1 as _sintetizar_instrucao_nivel1,
)
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo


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


def _analisar_diretiva_dados(
    tokens: list[Token],
    pos: int,
    mnemonica: str,
    linha_diretiva: int,
    tabela_efetiva: TabelaArquitetura,
) -> tuple[ItemPrograma, int]:
    """Analisa diretivas ``origem``, ``octetos`` e ``palavras`` e devolve o item e nova posição."""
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
        if tokens[pos].tipo == TipoToken.NOVA_LINHA:
            pos += 1
        return DiretivaOrigem(endereco=endereco, linha=linha_diretiva), pos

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
                        f"Valor {valor_d} fora do intervalo de 1 octeto.",
                        linha=tok_val.linha,
                    )
                buf_dados.extend(valor_d.to_bytes(1, byteorder="little", signed=valor_d < 0))
            else:
                if not (-32768 <= valor_d <= 65535):
                    raise ErroCodificacao(
                        f"Valor {valor_d} fora do intervalo de palavra de 16 dígitos binários.",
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
    if tokens[pos].tipo == TipoToken.NOVA_LINHA:
        pos += 1
    return DiretivaDados(dados=bytes(buf_dados), linha=linha_diretiva), pos


def _emitir_instrucao_validada(
    mnemonica: str,
    operandos_canonicos: tuple[Operando, ...],
    linha: int,
    nivel_corrente: str,
    tabela_efetiva: TabelaArquitetura,
    perfil_ativo: PerfilCPUResolvido | None,
    instrucoes_meta: dict[str, dict[str, Any]],
) -> list[ItemPrograma]:
    """Valida a disponibilidade da instrução no nível ativo e aplica síntese no Nível 1 quando necessário."""
    if nivel_corrente in {"0.3", "0.4"}:
        _validar_instrucao_nivel_03(
            mnemonica=mnemonica,
            linha=linha,
            tabela=tabela_efetiva,
            perfil=perfil_ativo,
            instrucoes_meta=instrucoes_meta,
            nivel_erro=nivel_corrente,
        )
        return [InstrucaoMontagem(mnemonica=mnemonica, operandos=operandos_canonicos, linha=linha)]

    if nivel_corrente == "1" and not _instrucao_nativa_disponivel(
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
            return [InstrucaoMontagem(mnemonica=mnemonica, operandos=operandos_canonicos, linha=linha)]
        return list(
            _sintetizar_instrucao_nivel1(
                mnemonica=mnemonica,
                operandos=operandos_canonicos,
                linha=linha,
                tabela=tabela_efetiva,
                perfil=perfil_ativo,
                instrucoes_meta=instrucoes_meta,
            )
        )

    return [InstrucaoMontagem(mnemonica=mnemonica, operandos=operandos_canonicos, linha=linha)]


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

        mnemonica = tok_atual.texto
        if mnemonica == "montagem":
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
            if tok_alvo.tipo != TipoToken.IDENTIFICADOR or tok_alvo.texto != "montagem":
                raise ErroSintatico(
                    f"Esperado 'montagem' após 'fim', encontrado '{tok_alvo.texto}'.",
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

        nivel_corrente = (
            nivel_efetivo
            if (pilha_blocos and nivel_efetivo in {"0.3", "0.4"})
            else ("0.3" if pilha_blocos else nivel_efetivo)
        )
        if mnemonica in {"origem", "octetos", "palavras"}:
            item_dir, pos = _analisar_diretiva_dados(
                tokens, pos, mnemonica, tok_atual.linha, tabela_efetiva
            )
            itens.append(item_dir)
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

        operandos_canonicos = _reordenar_operandos_para_canonica(
            mnemonica=mnemonica,
            operandos=operandos,
            tabela=tabela_efetiva,
            nivel=nivel_corrente,
            instrucoes_meta=instrucoes_meta,
        )
        itens.extend(
            _emitir_instrucao_validada(
                mnemonica=mnemonica,
                operandos_canonicos=operandos_canonicos,
                linha=tok_atual.linha,
                nivel_corrente=nivel_corrente,
                tabela_efetiva=tabela_efetiva,
                perfil_ativo=perfil_ativo,
                instrucoes_meta=instrucoes_meta,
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
    """Remove comentários `;` numa linha bruta dos Níveis 0.1 (binário) e 0.2 (hexadecimal)."""
    pos_pv = linha.find(";")
    if pos_pv != -1:
        return linha[:pos_pv]
    return linha


def _montar_nivel_01_ou_02(
    codigo_limpo: str,
    nivel: str,
    tabela_efetiva: TabelaArquitetura,
    endereco_base: int,
    simbolos_globais: tuple[str, ...],
) -> ResultadoBinario:
    """Converte entrada literal de Nível 0.1 (binário) ou Nível 0.2 (hexadecimal) em octetos."""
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
                    "apenas dígitos binários '0' e '1'"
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
                f"Quantidade total de dígitos binários ({len(junto)}) no Nível 0.1 deve ser múltipla de 8.",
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
    """Lê um ficheiro `.luso` em codificação universal de 8 dígitos binários e compila-o para octetos."""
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
