"""Representação intermédia (IR) independente de texto para o Nível 0 e Nível 1."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Union

if TYPE_CHECKING:
    from nucleo.tabela import TabelaArquitetura


@dataclass(frozen=True)
class OperandoRegisto:
    """Operando que referencia um registo universal ou específico."""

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
    """Acesso indireto à memória através de um registo base: [REGISTO]."""

    registo_base: str


@dataclass(frozen=True)
class OperandoMemoriaBaseDeslocamento:
    """Acesso à memória com registo base e deslocamento: [REGISTO + deslocamento]."""

    registo_base: str
    deslocamento: int


@dataclass(frozen=True)
class OperandoMemoriaIndexada:
    """Acesso indexado com escala e deslocamento: [BASE + ÍNDICE * escala + deslocamento]."""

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
    """Diretiva bare-metal ORIGEM <endereco> que define ou avança o endereço atual."""

    endereco: int
    linha: int = 0


@dataclass(frozen=True)
class DiretivaDados:
    """Diretiva bare-metal BYTES/PALAVRAS que emite bytes literais no binário."""

    dados: bytes
    linha: int = 0


ItemPrograma = Union[InstrucaoMontagem, DefinicaoEtiqueta, DiretivaOrigem, DiretivaDados]


@dataclass(frozen=True)
class RelocacaoObjeto:
    """Entrada de relocação para ficheiros objeto ELF64 (.rela.text)."""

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
