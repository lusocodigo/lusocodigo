"""Auditoria profunda da contagem automática de referências (ARC) no Nível 3."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from lusocodigo.empacotadores.executavel_windows import gravar_pe_executavel
from lusocodigo.nucleo.nivel3 import compilar_nivel3, traduzir_nivel3_para_nivel2
from lusocodigo.nucleo.nivel3.execucao_n3 import _RUNTIME_ARC_E_STDLIB_N2
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario
from lusocodigo.nucleo.tabela import TabelaArquitetura


def _executar_pe(tmp_path: Path, nome: str, res: ResultadoBinario) -> subprocess.CompletedProcess[str] | None:
    exe = tmp_path / nome
    gravar_pe_executavel(res, exe, ponto_entrada_simbolo="__inicio_lusocodigo")
    assert exe.read_bytes()[:2] == b"MZ"
    if sys.platform != "win32":
        return None
    return subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)


def test_arc_estruturas_aninhadas_contagem_exata(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
estrutura Filho:
    texto titulo
    lista[texto] etiquetas

estrutura Pai:
    Filho filho
    inteiro_64 codigo

função principal devolve inteiro_64:
    texto t = "base" + "_1"
    lista[texto] tags = []
    adicionar(tags, t)
    inteiro_64 rc_t_inicial = contagem_referências(t)
    inteiro_64 rc_tags_inicial = contagem_referências(tags)
    se 1:
        Filho f = Filho(t, tags)
        Pai p = Pai(f, 7)
        inteiro_64 rc_f = contagem_referências(f)
        inteiro_64 rc_t_dentro = contagem_referências(t)
        inteiro_64 rc_tags_dentro = contagem_referências(tags)
        se rc_f diferente 2 ou rc_t_dentro diferente 3 ou rc_tags_dentro diferente 2:
            devolver 99
    inteiro_64 rc_t_depois = contagem_referências(t)
    inteiro_64 rc_tags_depois = contagem_referências(tags)
    devolver rc_t_inicial * 100 + rc_tags_inicial * 10 + rc_t_depois + rc_tags_depois
"""
    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "arc_aninhado.exe", res)
    if proc is not None:
        # rc_t_inicial=2, rc_tags_inicial=1, rc_t_depois=2, rc_tags_depois=1 -> 200 + 10 + 2 + 1 = 213
        assert proc.returncode == 213


def test_arc_listas_de_listas_e_especializacao_vazia(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
estrutura Item:
    inteiro_64 valor
    texto nome

função criar_vazia devolve lista[Item]:
    devolver []

função principal devolve inteiro_64:
    lista[lista[texto]] matriz = []
    adicionar(matriz, [])
    texto s = "alfa" + "_0"
    adicionar(matriz[0], s)
    inteiro_64 rc_s1 = contagem_referências(s)
    matriz[0] = []
    inteiro_64 rc_s2 = contagem_referências(s)

    lista[lista[Item]] grupos = []
    adicionar(grupos, criar_vazia())
    Item it = Item(15, s)
    adicionar(grupos[0], it)
    inteiro_64 rc_it1 = contagem_referências(it)
    grupos = []
    inteiro_64 rc_it2 = contagem_referências(it)
    devolver rc_s1 * 10 + rc_s2 + rc_it1 + rc_it2
"""
    n2 = traduzir_nivel3_para_nivel2(codigo)
    # Garante que nenhuma sublista vazia de lista[texto] ou lista[Item] usou __lista_nova (etiqueta 2).
    assert "__lista_nova(" not in n2.split("função principal")[1]

    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "arc_listas_listas.exe", res)
    if proc is not None:
        # rc_s1=2, rc_s2=1 (após matriz[0] = [] e com 'it' ainda sem existir -> espera: it ainda não existia;
        # rc_it1=2, rc_it2=1 -> 2*10 + 1 + 2 + 1 = 24
        assert proc.returncode == 24


def test_arc_para_cada_colecao_com_continuar_quebrar_e_devolver(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
estrutura Item:
    inteiro_64 id
    texto nome

função procurar_soma(lista[Item] itens, texto alvo) devolve inteiro_64:
    inteiro_64 soma = 0
    para_cada Item it em itens:
        se it.id igual 2:
            continuar
        se textos_iguais(it.nome, alvo):
            devolver soma + it.id
        se it.id igual 4:
            quebrar
        soma = soma + it.id
    devolver soma

função principal devolve inteiro_64:
    Item i1 = Item(1, "um")
    Item i2 = Item(2, "dois")
    Item i3 = Item(3, "tres")
    Item i4 = Item(4, "quatro")
    lista[Item] itens = [i1, i2, i3, i4]
    inteiro_64 r1 = procurar_soma(itens, "tres")
    inteiro_64 r2 = procurar_soma(itens, "nenhum")
    inteiro_64 rc_i1 = contagem_referências(i1)
    inteiro_64 rc_i2 = contagem_referências(i2)
    inteiro_64 rc_i3 = contagem_referências(i3)
    inteiro_64 rc_i4 = contagem_referências(i4)
    devolver r1 + r2 + rc_i1 + rc_i2 + rc_i3 + rc_i4
"""
    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "arc_para_cada.exe", res)
    if proc is not None:
        # r1 = 1 + 3 = 4; r2 = 1 + 3 = 4; cada iK tem rc = 2 (variável + lista) -> 4 + 4 + 2 + 2 + 2 + 2 = 16
        assert proc.returncode == 16


def test_arc_ciclo_complexo_fraco_e_escrita_segura_expirado(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
estrutura NoB:
    inteiro_64 valor
    fraco NoA dono

estrutura NoA:
    inteiro_64 codigo
    NoB filho
    fraco NoB auxiliar

função principal devolve inteiro_64:
    NoA a = NoA(10, NoB(0, 0), 0)
    se 1:
        NoB b = NoB(32, a)
        a.filho = b
        a.auxiliar = b
    inteiro_64 leitura_viva = a.auxiliar.valor
    a.filho = NoB(1, 0)
    inteiro_64 leitura_expirada = a.auxiliar.valor
    a.auxiliar.valor = 99
    inteiro_64 leitura_apos_escrita = a.auxiliar.valor
    devolver leitura_viva + leitura_expirada + leitura_apos_escrita
"""
    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "arc_ciclo_fraco.exe", res)
    if proc is not None:
        # 32 + 0 + 0 = 32
        assert proc.returncode == 32


def test_auditoria_estatica_falhas_alocacao_runtime_n3() -> None:
    funcoes_alocacao = (
        ("__lista_nova", "__lista_adicionar"),
        ("__lista_arc_nova", "__lista_arc_adicionar"),
        ("__lista_arc_adicionar", "__lista_arc_obter"),
        ("__dic_novo", "__dic_crescer"),
        ("__dic_inserir_texto", "__dic_obter_texto"),
        ("__concatenar", "__textos_iguais"),
    )
    for nome_fn, prox_fn in funcoes_alocacao:
        ini = _RUNTIME_ARC_E_STDLIB_N2.index(f"função {nome_fn}(")
        fim = _RUNTIME_ARC_E_STDLIB_N2.index(f"função {prox_fn}(", ini)
        corpo = _RUNTIME_ARC_E_STDLIB_N2[ini:fim]
        assert "igual 0:" in corpo or "menor_que" in corpo, f"Falta guarda de alocação em {nome_fn}"

    # Garante que __dic_inserir_texto só retém chave_t depois de garantir espaço no dicionário.
    ini_dic = _RUNTIME_ARC_E_STDLIB_N2.index("função __dic_inserir_texto(")
    fim_dic = _RUNTIME_ARC_E_STDLIB_N2.index("função __dic_obter_texto(", ini_dic)
    corpo_dic = _RUNTIME_ARC_E_STDLIB_N2[ini_dic:fim_dic]
    assert corpo_dic.index("__arc_reter(chave_t)") > corpo_dic.index("se comp maior_ou_igual d[3]:")
