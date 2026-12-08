"""Testes de stress para gestão de memória ARC no Nível 3."""

from __future__ import annotations

from pathlib import Path

from nucleo.simulador import simular_codigo_nivel3
from nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo


def _tabela_x86() -> TabelaArquitetura:
    return carregar_tabela_arquivo(Path("tabelas_arquitetura/x86_64.json"))


def _executar_n3(codigo: str) -> int:
    tabela = _tabela_x86()
    res = simular_codigo_nivel3(codigo, tabela, passos_max=200_000)
    assert res.parou_normalmente, "O programa Nível 3 não terminou normalmente"
    acc = tabela.registos_universais["ACUMULADOR"]
    return res.estado.registos[acc]


def test_arc_partilha_e_libertacao_referencias() -> None:
    codigo = """
FUNÇÃO principal() -> INTEIRO_64:
    LISTA a = [10, 20, 30]
    INTEIRO_64 c1 = contagem_referências(a)
    LISTA b = a
    INTEIRO_64 c2 = contagem_referências(a)
    b = [99]
    INTEIRO_64 c3 = contagem_referências(a)
    SE c1 == 1 E c2 == 2 E c3 == 1:
        DEVOLVER 100
    DEVOLVER 0
"""
    assert _executar_n3(codigo) == 100


def test_arc_reatribuicao_em_ciclo_intenso() -> None:
    codigo = """
ESTRUTURA Ponto:
    INTEIRO_64 x
    INTEIRO_64 y
    TEXTO etiqueta

FUNÇÃO principal() -> INTEIRO_64:
    INTEIRO_64 i = 0
    INTEIRO_64 soma = 0
    LISTA xs = [1, 2]
    DICIONÁRIO d = {"k": 5}
    Ponto p = Ponto(1, 2, "ini")
    ENQUANTO i < 25:
        xs = [i, i + 1, i + 2]
        d = {"k": i * 2}
        p = Ponto(i, i + 3, "passo")
        soma = soma + p.x + d["k"] + comprimento(xs)
        i = i + 1
    SE contagem_referências(xs) == 1 E contagem_referências(d) == 1 E contagem_referências(p) == 1:
        DEVOLVER soma
    DEVOLVER -1
"""
    # Para i=0..24: soma(i) = 300, soma(2*i) = 600, soma(3) = 75 -> 975
    assert _executar_n3(codigo) == 975


def test_arc_retornos_antecipados_em_ciclos_e_condicionais() -> None:
    codigo = """
FUNÇÃO procurar(LISTA xs, INTEIRO_64 alvo) -> INTEIRO_64:
    TEXTO marcador = "busca"
    DICIONÁRIO registo = {"alvo": alvo}
    INTEIRO_64 idx = 0
    PARA_CADA INTEIRO_64 v EM xs:
        LISTA copia = [v, registo["alvo"]]
        SE v == alvo E comprimento_bytes(marcador) == 5:
            DEVOLVER idx + copia[0]
        idx = idx + 1
    DEVOLVER -1

FUNÇÃO principal() -> INTEIRO_64:
    LISTA base = [4, 8, 15, 16, 23, 42]
    INTEIRO_64 r1 = procurar(base, 16)
    INTEIRO_64 r2 = procurar(base, 99)
    SE contagem_referências(base) == 1:
        DEVOLVER r1 + r2
    DEVOLVER -999
"""
    # idx=3 + 16 = 19; r2 = -1 -> 18
    assert _executar_n3(codigo) == 18


def test_arc_estruturas_aninhadas_passagem_e_retorno() -> None:
    codigo = """
ESTRUTURA Sensor:
    TEXTO nome
    LISTA leituras

ESTRUTURA Estacao:
    TEXTO codigo
    Sensor principal_sensor

FUNÇÃO criar_estacao(TEXTO cod, INTEIRO_64 v1, INTEIRO_64 v2) -> Estacao:
    LISTA ls = [v1, v2]
    Sensor s = Sensor("Termico", ls)
    DEVOLVER Estacao(cod, s)

FUNÇÃO somar_estacao(Estacao e) -> INTEIRO_64:
    DEVOLVER somar_lista(e.principal_sensor.leituras)

FUNÇÃO principal() -> INTEIRO_64:
    Estacao est = criar_estacao("EST-01", 12, 30)
    INTEIRO_64 total = somar_estacao(est)
    SE contagem_referências(est) == 1 E contagem_referências(est.principal_sensor) == 1:
        DEVOLVER total
    DEVOLVER -1
"""
    assert _executar_n3(codigo) == 42
