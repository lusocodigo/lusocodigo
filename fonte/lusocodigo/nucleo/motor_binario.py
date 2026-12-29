"""Motor binário multi-alvo (Nível 0) totalmente dirigido por tabelas externas.

Este é o coração da geração de código de máquina no LusoCódigo: em vez de
conter regras codificadas à mão para cada família de processadores, o
`MotorBinario` lê a tabela da arquitetura em notação de objetos JavaScript e aplica um algoritmo clássico de **montagem em duas passagens**:
- **Passagem 1**: seleciona a variante compatível de cada instrução, calcula o
  seu tamanho exato em octetos usando valores provisórios para saltos,
  e regista na tabela de símbolos o endereço absoluto de cada etiqueta;
- **Passagem 2**: reemite todas as instruções agora que todas as etiquetas (mesmo
  as definidas mais à frente no ficheiro) têm endereços definitivos, calculando
  deslocamentos relativos ao contador de programa e registando entradas
  de relocação para símbolos externos.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Literal, cast

from lusocodigo.nucleo.erros import ErroCodificacao
from lusocodigo.nucleo.representacao_intermedia import (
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
    RelocacaoObjeto,
    ResultadoBinario,
)
from lusocodigo.nucleo.tabela import (
    CampoBits,
    CampoBitsConstante,
    CampoBitsDinamico,
    DefinicaoOperando,
    SegmentoByteComposto,
    SegmentoCodificacao,
    SegmentoConstanteBytes,
    SegmentoInteiro,
    SegmentoPalavraBits,
    TabelaArquitetura,
    TransformacaoValor,
    VarianteInstrucao,
)


def _aplicar_transformacao(valor: int, transf: TransformacaoValor | None) -> int:
    """Aplica transformações aritméticas e binárias numa ordem determinística."""
    if transf is None:
        return valor
    resultado = valor
    if transf.subtrair is not None:
        resultado -= transf.subtrair
    if transf.somar is not None:
        resultado += transf.somar
    if transf.subtrair_de is not None:
        resultado = transf.subtrair_de - resultado
    if transf.deslocar_direita is not None:
        resultado >>= transf.deslocar_direita
    if transf.deslocar_esquerda is not None:
        resultado <<= transf.deslocar_esquerda
    if transf.mascara_bits is not None:
        resultado &= transf.mascara_bits
    return resultado


def _validar_intervalo_inteiro(
    valor: int,
    largura_bits: int,
    sinalizado: bool,
    valor_minimo: int | None = None,
    valor_maximo: int | None = None,
) -> bool:
    """Verifica se um valor cabe na largura em dígitos binários e nos limites explícitos."""
    if valor_minimo is not None and valor < valor_minimo:
        return False
    if valor_maximo is not None and valor > valor_maximo:
        return False
    if sinalizado:
        min_implicito = -(1 << (largura_bits - 1))
        max_implicito = (1 << (largura_bits - 1)) - 1
    else:
        min_implicito = 0
        max_implicito = (1 << largura_bits) - 1
    return min_implicito <= valor <= max_implicito


class MotorBinario:
    """Codificador binário universal que interpreta regras declarativas em notação de objetos JavaScript."""

    def __init__(self, tabela: TabelaArquitetura) -> None:
        self.tabela = tabela
        self._simbolos_externos_ativos: set[str] = set()
        self._relocacoes_ativas: list[RelocacaoObjeto] = []
        self._externos_usados: set[str] = set()

    def codificar_instrucao(
        self,
        instrucao: InstrucaoMontagem,
        simbolos: dict[str, int] | None = None,
        endereco_atual: int = 0,
        endereco_base: int = 0,
    ) -> bytes:
        """Codifica uma única instrução para octetos segundo a tabela carregada."""
        variante = self._selecionar_variante(instrucao)
        mapa_operandos = {
            definicao.nome: operando
            for definicao, operando in zip(variante.operandos, instrucao.operandos)
        }
        return self._emitir_variante(
            variante=variante,
            mapa_operandos=mapa_operandos,
            simbolos=simbolos,
            inicio_instrucao=endereco_atual,
            endereco_base=endereco_base,
            linha=instrucao.linha,
            permitir_etiqueta_provisoria=False,
        )

    def codificar_programa(
        self,
        itens: Sequence[ItemPrograma],
        endereco_base: int = 0,
        simbolos_externos: Iterable[str] | None = None,
        simbolos_globais: Iterable[str] | None = None,
    ) -> ResultadoBinario:
        """Codifica uma sequência de etiquetas e instruções em duas passagens."""
        simbolos: dict[str, int] = {}
        registos_passagem1: list[
            tuple[str, object]
        ] = []

        self._simbolos_externos_ativos = set(simbolos_externos or ())
        self._relocacoes_ativas = []
        self._externos_usados = set()

        try:
            cfg_bin = self.tabela.formatos_binarios.get("binario_puro", {})
            byte_preench = int(cfg_bin.get("preenchimento_padrao", 0)) & 0xFF
            base_efetiva = endereco_base
            deslocamento_atual = 0
            origem_explicita = False
            # Passagem 1: calcula o endereço de todas as etiquetas e fixa o tamanho de cada item.
            for item in itens:
                if isinstance(item, DefinicaoEtiqueta):
                    if item.nome in simbolos:
                        raise ErroCodificacao(
                            f"Etiqueta duplicada '{item.nome}'.",
                            linha=item.linha,
                        )
                    simbolos[item.nome] = base_efetiva + deslocamento_atual
                    continue

                if isinstance(item, DiretivaOrigem):
                    origem_explicita = True
                    if deslocamento_atual == 0 and not simbolos and not registos_passagem1:
                        base_efetiva = item.endereco
                    else:
                        alvo_rel = item.endereco - base_efetiva
                        if alvo_rel < deslocamento_atual:
                            raise ErroCodificacao(
                                f"origem 0x{item.endereco:X} recua antes do endereço atual 0x{base_efetiva + deslocamento_atual:X}.",
                                linha=item.linha,
                            )
                        qtd_pad = alvo_rel - deslocamento_atual
                        if qtd_pad > 0:
                            registos_passagem1.append(("dados", bytes([byte_preench]) * qtd_pad))
                            deslocamento_atual += qtd_pad
                    continue

                if isinstance(item, DiretivaDados):
                    if item.dados:
                        registos_passagem1.append(("dados", item.dados))
                        deslocamento_atual += len(item.dados)
                    continue

                variante = self._selecionar_variante(item)
                mapa_operandos = {
                    definicao.nome: operando
                    for definicao, operando in zip(variante.operandos, item.operandos)
                }
                inicio_abs = base_efetiva + deslocamento_atual
                bytes_provisorios = self._emitir_variante(
                    variante=variante,
                    mapa_operandos=mapa_operandos,
                    simbolos=None,
                    inicio_instrucao=inicio_abs,
                    endereco_base=base_efetiva,
                    linha=item.linha,
                    permitir_etiqueta_provisoria=True,
                )
                tamanho = len(bytes_provisorios)
                registos_passagem1.append(
                    ("inst", (item, variante, mapa_operandos, inicio_abs, tamanho))
                )
                deslocamento_atual += tamanho

            # Passagem 2: emite os octetos definitivos com todas as referências simbólicas resolvidas.
            saida = bytearray()
            mapa_linhas: list[tuple[int, int]] = []
            for tipo_reg, payload in registos_passagem1:
                if tipo_reg == "dados":
                    saida.extend(cast(bytes, payload))
                    continue
                item_inst, variante, mapa_operandos, inicio_abs, tamanho_esperado = cast(
                    tuple[InstrucaoMontagem, VarianteInstrucao, dict[str, Operando], int, int],
                    payload,
                )
                if item_inst.linha > 0 and (not mapa_linhas or mapa_linhas[-1][1] != item_inst.linha):
                    mapa_linhas.append((len(saida), item_inst.linha))
                bytes_finais = self._emitir_variante(
                    variante=variante,
                    mapa_operandos=mapa_operandos,
                    simbolos=simbolos,
                    inicio_instrucao=inicio_abs,
                    endereco_base=base_efetiva,
                    linha=item_inst.linha,
                    permitir_etiqueta_provisoria=False,
                )
                if len(bytes_finais) != tamanho_esperado:
                    raise ErroCodificacao(
                        f"Tamanho inconsistente entre passagens para '{item_inst.mnemonica}'.",
                        linha=item_inst.linha,
                    )
                saida.extend(bytes_finais)

            lista_globais: list[str] = []
            vistos_globais: set[str] = set()
            for simb in simbolos_globais or ():
                if simb not in vistos_globais:
                    vistos_globais.add(simb)
                    lista_globais.append(simb)

            return ResultadoBinario(
                codigo=bytes(saida),
                simbolos=simbolos,
                tabela=self.tabela,
                endereco_base=base_efetiva,
                relocacoes=tuple(self._relocacoes_ativas),
                simbolos_externos=tuple(sorted(self._externos_usados)),
                mapa_linhas=tuple(mapa_linhas),
                simbolos_globais=lista_globais,
                origem_explicita=origem_explicita,
            )
        finally:
            self._simbolos_externos_ativos = set()
            self._relocacoes_ativas = []
            self._externos_usados = set()

    def _selecionar_variante(self, instrucao: InstrucaoMontagem) -> VarianteInstrucao:
        """Escolhe a primeira variante da tabela cujos tipos e restrições casam com os operandos."""
        definicao = self.tabela.obter_instrucao(instrucao.mnemonica)
        for variante in definicao.variantes:
            if len(variante.operandos) != len(instrucao.operandos):
                continue
            if all(
                self._operando_compativel(op, def_op, instrucao.linha)
                for op, def_op in zip(instrucao.operandos, variante.operandos)
            ):
                return variante

        raise ErroCodificacao(
            f"Nenhuma variante compatível para '{instrucao.mnemonica}' com os "
            f"operandos fornecidos.",
            linha=instrucao.linha,
        )

    def _operando_compativel(
        self,
        operando: Operando,
        definicao: DefinicaoOperando,
        linha: int,
    ) -> bool:
        """Verifica se um operando da representação intermédia satisfaz a definição da tabela."""
        if definicao.tipo == "registo":
            if not isinstance(operando, OperandoRegisto):
                return False
            return self._registo_compativel(operando.nome, definicao, linha)

        if definicao.tipo == "imediato":
            if not isinstance(operando, OperandoImediato):
                return False
            if definicao.alinhamento is not None and operando.valor % definicao.alinhamento != 0:
                return False
            largura = definicao.largura_bits or self.tabela.metadados.largura_palavra_bits
            return _validar_intervalo_inteiro(
                valor=operando.valor,
                largura_bits=largura,
                sinalizado=definicao.sinalizado,
                valor_minimo=definicao.valor_minimo,
                valor_maximo=definicao.valor_maximo,
            )

        if definicao.tipo == "etiqueta":
            return isinstance(operando, OperandoEtiqueta)

        if definicao.tipo == "memoria_indireta":
            if not isinstance(operando, OperandoMemoriaIndireta):
                return False
            return self._registo_compativel(operando.registo_base, definicao, linha)

        if definicao.tipo == "memoria_base_deslocamento":
            if not isinstance(operando, OperandoMemoriaBaseDeslocamento):
                return False
            if not self._registo_compativel(operando.registo_base, definicao, linha):
                return False
            if definicao.alinhamento is not None and operando.deslocamento % definicao.alinhamento != 0:
                return False
            largura_disp = self.tabela.metadados.largura_endereco_bits
            return _validar_intervalo_inteiro(
                valor=operando.deslocamento,
                largura_bits=largura_disp,
                sinalizado=definicao.sinalizado,
                valor_minimo=definicao.valor_minimo,
                valor_maximo=definicao.valor_maximo,
            )

        if definicao.tipo == "memoria_indexada":
            if not isinstance(operando, OperandoMemoriaIndexada):
                return False
            if not self._registo_compativel(operando.registo_base, definicao, linha):
                return False
            if not self._indice_compativel(operando.registo_indice, definicao, linha):
                return False
            if (
                definicao.escalas_permitidas is not None
                and operando.escala not in definicao.escalas_permitidas
            ):
                return False
            if definicao.alinhamento is not None and operando.deslocamento % definicao.alinhamento != 0:
                return False
            largura_disp = self.tabela.metadados.largura_endereco_bits
            return _validar_intervalo_inteiro(
                valor=operando.deslocamento,
                largura_bits=largura_disp,
                sinalizado=definicao.sinalizado,
                valor_minimo=definicao.valor_minimo,
                valor_maximo=definicao.valor_maximo,
            )

        if definicao.tipo == "memoria_direta":
            if not isinstance(operando, OperandoMemoriaDireta):
                return False
            if definicao.alinhamento is not None and operando.endereco % definicao.alinhamento != 0:
                return False
            largura_end = definicao.largura_bits or self.tabela.metadados.largura_endereco_bits
            return _validar_intervalo_inteiro(
                valor=operando.endereco,
                largura_bits=largura_end,
                sinalizado=definicao.sinalizado,
                valor_minimo=definicao.valor_minimo,
                valor_maximo=definicao.valor_maximo,
            )

        return False

    def _registo_compativel(
        self,
        nome_registo: str,
        definicao: DefinicaoOperando,
        linha: int,
    ) -> bool:
        """Valida largura em dígitos binários, classe e listas de permissão/proibição do registo."""
        try:
            nome_especifico = self.tabela.obter_nome_registo_especifico(nome_registo)
        except ErroCodificacao as erro:
            raise ErroCodificacao(str(erro), linha=linha) from erro

        def_reg = self.tabela.registos_especificos[nome_especifico]
        if definicao.largura_bits is not None and def_reg.largura_bits != definicao.largura_bits:
            return False
        if definicao.classe_registo is not None and def_reg.classe not in definicao.classe_registo:
            return False
        if definicao.registos_permitidos is not None:
            permitidos_especificos = {
                self.tabela.obter_nome_registo_especifico(r)
                for r in definicao.registos_permitidos
            }
            if nome_especifico not in permitidos_especificos:
                return False
        if definicao.registos_proibidos is not None:
            proibidos_especificos = {
                self.tabela.obter_nome_registo_especifico(r)
                for r in definicao.registos_proibidos
            }
            if nome_especifico in proibidos_especificos:
                return False
        return True

    def _indice_compativel(
        self,
        nome_indice: str,
        definicao: DefinicaoOperando,
        linha: int,
    ) -> bool:
        """Valida o registo usado como índice num operando de memória indexada."""
        try:
            nome_especifico = self.tabela.obter_nome_registo_especifico(nome_indice)
        except ErroCodificacao as erro:
            raise ErroCodificacao(str(erro), linha=linha) from erro

        def_reg = self.tabela.registos_especificos[nome_especifico]
        largura = definicao.largura_indice_bits or definicao.largura_bits
        if largura is not None and def_reg.largura_bits != largura:
            return False
        if definicao.classe_indice is not None and def_reg.classe not in definicao.classe_indice:
            return False
        if definicao.indices_proibidos is not None:
            proibidos_especificos = {
                self.tabela.obter_nome_registo_especifico(r)
                for r in definicao.indices_proibidos
            }
            if nome_especifico in proibidos_especificos:
                return False
        return True

    def _emitir_variante(
        self,
        variante: VarianteInstrucao,
        mapa_operandos: dict[str, Operando],
        simbolos: dict[str, int] | None,
        inicio_instrucao: int,
        endereco_base: int,
        linha: int,
        permitir_etiqueta_provisoria: bool,
    ) -> bytes:
        """Serializa todos os segmentos de uma variante para octetos."""
        # Primeiro calculamos o tamanho total da instrução porque saltos relativos ao contador de
        # programa dependem frequentemente do endereço final (`fim_instrucao`). Na Passagem 1
        # (`permitir_etiqueta_provisoria=True`), etiquetas usam 0 e o tamanho obtido já é definitivo.
        tamanho_total = self._estimar_tamanho_variante(
            variante=variante,
            mapa_operandos=mapa_operandos,
            inicio_instrucao=inicio_instrucao,
            endereco_base=endereco_base,
            linha=linha,
        )
        fim_instrucao = inicio_instrucao + tamanho_total

        buffer = bytearray()
        for segmento in variante.segmentos:
            buffer.extend(
                self._emitir_segmento(
                    segmento=segmento,
                    mapa_operandos=mapa_operandos,
                    simbolos=simbolos,
                    inicio_instrucao=inicio_instrucao,
                    fim_instrucao=fim_instrucao,
                    endereco_base=endereco_base,
                    linha=linha,
                    permitir_etiqueta_provisoria=permitir_etiqueta_provisoria,
                    offset_segmento=len(buffer),
                )
            )
        return bytes(buffer)

    def _estimar_tamanho_variante(
        self,
        variante: VarianteInstrucao,
        mapa_operandos: dict[str, Operando],
        inicio_instrucao: int,
        endereco_base: int,
        linha: int,
    ) -> int:
        """Calcula o comprimento exato em octetos da variante, considerando octetos opcionais."""
        total = 0
        for seg in variante.segmentos:
            if isinstance(seg, SegmentoConstanteBytes):
                total += len(seg.bytes_hex)
            elif isinstance(seg, SegmentoByteComposto):
                emitido = self._emitir_byte_composto(
                    segmento=seg,
                    mapa_operandos=mapa_operandos,
                    simbolos=None,
                    inicio_instrucao=inicio_instrucao,
                    fim_instrucao=inicio_instrucao,
                    endereco_base=endereco_base,
                    linha=linha,
                    permitir_etiqueta_provisoria=True,
                )
                total += len(emitido)
            elif isinstance(seg, SegmentoPalavraBits):
                total += seg.largura_bits // 8
            elif isinstance(seg, SegmentoInteiro):
                total += seg.largura_bytes
        return total

    def _emitir_segmento(
        self,
        segmento: SegmentoCodificacao,
        mapa_operandos: dict[str, Operando],
        simbolos: dict[str, int] | None,
        inicio_instrucao: int,
        fim_instrucao: int,
        endereco_base: int,
        linha: int,
        permitir_etiqueta_provisoria: bool,
        offset_segmento: int = 0,
    ) -> bytes:
        """Codifica um único segmento binário (constante, octeto composto, palavra de dígitos binários ou inteiro)."""
        if isinstance(segmento, SegmentoConstanteBytes):
            return bytes.fromhex("".join(segmento.bytes_hex))

        if isinstance(segmento, SegmentoByteComposto):
            return self._emitir_byte_composto(
                segmento=segmento,
                mapa_operandos=mapa_operandos,
                simbolos=simbolos,
                inicio_instrucao=inicio_instrucao,
                fim_instrucao=fim_instrucao,
                endereco_base=endereco_base,
                linha=linha,
                permitir_etiqueta_provisoria=permitir_etiqueta_provisoria,
            )

        if isinstance(segmento, SegmentoPalavraBits):
            palavra = 0
            for campo in segmento.campos_bits:
                if campo.bit_destino + campo.largura_bits > segmento.largura_bits:
                    raise ErroCodificacao(
                        f"Campo de dígitos binários excede largura da palavra ({segmento.largura_bits} dígitos binários).",
                        linha=linha,
                    )
                palavra |= self._avaliar_campo_bits(
                    campo=campo,
                    mapa_operandos=mapa_operandos,
                    simbolos=simbolos,
                    inicio_instrucao=inicio_instrucao,
                    fim_instrucao=fim_instrucao,
                    endereco_base=endereco_base,
                    linha=linha,
                    permitir_etiqueta_provisoria=permitir_etiqueta_provisoria,
                    largura_total_operando=self._largura_total_operando_no_segmento(segmento, campo),
                    menor_bit_origem=self._menor_bit_origem_no_segmento(segmento, campo),
                )
            ordem = (
                self.tabela.ordem_bytes.instrucoes
                if segmento.ordem_bytes == "padrao_instrucoes"
                else segmento.ordem_bytes
            )
            endian_bits: Literal["little", "big"] = "little" if ordem == "little_endian" else "big"
            return palavra.to_bytes(segmento.largura_bits // 8, byteorder=endian_bits, signed=False)

        if isinstance(segmento, SegmentoInteiro):
            operando = mapa_operandos[segmento.operando]
            valor = self._resolver_valor_referencia(
                operando=operando,
                propriedade=segmento.propriedade_operando,
                referencia=segmento.referencia,
                base_pc_relativo=segmento.base_pc_relativo,
                simbolos=simbolos,
                inicio_instrucao=inicio_instrucao,
                fim_instrucao=fim_instrucao,
                endereco_base=endereco_base,
                linha=linha,
                permitir_etiqueta_provisoria=permitir_etiqueta_provisoria,
                offset_segmento=offset_segmento,
            )
            valor = _aplicar_transformacao(valor, segmento.transformacao)
            largura_bits = segmento.largura_bytes * 8
            if not _validar_intervalo_inteiro(
                valor=valor,
                largura_bits=largura_bits,
                sinalizado=segmento.sinalizado,
            ):
                raise ErroCodificacao(
                    f"Valor {valor} fora do intervalo de {segmento.largura_bytes} octeto(s) "
                    f"({'com sinal' if segmento.sinalizado else 'sem sinal'}).",
                    linha=linha,
                )
            ordem = segmento.ordem_bytes
            if ordem == "padrao_dados":
                ordem = self.tabela.ordem_bytes.dados
            elif ordem == "padrao_instrucoes":
                ordem = self.tabela.ordem_bytes.instrucoes
            endian_int: Literal["little", "big"] = "little" if ordem == "little_endian" else "big"
            return valor.to_bytes(segmento.largura_bytes, byteorder=endian_int, signed=segmento.sinalizado)

        raise ErroCodificacao("Segmento de codificação desconhecido.", linha=linha)

    def _emitir_byte_composto(
        self,
        segmento: SegmentoByteComposto,
        mapa_operandos: dict[str, Operando],
        simbolos: dict[str, int] | None,
        inicio_instrucao: int,
        fim_instrucao: int,
        endereco_base: int,
        linha: int,
        permitir_etiqueta_provisoria: bool,
    ) -> bytes:
        """Agrupa vários campos de dígitos binários num único octeto, omitindo-o se a condição `emitir_se` se cumprir."""
        valor_byte = 0
        for campo in segmento.campos_bits:
            if campo.bit_destino + campo.largura_bits > 8:
                raise ErroCodificacao(
                    "Campo de dígitos binários excede 8 dígitos num segmento de octeto composto.",
                    linha=linha,
                )
            valor_byte |= self._avaliar_campo_bits(
                campo=campo,
                mapa_operandos=mapa_operandos,
                simbolos=simbolos,
                inicio_instrucao=inicio_instrucao,
                fim_instrucao=fim_instrucao,
                endereco_base=endereco_base,
                linha=linha,
                permitir_etiqueta_provisoria=permitir_etiqueta_provisoria,
            )

        if segmento.emitir_se == "se_nao_zero" and valor_byte == 0:
            return b""
        if (
            segmento.emitir_se == "se_diferente_valor_base"
            and segmento.valor_base_omissao is not None
            and valor_byte == segmento.valor_base_omissao
        ):
            return b""
        return bytes((valor_byte & 0xFF,))

    @staticmethod
    def _largura_total_operando_no_segmento(
        segmento: SegmentoPalavraBits,
        campo_alvo: CampoBitsDinamico | CampoBitsConstante,
    ) -> int | None:
        if not isinstance(campo_alvo, CampoBitsDinamico):
            return None
        maior = campo_alvo.bit_origem + campo_alvo.largura_bits
        for c in segmento.campos_bits:
            if (
                isinstance(c, CampoBitsDinamico)
                and c.operando == campo_alvo.operando
                and c.origem == campo_alvo.origem
            ):
                maior = max(maior, c.bit_origem + c.largura_bits)
        return maior

    @staticmethod
    def _menor_bit_origem_no_segmento(
        segmento: SegmentoPalavraBits,
        campo_alvo: CampoBitsDinamico | CampoBitsConstante,
    ) -> int | None:
        if not isinstance(campo_alvo, CampoBitsDinamico):
            return None
        menor = campo_alvo.bit_origem
        for c in segmento.campos_bits:
            if (
                isinstance(c, CampoBitsDinamico)
                and c.operando == campo_alvo.operando
                and c.origem == campo_alvo.origem
            ):
                menor = min(menor, c.bit_origem)
        return menor

    def _avaliar_campo_bits(
        self,
        campo: CampoBits,
        mapa_operandos: dict[str, Operando],
        simbolos: dict[str, int] | None,
        inicio_instrucao: int,
        fim_instrucao: int,
        endereco_base: int,
        linha: int,
        permitir_etiqueta_provisoria: bool,
        largura_total_operando: int | None = None,
        menor_bit_origem: int | None = None,
    ) -> int:
        """Calcula e posiciona um campo de dígitos binários dentro de um octeto ou palavra."""
        mascara = (1 << campo.largura_bits) - 1
        if isinstance(campo, CampoBitsConstante):
            return (campo.valor & mascara) << campo.bit_destino

        if isinstance(campo, CampoBitsDinamico):
            operando = mapa_operandos[campo.operando]
            valor = self._resolver_valor_referencia(
                operando=operando,
                propriedade=campo.propriedade_operando,
                referencia="valor" if campo.origem == "operando" else campo.origem,
                base_pc_relativo=campo.base_pc_relativo,
                simbolos=simbolos,
                inicio_instrucao=inicio_instrucao,
                fim_instrucao=fim_instrucao,
                endereco_base=endereco_base,
                linha=linha,
                permitir_etiqueta_provisoria=permitir_etiqueta_provisoria,
            )
            if (
                campo.origem in {"relativo_pc", "absoluto"}
                and not permitir_etiqueta_provisoria
                and self.tabela.metadados.unidade_enderecamento_codigo == "byte"
                and campo.transformacao is not None
                and campo.transformacao.deslocar_direita is not None
                and campo.transformacao.deslocar_direita > 0
            ):
                passo = 1 << campo.transformacao.deslocar_direita
                val_pre = valor
                if campo.transformacao.subtrair is not None:
                    val_pre -= campo.transformacao.subtrair
                if campo.transformacao.somar is not None:
                    val_pre += campo.transformacao.somar
                if val_pre % passo != 0:
                    raise ErroCodificacao(
                        f"Endereço {val_pre} desalinhado para deslocamento de {passo} octetos.",
                        linha=linha,
                    )

            valor = _aplicar_transformacao(valor, campo.transformacao)
            eh_campo_primario = campo.bit_origem == (
                menor_bit_origem if menor_bit_origem is not None else 0
            )
            if (
                campo.origem in {"relativo_pc", "absoluto"}
                and not permitir_etiqueta_provisoria
                and eh_campo_primario
                and (largura_total_operando or campo.largura_bits) < 64
            ):
                if (
                    campo.bit_origem > 0
                    and self.tabela.metadados.unidade_enderecamento_codigo == "byte"
                    and (campo.transformacao is None or campo.transformacao.deslocar_direita is None)
                ):
                    passo_implicit = 1 << campo.bit_origem
                    if valor % passo_implicit != 0:
                        raise ErroCodificacao(
                            f"Deslocamento {valor} desalinhado para múltiplo de {passo_implicit} octetos.",
                            linha=linha,
                        )
                larg_val = largura_total_operando or campo.largura_bits
                if campo.origem == "relativo_pc":
                    min_rel = -(1 << (larg_val - 1))
                    max_rel = (1 << (larg_val - 1)) - 1
                    if not (min_rel <= valor <= max_rel):
                        raise ErroCodificacao(
                            f"Deslocamento relativo {valor} fora do alcance de "
                            f"{larg_val} dígitos binários ({min_rel} até {max_rel}).",
                            linha=linha,
                        )
                else:
                    max_abs = (1 << larg_val) - 1
                    if not (0 <= valor <= max_abs):
                        raise ErroCodificacao(
                            f"Endereço absoluto {valor} fora do alcance de {larg_val} dígitos binários.",
                            linha=linha,
                        )

            extraido = (valor >> campo.bit_origem) & mascara
            return extraido << campo.bit_destino

        raise ErroCodificacao("Tipo de campo de dígitos binários desconhecido.", linha=linha)

    def _resolver_valor_referencia(
        self,
        operando: Operando,
        propriedade: str,
        referencia: str,
        base_pc_relativo: str,
        simbolos: dict[str, int] | None,
        inicio_instrucao: int,
        fim_instrucao: int,
        endereco_base: int,
        linha: int,
        permitir_etiqueta_provisoria: bool,
        offset_segmento: int = 0,
    ) -> int:
        """Resolve o valor numérico de um operando, endereço absoluto ou salto relativo ao contador de programa."""
        if referencia == "valor":
            return self._extrair_propriedade_operando(operando, propriedade, linha)

        if isinstance(operando, OperandoEtiqueta):
            if simbolos is None:
                if permitir_etiqueta_provisoria:
                    return 0
                raise ErroCodificacao(
                    f"Etiqueta '{operando.nome}' não encontrada (tabela de símbolos ausente).",
                    linha=linha,
                )
            if operando.nome not in simbolos:
                # Se a etiqueta pertencer aos símbolos externos declarados, emitimos 0 provisório
                # e registamos uma entrada de relocação para o ligador resolver depois.
                if operando.nome in self._simbolos_externos_ativos:
                    if not permitir_etiqueta_provisoria:
                        self._externos_usados.add(operando.nome)
                        relocacao_cfg = self.tabela.formatos_binarios.get("relocacao_chamada_externa")
                        if not isinstance(relocacao_cfg, dict):
                            raise ErroCodificacao(
                                f"A arquitetura '{self.tabela.metadados.identificador}' não declara "
                                "suporte a relocações de símbolos externos.",
                                linha=linha,
                            )
                        ancora = str(relocacao_cfg["ancora"])
                        rel_off = (inicio_instrucao - endereco_base) + (
                            offset_segmento if ancora == "segmento" else 0
                        )
                        rel_tipo = str(relocacao_cfg["tipo"])
                        rel_addend = int(relocacao_cfg["adendo"])
                        if not any(
                            r.offset == rel_off and r.simbolo == operando.nome
                            for r in self._relocacoes_ativas
                        ):
                            self._relocacoes_ativas.append(
                                RelocacaoObjeto(
                                    offset=rel_off,
                                    simbolo=operando.nome,
                                    tipo=rel_tipo,
                                    addend=rel_addend,
                                )
                            )
                    return 0
                raise ErroCodificacao(
                    f"Etiqueta não definida: '{operando.nome}'.",
                    linha=linha,
                )
            endereco_alvo = simbolos[operando.nome]
        elif isinstance(operando, OperandoImediato):
            endereco_alvo = endereco_base + operando.valor
        else:
            raise ErroCodificacao(
                "Referência de endereço requer operando de etiqueta ou imediato.",
                linha=linha,
            )

        if referencia == "absoluto":
            unidade = self.tabela.metadados.unidade_enderecamento_codigo
            if unidade == "byte":
                return endereco_alvo
            divisor = 2 if unidade == "palavra_16" else 4
            if endereco_alvo % divisor != 0:
                raise ErroCodificacao(
                    f"Endereço absoluto ({endereco_alvo} octetos) não está alinhado à "
                    f"unidade de código '{unidade}'.",
                    linha=linha,
                )
            return endereco_alvo // divisor

        if referencia == "relativo_pc":
            pc_ref = (
                inicio_instrucao if base_pc_relativo == "inicio_instrucao" else fim_instrucao
            )
            diferenca_bytes = endereco_alvo - pc_ref
            unidade = self.tabela.metadados.unidade_enderecamento_codigo
            if unidade == "byte":
                return diferenca_bytes
            divisor = 2 if unidade == "palavra_16" else 4
            if diferenca_bytes % divisor != 0:
                raise ErroCodificacao(
                    f"Deslocamento relativo ({diferenca_bytes} octetos) não está alinhado à "
                    f"unidade de código '{unidade}'.",
                    linha=linha,
                )
            return diferenca_bytes // divisor

        raise ErroCodificacao(f"Modo de referência desconhecido: '{referencia}'.", linha=linha)

    def _extrair_propriedade_operando(
        self,
        operando: Operando,
        propriedade: str,
        linha: int,
    ) -> int:
        """Extrai o código físico do equipamento, deslocamento, escala ou valor imediato de um operando."""
        if isinstance(operando, OperandoImediato):
            if propriedade != "valor":
                raise ErroCodificacao(
                    f"Operando imediato não suporta propriedade '{propriedade}'.",
                    linha=linha,
                )
            return operando.valor

        if isinstance(operando, OperandoRegisto):
            if propriedade == "codigo_hardware":
                return self.tabela.resolver_registo(operando.nome).codigo_hardware
            raise ErroCodificacao(
                f"Operando registo não suporta propriedade '{propriedade}'.",
                linha=linha,
            )

        if isinstance(operando, OperandoMemoriaIndireta):
            if propriedade in {"codigo_hardware", "registo_base"}:
                return self.tabela.resolver_registo(operando.registo_base).codigo_hardware
            raise ErroCodificacao(
                f"Operando memória indireta não suporta propriedade '{propriedade}'.",
                linha=linha,
            )

        if isinstance(operando, OperandoMemoriaBaseDeslocamento):
            if propriedade in {"codigo_hardware", "registo_base"}:
                return self.tabela.resolver_registo(operando.registo_base).codigo_hardware
            if propriedade in {"deslocamento", "valor"}:
                return operando.deslocamento
            raise ErroCodificacao(
                f"Operando memória base+deslocamento não suporta propriedade '{propriedade}'.",
                linha=linha,
            )

        if isinstance(operando, OperandoMemoriaIndexada):
            if propriedade in {"codigo_hardware", "registo_base"}:
                return self.tabela.resolver_registo(operando.registo_base).codigo_hardware
            if propriedade == "registo_indice":
                return self.tabela.resolver_registo(operando.registo_indice).codigo_hardware
            if propriedade == "escala":
                return operando.escala
            if propriedade == "log2_escala":
                mapa_escala = {1: 0, 2: 1, 4: 2, 8: 3}
                if operando.escala not in mapa_escala:
                    raise ErroCodificacao(
                        f"Escala '{operando.escala}' sem log2 suportado (use 1, 2, 4 ou 8).",
                        linha=linha,
                    )
                return mapa_escala[operando.escala]
            if propriedade in {"deslocamento", "valor"}:
                return operando.deslocamento
            raise ErroCodificacao(
                f"Operando memória indexada não suporta propriedade '{propriedade}'.",
                linha=linha,
            )

        if isinstance(operando, OperandoMemoriaDireta):
            if propriedade in {"endereco", "valor"}:
                return operando.endereco
            raise ErroCodificacao(
                f"Operando memória direta não suporta propriedade '{propriedade}'.",
                linha=linha,
            )

        raise ErroCodificacao(
            f"Não é possível extrair propriedade '{propriedade}' de etiqueta sem referência.",
            linha=linha,
        )
