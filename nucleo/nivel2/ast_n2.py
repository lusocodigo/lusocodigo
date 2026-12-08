"""Árvore sintática abstrata (AST) da camada estruturada Nível 2 (LusoCódigo)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Union

TIPOS_INTEIROS: frozenset[str] = frozenset(
    {"INTEIRO_8", "INTEIRO_16", "INTEIRO_32", "INTEIRO_64", "CARACTERE", "BOOLEANO"}
)
TIPOS_VALIDOS: frozenset[str] = TIPOS_INTEIROS | {"DECIMAL", "PONTEIRO", "VAZIO"}


@dataclass(frozen=True)
class LiteralInteiro:
    """Literal numérico inteiro."""

    valor: int
    linha: int


@dataclass(frozen=True)
class LiteralDecimal:
    """Literal numérico decimal."""

    valor: float
    linha: int


@dataclass(frozen=True)
class LiteralCaractere:
    """Literal de caractere convertido para o seu código numérico (0..255)."""

    codigo: int
    linha: int


@dataclass(frozen=True)
class LiteralBooleano:
    """Literal booleano (VERDADEIRO ou FALSO)."""

    valor: bool
    linha: int


@dataclass(frozen=True)
class ReferenciaVariavel:
    """Leitura de uma variável ou parâmetro."""

    nome: str
    linha: int


@dataclass(frozen=True)
class ExpressaoUnaria:
    """Operação unária ('-' ou 'NÃO')."""

    operador: str
    operando: Expressao
    linha: int


@dataclass(frozen=True)
class ExpressaoBinaria:
    """Operação binária aritmética, relacional ou lógica."""

    operador: str
    esquerda: Expressao
    direita: Expressao
    linha: int


@dataclass(frozen=True)
class ChamadaFuncao:
    """Invocação de uma função definida no programa."""

    nome: str
    argumentos: tuple[Expressao, ...]
    linha: int


@dataclass(frozen=True)
class AlocarMemoria:
    """Expressão ALOCAR_MEMÓRIA(tamanho_em_bytes) que devolve PONTEIRO."""

    tamanho: Expressao
    linha: int


@dataclass(frozen=True)
class AcessoIndice:
    """Leitura indexada de memória através de um ponteiro: ponteiro[indice]."""

    alvo: str
    indice: Expressao
    linha: int


Expressao = Union[
    LiteralInteiro,
    LiteralDecimal,
    LiteralCaractere,
    LiteralBooleano,
    ReferenciaVariavel,
    ExpressaoUnaria,
    ExpressaoBinaria,
    ChamadaFuncao,
    AlocarMemoria,
    AcessoIndice,
]


@dataclass(frozen=True)
class DeclaracaoVariavel:
    """Declaração tipada com inicialização obrigatória: TIPO nome = expressao."""

    tipo: str
    nome: str
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class Atribuicao:
    """Atribuição a variável existente: nome = expressao."""

    nome: str
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class AtribuicaoIndice:
    """Escrita indexada em memória: ponteiro[indice] = expressao."""

    alvo: str
    indice: Expressao
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class InstrucaoSe:
    """Bloco condicional SE / SE_NÃO."""

    condicao: Expressao
    bloco_entao: tuple[Instrucao, ...]
    bloco_senao: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoEnquanto:
    """Ciclo condicional ENQUANTO."""

    condicao: Expressao
    corpo: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoParaCada:
    """Ciclo contado por intervalo: PARA_CADA TIPO nome EM inicio..fim:."""

    tipo_variavel: str
    nome_variavel: str
    inicio: Expressao
    fim: Expressao
    corpo: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoDevolver:
    """Instrução DEVOLVER [expressao]."""

    valor: Expressao | None
    linha: int


@dataclass(frozen=True)
class InstrucaoQuebrar:
    """Instrução QUEBRAR para interromper o ciclo atual."""

    linha: int


@dataclass(frozen=True)
class InstrucaoContinuar:
    """Instrução CONTINUAR para avançar à próxima iteração do ciclo."""

    linha: int


@dataclass(frozen=True)
class InstrucaoLibertarMemoria:
    """Instrução LIBERTAR_MEMÓRIA(ponteiro)."""

    ponteiro: Expressao
    linha: int


@dataclass(frozen=True)
class InstrucaoExpressao:
    """Expressão executada como instrução (ex.: chamada de função)."""

    expressao: Expressao
    linha: int


@dataclass(frozen=True)
class BlocoMaquina:
    """Bloco embutido de Assembly Nível 1: MONTADOR_INÍCIO[(alvo)] ... MONTADOR_FIM."""

    codigo_montagem: str
    linha: int
    arquitetura_alvo: str | None = None


Instrucao = Union[
    DeclaracaoVariavel,
    Atribuicao,
    AtribuicaoIndice,
    InstrucaoSe,
    InstrucaoEnquanto,
    InstrucaoParaCada,
    InstrucaoDevolver,
    InstrucaoQuebrar,
    InstrucaoContinuar,
    InstrucaoLibertarMemoria,
    InstrucaoExpressao,
    BlocoMaquina,
]


@dataclass(frozen=True)
class Parametro:
    """Parâmetro formal tipado de função."""

    nome: str
    tipo: str
    linha: int


@dataclass(frozen=True)
class DeclaracaoFuncao:
    """Definição de função de topo."""

    nome: str
    parametros: tuple[Parametro, ...]
    tipo_retorno: str
    corpo: tuple[Instrucao, ...]
    linha: int
    eh_externa: bool = False


@dataclass(frozen=True)
class Programa:
    """Programa completo do Nível 2."""

    funcoes: tuple[DeclaracaoFuncao, ...]
