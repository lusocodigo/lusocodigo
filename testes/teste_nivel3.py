"""Testes completos do Nível 3 (LISTA, DICIONÁRIO, TEXTO, ESTRUTURA, stdlib e ARC)."""

from __future__ import annotations

import struct
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from lusocodigo.empacotadores.executavel_linux import empacotar_elf64_executavel
from lusocodigo.empacotadores.executavel_windows import gravar_pe_executavel
from lusocodigo.nucleo.erros import ErroLexico, ErroTipo
from lusocodigo.nucleo.nivel3 import (
    compilar_ficheiro_nivel3,
    compilar_nivel3,
    traduzir_nivel3_para_nivel2,
)
from lusocodigo.nucleo.tabela import TabelaArquitetura


@pytest.mark.parametrize(
    ("codigo_errado", "sugestao"),
    [
        ("funcao principal() -> inteiro_64:\n    devolver 0\n", "função"),
        ("função principal devolve inteiro_64:\n    dicionario d = {}\n    devolver 0\n", "dicionário"),
        (
            "função principal devolve inteiro_64:\n    dicionário d = {}\n    devolver contem_chave(d, 1)\n",
            "contém_chave",
        ),
        ("função principal devolve inteiro_64:\n    devolver maximo(1, 2)\n", "máximo"),
        ("função principal devolve inteiro_64:\n    devolver minimo(1, 2)\n", "mínimo"),
    ],
)
def test_nivel3_rigor_ortografico_estrito(
    codigo_errado: str,
    sugestao: str,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    with pytest.raises(ErroLexico) as info:
        compilar_nivel3(codigo_errado, tabela_x86_64)
    assert "rigor ortográfico" in str(info.value)
    assert sugestao in str(info.value)


def test_nivel3_verificacao_tipos_estatica(tabela_x86_64: TabelaArquitetura) -> None:
    # Campo inexistente em estrutura
    with pytest.raises(ErroTipo, match="campo 'z'"):
        compilar_nivel3(
            "estrutura Ponto:\n    inteiro_64 x\n"
            "função principal devolve inteiro_64:\n    Ponto p = Ponto(1)\n    devolver p.z\n",
            tabela_x86_64,
        )

    # Número errado de campos no construtor de estrutura
    with pytest.raises(ErroTipo, match="espera 2 campo"):
        compilar_nivel3(
            "estrutura Ponto:\n    inteiro_64 x\n    inteiro_64 y\n"
            "função principal devolve inteiro_64:\n    Ponto p = Ponto(1)\n    devolver 0\n",
            tabela_x86_64,
        )

    # Tipo incompatível em lista
    with pytest.raises(ErroTipo, match="lista"):
        compilar_nivel3(
            'função principal devolve inteiro_64:\n    lista l = ["ola"]\n    devolver 0\n',
            tabela_x86_64,
        )

    # Soma inválida entre texto e inteiro
    with pytest.raises(ErroTipo, match="incompatível"):
        compilar_nivel3(
            'função principal devolve inteiro_64:\n    texto t = "ola" + 1\n    devolver 0\n',
            tabela_x86_64,
        )


def test_nivel3_traducao_para_nivel2_contem_arc() -> None:
    codigo_n3 = textwrap.dedent(
        """
        função principal devolve inteiro_64:
            lista a = [10, 20]
            lista b = a
            devolver comprimento(b)
        """
    )
    codigo_n2 = traduzir_nivel3_para_nivel2(codigo_n3)
    assert "__arc_reter(" in codigo_n2
    assert "__arc_libertar(" in codigo_n2
    assert "ponteiro a =" in codigo_n2
    assert "ponteiro b = __arc_reter(a)" in codigo_n2


def _compilar_e_executar_n3(
    tmp_path: Path,
    nome: str,
    codigo: str,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
    codigo_saida_esperado: int,
) -> None:
    ficheiro = tmp_path / f"{nome}.luso"
    ficheiro.write_text(textwrap.dedent(codigo), encoding="utf-8")

    # 1. Portabilidade ARM64 -> ELF64
    res_arm64 = compilar_ficheiro_nivel3(ficheiro, tabela_arm64)
    elf_arm64 = empacotar_elf64_executavel(res_arm64)
    assert elf_arm64[0:4] == b"\x7fELF"
    assert struct.unpack_from("<H", elf_arm64, 18)[0] == 183

    # 2. x86-64 -> ELF64 + PE32+ (.exe nativo)
    res_x86 = compilar_ficheiro_nivel3(ficheiro, tabela_x86_64)
    elf_x86 = empacotar_elf64_executavel(res_x86)
    assert struct.unpack_from("<H", elf_x86, 18)[0] == 62

    if sys.platform == "win32":
        caminho_exe = gravar_pe_executavel(res_x86, tmp_path / f"{nome}.exe")
        execucao = subprocess.run([str(caminho_exe)], check=False)
        assert execucao.returncode == codigo_saida_esperado


@pytest.mark.binario
def test_nivel3_lista_e_para_cada_colecao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    função principal devolve inteiro_64:
        lista nums = [10, 20, 30]
        adicionar(nums, 5)
        nums[1] = 15
        inteiro_64 ultimo = remover_último(nums)    ; 5
        inteiro_64 soma_ciclo = 0
        para_cada inteiro_64 x em nums:
            soma_ciclo = soma_ciclo + x             ; 10 + 15 + 30 = 55
        inteiro_64 soma_std = somar_lista(nums)     ; 55
        se soma_ciclo igual soma_std e comprimento(nums) igual 3:
            devolver soma_ciclo + ultimo            ; 60
        devolver 0
    """
    _compilar_e_executar_n3(tmp_path, "n3_lista", codigo, tabela_x86_64, tabela_arm64, 60)


@pytest.mark.binario
def test_nivel3_dicionario_chaves_texto_e_inteiro(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    função principal devolve inteiro_64:
        dicionário idades = {"ana": 20, "rui": 12}
        texto chave_eva = "eva"
        idades[chave_eva] = 10
        se contém_chave(idades, "ana") e contém_chave(idades, chave_eva) e comprimento(idades) igual 3:
            devolver idades["ana"] + idades["rui"] + idades[chave_eva]   ; 42
        devolver 0
    """
    _compilar_e_executar_n3(tmp_path, "n3_dicionario", codigo, tabela_x86_64, tabela_arm64, 42)


@pytest.mark.binario
def test_nivel3_texto_utf8_concatenacao_e_comparacao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    função principal devolve inteiro_64:
        texto a = "Olá"
        texto b = " Mundo"
        texto c = a + b
        caractere primeiro = caractere_em(c, 0)   ; 'O' = 79
        se c igual "Olá Mundo" e comprimento(c) igual 9 e comprimento_octetos(c) igual 10 e primeiro igual 'O':
            devolver 42
        devolver 0
    """
    _compilar_e_executar_n3(tmp_path, "n3_texto", codigo, tabela_x86_64, tabela_arm64, 42)


@pytest.mark.binario
def test_nivel3_estrutura_e_biblioteca_padrao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    estrutura Ponto:
        inteiro_64 x
        inteiro_64 y

    função somar_ponto(Ponto p) devolve inteiro_64:
        devolver p.x + p.y

    função principal devolve inteiro_64:
        Ponto p = Ponto(10, -25)
        p.x = máximo(p.x, 12)
        inteiro_64 abs_y = valor_absoluto(p.y)
        p.y = mínimo(abs_y, 30)
        devolver somar_ponto(p)     ; 12 + 25 = 37
    """
    _compilar_e_executar_n3(tmp_path, "n3_estrutura", codigo, tabela_x86_64, tabela_arm64, 37)


@pytest.mark.binario
def test_nivel3_arc_contagem_referencias_em_execucao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    função inspecionar(lista lst) devolve inteiro_64:
        devolver contagem_referências(lst)

    função criar_lista devolve lista:
        lista local = [1, 2, 3]
        devolver local

    função principal devolve inteiro_64:
        lista a = [10, 20]
        inteiro_64 r1 = contagem_referências(a)     ; 1
        lista b = a
        inteiro_64 r2 = contagem_referências(a)     ; 2
        inteiro_64 r3 = inspecionar(a)              ; 3 dentro da função
        inteiro_64 r4 = contagem_referências(a)     ; volta a 2
        b = [99]
        inteiro_64 r5 = contagem_referências(a)     ; cai para 1
        lista c = criar_lista()
        inteiro_64 r6 = contagem_referências(c)     ; 1 após retorno
        se r1 igual 1 e r2 igual 2 e r3 igual 3 e r4 igual 2 e r5 igual 1 e r6 igual 1:
            devolver 42
        devolver 1
    """
    _compilar_e_executar_n3(tmp_path, "n3_arc", codigo, tabela_x86_64, tabela_arm64, 42)
