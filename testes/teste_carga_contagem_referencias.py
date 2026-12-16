"""Testes de stress para gestão de memória ARC no Nível 3."""

from __future__ import annotations

from pathlib import Path

from lusocodigo.nucleo.simulador import simular_codigo_nivel3
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas


def _tabela_x86() -> TabelaArquitetura:
    return carregar_tabela_arquivo((obter_diretorio_tabelas() / "x86_64.json"))


def _executar_n3(codigo: str) -> int:
    tabela = _tabela_x86()
    res = simular_codigo_nivel3(codigo, tabela, passos_max=200_000)
    assert res.parou_normalmente, "O programa Nível 3 não terminou normalmente"
    acc = tabela.registos_universais["acumulador"]
    assert acc is not None
    return res.estado.registos[acc]


def test_arc_partilha_e_libertacao_referencias() -> None:
    codigo = """
função principal devolve inteiro_64:
    lista a = [10, 20, 30]
    inteiro_64 c1 = contagem_referências(a)
    lista b = a
    inteiro_64 c2 = contagem_referências(a)
    b = [99]
    inteiro_64 c3 = contagem_referências(a)
    se c1 igual 1 e c2 igual 2 e c3 igual 1:
        devolver 100
    devolver 0
"""
    assert _executar_n3(codigo) == 100


def test_arc_reatribuicao_em_ciclo_intenso() -> None:
    codigo = """
estrutura Ponto:
    inteiro_64 x
    inteiro_64 y
    texto etiqueta

função principal devolve inteiro_64:
    inteiro_64 i = 0
    inteiro_64 soma = 0
    lista xs = [1, 2]
    dicionário d = {"k": 5}
    Ponto p = Ponto(1, 2, "ini")
    enquanto i menor_que 25:
        xs = [i, i + 1, i + 2]
        d = {"k": i * 2}
        p = Ponto(i, i + 3, "passo")
        soma = soma + p.x + d["k"] + comprimento(xs)
        i = i + 1
    se contagem_referências(xs) igual 1 e contagem_referências(d) igual 1 e contagem_referências(p) igual 1:
        devolver soma
    devolver -1
"""
    # Para i=0..24: soma(i) = 300, soma(2*i) = 600, soma(3) = 75 -> 975
    assert _executar_n3(codigo) == 975


def test_arc_retornos_antecipados_em_ciclos_e_condicionais() -> None:
    codigo = """
função procurar(lista xs, inteiro_64 alvo) devolve inteiro_64:
    texto marcador = "busca"
    dicionário registo = {"alvo": alvo}
    inteiro_64 idx = 0
    para_cada inteiro_64 v em xs:
        lista copia = [v, registo["alvo"]]
        se v igual alvo e comprimento_octetos(marcador) igual 5:
            devolver idx + copia[0]
        idx = idx + 1
    devolver -1

função principal devolve inteiro_64:
    lista base = [4, 8, 15, 16, 23, 42]
    inteiro_64 r1 = procurar(base, 16)
    inteiro_64 r2 = procurar(base, 99)
    se contagem_referências(base) igual 1:
        devolver r1 + r2
    devolver -999
"""
    # idx=3 + 16 = 19; r2 = -1 -> 18
    assert _executar_n3(codigo) == 18


def test_arc_estruturas_aninhadas_passagem_e_retorno() -> None:
    codigo = """
estrutura Sensor:
    texto nome
    lista leituras

estrutura Estacao:
    texto codigo
    Sensor principal_sensor

função criar_estacao(texto cod, inteiro_64 v1, inteiro_64 v2) devolve Estacao:
    lista ls = [v1, v2]
    Sensor s = Sensor("Termico", ls)
    devolver Estacao(cod, s)

função somar_estacao(Estacao est_arg) devolve inteiro_64:
    devolver somar_lista(est_arg.principal_sensor.leituras)

função principal devolve inteiro_64:
    Estacao est = criar_estacao("EST-01", 12, 30)
    inteiro_64 total = somar_estacao(est)
    se contagem_referências(est) igual 1 e contagem_referências(est.principal_sensor) igual 1:
        devolver total
    devolver -1
"""
    assert _executar_n3(codigo) == 42
