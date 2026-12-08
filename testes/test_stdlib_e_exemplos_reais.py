"""Testes da biblioteca padrão (biblioteca/) e do exemplo realista de inventário."""

from __future__ import annotations

from pathlib import Path

from nucleo.erros import ErroLexico, formatar_erro_com_contexto
from nucleo.nivel3 import compilar_ficheiro_nivel3
from nucleo.simulador import simular_codigo_nivel3
from nucleo.tabela import carregar_tabela_arquivo


def test_stdlib_matematica_e_colecoes_em_simulador() -> None:
    tabela = carregar_tabela_arquivo(Path("tabelas_arquitetura/x86_64.json"))
    codigo = """
IMPORTAR "std/matematica.luso" COMO mat
IMPORTAR "std/colecoes.luso" COMO col

FUNÇÃO principal() -> INTEIRO_64:
    LISTA xs = [4, 9, 4, 2, 15]
    INTEIRO_64 p = mat.potencia(3, 4)
    INTEIRO_64 f = mat.fatorial(5)
    INTEIRO_64 g = mat.mdc(48, 18)
    INTEIRO_64 m = mat.mmc(12, 18)
    INTEIRO_64 lim = mat.limitar_intervalo(50, 0, 20)
    INTEIRO_64 mx = col.maximo_lista(xs)
    INTEIRO_64 mn = col.minimo_lista(xs)
    INTEIRO_64 oc = col.contar_ocorrencias(xs, 4)
    INTEIRO_64 idx = col.indice_de(xs, 15)
    LISTA inv = col.inverter_lista(xs)
    LISTA filt = col.filtrar_maiores_que(xs, 5)
    SE mat.eh_par(10) E col.contem_inteiro(xs, 9) E inv[0] == 15 E comprimento(filt) == 2:
        DEVOLVER p + f + g + m + lim + mx + mn + oc + idx
    DEVOLVER -1
"""
    res = simular_codigo_nivel3(codigo, tabela, passos_max=250_000)
    assert res.parou_normalmente
    acc = tabela.registos_universais["ACUMULADOR"]
    # 81 + 120 + 6 + 36 + 20 + 15 + 2 + 2 + 4 = 286
    assert res.estado.registos[acc] == 286


def test_stdlib_texto_em_simulador() -> None:
    tabela = carregar_tabela_arquivo(Path("tabelas_arquitetura/x86_64.json"))
    codigo = """
IMPORTAR "std/texto.luso" COMO txt

FUNÇÃO principal() -> INTEIRO_64:
    SE txt.texto_vazio("") E NÃO txt.texto_vazio("abc"):
        SE txt.comeca_com("LusoCodigo", "Luso") E txt.termina_com("LusoCodigo", "digo"):
            INTEIRO_64 c = txt.contar_caractere("banana", 'a')
            TEXTO rep = txt.repetir_texto("ab", 3)
            SE c == 3 E textos_iguais(rep, "ababab"):
                DEVOLVER 1
    DEVOLVER 0
"""
    res = simular_codigo_nivel3(codigo, tabela, passos_max=250_000)
    assert res.parou_normalmente
    acc = tabela.registos_universais["ACUMULADOR"]
    assert res.estado.registos[acc] == 1


def test_exemplo_gestor_inventario_compila_multi_arquitetura() -> None:
    caminho = Path("exemplos/nivel3_gestor_inventario.luso")
    for arq, ext in [("x86_64", "decimal_sse2"), ("arm64", "decimal_fp64")]:
        tab = carregar_tabela_arquivo(
            Path(f"tabelas_arquitetura/{arq}.json"),
            extensoes_extras=[ext],
        )
        res = compilar_ficheiro_nivel3(caminho, tab)
        assert len(res.codigo) > 1000
        assert "principal" in res.simbolos


def test_formatar_erro_com_contexto() -> None:
    codigo = "FUNCAO principal() -> INTEIRO_64:\n    DEVOLVER 0\n"
    erro = ErroLexico("Palavra sem rigor ortográfico.", linha=1, coluna=1)
    texto = formatar_erro_com_contexto(erro, codigo, "teste.luso")
    assert "teste.luso:1:" in texto
    assert "1 | FUNCAO principal() -> INTEIRO_64:" in texto
    assert "^" in texto
