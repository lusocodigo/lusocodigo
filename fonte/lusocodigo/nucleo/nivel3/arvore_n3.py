"""Árvore sintática abstrata da camada de alto nível Nível 3 (LusoCódigo).

Este módulo define todos os nós estruturais que representam um programa escrito
em Nível 3 após a análise sintática: expressões (literais, operações, chamadas
e acessos), instruções (variáveis, controlo de fluxo e ciclos) e declarações
globais (estruturas de dados e funções).

Cada nó é imutável (``frozen=True``) e guarda o número da linha de origem para
permitir mensagens de erro precisas nas fases seguintes do compilador.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Union

# Tipos inteiros e afins armazenados diretamente por valor (64 dígitos binários ou menores).
TIPOS_INTEIROS_N3: frozenset[str] = frozenset(
    {"inteiro_8", "inteiro_16", "inteiro_32", "inteiro_64", "caractere", "booleano"}
)
# Tipos primitivos que não são geridos por contagem automática de referências.
TIPOS_PRIMITIVOS_N3: frozenset[str] = TIPOS_INTEIROS_N3 | {"decimal", "ponteiro", "vazio"}
# Tipos dinâmicos alocados na memória dinâmica e geridos automaticamente por contagem automática de referências.
TIPOS_DINAMICOS_N3: frozenset[str] = frozenset({"texto", "lista", "dicionário"})
# Conjunto completo de tipos pré-definidos reconhecidos pela sintaxe da linguagem.
TIPOS_BASE_N3: frozenset[str] = TIPOS_PRIMITIVOS_N3 | TIPOS_DINAMICOS_N3


@dataclass(frozen=True)
class LiteralInteiro:
    """Nó que representa um número inteiro literal no código-fonte (por exemplo, ``42``, ``0xFF``)."""

    valor: int
    linha: int


@dataclass(frozen=True)
class LiteralDecimal:
    """Nó que representa um número decimal em vírgula flutuante (por exemplo, ``3.14``)."""

    valor: float
    linha: int


@dataclass(frozen=True)
class LiteralCaractere:
    """Nó que representa um único caractere convertido no seu código numérico (0 a 255)."""

    codigo: int
    linha: int


@dataclass(frozen=True)
class LiteralBooleano:
    """Nó que representa um valor lógico literal (``verdadeiro`` ou ``falso``)."""

    valor: bool
    linha: int


@dataclass(frozen=True)
class LiteralTexto:
    """Nó que representa uma cadeia de caracteres literal (por exemplo, ``"Olá"``)."""

    valor: str
    linha: int


@dataclass(frozen=True)
class LiteralLista:
    """Nó que representa uma lista dinâmica literal (por exemplo, ``[1, 2, 3]``)."""

    elementos: tuple[Expressao, ...]
    linha: int


@dataclass(frozen=True)
class LiteralDicionario:
    """Nó que representa um dicionário literal de pares chave-valor (por exemplo, ``{"a": 1}``)."""

    pares: tuple[tuple[Expressao, Expressao], ...]
    linha: int


@dataclass(frozen=True)
class ReferenciaVariavel:
    """Nó que representa a leitura do valor guardado numa variável ou parâmetro."""

    nome: str
    linha: int


@dataclass(frozen=True)
class ExpressaoUnaria:
    """Nó que representa uma operação com um único operando (``-``, ``inverter_bits`` ou ``não``)."""

    operador: str
    operando: Expressao
    linha: int


@dataclass(frozen=True)
class ExpressaoBinaria:
    """Nó que representa uma operação entre duas expressões (aritmética, lógica ou relacional)."""

    operador: str
    esquerda: Expressao
    direita: Expressao
    linha: int


@dataclass(frozen=True)
class ChamadaFuncao:
    """Nó que representa a invocação de uma função ou a construção de uma estrutura."""

    nome: str
    argumentos: tuple[Expressao, ...]
    linha: int


@dataclass(frozen=True)
class AlocarMemoria:
    """Nó que representa uma reserva manual de memória dinâmica (``alocar_memória``)."""

    tamanho: Expressao
    linha: int


@dataclass(frozen=True)
class AcessoIndice:
    """Nó que representa a leitura indexada de uma lista, texto, dicionário ou ponteiro."""

    alvo: Expressao
    indice: Expressao
    linha: int


@dataclass(frozen=True)
class AcessoCampo:
    """Nó que representa a leitura de um campo específico de uma estrutura (``alvo.campo``)."""

    alvo: Expressao
    campo: str
    linha: int


# União de todos os tipos de nós que produzem um valor quando avaliados.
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
    """Instrução que cria uma nova variável tipada e lhe atribui um valor inicial."""

    tipo: str
    nome: str
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class Atribuicao:
    """Instrução que atualiza o valor de uma variável já existente."""

    nome: str
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class AtribuicaoIndice:
    """Instrução que altera um elemento numa lista, dicionário ou endereço de memória."""

    alvo: str | Expressao
    indice: Expressao
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class AtribuicaoCampo:
    """Instrução que atualiza o valor de um campo pertencente a uma estrutura."""

    alvo: str | Expressao
    campo: str
    valor: Expressao
    linha: int


@dataclass(frozen=True)
class InstrucaoSe:
    """Instrução condicional (``se`` / ``se_não_se`` / ``se_não``) com dois ramos possíveis."""

    condicao: Expressao
    bloco_entao: tuple[Instrucao, ...]
    bloco_senao: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoEnquanto:
    """Ciclo condicional que repete um bloco enquanto a condição for verdadeira."""

    condicao: Expressao
    corpo: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoParaCadaIntervalo:
    """Ciclo de iteração sobre um intervalo numérico (por exemplo, ``para_cada inteiro_64 i de 0 até 10``)."""

    tipo_variavel: str
    nome_variavel: str
    inicio: Expressao
    fim: Expressao
    corpo: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoParaCadaColecao:
    """Ciclo de iteração sobre cada elemento de uma lista ou cada caractere de um texto."""

    tipo_variavel: str
    nome_variavel: str
    colecao: Expressao
    corpo: tuple[Instrucao, ...]
    linha: int


@dataclass(frozen=True)
class InstrucaoDevolver:
    """Instrução que encerra a função atual e devolve opcionalmente um resultado."""

    valor: Expressao | None
    linha: int


@dataclass(frozen=True)
class InstrucaoQuebrar:
    """Instrução que interrompe imediatamente o ciclo envolvente mais próximo."""

    linha: int


@dataclass(frozen=True)
class InstrucaoContinuar:
    """Instrução que salta para a iteração seguinte do ciclo envolvente mais próximo."""

    linha: int


@dataclass(frozen=True)
class InstrucaoLibertarMemoria:
    """Instrução explícita para libertar um bloco reservado com ``alocar_memória``."""

    ponteiro: Expressao
    linha: int


@dataclass(frozen=True)
class InstrucaoExpressao:
    """Instrução constituída apenas por uma expressão avaliada pelos seus efeitos."""

    expressao: Expressao
    linha: int


@dataclass(frozen=True)
class BlocoMaquina:
    """Bloco embutido de linguagem de montagem de baixo nível entre ``montador_início`` e ``montador_fim``."""

    codigo_montagem: str
    linha: int
    arquitetura_alvo: str | None = None


# União de todos os tipos de instruções executáveis dentro do corpo de uma função.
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
    """Definição de um campo dentro de uma ``estrutura``, podendo ser marcado como ``fraco``.

    Um campo com referência fraca (weak reference) não incrementa a contagem de
    referências do objeto apontado, permitindo evitar ciclos de referências.
    """

    tipo: str
    nome: str
    linha: int
    fraco: bool = False


@dataclass(frozen=True)
class DeclaracaoEstrutura:
    """Declaração de um tipo composto definido pelo programador através de ``estrutura``."""

    nome: str
    campos: tuple[CampoEstrutura, ...]
    linha: int


@dataclass(frozen=True)
class Parametro:
    """Parâmetro formal recebido na assinatura de uma função."""

    nome: str
    tipo: str
    linha: int


@dataclass(frozen=True)
class DeclaracaoFuncao:
    """Declaração de uma função do Nível 3 ou assinatura externa sem corpo (``externo``)."""

    nome: str
    parametros: tuple[Parametro, ...]
    tipo_retorno: str
    corpo: tuple[Instrucao, ...]
    linha: int
    eh_externa: bool = False


@dataclass(frozen=True)
class ProgramaN3:
    """Nó raiz da árvore sintática abstrata, agrupando estruturas e funções do programa."""

    estruturas: tuple[DeclaracaoEstrutura, ...]
    funcoes: tuple[DeclaracaoFuncao, ...]
