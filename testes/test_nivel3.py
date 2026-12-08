"""Testes completos do Nível 3 (LISTA, DICIONÁRIO, TEXTO, ESTRUTURA, stdlib e ARC)."""

from __future__ import annotations

import struct
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from empacotadores.elf import empacotar_elf64_executavel
from empacotadores.pe import gravar_pe_executavel
from nucleo.erros import ErroLexico, ErroTipo
from nucleo.nivel3 import (
    compilar_ficheiro_nivel3,
    compilar_nivel3,
    traduzir_nivel3_para_nivel2,
)
from nucleo.tabela import TabelaArquitetura


@pytest.mark.parametrize(
    ("codigo_errado", "sugestao"),
    [
        ("FUNCAO principal() -> INTEIRO_64:\n    DEVOLVER 0\n", "FUNÇÃO"),
        ("FUNÇÃO principal() -> INTEIRO_64:\n    DICIONARIO d = {}\n    DEVOLVER 0\n", "DICIONÁRIO"),
        (
            "FUNÇÃO principal() -> INTEIRO_64:\n    DICIONÁRIO d = {}\n    DEVOLVER contem_chave(d, 1)\n",
            "contém_chave",
        ),
        ("FUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER maximo(1, 2)\n", "máximo"),
        ("FUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER minimo(1, 2)\n", "mínimo"),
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
    # Campo inexistente em ESTRUTURA
    with pytest.raises(ErroTipo, match="campo 'z'"):
        compilar_nivel3(
            "ESTRUTURA Ponto:\n    INTEIRO_64 x\n"
            "FUNÇÃO principal() -> INTEIRO_64:\n    Ponto p = Ponto(1)\n    DEVOLVER p.z\n",
            tabela_x86_64,
        )

    # Número errado de campos no construtor de ESTRUTURA
    with pytest.raises(ErroTipo, match="espera 2 campo"):
        compilar_nivel3(
            "ESTRUTURA Ponto:\n    INTEIRO_64 x\n    INTEIRO_64 y\n"
            "FUNÇÃO principal() -> INTEIRO_64:\n    Ponto p = Ponto(1)\n    DEVOLVER 0\n",
            tabela_x86_64,
        )

    # Tipo incompatível em LISTA
    with pytest.raises(ErroTipo, match="LISTA"):
        compilar_nivel3(
            'FUNÇÃO principal() -> INTEIRO_64:\n    LISTA l = ["ola"]\n    DEVOLVER 0\n',
            tabela_x86_64,
        )

    # Soma inválida entre TEXTO e inteiro
    with pytest.raises(ErroTipo, match="incompatível"):
        compilar_nivel3(
            'FUNÇÃO principal() -> INTEIRO_64:\n    TEXTO t = "ola" + 1\n    DEVOLVER 0\n',
            tabela_x86_64,
        )


def test_nivel3_traducao_para_nivel2_contem_arc() -> None:
    codigo_n3 = textwrap.dedent(
        """
        FUNÇÃO principal() -> INTEIRO_64:
            LISTA a = [10, 20]
            LISTA b = a
            DEVOLVER comprimento(b)
        """
    )
    codigo_n2 = traduzir_nivel3_para_nivel2(codigo_n3)
    assert "__arc_reter(" in codigo_n2
    assert "__arc_libertar(" in codigo_n2
    assert "PONTEIRO a =" in codigo_n2
    assert "PONTEIRO b = __arc_reter(a)" in codigo_n2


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
    FUNÇÃO principal() -> INTEIRO_64:
        LISTA nums = [10, 20, 30]
        adicionar(nums, 5)
        nums[1] = 15
        INTEIRO_64 ultimo = remover_ultimo(nums)    ; 5
        INTEIRO_64 soma_ciclo = 0
        PARA_CADA INTEIRO_64 x EM nums:
            soma_ciclo = soma_ciclo + x             ; 10 + 15 + 30 = 55
        INTEIRO_64 soma_std = somar_lista(nums)     ; 55
        SE soma_ciclo == soma_std E comprimento(nums) == 3:
            DEVOLVER soma_ciclo + ultimo            ; 60
        DEVOLVER 0
    """
    _compilar_e_executar_n3(tmp_path, "n3_lista", codigo, tabela_x86_64, tabela_arm64, 60)


@pytest.mark.binario
def test_nivel3_dicionario_chaves_texto_e_inteiro(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    FUNÇÃO principal() -> INTEIRO_64:
        DICIONÁRIO idades = {"ana": 20, "rui": 12}
        TEXTO chave_eva = "eva"
        idades[chave_eva] = 10
        SE contém_chave(idades, "ana") E contém_chave(idades, chave_eva) E comprimento(idades) == 3:
            DEVOLVER idades["ana"] + idades["rui"] + idades[chave_eva]   ; 42
        DEVOLVER 0
    """
    _compilar_e_executar_n3(tmp_path, "n3_dicionario", codigo, tabela_x86_64, tabela_arm64, 42)


@pytest.mark.binario
def test_nivel3_texto_utf8_concatenacao_e_comparacao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    FUNÇÃO principal() -> INTEIRO_64:
        TEXTO a = "Olá"
        TEXTO b = " Mundo"
        TEXTO c = a + b
        CARACTERE primeiro = caractere_em(c, 0)   ; 'O' = 79
        SE c == "Olá Mundo" E comprimento(c) == 9 E comprimento_bytes(c) == 10 E primeiro == 'O':
            DEVOLVER 42
        DEVOLVER 0
    """
    _compilar_e_executar_n3(tmp_path, "n3_texto", codigo, tabela_x86_64, tabela_arm64, 42)


@pytest.mark.binario
def test_nivel3_estrutura_e_biblioteca_padrao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    ESTRUTURA Ponto:
        INTEIRO_64 x
        INTEIRO_64 y

    FUNÇÃO somar_ponto(Ponto p) -> INTEIRO_64:
        DEVOLVER p.x + p.y

    FUNÇÃO principal() -> INTEIRO_64:
        Ponto p = Ponto(10, -25)
        p.x = máximo(p.x, 12)
        INTEIRO_64 abs_y = valor_absoluto(p.y)
        p.y = mínimo(abs_y, 30)
        DEVOLVER somar_ponto(p)     ; 12 + 25 = 37
    """
    _compilar_e_executar_n3(tmp_path, "n3_estrutura", codigo, tabela_x86_64, tabela_arm64, 37)


@pytest.mark.binario
def test_nivel3_arc_contagem_referencias_em_execucao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    FUNÇÃO inspecionar(LISTA lst) -> INTEIRO_64:
        DEVOLVER contagem_referencias(lst)

    FUNÇÃO criar_lista() -> LISTA:
        LISTA local = [1, 2, 3]
        DEVOLVER local

    FUNÇÃO principal() -> INTEIRO_64:
        LISTA a = [10, 20]
        INTEIRO_64 r1 = contagem_referencias(a)     ; 1
        LISTA b = a
        INTEIRO_64 r2 = contagem_referencias(a)     ; 2
        INTEIRO_64 r3 = inspecionar(a)              ; 3 dentro da função
        INTEIRO_64 r4 = contagem_referencias(a)     ; volta a 2
        b = [99]
        INTEIRO_64 r5 = contagem_referencias(a)     ; cai para 1
        LISTA c = criar_lista()
        INTEIRO_64 r6 = contagem_referencias(c)     ; 1 após retorno
        SE r1 == 1 E r2 == 2 E r3 == 3 E r4 == 2 E r5 == 1 E r6 == 1:
            DEVOLVER 42
        DEVOLVER 1
    """
    _compilar_e_executar_n3(tmp_path, "n3_arc", codigo, tabela_x86_64, tabela_arm64, 42)
