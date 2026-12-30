"""Carregamento e validação de tabelas externas de arquitetura em notação de objetos JavaScript.

Um compilador dirigido por tabelas separa o motor de codificação (código Python)
das regras concretas de cada processador (dados externos em `tabelas_arquitetura/`).
Este módulo lê os ficheiros de tabela das arquiteturas, resolve herança (`estende`) e
módulos opcionais (`extensoes`), e valida a integridade estrutural de registos,
operandos e segmentos binários antes da montagem.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Union

from lusocodigo.nucleo.erros import ErroCodificacao, ErroTabelaArquitetura

_REGISTOS_UNIVERSAIS_OBRIGATORIOS: tuple[str, ...] = (
    "acumulador",
    "base",
    "contador",
    "dados",
    "ponteiro_pilha",
    "ponteiro_base",
)

_ORDENS_BYTES_VALIDAS = {"little_endian", "big_endian"}
_UNIDADES_ENDERECAMENTO_VALIDAS = {"byte", "palavra_16", "palavra_32"}


@dataclass(frozen=True)
class SintaxeClassicaArquitetura:
    """Convenções da linguagem de montagem clássica em inglês para uma arquitetura."""

    dialeto: str = "intel"
    estilo_memoria: str = "colchetes"
    ordem_operandos_padrao_03: str = "canonica"
    ordem_operandos_padrao_04: str = "origem_destino"


@dataclass(frozen=True)
class MetadadosArquitetura:
    """Metadados físicos e estruturais de uma arquitetura alvo."""

    identificador: str
    nome_completo: str
    familia: str
    largura_palavra_bits: int
    largura_endereco_bits: int
    largura_instrucao_modo: str
    largura_instrucao_minima_bytes: int
    largura_instrucao_maxima_bytes: int
    alinhamento_instrucao_bytes: int
    alinhamento_pilha_bytes: int
    unidade_enderecamento_codigo: str
    descricao: str | None = None
    sintaxe_classica: SintaxeClassicaArquitetura = field(default_factory=SintaxeClassicaArquitetura)


@dataclass(frozen=True)
class OrdemBytes:
    """Ordem dos octetos em memória para dados e para instruções."""

    dados: str
    instrucoes: str


@dataclass(frozen=True)
class DefinicaoRegisto:
    """Descrição física de um registo específico do equipamento físico (hardware)."""

    codigo_hardware: int
    largura_bits: int
    classe: str
    registo_pai: str | None = None
    deslocamento_bits_no_pai: int = 0
    somente_leitura: bool = False
    reservado_sistema: bool = False
    nome_nativo_referencia: str | None = None
    aliases_nativos: tuple[str, ...] = ()
    descricao: str | None = None


@dataclass(frozen=True)
class TransformacaoValor:
    """Transformações aritméticas e binárias aplicadas a um valor."""

    subtrair: int | None = None
    somar: int | None = None
    subtrair_de: int | None = None
    deslocar_direita: int | None = None
    deslocar_esquerda: int | None = None
    mascara_bits: int | None = None


@dataclass(frozen=True)
class CampoBitsConstante:
    """Campo de dígitos binários com valor constante fixo."""

    bit_destino: int
    largura_bits: int
    valor: int


@dataclass(frozen=True)
class CampoBitsDinamico:
    """Campo de dígitos binários extraído dinamicamente de um operando ou endereço."""

    origem: str
    bit_destino: int
    largura_bits: int
    operando: str
    propriedade_operando: str = "valor"
    bit_origem: int = 0
    base_pc_relativo: str = "fim_instrucao"
    transformacao: TransformacaoValor | None = None


CampoBits = Union[CampoBitsConstante, CampoBitsDinamico]


@dataclass(frozen=True)
class SegmentoConstanteBytes:
    """Sequência fixa de octetos em hexadecimal (por exemplo, códigos de operação constantes)."""

    bytes_hex: tuple[str, ...]


@dataclass(frozen=True)
class SegmentoByteComposto:
    """Um octeto construído a partir de campos de dígitos binários, com emissão opcional."""

    campos_bits: tuple[CampoBits, ...]
    nome: str | None = None
    emitir_se: str = "sempre"
    valor_base_omissao: int | None = None


@dataclass(frozen=True)
class SegmentoPalavraBits:
    """Palavra binária de largura fixa (16, 32 ou 64 dígitos binários) montada por campos de dígitos binários."""

    largura_bits: int
    campos_bits: tuple[CampoBits, ...]
    ordem_bytes: str = "padrao_instrucoes"


@dataclass(frozen=True)
class SegmentoInteiro:
    """Valor inteiro completo serializado em octetos na ordem configurada."""

    operando: str
    largura_bytes: int
    propriedade_operando: str = "valor"
    sinalizado: bool = False
    ordem_bytes: str = "padrao_dados"
    referencia: str = "valor"
    base_pc_relativo: str = "fim_instrucao"
    transformacao: TransformacaoValor | None = None


SegmentoCodificacao = Union[
    SegmentoConstanteBytes,
    SegmentoByteComposto,
    SegmentoPalavraBits,
    SegmentoInteiro,
]


@dataclass(frozen=True)
class DefinicaoOperando:
    """Restrições de tipo, largura e domínio de um operando de instrução."""

    nome: str
    tipo: str
    largura_bits: int | None = None
    sinalizado: bool = False
    classe_registo: tuple[str, ...] | None = None
    registos_permitidos: tuple[str, ...] | None = None
    registos_proibidos: tuple[str, ...] | None = None
    classe_indice: tuple[str, ...] | None = None
    largura_indice_bits: int | None = None
    indices_proibidos: tuple[str, ...] | None = None
    escalas_permitidas: tuple[int, ...] | None = None
    valor_minimo: int | None = None
    valor_maximo: int | None = None
    alinhamento: int | None = None


@dataclass(frozen=True)
class VarianteInstrucao:
    """Assinatura específica de operandos e sequência de segmentos binários."""

    identificador: str
    operandos: tuple[DefinicaoOperando, ...]
    segmentos: tuple[SegmentoCodificacao, ...]
    descricao: str | None = None
    mnemonica_classica: str | None = None
    aliases_classicos: tuple[str, ...] = ()
    operandos_implicitos_classicos: dict[str, str] = field(default_factory=dict)
    ordem_operandos_03: tuple[str, ...] | None = None
    ordem_operandos_04: tuple[str, ...] | None = None


@dataclass(frozen=True)
class DefinicaoInstrucao:
    """Definição semântica e variantes de codificação de uma instrução."""

    mnemonica: str
    categoria: str
    descricao: str
    variantes: tuple[VarianteInstrucao, ...]
    altera_estado: bool | None = None
    mnemonica_classica: str | None = None
    aliases_classicos: tuple[str, ...] = ()
    ordem_operandos_03: tuple[str, ...] | None = None
    ordem_operandos_04: tuple[str, ...] | None = None


@dataclass(frozen=True)
class TabelaArquitetura:
    """Representação completa e validada de uma tabela de arquitetura."""

    versao_esquema: str
    metadados: MetadadosArquitetura
    ordem_bytes: OrdemBytes
    registos_universais: dict[str, str | None]
    registos_especificos: dict[str, DefinicaoRegisto]
    instrucoes: dict[str, DefinicaoInstrucao]
    formatos_binarios: dict[str, dict[str, Any]] = field(default_factory=dict)
    extensoes_carregadas: tuple[str, ...] = ()

    def existe_registo(self, nome: str) -> bool:
        """Indica se um nome de registo universal ou específico existe na tabela."""
        return nome in self.registos_universais or nome in self.registos_especificos

    def obter_nome_registo_especifico(self, nome: str) -> str:
        """Resolve um nome de registo (universal ou específico) para o nome específico."""
        if nome in self.registos_especificos:
            return nome
        if nome in self.registos_universais:
            alvo = self.registos_universais[nome]
            if alvo is None:
                raise ErroCodificacao(
                    f"O registo universal '{nome}' não possui equivalente na arquitetura "
                    f"'{self.metadados.identificador}'."
                )
            return alvo
        raise ErroCodificacao(
            f"Registo desconhecido '{nome}' na arquitetura '{self.metadados.identificador}'."
        )

    def resolver_registo(self, nome: str) -> DefinicaoRegisto:
        """Devolve a definição física para um registo universal ou específico."""
        nome_especifico = self.obter_nome_registo_especifico(nome)
        return self.registos_especificos[nome_especifico]

    def obter_instrucao(self, mnemonica: str) -> DefinicaoInstrucao:
        """Devolve a definição de instrução ou lança ErroCodificacao."""
        if mnemonica not in self.instrucoes:
            raise ErroCodificacao(
                f"Instrução '{mnemonica}' não definida na arquitetura "
                f"'{self.metadados.identificador}'."
            )
        return self.instrucoes[mnemonica]

    def resolver_registo_nativo(self, nome_classico: str) -> str | None:
        """Resolve um nome de registo clássico em inglês (ou sinónimo) para o registo específico Luso."""
        alvo = nome_classico.strip().lower()
        for nome_luso, def_reg in self.registos_especificos.items():
            if def_reg.nome_nativo_referencia and def_reg.nome_nativo_referencia.lower() == alvo:
                return nome_luso
            for sin in def_reg.aliases_nativos:
                if sin.lower() == alvo:
                    return nome_luso
        return None

    def obter_mnemonica_classica(
        self,
        definicao: DefinicaoInstrucao,
        variante: VarianteInstrucao | None = None,
    ) -> str:
        """Devolve a mnemónica em linguagem de montagem clássica para a instrução ou variante."""
        if variante is not None and variante.mnemonica_classica:
            return variante.mnemonica_classica
        if definicao.mnemonica_classica:
            return definicao.mnemonica_classica
        return definicao.mnemonica

    def obter_ordem_operandos_nivel(
        self,
        definicao: DefinicaoInstrucao,
        variante: VarianteInstrucao,
        nivel: str,
    ) -> tuple[str, ...]:
        """Devolve a sequência de nomes de operandos na ordem esperada pelo Nível 0.3, 0.4 ou 1."""
        canonicos = tuple(op.nome for op in variante.operandos)
        conjunto = set(canonicos)

        if nivel == "0.3":
            for cand in (variante.ordem_operandos_03, definicao.ordem_operandos_03):
                if cand is not None and len(cand) == len(canonicos) and set(cand) == conjunto:
                    return cand
            return canonicos

        if nivel in {"0.4", "1"}:
            for cand in (variante.ordem_operandos_04, definicao.ordem_operandos_04):
                if cand is not None and len(cand) == len(canonicos) and set(cand) == conjunto:
                    return cand
            # Regra uniforme dos Níveis 0.4 e 1: destino sempre no fim.
            if len(canonicos) == 2:
                primeiro, segundo = canonicos
                destinos_possiveis = {"destino", "memoria", "endereco", "porta"}
                origens_possiveis = {
                    "origem",
                    "valor",
                    "memoria",
                    "mem",
                    "endereco",
                    "porta",
                    "contagem",
                    "divisor",
                    "ponteiro_z",
                }
                if primeiro in destinos_possiveis and segundo in origens_possiveis and segundo != "destino":
                    return (segundo, primeiro)
            elif len(canonicos) == 3 and canonicos[0] == "destino":
                return (canonicos[1], canonicos[2], canonicos[0])
            return canonicos

        return canonicos


def _exigir_chave(dados: dict[str, Any], chave: str, contexto: str) -> Any:
    """Obtém uma chave obrigatória do dicionário ou lança `ErroTabelaArquitetura`."""
    if chave not in dados:
        raise ErroTabelaArquitetura(
            f"Campo obrigatório '{chave}' em falta em {contexto}."
        )
    return dados[chave]


def _analisar_transformacao(dados: dict[str, Any] | None) -> TransformacaoValor | None:
    """Constrói uma especificação opcional de transformação aritmética ou binária."""
    if dados is None:
        return None
    return TransformacaoValor(
        subtrair=dados.get("subtrair"),
        somar=dados.get("somar"),
        subtrair_de=dados.get("subtrair_de"),
        deslocar_direita=dados.get("deslocar_direita"),
        deslocar_esquerda=dados.get("deslocar_esquerda"),
        mascara_bits=dados.get("mascara_bits"),
    )


def _analisar_campo_bits(
    dados: dict[str, Any],
    nomes_operandos: set[str],
    contexto: str,
) -> CampoBits:
    """Valida e converte um campo de dígitos binários (constante, operando ou endereço)."""
    origem = _exigir_chave(dados, "origem", contexto)
    bit_destino = int(_exigir_chave(dados, "bit_destino", contexto))
    largura_bits = int(_exigir_chave(dados, "largura_bits", contexto))
    if largura_bits < 1 or largura_bits > 64:
        raise ErroTabelaArquitetura(
            f"largura_bits inválida ({largura_bits}) em {contexto}."
        )

    if origem == "constante":
        if "valor" in dados:
            valor = int(dados["valor"])
        elif "bits" in dados:
            valor = int(str(dados["bits"]), 2)
        else:
            raise ErroTabelaArquitetura(
                f"Campo de bits constante deve indicar 'valor' ou 'bits' em {contexto}."
            )
        return CampoBitsConstante(
            bit_destino=bit_destino,
            largura_bits=largura_bits,
            valor=valor,
        )

    if origem in {"operando", "relativo_pc", "absoluto"}:
        operando = str(_exigir_chave(dados, "operando", contexto))
        if operando not in nomes_operandos:
            raise ErroTabelaArquitetura(
                f"Operando '{operando}' referenciado em {contexto} não existe na variante."
            )
        return CampoBitsDinamico(
            origem=origem,
            bit_destino=bit_destino,
            largura_bits=largura_bits,
            operando=operando,
            propriedade_operando=str(dados.get("propriedade_operando", "valor")),
            bit_origem=int(dados.get("bit_origem", 0)),
            base_pc_relativo=str(dados.get("base_pc_relativo", "fim_instrucao")),
            transformacao=_analisar_transformacao(dados.get("transformacao")),
        )

    raise ErroTabelaArquitetura(f"Origem de campo de bits desconhecida '{origem}' em {contexto}.")


def _analisar_segmento(
    dados: dict[str, Any],
    nomes_operandos: set[str],
    contexto: str,
) -> SegmentoCodificacao:
    """Analisa um segmento de codificação binária da instrução (octetos fixos, campos de dígitos binários ou inteiro)."""
    tipo = _exigir_chave(dados, "tipo", contexto)
    if tipo == "constante_bytes":
        bytes_lista = _exigir_chave(dados, "bytes", contexto)
        if not isinstance(bytes_lista, list) or not bytes_lista:
            raise ErroTabelaArquitetura(f"Lista 'bytes' vazia ou inválida em {contexto}.")
        return SegmentoConstanteBytes(bytes_hex=tuple(str(b) for b in bytes_lista))

    if tipo == "byte_composto":
        campos_raw = _exigir_chave(dados, "campos_bits", contexto)
        campos = tuple(
            _analisar_campo_bits(c, nomes_operandos, f"{contexto}.campos_bits[{idx}]")
            for idx, c in enumerate(campos_raw)
        )
        valor_base = dados.get("valor_base_omissao")
        return SegmentoByteComposto(
            campos_bits=campos,
            nome=dados.get("nome"),
            emitir_se=str(dados.get("emitir_se", "sempre")),
            valor_base_omissao=int(valor_base) if valor_base is not None else None,
        )

    if tipo == "palavra_bits":
        largura_bits = int(_exigir_chave(dados, "largura_bits", contexto))
        if largura_bits not in {16, 32, 64}:
            raise ErroTabelaArquitetura(
                f"largura_bits inválida ({largura_bits}) em {contexto}."
            )
        campos_raw = _exigir_chave(dados, "campos_bits", contexto)
        campos = tuple(
            _analisar_campo_bits(c, nomes_operandos, f"{contexto}.campos_bits[{idx}]")
            for idx, c in enumerate(campos_raw)
        )
        return SegmentoPalavraBits(
            largura_bits=largura_bits,
            campos_bits=campos,
            ordem_bytes=str(dados.get("ordem_bytes", "padrao_instrucoes")),
        )

    if tipo == "inteiro":
        operando = str(_exigir_chave(dados, "operando", contexto))
        if operando not in nomes_operandos:
            raise ErroTabelaArquitetura(
                f"Operando '{operando}' referenciado em {contexto} não existe na variante."
            )
        largura_bytes = int(_exigir_chave(dados, "largura_bytes", contexto))
        if largura_bytes not in {1, 2, 4, 8}:
            raise ErroTabelaArquitetura(
                f"largura_bytes inválida ({largura_bytes}) em {contexto}."
            )
        return SegmentoInteiro(
            operando=operando,
            largura_bytes=largura_bytes,
            propriedade_operando=str(dados.get("propriedade_operando", "valor")),
            sinalizado=bool(dados.get("sinalizado", False)),
            ordem_bytes=str(dados.get("ordem_bytes", "padrao_dados")),
            referencia=str(dados.get("referencia", "valor")),
            base_pc_relativo=str(dados.get("base_pc_relativo", "fim_instrucao")),
            transformacao=_analisar_transformacao(dados.get("transformacao")),
        )

    raise ErroTabelaArquitetura(f"Tipo de segmento desconhecido '{tipo}' em {contexto}.")


def _analisar_operando(dados: dict[str, Any], contexto: str) -> DefinicaoOperando:
    """Analisa a assinatura e restrições de um operando de variante de instrução."""
    nome = str(_exigir_chave(dados, "nome", contexto))
    tipo = str(_exigir_chave(dados, "tipo", contexto))
    classe_raw = dados.get("classe_registo")
    classe_registo: tuple[str, ...] | None = None
    if isinstance(classe_raw, str):
        classe_registo = (classe_raw,)
    elif isinstance(classe_raw, list):
        classe_registo = tuple(str(c) for c in classe_raw)

    permitidos_raw = dados.get("registos_permitidos")
    registos_permitidos = (
        tuple(str(r) for r in permitidos_raw) if isinstance(permitidos_raw, list) else None
    )

    proibidos_raw = dados.get("registos_proibidos")
    registos_proibidos = (
        tuple(str(r) for r in proibidos_raw) if isinstance(proibidos_raw, list) else None
    )

    classe_indice_raw = dados.get("classe_indice")
    classe_indice: tuple[str, ...] | None = None
    if isinstance(classe_indice_raw, str):
        classe_indice = (classe_indice_raw,)
    elif isinstance(classe_indice_raw, list):
        classe_indice = tuple(str(c) for c in classe_indice_raw)

    indices_proibidos_raw = dados.get("indices_proibidos")
    indices_proibidos = (
        tuple(str(r) for r in indices_proibidos_raw)
        if isinstance(indices_proibidos_raw, list)
        else None
    )

    escalas_raw = dados.get("escalas_permitidas")
    escalas_permitidas = (
        tuple(int(e) for e in escalas_raw) if isinstance(escalas_raw, list) else None
    )

    return DefinicaoOperando(
        nome=nome,
        tipo=tipo,
        largura_bits=int(dados["largura_bits"]) if dados.get("largura_bits") is not None else None,
        sinalizado=bool(dados.get("sinalizado", False)),
        classe_registo=classe_registo,
        registos_permitidos=registos_permitidos,
        registos_proibidos=registos_proibidos,
        classe_indice=classe_indice,
        largura_indice_bits=(
            int(dados["largura_indice_bits"])
            if dados.get("largura_indice_bits") is not None
            else None
        ),
        indices_proibidos=indices_proibidos,
        escalas_permitidas=escalas_permitidas,
        valor_minimo=int(dados["valor_minimo"]) if dados.get("valor_minimo") is not None else None,
        valor_maximo=int(dados["valor_maximo"]) if dados.get("valor_maximo") is not None else None,
        alinhamento=int(dados["alinhamento"]) if dados.get("alinhamento") is not None else None,
    )


def carregar_tabela_dados(
    dados: dict[str, Any],
    extensoes_carregadas: tuple[str, ...] = (),
) -> TabelaArquitetura:
    """Constrói e valida uma `TabelaArquitetura` a partir de um dicionário em notação de objetos JavaScript."""
    if not isinstance(dados, dict):
        raise ErroTabelaArquitetura("A raiz da tabela de arquitetura deve ser um objeto JSON.")

    versao_esquema = str(_exigir_chave(dados, "versao_esquema", "raiz"))
    if versao_esquema not in {"1.0.0", "2.0.0"}:
        raise ErroTabelaArquitetura(
            f"Versão de esquema não suportada: '{versao_esquema}' (esperado '1.0.0' ou '2.0.0')."
        )
    meta_raw = _exigir_chave(dados, "metadados", "raiz")
    ordem_raw = _exigir_chave(dados, "ordem_bytes", "raiz")
    registos_raw = _exigir_chave(dados, "registos", "raiz")
    instrucoes_raw = _exigir_chave(dados, "instrucoes", "raiz")

    min_bytes = int(_exigir_chave(meta_raw, "largura_instrucao_minima_bytes", "metadados"))
    max_bytes = int(_exigir_chave(meta_raw, "largura_instrucao_maxima_bytes", "metadados"))
    if min_bytes < 1 or min_bytes > max_bytes:
        raise ErroTabelaArquitetura(
            f"Intervalo de largura de instrução inválido: mínimo={min_bytes}, máximo={max_bytes}."
        )

    unidade_codigo = str(_exigir_chave(meta_raw, "unidade_enderecamento_codigo", "metadados"))
    if unidade_codigo not in _UNIDADES_ENDERECAMENTO_VALIDAS:
        raise ErroTabelaArquitetura(
            f"Unidade de endereçamento de código inválida: '{unidade_codigo}'."
        )

    sintaxe_raw = meta_raw.get("sintaxe_classica") or {}
    sintaxe_classica = SintaxeClassicaArquitetura(
        dialeto=str(sintaxe_raw.get("dialeto", "intel")),
        estilo_memoria=str(sintaxe_raw.get("estilo_memoria", "colchetes")),
        ordem_operandos_padrao_03=str(sintaxe_raw.get("ordem_operandos_padrao_03", "canonica")),
        ordem_operandos_padrao_04=str(sintaxe_raw.get("ordem_operandos_padrao_04", "origem_destino")),
    )

    metadados = MetadadosArquitetura(
        identificador=str(_exigir_chave(meta_raw, "identificador", "metadados")),
        nome_completo=str(_exigir_chave(meta_raw, "nome_completo", "metadados")),
        familia=str(_exigir_chave(meta_raw, "familia", "metadados")),
        largura_palavra_bits=int(_exigir_chave(meta_raw, "largura_palavra_bits", "metadados")),
        largura_endereco_bits=int(_exigir_chave(meta_raw, "largura_endereco_bits", "metadados")),
        largura_instrucao_modo=str(_exigir_chave(meta_raw, "largura_instrucao_modo", "metadados")),
        largura_instrucao_minima_bytes=min_bytes,
        largura_instrucao_maxima_bytes=max_bytes,
        alinhamento_instrucao_bytes=int(
            _exigir_chave(meta_raw, "alinhamento_instrucao_bytes", "metadados")
        ),
        alinhamento_pilha_bytes=int(
            _exigir_chave(meta_raw, "alinhamento_pilha_bytes", "metadados")
        ),
        unidade_enderecamento_codigo=unidade_codigo,
        descricao=meta_raw.get("descricao"),
        sintaxe_classica=sintaxe_classica,
    )

    ordem_dados = str(_exigir_chave(ordem_raw, "dados", "ordem_bytes"))
    ordem_inst = str(_exigir_chave(ordem_raw, "instrucoes", "ordem_bytes"))
    if ordem_dados not in _ORDENS_BYTES_VALIDAS or ordem_inst not in _ORDENS_BYTES_VALIDAS:
        raise ErroTabelaArquitetura("ordem_bytes deve usar 'little_endian' ou 'big_endian'.")
    ordem_bytes = OrdemBytes(dados=ordem_dados, instrucoes=ordem_inst)

    universais_raw = _exigir_chave(registos_raw, "universais", "registos")
    especificos_raw = _exigir_chave(registos_raw, "especificos", "registos")

    for obrigatorio in _REGISTOS_UNIVERSAIS_OBRIGATORIOS:
        if obrigatorio not in universais_raw:
            raise ErroTabelaArquitetura(
                f"Registo universal obrigatório '{obrigatorio}' em falta."
            )

    registos_especificos: dict[str, DefinicaoRegisto] = {}
    for nome_reg, reg_dados in especificos_raw.items():
        registos_especificos[nome_reg] = DefinicaoRegisto(
            codigo_hardware=int(_exigir_chave(reg_dados, "codigo_hardware", f"registo.{nome_reg}")),
            largura_bits=int(_exigir_chave(reg_dados, "largura_bits", f"registo.{nome_reg}")),
            classe=str(_exigir_chave(reg_dados, "classe", f"registo.{nome_reg}")),
            registo_pai=reg_dados.get("registo_pai"),
            deslocamento_bits_no_pai=int(reg_dados.get("deslocamento_bits_no_pai", 0)),
            somente_leitura=bool(reg_dados.get("somente_leitura", False)),
            reservado_sistema=bool(reg_dados.get("reservado_sistema", False)),
            nome_nativo_referencia=reg_dados.get("nome_nativo_referencia"),
            aliases_nativos=tuple(str(a) for a in reg_dados.get("aliases_nativos", ())),
            descricao=reg_dados.get("descricao"),
        )

    # Garante a integridade da árvore de sub-registos (por exemplo, registos de 32/16/8 dígitos binários dentro de 64 dígitos binários).
    for nome_reg, def_reg in registos_especificos.items():
        if def_reg.registo_pai is not None and def_reg.registo_pai not in registos_especificos:
            raise ErroTabelaArquitetura(
                f"O registo '{nome_reg}' referencia registo_pai inexistente '{def_reg.registo_pai}'."
            )

    registos_universais: dict[str, str | None] = {}
    for nome_univ, alvo in universais_raw.items():
        if alvo is not None and alvo not in registos_especificos:
            raise ErroTabelaArquitetura(
                f"O registo universal '{nome_univ}' aponta para '{alvo}', "
                "que não existe em 'registos.especificos'."
            )
        registos_universais[nome_univ] = alvo

    instrucoes: dict[str, DefinicaoInstrucao] = {}
    for mnemonica, inst_dados in instrucoes_raw.items():
        ctx_inst = f"instrucoes.{mnemonica}"
        categoria = str(_exigir_chave(inst_dados, "categoria", ctx_inst))
        descricao = str(_exigir_chave(inst_dados, "descricao", ctx_inst))
        variantes_raw = _exigir_chave(inst_dados, "variantes", ctx_inst)
        if not isinstance(variantes_raw, list) or not variantes_raw:
            raise ErroTabelaArquitetura(f"A instrução '{mnemonica}' não possui variantes.")

        variantes: list[VarianteInstrucao] = []
        for idx_var, var_dados in enumerate(variantes_raw):
            ctx_var = f"{ctx_inst}.variantes[{idx_var}]"
            identificador = str(_exigir_chave(var_dados, "identificador", ctx_var))
            operandos_raw = _exigir_chave(var_dados, "operandos", ctx_var)
            segmentos_raw = _exigir_chave(var_dados, "segmentos", ctx_var)

            operandos = tuple(
                _analisar_operando(op, f"{ctx_var}.operandos[{i}]")
                for i, op in enumerate(operandos_raw)
            )
            nomes_operandos = {op.nome for op in operandos}
            segmentos = tuple(
                _analisar_segmento(seg, nomes_operandos, f"{ctx_var}.segmentos[{i}]")
                for i, seg in enumerate(segmentos_raw)
            )
            variantes.append(
                VarianteInstrucao(
                    identificador=identificador,
                    operandos=operandos,
                    segmentos=segmentos,
                    descricao=var_dados.get("descricao"),
                    mnemonica_classica=var_dados.get("mnemonica_classica"),
                    aliases_classicos=tuple(str(a) for a in var_dados.get("aliases_classicos", ())),
                    operandos_implicitos_classicos={
                        str(k): str(v)
                        for k, v in (var_dados.get("operandos_implicitos_classicos") or {}).items()
                    },
                    ordem_operandos_03=(
                        tuple(str(x) for x in var_dados["ordem_operandos_03"])
                        if "ordem_operandos_03" in var_dados
                        else None
                    ),
                    ordem_operandos_04=(
                        tuple(str(x) for x in var_dados["ordem_operandos_04"])
                        if "ordem_operandos_04" in var_dados
                        else None
                    ),
                )
            )

        nativo_bloco = inst_dados.get("nativo")
        mnem_classica_inst = inst_dados.get("mnemonica_classica")
        if not mnem_classica_inst and isinstance(nativo_bloco, dict):
            mnem_classica_inst = nativo_bloco.get("mnemonica_metal")

        instrucoes[mnemonica] = DefinicaoInstrucao(
            mnemonica=mnemonica,
            categoria=categoria,
            descricao=descricao,
            variantes=tuple(variantes),
            altera_estado=inst_dados.get("altera_estado"),
            mnemonica_classica=mnem_classica_inst,
            aliases_classicos=tuple(str(a) for a in inst_dados.get("aliases_classicos", ())),
            ordem_operandos_03=(
                tuple(str(x) for x in inst_dados["ordem_operandos_03"])
                if "ordem_operandos_03" in inst_dados
                else None
            ),
            ordem_operandos_04=(
                tuple(str(x) for x in inst_dados["ordem_operandos_04"])
                if "ordem_operandos_04" in inst_dados
                else None
            ),
        )

    formatos_binarios = dados.get("formatos_binarios", {})
    if not isinstance(formatos_binarios, dict):
        raise ErroTabelaArquitetura("'formatos_binarios' deve ser um objeto JSON.")

    return TabelaArquitetura(
        versao_esquema=versao_esquema,
        metadados=metadados,
        ordem_bytes=ordem_bytes,
        registos_universais=registos_universais,
        registos_especificos=registos_especificos,
        instrucoes=instrucoes,
        formatos_binarios=formatos_binarios,
        extensoes_carregadas=extensoes_carregadas,
    )


def _ler_json_tabela(caminho: Path) -> dict[str, Any]:
    """Lê e valida a raiz de um ficheiro de tabela em notação de objetos JavaScript."""
    if not caminho.is_file():
        raise ErroTabelaArquitetura(f"Tabela de arquitetura não encontrada: {caminho}")
    try:
        with caminho.open("r", encoding="utf-8") as ficheiro:
            dados = json.load(ficheiro)
    except json.JSONDecodeError as erro:
        raise ErroTabelaArquitetura(
            f"JSON inválido na tabela '{caminho}': {erro}"
        ) from erro
    if not isinstance(dados, dict):
        raise ErroTabelaArquitetura(f"A tabela '{caminho}' deve ter um objeto JSON na raiz.")
    return dados


def _mesclar_fragmento_dados(
    base: dict[str, Any],
    fragmento: dict[str, Any],
    origem: str,
) -> tuple[dict[str, Any], str | None]:
    """Compõe um módulo de extensão ou tabela derivada sobre os dados base."""
    resultado = copy.deepcopy(base)
    id_extensao: str | None = None

    ext_meta = fragmento.get("extensao")
    if ext_meta is not None:
        if not isinstance(ext_meta, dict) or "identificador" not in ext_meta:
            raise ErroTabelaArquitetura(
                f"Bloco 'extensao' inválido em '{origem}': requer 'identificador'."
            )
        id_extensao = str(ext_meta["identificador"])
        alvo_req = ext_meta.get("arquitetura_alvo")
        id_base = resultado.get("metadados", {}).get("identificador")
        if alvo_req is not None and id_base is not None and str(alvo_req) != str(id_base):
            raise ErroTabelaArquitetura(
                f"Extensão '{id_extensao}' destina-se à arquitetura '{alvo_req}', "
                f"incompatível com '{id_base}'."
            )

    if "versao_esquema" in fragmento:
        resultado["versao_esquema"] = fragmento["versao_esquema"]

    if "metadados" in fragmento and isinstance(fragmento["metadados"], dict):
        resultado.setdefault("metadados", {}).update(copy.deepcopy(fragmento["metadados"]))

    if "ordem_bytes" in fragmento and isinstance(fragmento["ordem_bytes"], dict):
        resultado.setdefault("ordem_bytes", {}).update(copy.deepcopy(fragmento["ordem_bytes"]))

    if "formatos_binarios" in fragmento and isinstance(fragmento["formatos_binarios"], dict):
        fb = resultado.setdefault("formatos_binarios", {})
        for fmt, cfg in fragmento["formatos_binarios"].items():
            if isinstance(cfg, dict) and isinstance(fb.get(fmt), dict):
                fb[fmt].update(copy.deepcopy(cfg))
            else:
                fb[fmt] = copy.deepcopy(cfg)

    if "registos" in fragmento and isinstance(fragmento["registos"], dict):
        regs_base = resultado.setdefault("registos", {})
        regs_frag = fragmento["registos"]
        if "especificos" in regs_frag and isinstance(regs_frag["especificos"], dict):
            regs_base.setdefault("especificos", {}).update(copy.deepcopy(regs_frag["especificos"]))
        if "universais" in regs_frag and isinstance(regs_frag["universais"], dict):
            regs_base.setdefault("universais", {}).update(copy.deepcopy(regs_frag["universais"]))

    # Permite que uma extensão acrescente novas variantes a uma instrução existente
    # (por exemplo, novos modos de endereçamento ou larguras) sem apagar a definição base.
    if "instrucoes" in fragmento and isinstance(fragmento["instrucoes"], dict):
        insts_base = resultado.setdefault("instrucoes", {})
        for mnem, inst_frag in fragmento["instrucoes"].items():
            if not isinstance(inst_frag, dict):
                raise ErroTabelaArquitetura(
                    f"Definição inválida para instrução '{mnem}' em '{origem}'."
                )
            deve_mesclar = bool(inst_frag.get("mesclar_variantes", False)) or (
                mnem in insts_base
                and "categoria" not in inst_frag
                and "descricao" not in inst_frag
                and "variantes" in inst_frag
            )
            if deve_mesclar and mnem in insts_base:
                inst_atual = insts_base[mnem]
                novas_vars = copy.deepcopy(inst_frag.get("variantes", []))
                for nova_v in novas_vars:
                    for chave_prop in ("mnemonica_classica", "aliases_classicos", "ordem_operandos_03", "ordem_operandos_04"):
                        if chave_prop in inst_frag and chave_prop not in nova_v:
                            nova_v[chave_prop] = copy.deepcopy(inst_frag[chave_prop])
                if not isinstance(novas_vars, list) or not novas_vars:
                    raise ErroTabelaArquitetura(
                        f"Mesclagem de variantes vazia para '{mnem}' em '{origem}'."
                    )
                substituir = bool(inst_frag.get("substituir_variantes", False))
                vars_atuais = list(inst_atual.get("variantes", []))
                ids_atuais = {v.get("identificador"): idx for idx, v in enumerate(vars_atuais)}
                novas_para_inserir: list[dict[str, Any]] = []
                for nova in novas_vars:
                    id_var = nova.get("identificador")
                    if id_var in ids_atuais:
                        if substituir:
                            vars_atuais[ids_atuais[id_var]] = nova
                        else:
                            raise ErroTabelaArquitetura(
                                f"Variante duplicada '{id_var}' na instrução '{mnem}' em '{origem}'."
                            )
                    else:
                        novas_para_inserir.append(nova)
                if inst_frag.get("posicao_variantes") == "inicio":
                    inst_atual["variantes"] = novas_para_inserir + vars_atuais
                else:
                    inst_atual["variantes"] = vars_atuais + novas_para_inserir
                if "descricao" in inst_frag:
                    inst_atual["descricao"] = inst_frag["descricao"]
                if "altera_estado" in inst_frag:
                    inst_atual["altera_estado"] = inst_frag["altera_estado"]
            else:
                copia_inst = {
                    k: v
                    for k, v in copy.deepcopy(inst_frag).items()
                    if k not in {"mesclar_variantes", "posicao_variantes", "substituir_variantes"}
                }
                insts_base[mnem] = copia_inst

    return resultado, id_extensao


def _resolver_caminho_extensao(
    dir_base: Path,
    id_arquitetura: str | None,
    referencia: str | Path,
) -> Path:
    """Localiza um módulo de extensão procurando no diretório base e na subpasta da arquitetura."""
    ref_path = Path(referencia)
    if ref_path.is_file():
        return ref_path
    candidatos: list[Path] = [dir_base / ref_path]
    if id_arquitetura:
        candidatos.append(dir_base / id_arquitetura / f"{referencia}.json")
        candidatos.append(dir_base / id_arquitetura / ref_path)
    candidatos.append(dir_base / f"{referencia}.json")
    for cand in candidatos:
        if cand.is_file():
            return cand
    raise ErroTabelaArquitetura(
        f"Módulo de extensão '{referencia}' não encontrado a partir de '{dir_base}'."
    )


def _aplicar_modulos_base(
    dados_atuais: dict[str, Any],
    dir_raiz: Path,
    caminho: Path,
) -> dict[str, Any]:
    """Compõe os fragmentos listados em ``modulos_base`` sem os registar como extensões."""
    lista_base = dados_atuais.get("modulos_base")
    if lista_base is None:
        return dados_atuais
    if not isinstance(lista_base, list):
        raise ErroTabelaArquitetura(f"'modulos_base' deve ser uma lista em '{caminho}'.")
    id_arq = dados_atuais.get("metadados", {}).get("identificador")
    resultado = dados_atuais
    for ref_base in lista_base:
        cam_frag = _resolver_caminho_extensao(dir_raiz, id_arq, str(ref_base))
        frag = _ler_json_tabela(cam_frag)
        resultado, _ = _mesclar_fragmento_dados(resultado, frag, str(cam_frag))
    return resultado


def _carregar_dados_resolvidos(
    caminho: Path,
    visitados: set[Path],
    extensoes_extras: Sequence[str | Path] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Carrega uma tabela aplicando herança (`estende`) e módulos (`extensoes`), evitando ciclos."""
    resolvido = caminho.resolve()
    if resolvido in visitados:
        raise ErroTabelaArquitetura(
            f"Ciclo de herança/extensão detetado ao carregar '{caminho}'."
        )
    visitados.add(resolvido)

    dados_proprios = _ler_json_tabela(resolvido)
    extensoes_carregadas: list[str] = []

    if "estende" in dados_proprios:
        caminho_pai = (resolvido.parent / str(dados_proprios["estende"])).resolve()
        dados_base, exts_pai = _carregar_dados_resolvidos(caminho_pai, visitados, None)
        extensoes_carregadas.extend(exts_pai)
        dados_atuais, _ = _mesclar_fragmento_dados(dados_base, dados_proprios, str(caminho))
    else:
        dados_atuais = dados_proprios

    dados_atuais = _aplicar_modulos_base(dados_atuais, resolvido.parent, caminho)

    id_arq = dados_atuais.get("metadados", {}).get("identificador")
    lista_ext = dados_proprios.get("extensoes", [])
    if lista_ext is not None:
        if not isinstance(lista_ext, list):
            raise ErroTabelaArquitetura(f"'extensoes' deve ser uma lista em '{caminho}'.")
        for ref_ext in lista_ext:
            cam_ext = _resolver_caminho_extensao(resolvido.parent, id_arq, str(ref_ext))
            frag = _ler_json_tabela(cam_ext)
            dados_atuais, id_ext = _mesclar_fragmento_dados(dados_atuais, frag, str(cam_ext))
            nome_reg = id_ext or cam_ext.stem
            if nome_reg not in extensoes_carregadas:
                extensoes_carregadas.append(nome_reg)

    if extensoes_extras:
        for ref_extra in extensoes_extras:
            cam_ext = _resolver_caminho_extensao(resolvido.parent, id_arq, ref_extra)
            frag = _ler_json_tabela(cam_ext)
            dados_atuais, id_ext = _mesclar_fragmento_dados(dados_atuais, frag, str(cam_ext))
            nome_reg = id_ext or cam_ext.stem
            if nome_reg not in extensoes_carregadas:
                extensoes_carregadas.append(nome_reg)

    visitados.remove(resolvido)
    return dados_atuais, extensoes_carregadas


def carregar_tabela_arquivo(
    caminho: Path,
    extensoes_extras: Sequence[str | Path] | None = None,
) -> TabelaArquitetura:
    """Lê um ficheiro em notação de objetos JavaScript com codificação universal de 8 dígitos binários e devolve uma `TabelaArquitetura` validada."""
    dados, extensoes_carregadas = _carregar_dados_resolvidos(
        caminho=caminho,
        visitados=set(),
        extensoes_extras=extensoes_extras,
    )
    return carregar_tabela_dados(dados, extensoes_carregadas=tuple(extensoes_carregadas))
