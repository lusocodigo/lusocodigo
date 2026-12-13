"""Desmontador automático universal dirigido pelas tabelas de arquitetura em notação de objetos JavaScript.

A desmontagem realiza engenharia reversa sobre código de máquina bruto,
reconstruindo instruções legíveis a partir de uma sequência de octetos.
Como este compilador é multi-arquitetura e dirigido por tabelas, o desmontador
não contém descodificadores escritos manualmente por processador:
1. Ordena todas as variantes da tabela das mais específicas (mais dígitos binários
   constantes no código de operação) para as mais genéricas;
2. Tenta encaixar os octetos seguintes na sequência de segmentos da variante,
   testando combinações de octetos opcionais;
3. Recombina os campos extraídos, inverte transformações aritméticas e reconstrói
   registos, imediatos, acessos à memória e etiquetas;
4. Executa uma validação bidirecional reemitindo a instrução com o
   `MotorBinario` e confirmando que produz exatamente os mesmos octetos originais.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from nucleo.erros import ErroCodificacao
from nucleo.representacao_intermedia import (
    InstrucaoMontagem,
    Operando,
    OperandoEtiqueta,
    OperandoImediato,
    OperandoMemoriaBaseDeslocamento,
    OperandoMemoriaDireta,
    OperandoMemoriaIndexada,
    OperandoMemoriaIndireta,
    OperandoRegisto,
)
from nucleo.motor_binario import MotorBinario
from nucleo.tabela import (
    CampoBitsConstante,
    CampoBitsDinamico,
    DefinicaoOperando,
    SegmentoByteComposto,
    SegmentoConstanteBytes,
    SegmentoInteiro,
    SegmentoPalavraBits,
    TabelaArquitetura,
    TransformacaoValor,
    VarianteInstrucao,
)

if TYPE_CHECKING:
    from empacotadores.leitor_binarios import ImagemBinaria, RegiaoBinaria


@dataclass(frozen=True)
class CampoDesmontado:
    """Representação pedagógica de um campo de dígitos binários ou segmento descodificado."""

    segmento: str
    bits: str
    descricao: str
    valor: int


@dataclass(frozen=True)
class InstrucaoDesmontada:
    """Instrução reconstruída a partir do binário com o seu mapa de dígitos binários."""

    endereco: int
    bytes_brutos: bytes
    mnemonica: str
    variante_id: str
    operandos: tuple[Operando, ...]
    operandos_texto: str
    mapa_bits: tuple[CampoDesmontado, ...]


def _inverter_transformacao(valor: int, transf: TransformacaoValor | None) -> int:
    """Inverte, na ordem contrária, as transformações aritméticas e binárias da tabela."""
    if transf is None:
        return valor
    res = valor
    if transf.deslocar_esquerda is not None:
        res >>= transf.deslocar_esquerda
    if transf.deslocar_direita is not None:
        res <<= transf.deslocar_direita
    if transf.subtrair_de is not None:
        res = transf.subtrair_de - res
    if transf.somar is not None:
        res -= transf.somar
    if transf.subtrair is not None:
        res += transf.subtrair
    return res


def _estender_sinal(valor: int, largura_bits: int) -> int:
    """Converte um inteiro sem sinal de `largura_bits` para inteiro com sinal em complemento para dois."""
    if largura_bits <= 0 or largura_bits >= 64:
        return valor
    mascara = (1 << largura_bits) - 1
    v = valor & mascara
    sinal = 1 << (largura_bits - 1)
    if v & sinal:
        return v - (1 << largura_bits)
    return v


def _formatar_operando(op: Operando) -> str:
    """Formata um operando reconstruído na sintaxe textual LusoCódigo."""
    if isinstance(op, OperandoRegisto):
        return op.nome
    if isinstance(op, OperandoImediato):
        return f"0x{op.valor:X}" if op.valor > 255 else str(op.valor)
    if isinstance(op, OperandoEtiqueta):
        return op.nome
    if isinstance(op, OperandoMemoriaIndireta):
        return f"[{op.registo_base}]"
    if isinstance(op, OperandoMemoriaBaseDeslocamento):
        sinal = "+" if op.deslocamento >= 0 else "-"
        return f"[{op.registo_base} {sinal} {abs(op.deslocamento)}]"
    if isinstance(op, OperandoMemoriaIndexada):
        partes = [op.registo_base, "+", op.registo_indice]
        if op.escala != 1:
            partes[-1] = f"{op.registo_indice} * {op.escala}"
        if op.deslocamento != 0:
            sinal = "+" if op.deslocamento > 0 else "-"
            partes.extend([sinal, str(abs(op.deslocamento))])
        return "[" + " ".join(partes) + "]"
    if isinstance(op, OperandoMemoriaDireta):
        return f"[0x{op.endereco:04X}]"
    return str(op)


def _pontuar_variante(variante: VarianteInstrucao) -> tuple[int, int, int]:
    """Atribui prioridade a cada variante: mais dígitos binários fixos primeiro para evitar falsos casamentos."""
    bits_fixos = 0
    for seg in variante.segmentos:
        if isinstance(seg, SegmentoConstanteBytes):
            bits_fixos += len(seg.bytes_hex) * 8
        elif isinstance(seg, (SegmentoByteComposto, SegmentoPalavraBits)):
            for c in seg.campos_bits:
                if isinstance(c, CampoBitsConstante):
                    bits_fixos += c.largura_bits
    return (bits_fixos, len(variante.segmentos), -len(variante.operandos))


class DesmontadorBinario:
    """Desmontador universal que inverte as regras declarativas da tabela em notação de objetos JavaScript."""

    def __init__(self, tabela: TabelaArquitetura) -> None:
        self.tabela = tabela
        self._motor = MotorBinario(tabela)
        candidatos: list[tuple[tuple[int, int, int], int, str, VarianteInstrucao]] = []
        ordem_idx = 0
        for mnem, def_inst in tabela.instrucoes.items():
            for var in def_inst.variantes:
                candidatos.append((_pontuar_variante(var), -ordem_idx, mnem, var))
                ordem_idx += 1
        candidatos.sort(key=lambda item: (item[0], item[1]), reverse=True)
        self._variantes_ordenadas: list[tuple[str, VarianteInstrucao]] = [
            (mnem, var) for _, _, mnem, var in candidatos
        ]

    def desmontar(
        self,
        codigo: bytes,
        endereco_base: int = 0,
        simbolos: dict[str, int] | None = None,
    ) -> list[InstrucaoDesmontada]:
        """Descodifica um bloco de octetos em instruções LusoCódigo com mapa de dígitos binários."""
        mapa_simbolos: dict[int, str] = {}
        if simbolos:
            for nome, end in simbolos.items():
                mapa_simbolos.setdefault(end, nome)

        resultado: list[InstrucaoDesmontada] = []
        pos = 0
        total = len(codigo)
        passo_fallback = max(1, self.tabela.metadados.alinhamento_instrucao_bytes)

        while pos < total:
            endereco_atual = endereco_base + pos
            casada = self._tentar_desmontar_em(
                codigo=codigo,
                pos=pos,
                endereco_atual=endereco_atual,
                endereco_base=endereco_base,
                mapa_simbolos=mapa_simbolos,
                simbolos=simbolos,
            )
            # Se nenhuma variante casar, emite os octetos como dados brutos e avança segundo o alinhamento.
            if casada is not None:
                resultado.append(casada)
                pos += len(casada.bytes_brutos)
            else:
                fatia = codigo[pos : min(total, pos + passo_fallback)]
                valores_txt = ", ".join(f"0x{b:02X}" for b in fatia)
                resultado.append(
                    InstrucaoDesmontada(
                        endereco=endereco_atual,
                        bytes_brutos=fatia,
                        mnemonica="octetos",
                        variante_id="dados_brutos",
                        operandos=(),
                        operandos_texto=valores_txt,
                        mapa_bits=(
                            CampoDesmontado(
                                segmento="dados",
                                bits=" ".join(f"{b:08b}" for b in fatia),
                                descricao="Dados ou opcode não reconhecido",
                                valor=int.from_bytes(fatia, "little"),
                            ),
                        ),
                    )
                )
                pos += len(fatia)

        return resultado

    def desmontar_imagem(
        self,
        imagem: ImagemBinaria,
    ) -> tuple[list[tuple[RegiaoBinaria, list[InstrucaoDesmontada]]], list[RegiaoBinaria]]:
        """Desmonta linearmente as secções executáveis de uma imagem e separa as secções de dados."""
        secoes_codigo: list[tuple[RegiaoBinaria, list[InstrucaoDesmontada]]] = []
        for regiao in imagem.regioes_executaveis:
            insts = self.desmontar(
                regiao.dados,
                endereco_base=regiao.endereco_virtual,
                simbolos=imagem.simbolos,
            )
            secoes_codigo.append((regiao, insts))
        return secoes_codigo, list(imagem.regioes_dados)

    def formatar_imagem_para_nivel(
        self,
        imagem: ImagemBinaria,
        nivel_saida: str = "0.3",
        modelo: str | None = None,
        usar_preposicoes: bool = False,
    ) -> str:
        """Emite o resultado da desmontagem de um executável ou binário em `0.2`, `0.3`, `0.4`, `1` ou `ingles`."""
        from nucleo.tradutor_classico import (
            formatar_instrucao_classica,
            formatar_instrucao_luso_nivel,
        )

        destino = nivel_saida.strip().lower()
        if destino not in {"0.2", "0.3", "0.4", "1", "ingles"}:
            raise ErroCodificacao(
                f"Formato de saída de desmontagem inválido '{nivel_saida}'. "
                "Use '0.2', '0.3', '0.4', '1' ou 'ingles'."
            )

        secoes_codigo, secoes_dados = self.desmontar_imagem(imagem)
        arq_id = self.tabela.metadados.identificador
        modelo_efetivo = modelo or f"{arq_id}_generico"

        etiquetas_ref: set[str] = set()
        for _, insts in secoes_codigo:
            for inst in insts:
                for op in inst.operandos:
                    if isinstance(op, OperandoEtiqueta):
                        etiquetas_ref.add(op.nome)

        simb_por_end: dict[int, list[str]] = {}
        for nome_s, end_s in imagem.simbolos.items():
            simb_por_end.setdefault(end_s, []).append(nome_s)

        def _etqs_em(endereco: int) -> list[str]:
            nomes: list[str] = []
            for s in simb_por_end.get(endereco, ()):
                if s not in nomes:
                    nomes.append(s)
            etq_padrao = f"etq_0x{endereco:X}"
            if etq_padrao in etiquetas_ref and etq_padrao not in nomes:
                nomes.append(etq_padrao)
            return nomes

        linhas: list[str] = []
        if destino == "ingles":
            dialeto = self.tabela.metadados.sintaxe_classica.dialeto
            linhas.append(f"; Desmontado de {imagem.formato} ({arq_id}, dialeto {dialeto})")
            if dialeto == "intel":
                linhas.append(".intel_syntax noprefix")
            linhas.append("")
        elif destino == "0.2":
            linhas.append('.nível "0.2"')
            linhas.append(f'.arquitetura "{arq_id}"')
            linhas.append(f'.modelo "{modelo_efetivo}"')
            linhas.append("")
        elif destino in {"0.3", "0.4"}:
            linhas.append(f'.nível "{destino}"')
            linhas.append(f'.arquitetura "{arq_id}"')
            linhas.append(f'.modelo "{modelo_efetivo}"')
            linhas.append("")
        else:
            linhas.append('.nível "1"')
            linhas.append(f'.arquitetura "{arq_id}"')
            linhas.append("")

        mapa_inverso: dict[str, str] = {}
        if destino == "1":
            for reg_univ, reg_esp in self.tabela.registos_universais.items():
                if reg_esp is not None and reg_esp not in mapa_inverso:
                    mapa_inverso[reg_esp] = reg_univ

        for regiao, insts in secoes_codigo:
            linhas.append(
                f"; --- Secção executável {regiao.nome} (0x{regiao.endereco_virtual:X}, {len(regiao.dados)} octeto(s)) ---"
            )
            for inst in insts:
                if destino == "0.2":
                    hex_str = " ".join(f"{b:02X}" for b in inst.bytes_brutos)
                    mnem_txt = formatar_instrucao_luso_nivel(inst, self.tabela, nivel="0.3")
                    linhas.append(f"{hex_str:<24} ; 0x{inst.endereco:08X} | {mnem_txt}")
                    continue

                for etq in _etqs_em(inst.endereco):
                    linhas.append(f"{etq}:")

                if destino == "ingles":
                    linhas.append(f"    {formatar_instrucao_classica(inst, self.tabela)}")
                elif destino in {"0.3", "0.4"}:
                    linhas.append(
                        f"    {formatar_instrucao_luso_nivel(inst, self.tabela, nivel=destino, usar_preposicoes=usar_preposicoes)}"
                    )
                else:
                    # Nível 1: substitui registos nativos por universais quando existentes.
                    ops_elev: list[str] = []
                    for op in inst.operandos:
                        if isinstance(op, OperandoRegisto):
                            ops_elev.append(mapa_inverso.get(op.nome, op.nome))
                        elif isinstance(op, OperandoMemoriaIndireta):
                            ops_elev.append(f"[{mapa_inverso.get(op.registo_base, op.registo_base)}]")
                        elif isinstance(op, OperandoMemoriaBaseDeslocamento):
                            b_nome = mapa_inverso.get(op.registo_base, op.registo_base)
                            sinal = "+" if op.deslocamento >= 0 else "-"
                            ops_elev.append(f"[{b_nome} {sinal} {abs(op.deslocamento)}]")
                        else:
                            ops_elev.append(_formatar_operando(op))
                    if ops_elev:
                        linhas.append(f"    {inst.mnemonica}({', '.join(ops_elev)})")
                    else:
                        linhas.append(f"    {inst.mnemonica}")

        for reg_dados in secoes_dados:
            linhas.append("")
            linhas.append(
                f"; --- Secção de dados {reg_dados.nome} (0x{reg_dados.endereco_virtual:X}, {len(reg_dados.dados)} octeto(s)) ---"
            )
            if destino == "0.2":
                for i in range(0, len(reg_dados.dados), 16):
                    fatia = reg_dados.dados[i : i + 16]
                    hex_d = " ".join(f"{b:02X}" for b in fatia)
                    linhas.append(f"; 0x{reg_dados.endereco_virtual + i:08X} [dados]: {hex_d}")
            else:
                diretiva_d = ".byte" if destino == "ingles" else "octetos"
                for i in range(0, len(reg_dados.dados), 16):
                    fatia = reg_dados.dados[i : i + 16]
                    vals = ", ".join(f"0x{b:02X}" for b in fatia)
                    linhas.append(f"    {diretiva_d} {vals}")

        return "\n".join(linhas) + "\n"

    def formatar_listagem(
        self,
        instrucoes: Sequence[InstrucaoDesmontada],
        incluir_mapa_bits: bool = False,
    ) -> str:
        """Formata instruções desmontadas numa listagem legível estilo Raio-X."""
        linhas: list[str] = []
        for inst in instrucoes:
            hex_str = " ".join(f"{b:02X}" for b in inst.bytes_brutos)
            cabecalho = (
                f"0x{inst.endereco:08X} | {hex_str:<24} | "
                f"{inst.mnemonica}({inst.operandos_texto})"
                if inst.operandos_texto
                else f"0x{inst.endereco:08X} | {hex_str:<24} | {inst.mnemonica}"
            )
            linhas.append(cabecalho)
            if incluir_mapa_bits:
                for campo in inst.mapa_bits:
                    linhas.append(
                        f"             [{campo.segmento}] {campo.bits} -> {campo.descricao} = {campo.valor}"
                    )
        return "\n".join(linhas)

    def _tentar_desmontar_em(
        self,
        codigo: bytes,
        pos: int,
        endereco_atual: int,
        endereco_base: int,
        mapa_simbolos: dict[int, str],
        simbolos: dict[str, int] | None,
    ) -> InstrucaoDesmontada | None:
        """Percorre as variantes ordenadas por especificidade até encontrar a primeira compatível."""
        for mnem, var in self._variantes_ordenadas:
            candidato = self._casar_variante(
                mnem=mnem,
                variante=var,
                codigo=codigo,
                pos=pos,
                endereco_atual=endereco_atual,
                endereco_base=endereco_base,
                mapa_simbolos=mapa_simbolos,
                simbolos=simbolos,
            )
            if candidato is not None:
                return candidato
        return None

    def _casar_variante(
        self,
        mnem: str,
        variante: VarianteInstrucao,
        codigo: bytes,
        pos: int,
        endereco_atual: int,
        endereco_base: int,
        mapa_simbolos: dict[int, str],
        simbolos: dict[str, int] | None,
    ) -> InstrucaoDesmontada | None:
        # Gera combinações de octetos opcionais (`emitir_se != "sempre"`), testando
        # primeiro a hipótese de estarem presentes e depois a hipótese de terem sido omitidos.
        segs = variante.segmentos
        indices_opc = [
            i for i, s in enumerate(segs)
            if isinstance(s, SegmentoByteComposto) and s.emitir_se != "sempre"
        ]
        mascaras = [0]
        for idx_opc in indices_opc:
            novas: list[int] = []
            for m in mascaras:
                novas.append(m | (1 << idx_opc))  # tentar presente primeiro
                novas.append(m)                   # tentar omitido
            mascaras = novas

        for mask_opc in mascaras:
            res = self._casar_variante_com_mascara(
                mnem=mnem,
                variante=variante,
                codigo=codigo,
                pos=pos,
                endereco_atual=endereco_atual,
                endereco_base=endereco_base,
                mapa_simbolos=mapa_simbolos,
                simbolos=simbolos,
                mask_opc=mask_opc,
            )
            if res is not None:
                return res
        return None

    def _casar_variante_com_mascara(
        self,
        mnem: str,
        variante: VarianteInstrucao,
        codigo: bytes,
        pos: int,
        endereco_atual: int,
        endereco_base: int,
        mapa_simbolos: dict[int, str],
        simbolos: dict[str, int] | None,
        mask_opc: int,
    ) -> InstrucaoDesmontada | None:
        cursor = pos
        total = len(codigo)
        # (operando, propriedade, origem, base_pc) -> lista de (bit_origem, largura, valor_bits, transformação)
        extraidos: dict[tuple[str, str, str, str], list[tuple[int, int, int, TransformacaoValor | None]]] = {}
        campos_desc: list[CampoDesmontado] = []

        for idx_seg, seg in enumerate(variante.segmentos):
            if isinstance(seg, SegmentoConstanteBytes):
                esperado = bytes.fromhex("".join(seg.bytes_hex))
                if cursor + len(esperado) > total or codigo[cursor : cursor + len(esperado)] != esperado:
                    return None
                campos_desc.append(
                    CampoDesmontado(
                        segmento="constante_bytes",
                        bits=" ".join(f"{b:08b}" for b in esperado),
                        descricao="Opcode fixo",
                        valor=int.from_bytes(esperado, "big"),
                    )
                )
                cursor += len(esperado)

            elif isinstance(seg, SegmentoByteComposto):
                if seg.emitir_se != "sempre" and not (mask_opc & (1 << idx_seg)):
                    # Quando o octeto opcional foi omitido, preenchemos os campos dinâmicos com 0 ou com o valor base.
                    if seg.emitir_se == "se_diferente_valor_base" and seg.valor_base_omissao is not None:
                        b_val = seg.valor_base_omissao
                    else:
                        b_val = 0
                    for c in seg.campos_bits:
                        if isinstance(c, CampoBitsConstante):
                            if ((b_val >> c.bit_destino) & ((1 << c.largura_bits) - 1)) != c.valor:
                                return None
                        elif isinstance(c, CampoBitsDinamico):
                            chave = (c.operando, c.propriedade_operando, c.origem, c.base_pc_relativo)
                            v_bits = (b_val >> c.bit_destino) & ((1 << c.largura_bits) - 1)
                            extraidos.setdefault(chave, []).append((c.bit_origem, c.largura_bits, v_bits, c.transformacao))
                    continue

                if cursor >= total:
                    return None
                b_val = codigo[cursor]
                if seg.emitir_se == "se_nao_zero" and b_val == 0:
                    return None
                if seg.emitir_se == "se_diferente_valor_base" and b_val == seg.valor_base_omissao:
                    return None
                for c in seg.campos_bits:
                    mascara = (1 << c.largura_bits) - 1
                    v_bits = (b_val >> c.bit_destino) & mascara
                    if isinstance(c, CampoBitsConstante):
                        if v_bits != c.valor:
                            return None
                        campos_desc.append(
                            CampoDesmontado(seg.nome or "byte_composto", f"{v_bits:0{c.largura_bits}b}", "constante", v_bits)
                        )
                    elif isinstance(c, CampoBitsDinamico):
                        chave = (c.operando, c.propriedade_operando, c.origem, c.base_pc_relativo)
                        extraidos.setdefault(chave, []).append((c.bit_origem, c.largura_bits, v_bits, c.transformacao))
                        campos_desc.append(
                            CampoDesmontado(
                                seg.nome or "byte_composto",
                                f"{v_bits:0{c.largura_bits}b}",
                                f"{c.operando}.{c.propriedade_operando}[{c.bit_origem}..{c.bit_origem + c.largura_bits - 1}]",
                                v_bits,
                            )
                        )
                cursor += 1

            elif isinstance(seg, SegmentoPalavraBits):
                nbytes = seg.largura_bits // 8
                if cursor + nbytes > total:
                    return None
                ordem = (
                    self.tabela.ordem_bytes.instrucoes
                    if seg.ordem_bytes == "padrao_instrucoes"
                    else seg.ordem_bytes
                )
                palavra = int.from_bytes(
                    codigo[cursor : cursor + nbytes],
                    "little" if ordem == "little_endian" else "big",
                    signed=False,
                )
                for c in seg.campos_bits:
                    mascara = (1 << c.largura_bits) - 1
                    v_bits = (palavra >> c.bit_destino) & mascara
                    if isinstance(c, CampoBitsConstante):
                        if v_bits != c.valor:
                            return None
                        campos_desc.append(
                            CampoDesmontado("palavra_bits", f"{v_bits:0{c.largura_bits}b}", "constante", v_bits)
                        )
                    elif isinstance(c, CampoBitsDinamico):
                        chave = (c.operando, c.propriedade_operando, c.origem, c.base_pc_relativo)
                        extraidos.setdefault(chave, []).append((c.bit_origem, c.largura_bits, v_bits, c.transformacao))
                        campos_desc.append(
                            CampoDesmontado(
                                "palavra_bits",
                                f"{v_bits:0{c.largura_bits}b}",
                                f"{c.operando}.{c.propriedade_operando}[{c.bit_origem}..{c.bit_origem + c.largura_bits - 1}]",
                                v_bits,
                            )
                        )
                cursor += nbytes

            elif isinstance(seg, SegmentoInteiro):
                if cursor + seg.largura_bytes > total:
                    return None
                ordem = seg.ordem_bytes
                if ordem == "padrao_dados":
                    ordem = self.tabela.ordem_bytes.dados
                elif ordem == "padrao_instrucoes":
                    ordem = self.tabela.ordem_bytes.instrucoes
                raw = codigo[cursor : cursor + seg.largura_bytes]
                val_int = int.from_bytes(
                    raw,
                    "little" if ordem == "little_endian" else "big",
                    signed=seg.sinalizado,
                )
                chave = (seg.operando, seg.propriedade_operando, seg.referencia, seg.base_pc_relativo)
                extraidos.setdefault(chave, []).append((0, seg.largura_bytes * 8, val_int, seg.transformacao))
                campos_desc.append(
                    CampoDesmontado(
                        "inteiro",
                        " ".join(f"{b:08b}" for b in raw),
                        f"{seg.operando}.{seg.propriedade_operando}",
                        val_int,
                    )
                )
                cursor += seg.largura_bytes

        fim_instrucao = endereco_base + cursor
        valores_op = self._recombinar_valores(extraidos)
        operandos = self._reconstruir_operandos(
            variante=variante,
            valores_op=valores_op,
            inicio_instrucao=endereco_atual,
            fim_instrucao=fim_instrucao,
            endereco_base=endereco_base,
            mapa_simbolos=mapa_simbolos,
        )
        if operandos is None:
            return None

        # Validação bidirecional exata contra o `MotorBinario`: só aceitamos
        # a descodificação se reemitir os operandos reconstruídos produzir octetos idênticos.
        bytes_consumidos = codigo[pos:cursor]
        inst_ir = InstrucaoMontagem(mnemonica=mnem, operandos=tuple(operandos))
        simbolos_verif = dict(simbolos or {})
        for op in operandos:
            if isinstance(op, OperandoEtiqueta) and op.nome not in simbolos_verif:
                if op.nome.startswith("etq_0x"):
                    simbolos_verif[op.nome] = int(op.nome[4:], 16)
                elif op.nome.startswith("0x"):
                    simbolos_verif[op.nome] = int(op.nome, 16)
        try:
            reemitido = self._motor.codificar_instrucao(
                inst_ir,
                simbolos=simbolos_verif,
                endereco_atual=endereco_atual,
                endereco_base=endereco_base,
            )
        except ErroCodificacao:
            return None
        if reemitido != bytes_consumidos:
            return None

        operandos_txt = ", ".join(_formatar_operando(op) for op in operandos)
        return InstrucaoDesmontada(
            endereco=endereco_atual,
            bytes_brutos=bytes_consumidos,
            mnemonica=mnem,
            variante_id=variante.identificador,
            operandos=tuple(operandos),
            operandos_texto=operandos_txt,
            mapa_bits=tuple(campos_desc),
        )

    def _recombinar_valores(
        self,
        extraidos: dict[tuple[str, str, str, str], list[tuple[int, int, int, TransformacaoValor | None]]],
    ) -> dict[tuple[str, str], tuple[int, str, str, int]]:
        """Recombina campos partidos e devolve `(operando, propriedade) -> (valor_bruto, origem, base_pc, largura_total_bits)`."""
        resultado: dict[tuple[str, str], tuple[int, str, str, int]] = {}
        por_op_prop: dict[tuple[str, str], list[tuple[str, str, int, int, int, TransformacaoValor | None]]] = {}
        for (op, prop, orig, base_pc), lista in extraidos.items():
            for bit_o, larg, val, transf in lista:
                por_op_prop.setdefault((op, prop), []).append((orig, base_pc, bit_o, larg, val, transf))

        for (op, prop), pecas in por_op_prop.items():
            orig = pecas[0][0]
            base_pc = pecas[0][1]
            # Se houver apenas 1 peça, aplica inversão direta (pode ter vindo de `SegmentoInteiro` já com sinal).
            if len(pecas) == 1:
                _, _, bit_o, larg, val, transf = pecas[0]
                combinado = val << bit_o
                larg_total = bit_o + larg
                valor_inv = _inverter_transformacao(combinado, transf)
                resultado[(op, prop)] = (valor_inv, orig, base_pc, larg_total)
            else:
                sobrepostas = len({(bit_o, larg) for _, _, bit_o, larg, _, _ in pecas}) < len(pecas)
                if sobrepostas and all(bit_o == 0 for _, _, bit_o, _, _, _ in pecas):
                    escolhida = next(
                        (p for p in pecas if p[5] is None or p[5].mascara_bits is None),
                        pecas[0],
                    )
                    _, _, bit_o, larg, val, transf = escolhida
                    valor_inv = _inverter_transformacao(val << bit_o, transf)
                    larg_total = bit_o + larg
                else:
                    transfs_distintas = {p[5] for p in pecas}
                    combinado = 0
                    larg_total = 0
                    if len(transfs_distintas) == 1:
                        for _, _, bit_o, larg, val, _ in pecas:
                            combinado |= (val & ((1 << larg) - 1)) << bit_o
                            larg_total = max(larg_total, bit_o + larg)
                        valor_inv = _inverter_transformacao(combinado, pecas[0][5])
                    else:
                        for _, _, bit_o, larg, val, transf in pecas:
                            mask = (1 << larg) - 1
                            if transf is not None:
                                shift_efetivo = (
                                    bit_o
                                    + (transf.deslocar_direita or 0)
                                    - (transf.deslocar_esquerda or 0)
                                )
                                val_inv = _inverter_transformacao(val, transf)
                                val_peca = (val_inv >> shift_efetivo) & mask
                                pos_destino = shift_efetivo
                            else:
                                val_peca = val & mask
                                pos_destino = bit_o
                            combinado |= val_peca << pos_destino
                            larg_total = max(larg_total, pos_destino + larg)
                        valor_inv = combinado
                resultado[(op, prop)] = (valor_inv, orig, base_pc, larg_total)
        return resultado

    def _resolver_registo_por_hw(
        self,
        codigo_hw: int,
        definicao: DefinicaoOperando,
        eh_indice: bool = False,
    ) -> str | None:
        """Procura o nome do registo físico correspondente ao código numérico do equipamento físico (hardware)."""
        larg = (definicao.largura_indice_bits or definicao.largura_bits) if eh_indice else definicao.largura_bits
        classes = definicao.classe_indice if eh_indice else definicao.classe_registo
        permitidos = (
            {self.tabela.obter_nome_registo_especifico(r) for r in definicao.registos_permitidos}
            if not eh_indice and definicao.registos_permitidos is not None
            else None
        )
        proibidos_src = definicao.indices_proibidos if eh_indice else definicao.registos_proibidos
        proibidos = (
            {self.tabela.obter_nome_registo_especifico(r) for r in proibidos_src}
            if proibidos_src is not None
            else set()
        )
        for nome_esp, def_reg in self.tabela.registos_especificos.items():
            if def_reg.codigo_hardware != codigo_hw:
                continue
            if larg is not None and def_reg.largura_bits != larg:
                continue
            if classes is not None and def_reg.classe not in classes:
                continue
            if permitidos is not None and nome_esp not in permitidos:
                continue
            if nome_esp in proibidos:
                continue
            return nome_esp
        return None

    def _resolver_registo_com_parcial(
        self,
        codigo_hw: int,
        definicao: DefinicaoOperando,
    ) -> str | None:
        """Resolve códigos físicos de 3 dígitos binários quando o prefixo alto do registo está implícito."""
        reg = self._resolver_registo_por_hw(codigo_hw, definicao)
        if reg is not None or not definicao.registos_permitidos:
            return reg
        candidatos: list[str] = []
        for reg_perm in definicao.registos_permitidos:
            nome_esp = self.tabela.obter_nome_registo_especifico(reg_perm)
            def_reg = self.tabela.registos_especificos[nome_esp]
            if (codigo_hw | (def_reg.codigo_hardware & 0x7)) == def_reg.codigo_hardware:
                cand = self._resolver_registo_por_hw(def_reg.codigo_hardware, definicao)
                if cand is not None and cand not in candidatos:
                    candidatos.append(cand)
        if len(candidatos) == 1:
            return candidatos[0]
        return None

    def _reconstruir_operandos(
        self,
        variante: VarianteInstrucao,
        valores_op: dict[tuple[str, str], tuple[int, str, str, int]],
        inicio_instrucao: int,
        fim_instrucao: int,
        endereco_base: int,
        mapa_simbolos: dict[int, str],
    ) -> list[Operando] | None:
        """Reconstrói os operandos tipados da representação intermédia a partir dos campos descodificados."""
        operandos: list[Operando] = []
        for def_op in variante.operandos:
            nome = def_op.nome
            if def_op.tipo == "registo":
                if (nome, "codigo_hardware") in valores_op:
                    hw = valores_op[(nome, "codigo_hardware")][0]
                    reg = self._resolver_registo_por_hw(hw, def_op)
                elif def_op.registos_permitidos and len(def_op.registos_permitidos) == 1:
                    reg = self.tabela.obter_nome_registo_especifico(def_op.registos_permitidos[0])
                else:
                    return None
                if reg is None:
                    return None
                operandos.append(OperandoRegisto(reg))

            elif def_op.tipo == "imediato":
                if (nome, "valor") not in valores_op:
                    return None
                val, _, _, larg = valores_op[(nome, "valor")]
                if def_op.sinalizado and val >= 0 and larg < 64:
                    val = _estender_sinal(val, larg)
                operandos.append(OperandoImediato(val))

            elif def_op.tipo == "etiqueta":
                if (nome, "valor") not in valores_op:
                    return None
                val, orig, base_pc, larg = valores_op[(nome, "valor")]
                unidade = self.tabela.metadados.unidade_enderecamento_codigo
                mult = 1 if unidade == "byte" else (2 if unidade == "palavra_16" else 4)
                if orig == "absoluto":
                    alvo_abs = val * mult
                else:
                    if val >= 0 and larg < 64:
                        val = _estender_sinal(val, larg)
                    pc_ref = inicio_instrucao if base_pc == "inicio_instrucao" else fim_instrucao
                    alvo_abs = pc_ref + val * mult
                etq = mapa_simbolos.get(alvo_abs, f"etq_0x{alvo_abs:X}")
                operandos.append(OperandoEtiqueta(etq))

            elif def_op.tipo == "memoria_indireta":
                chave = (nome, "registo_base") if (nome, "registo_base") in valores_op else (nome, "codigo_hardware")
                if chave in valores_op:
                    reg = self._resolver_registo_com_parcial(valores_op[chave][0], def_op)
                elif def_op.registos_permitidos and len(def_op.registos_permitidos) == 1:
                    reg = self.tabela.obter_nome_registo_especifico(def_op.registos_permitidos[0])
                else:
                    return None
                if reg is None:
                    return None
                operandos.append(OperandoMemoriaIndireta(reg))

            elif def_op.tipo == "memoria_base_deslocamento":
                if (nome, "deslocamento") not in valores_op:
                    return None
                chave_b = (nome, "registo_base") if (nome, "registo_base") in valores_op else (nome, "codigo_hardware")
                if chave_b in valores_op:
                    reg = self._resolver_registo_com_parcial(valores_op[chave_b][0], def_op)
                elif def_op.registos_permitidos and len(def_op.registos_permitidos) == 1:
                    reg = self.tabela.obter_nome_registo_especifico(def_op.registos_permitidos[0])
                else:
                    return None
                if reg is None:
                    return None
                disp, _, _, larg = valores_op[(nome, "deslocamento")]
                if def_op.sinalizado and disp >= 0 and larg < 64:
                    disp = _estender_sinal(disp, larg)
                operandos.append(OperandoMemoriaBaseDeslocamento(reg, disp))

            elif def_op.tipo == "memoria_indexada":
                if (nome, "registo_base") not in valores_op or (nome, "registo_indice") not in valores_op:
                    return None
                base = self._resolver_registo_por_hw(valores_op[(nome, "registo_base")][0], def_op)
                indice = self._resolver_registo_por_hw(valores_op[(nome, "registo_indice")][0], def_op, eh_indice=True)
                if base is None or indice is None:
                    return None
                if (nome, "log2_escala") in valores_op:
                    escala = 1 << valores_op[(nome, "log2_escala")][0]
                elif (nome, "escala") in valores_op:
                    escala = valores_op[(nome, "escala")][0]
                elif def_op.escalas_permitidas and len(def_op.escalas_permitidas) == 1:
                    escala = def_op.escalas_permitidas[0]
                else:
                    escala = 1
                disp = 0
                if (nome, "deslocamento") in valores_op:
                    disp, _, _, larg = valores_op[(nome, "deslocamento")]
                    if def_op.sinalizado and disp >= 0 and larg < 64:
                        disp = _estender_sinal(disp, larg)
                operandos.append(OperandoMemoriaIndexada(base, indice, escala, disp))

            elif def_op.tipo == "memoria_direta":
                chave_d = (nome, "endereco") if (nome, "endereco") in valores_op else (nome, "valor")
                if chave_d not in valores_op:
                    return None
                operandos.append(OperandoMemoriaDireta(valores_op[chave_d][0]))
            else:
                return None

        return operandos
