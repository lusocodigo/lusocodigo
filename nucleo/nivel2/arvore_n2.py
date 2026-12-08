"""Árvore sintática abstrata (AST) da camada estruturada Nível 2 (LusoCódigo).

A árvore sintática abstrata (AST) representa a estrutura hierárquica de um
programa depois de o analisador sintático validar a gramática: cada expressão,
instrução, parâmetro e função torna-se um nó imutável, pronto para verificação
de tipos, otimização e geração de código.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Union

# Tipos inteiros reconhecidos pelo sistema de tipos (inclui caractere e booleano)
TIPOS_INTEIROS: frozenset[str] = frozenset(
    {"inteiro_8", "inteiro_16", "inteiro_32", "inteiro_64", "caractere", "booleano"}
)
# Conjunto completo de tipos válidos para variáveis, parâmetros e retornos
TIPOS_VALIDOS: frozenset[str] = TIPOS_INTEIROS | {"decimal", "ponteiro", "vazio"}


# ---------------------------------------------------------------------------
# Nós de expressão (produzem um valor quando avaliados)
# ---------------------------------------------------------------------------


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
    """Literal booleano (verdadeiro ou falso)."""

    valor: bool
    linha: int


@dataclass(frozen=True)
class ReferenciaVariavel:
    """Leitura de uma variável ou parâmetro."""

    nome: str
    linha: int


@dataclass(frozen=True)
class ExpressaoUnaria:
    """Operação unária ('-', '~' ou 'não')."""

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
    """Expressão alocar_memória(tamanho_em_octetos) que devolve um ponteiro."""

    tamanho: Expressao
    linha: int


@dataclass(frozen=True)
class AcessoIndice:
    """Leitura indexada de memória através de um ponteiro: ponteiro[índice]."""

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


# ---------------------------------------------------------------------------
# Nós de instrução (executam ações ou controlam o fluxo do programa)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DeclaracaoVariavel:
    """Declaração tipada com inicialização obrigatória: TIPO nome = expressão."""

    tipo: str
    nome: str
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class Atribuicao:
    """Atribuição a variável existente: nome = expressão."""

    nome: str
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class AtribuicaoIndice:
    """Escrita indexada em memória: ponteiro[índice] = expressão."""

    alvo: str
    indice: Expressao
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class InstrucaoSe:
    """Bloco condicional (se / se_não_se / se_não)."""

    condicao: Expressao
    bloco_entao: tuple[Instrucao, ...]
    bloco_senao: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoEnquanto:
    """Ciclo condicional enquanto."""

    condicao: Expressao
    corpo: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoParaCada:
    """Ciclo contado por intervalo: para_cada tipo nome em início..fim:."""

    tipo_variavel: str
    nome_variavel: str
    inicio: Expressao
    fim: Expressao
    corpo: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoDevolver:
    """Instrução devolver [expressão]."""

    valor: Expressao | None
    linha: int


@dataclass(frozen=True)
class InstrucaoQuebrar:
    """Instrução quebrar para interromper o ciclo atual."""

    linha: int


@dataclass(frozen=True)
class InstrucaoContinuar:
    """Instrução continuar para avançar à próxima iteração do ciclo."""

    linha: int


@dataclass(frozen=True)
class InstrucaoLibertarMemoria:
    """Instrução libertar_memória(ponteiro)."""

    ponteiro: Expressao
    linha: int


@dataclass(frozen=True)
class InstrucaoExpressao:
    """Expressão executada como instrução (ex.: chamada de função)."""

    expressao: Expressao
    linha: int


@dataclass(frozen=True)
class BlocoMaquina:
    """Bloco embutido em linguagem de montagem (Assembly) do Nível 1."""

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


# ---------------------------------------------------------------------------
# Nós estruturais de topo (parâmetros, funções e programa)
# ---------------------------------------------------------------------------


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
