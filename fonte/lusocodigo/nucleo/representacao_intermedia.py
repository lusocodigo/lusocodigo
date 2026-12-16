"""Representação intermédia independente de texto para o Nível 0, Nível 1 e imagens binárias.

Em vez de o codificador binário, o simulador ou os empacotadores analisarem texto
diretamente, o analisador sintático converte o código-fonte nesta representação
intermédia tipada. Inclui também as estruturas imutáveis ``RegiaoBinaria`` e
``ImagemBinaria`` partilhadas entre ``fonte/lusocodigo/empacotadores/leitor_binarios.py`` e
``fonte/lusocodigo/nucleo/desmontador.py``. Esta separação clássica de compiladores permite que
diferentes níveis da linguagem (montador de Nível 1 e gerador de Nível 2) produzam
os mesmos objetos estruturados, consumidos uniformemente pelo motor binário e pelo
simulador.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Union

if TYPE_CHECKING:
    from lusocodigo.nucleo.tabela import TabelaArquitetura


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
# Itens estruturais de um programa em representação intermédia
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
    """Diretiva de programação direta no equipamento físico `origem <endereço>` que define ou avança o endereço atual."""

    endereco: int
    linha: int = 0


@dataclass(frozen=True)
class DiretivaDados:
    """Diretiva de programação direta no equipamento físico `octetos`/`palavras` que emite octetos literais no binário."""

    dados: bytes
    linha: int = 0


ItemPrograma = Union[InstrucaoMontagem, DefinicaoEtiqueta, DiretivaOrigem, DiretivaDados]


# ---------------------------------------------------------------------------
# Relocações e resultado final da montagem binária
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RelocacaoObjeto:
    """Entrada de relocação para ficheiros objeto relocáveis (formatos de 64 dígitos binários de Linux, Windows e macOS)."""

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


# ---------------------------------------------------------------------------
# Imagens binárias extraídas de executáveis para desmontagem
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RegiaoBinaria:
    """Secção ou segmento extraído de um ficheiro binário ou executável."""

    nome: str
    endereco_virtual: int
    dados: bytes
    executavel: bool


@dataclass(frozen=True)
class ImagemBinaria:
    """Representação uniforme de um executável ou binário puro pronto para desmontagem."""

    formato: str
    arquitetura_inferida: str | None
    ponto_entrada: int
    regioes: tuple[RegiaoBinaria, ...]
    simbolos: dict[str, int] = field(default_factory=dict)

    @property
    def regioes_executaveis(self) -> tuple[RegiaoBinaria, ...]:
        """Devolve apenas as secções ou segmentos marcados como executáveis."""
        return tuple(r for r in self.regioes if r.executavel and r.dados)

    @property
    def regioes_dados(self) -> tuple[RegiaoBinaria, ...]:
        """Devolve as secções de dados não executáveis."""
        return tuple(r for r in self.regioes if not r.executavel and r.dados)
