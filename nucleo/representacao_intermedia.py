"""Representação intermédia (IR) independente de texto para o Nível 0 e Nível 1.

Em vez de o codificador binário ou o simulador analisarem texto diretamente, o
analisador sintático converte o código-fonte nesta representação intermédia
(IR) tipada. Esta separação clássica de compiladores permite que diferentes
níveis da linguagem (montador de Nível 1 e gerador de Nível 2) produzam os
mesmos objetos estruturados, consumidos uniformemente pelo motor binário e pelo
simulador.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Union

if TYPE_CHECKING:
    from nucleo.tabela import TabelaArquitetura


# ---------------------------------------------------------------------------
# Operandos das instruções de montagem
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OperandoRegisto:
    """Operando que referencia um registo universal ou específico do processador."""

    nome: str


@dataclass(frozen=True)
class OperandoImediato:
    """Operando numérico imediato."""

    valor: int


@dataclass(frozen=True)
class OperandoEtiqueta:
    """Operando simbólico que referencia uma etiqueta de código."""

    nome: str


@dataclass(frozen=True)
class OperandoMemoriaIndireta:
    """Acesso indireto à memória através de um registo base: `[registo]`."""

    registo_base: str


@dataclass(frozen=True)
class OperandoMemoriaBaseDeslocamento:
    """Acesso à memória com registo base e deslocamento: `[registo + deslocamento]`."""

    registo_base: str
    deslocamento: int


@dataclass(frozen=True)
class OperandoMemoriaIndexada:
    """Acesso indexado com escala e deslocamento: `[base + índice * escala + deslocamento]`."""

    registo_base: str
    registo_indice: str
    escala: int = 1
    deslocamento: int = 0


@dataclass(frozen=True)
class OperandoMemoriaDireta:
    """Acesso direto à memória por endereço numérico imediato: [0x0020]."""

    endereco: int


Operando = Union[
    OperandoRegisto,
    OperandoImediato,
    OperandoEtiqueta,
    OperandoMemoriaIndireta,
    OperandoMemoriaBaseDeslocamento,
    OperandoMemoriaIndexada,
    OperandoMemoriaDireta,
]


# ---------------------------------------------------------------------------
# Itens estruturais de um programa em representação intermédia (IR)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class InstrucaoMontagem:
    """Instrução de montagem pronta para ser codificada pelo motor binário."""

    mnemonica: str
    operandos: tuple[Operando, ...]
    linha: int = 0


@dataclass(frozen=True)
class DefinicaoEtiqueta:
    """Marca de etiqueta simbólica na sequência de instruções."""

    nome: str
    linha: int = 0


@dataclass(frozen=True)
class DiretivaOrigem:
    """Diretiva de programação direta no equipamento físico (bare-metal) `origem <endereço>` que define ou avança o endereço atual."""

    endereco: int
    linha: int = 0


@dataclass(frozen=True)
class DiretivaDados:
    """Diretiva de programação direta no equipamento físico (bare-metal) `octetos`/`palavras` que emite octetos (bytes) literais no binário."""

    dados: bytes
    linha: int = 0


ItemPrograma = Union[InstrucaoMontagem, DefinicaoEtiqueta, DiretivaOrigem, DiretivaDados]


# ---------------------------------------------------------------------------
# Relocações e resultado final da montagem binária
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RelocacaoObjeto:
    """Entrada de relocação para ficheiros objeto no formato executável e ligável de 64 bits (ELF64)."""

    offset: int
    simbolo: str
    tipo: str
    addend: int = 0


@dataclass(frozen=True)
class ResultadoBinario:
    """Resultado completo da codificação binária de um programa."""

    codigo: bytes
    simbolos: dict[str, int]
    tabela: TabelaArquitetura
    endereco_base: int = 0
    relocacoes: tuple[RelocacaoObjeto, ...] = ()
    simbolos_externos: tuple[str, ...] = ()
    mapa_linhas: tuple[tuple[int, int], ...] = ()
    simbolos_globais: list[str] = field(default_factory=list)
    origem_explicita: bool = False
