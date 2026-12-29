"""Testes da biblioteca padrão (biblioteca/) e do exemplo realista de inventário."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from lusocodigo.empacotadores.executavel_windows import gravar_pe_executavel
from lusocodigo.nucleo.erros import ErroLexico, formatar_erro_com_contexto
from lusocodigo.nucleo.nivel3 import compilar_ficheiro_nivel3
from lusocodigo.nucleo.simulador import simular_codigo_nivel3
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas


def test_stdlib_matematica_e_colecoes_em_simulador() -> None:
    tabela = carregar_tabela_arquivo((obter_diretorio_tabelas() / "x86_64.json"))
    codigo = """
importar "padrão/matematica.luso" como mat
importar "padrão/colecoes.luso" como col

função principal devolve inteiro_64:
    lista xs = [4, 9, 4, 2, 15]
    inteiro_64 p = mat.potência(3, 4)
    inteiro_64 f = mat.fatorial(5)
    inteiro_64 g = mat.máximo_divisor_comum(48, 18)
    inteiro_64 m = mat.mínimo_múltiplo_comum(12, 18)
    inteiro_64 lim = mat.limitar_intervalo(50, 0, 20)
    inteiro_64 mx = col.máximo_lista(xs)
    inteiro_64 mn = col.mínimo_lista(xs)
    inteiro_64 oc = col.contar_ocorrências(xs, 4)
    inteiro_64 idx = col.índice_de(xs, 15)
    lista inv = col.inverter_lista(xs)
    lista filt = col.filtrar_maiores_que(xs, 5)
    se mat.é_par(10) e col.contém_inteiro(xs, 9) e inv[0] igual 15 e comprimento(filt) igual 2:
        devolver p + f + g + m + lim + mx + mn + oc + idx
    devolver -1
"""
    res = simular_codigo_nivel3(codigo, tabela, passos_max=250_000)
    assert res.parou_normalmente
    acc = tabela.registos_universais["acumulador"]
    assert acc is not None
    # 81 + 120 + 6 + 36 + 20 + 15 + 2 + 2 + 4 = 286
    assert res.estado.registos[acc] == 286


def test_stdlib_texto_em_simulador() -> None:
    tabela = carregar_tabela_arquivo((obter_diretorio_tabelas() / "x86_64.json"))
    codigo = """
importar "padrão/texto.luso" como txt

função principal devolve inteiro_64:
    se txt.texto_vazio("") e não txt.texto_vazio("abc"):
        se txt.começa_com("LusoCodigo", "Luso") e txt.termina_com("LusoCodigo", "digo"):
            inteiro_64 c = txt.contar_caractere("banana", 'a')
            texto rep = txt.repetir_texto("ab", 3)
            se c igual 3 e textos_iguais(rep, "ababab"):
                devolver 1
    devolver 0
"""
    res = simular_codigo_nivel3(codigo, tabela, passos_max=250_000)
    assert res.parou_normalmente
    acc = tabela.registos_universais["acumulador"]
    assert acc is not None
    assert res.estado.registos[acc] == 1


def test_exemplo_gestor_inventario_compila_multi_arquitetura() -> None:
    caminho = Path("exemplos/nivel3_gestor_inventario.luso")
    for arq, ext in [("x86_64", "decimal_64"), ("arm64", "decimal_64")]:
        tab = carregar_tabela_arquivo(
            (obter_diretorio_tabelas() / f"{arq}.json"),
            extensoes_extras=[ext],
        )
        res = compilar_ficheiro_nivel3(caminho, tab)
        assert len(res.codigo) > 1000
        assert "principal" in res.simbolos


def test_formatar_erro_com_contexto() -> None:
    codigo = "funcao principal devolve inteiro_64:\n    devolver 0\n"
    erro = ErroLexico("Palavra sem rigor ortográfico.", linha=1, coluna=1)
    texto = formatar_erro_com_contexto(erro, codigo, "teste.luso")
    assert "teste.luso:1:" in texto
    assert "1 | funcao principal devolve inteiro_64:" in texto
    assert "^" in texto


def test_exemplo_referencia_gestor_tarefas_nivel3(
    diretorio_raiz: Path,
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    exemplo = diretorio_raiz / "exemplos" / "nivel3_gestor_tarefas.luso"
    assert exemplo.is_file()
    res = compilar_ficheiro_nivel3(exemplo, tabela_x86_64)
    assert "principal" in res.simbolos

    exe = tmp_path / "gestor_tarefas.exe"
    gravar_pe_executavel(res, exe, ponto_entrada_simbolo="__inicio_lusocodigo")
    assert exe.read_bytes()[:2] == b"MZ"
    if sys.platform == "win32":
        proc = subprocess.run([str(exe)], capture_output=True, text=True, encoding="utf-8", timeout=15)
        assert proc.returncode == 0
        assert "Quadro: LusoCódigo 0.4.3" in proc.stdout
        assert "Pendentes: 3" in proc.stdout
        assert "Peso total pendente: 14" in proc.stdout
        assert "Tarefas urgentes (prioridade >= 4): 3" in proc.stdout
