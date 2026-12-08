"""Árvore sintática abstrata (AST) da camada de alto nível Nível 3 (LusoCódigo)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Union

TIPOS_INTEIROS_N3: frozenset[str] = frozenset(
    {"INTEIRO_8", "INTEIRO_16", "INTEIRO_32", "INTEIRO_64", "CARACTERE", "BOOLEANO"}
)
TIPOS_PRIMITIVOS_N3: frozenset[str] = TIPOS_INTEIROS_N3 | {"DECIMAL", "PONTEIRO", "VAZIO"}
TIPOS_DINAMICOS_N3: frozenset[str] = frozenset({"TEXTO", "LISTA", "DICIONÁRIO"})
TIPOS_BASE_N3: frozenset[str] = TIPOS_PRIMITIVOS_N3 | TIPOS_DINAMICOS_N3


@dataclass(frozen=True)
class LiteralInteiro:
    valor: int
    linha: int


@dataclass(frozen=True)
class LiteralDecimal:
    valor: float
    linha: int


@dataclass(frozen=True)
class LiteralCaractere:
    codigo: int
    linha: int


@dataclass(frozen=True)
class LiteralBooleano:
    valor: bool
    linha: int


@dataclass(frozen=True)
class LiteralTexto:
    valor: str
    linha: int


@dataclass(frozen=True)
class LiteralLista:
    elementos: tuple[Expressao, ...]
    linha: int


@dataclass(frozen=True)
class LiteralDicionario:
    pares: tuple[tuple[Expressao, Expressao], ...]
    linha: int


@dataclass(frozen=True)
class ReferenciaVariavel:
    nome: str
    linha: int


@dataclass(frozen=True)
class ExpressaoUnaria:
    operador: str
    operando: Expressao
    linha: int


@dataclass(frozen=True)
class ExpressaoBinaria:
    operador: str
    esquerda: Expressao
    direita: Expressao
    linha: int


@dataclass(frozen=True)
class ChamadaFuncao:
    nome: str
    argumentos: tuple[Expressao, ...]
    linha: int


@dataclass(frozen=True)
class AlocarMemoria:
    tamanho: Expressao
    linha: int


@dataclass(frozen=True)
class AcessoIndice:
    alvo: Expressao
    indice: Expressao
    linha: int


@dataclass(frozen=True)
class AcessoCampo:
    alvo: Expressao
    campo: str
    linha: int


Expressao = Union[
    LiteralInteiro,
    LiteralDecimal,
    LiteralCaractere,
    LiteralBooleano,
    LiteralTexto,
    LiteralLista,
    LiteralDicionario,
    ReferenciaVariavel,
    ExpressaoUnaria,
    ExpressaoBinaria,
    ChamadaFuncao,
    AlocarMemoria,
    AcessoIndice,
    AcessoCampo,
]


@dataclass(frozen=True)
class DeclaracaoVariavel:
    tipo: str
    nome: str
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class Atribuicao:
    nome: str
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class AtribuicaoIndice:
    alvo: str | Expressao
    indice: Expressao
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class AtribuicaoCampo:
    alvo: str | Expressao
    campo: str
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class InstrucaoSe:
    condicao: Expressao
    bloco_entao: tuple[Instrucao, ...]
    bloco_senao: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoEnquanto:
    condicao: Expressao
    corpo: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoParaCadaIntervalo:
    tipo_variavel: str
    nome_variavel: str
    inicio: Expressao
    fim: Expressao
    corpo: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoParaCadaColecao:
    tipo_variavel: str
    nome_variavel: str
    colecao: Expressao
    corpo: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoDevolver:
    valor: Expressao | None
    linha: int


@dataclass(frozen=True)
class InstrucaoQuebrar:
    linha: int


@dataclass(frozen=True)
class InstrucaoContinuar:
    linha: int


@dataclass(frozen=True)
class InstrucaoLibertarMemoria:
    ponteiro: Expressao
    linha: int


@dataclass(frozen=True)
class InstrucaoExpressao:
    expressao: Expressao
    linha: int


@dataclass(frozen=True)
class BlocoMaquina:
    codigo_montagem: str
    linha: int
    arquitetura_alvo: str | None = None


Instrucao = Union[
    DeclaracaoVariavel,
    Atribuicao,
    AtribuicaoIndice,
    AtribuicaoCampo,
    InstrucaoSe,
    InstrucaoEnquanto,
    InstrucaoParaCadaIntervalo,
    InstrucaoParaCadaColecao,
    InstrucaoDevolver,
    InstrucaoQuebrar,
    InstrucaoContinuar,
    InstrucaoLibertarMemoria,
    InstrucaoExpressao,
    BlocoMaquina,
]


@dataclass(frozen=True)
class CampoEstrutura:
    tipo: str
    nome: str
    linha: int
    fraco: bool = False


@dataclass(frozen=True)
class DeclaracaoEstrutura:
    nome: str
    campos: tuple[CampoEstrutura, ...]
    linha: int


@dataclass(frozen=True)
class Parametro:
    nome: str
    tipo: str
    linha: int


@dataclass(frozen=True)
class DeclaracaoFuncao:
    nome: str
    parametros: tuple[Parametro, ...]
    tipo_retorno: str
    corpo: tuple[Instrucao, ...]
    linha: int
    eh_externa: bool = False


@dataclass(frozen=True)
class ProgramaN3:
    estruturas: tuple[DeclaracaoEstrutura, ...]
    funcoes: tuple[DeclaracaoFuncao, ...]
