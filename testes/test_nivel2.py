"""Testes completos do compilador Nível 2 (LusoCódigo Estruturado) para x86-64 e ARM64."""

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
from nucleo.nivel2 import compilar_ficheiro_nivel2, compilar_nivel2
from nucleo.tabela import TabelaArquitetura


@pytest.mark.parametrize(
    ("codigo_errado", "sugestao"),
    [
        ("FUNCAO principal() -> INTEIRO_64:\n    DEVOLVER 0\n", "FUNÇÃO"),
        (
            "FUNÇÃO principal() -> INTEIRO_64:\n    SE 1:\n        DEVOLVER 1\n    SE_NAO:\n        DEVOLVER 0\n",
            "SE_NÃO",
        ),
        ("FUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER NAO 0\n", "NÃO"),
        ("FUNÇÃO principal() -> INTEIRO_64:\n    PONTEIRO p = ALOCAR_MEMORIA(8)\n    DEVOLVER 0\n", "ALOCAR_MEMÓRIA"),
        ("FUNÇÃO principal() -> INTEIRO_64:\n    MONTADOR_INICIO\n    MONTADOR_FIM\n    DEVOLVER 0\n", "MONTADOR_INÍCIO"),
    ],
)
def test_nivel2_rigor_ortografico_estrito(codigo_errado: str, sugestao: str, tabela_x86_64: TabelaArquitetura) -> None:
    with pytest.raises(ErroLexico) as info:
        compilar_nivel2(codigo_errado, tabela_x86_64)
    assert "rigor ortográfico" in str(info.value)
    assert sugestao in str(info.value)


def test_nivel2_verificacao_tipos_estatica(tabela_x86_64: TabelaArquitetura) -> None:
    # Overflow em INTEIRO_8
    with pytest.raises(ErroTipo, match="INTEIRO_8"):
        compilar_nivel2(
            "FUNÇÃO principal() -> INTEIRO_64:\n    INTEIRO_8 x = 200\n    DEVOLVER 0\n",
            tabela_x86_64,
        )

    # Variável não declarada
    with pytest.raises(ErroTipo, match="antes da declaração"):
        compilar_nivel2(
            "FUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER y\n",
            tabela_x86_64,
        )

    # Incompatibilidade PONTEIRO vs INTEIRO_64
    with pytest.raises(ErroTipo, match="Incompatibilidade"):
        compilar_nivel2(
            "FUNÇÃO principal() -> INTEIRO_64:\n    INTEIRO_64 x = ALOCAR_MEMÓRIA(16)\n    DEVOLVER x\n",
            tabela_x86_64,
        )

    # Número errado de argumentos
    with pytest.raises(ErroTipo, match="argumento"):
        compilar_nivel2(
            "FUNÇÃO f(INTEIRO_64 a) -> INTEIRO_64:\n    DEVOLVER a\n"
            "FUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER f(1, 2)\n",
            tabela_x86_64,
        )


def _compilar_e_executar_ambos(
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
    res_arm64 = compilar_ficheiro_nivel2(ficheiro, tabela_arm64)
    elf_arm64 = empacotar_elf64_executavel(res_arm64)
    assert elf_arm64[0:4] == b"\x7fELF"
    assert struct.unpack_from("<H", elf_arm64, 18)[0] == 183

    # 2. x86-64 -> ELF64 + PE32+ (.exe nativo)
    res_x86 = compilar_ficheiro_nivel2(ficheiro, tabela_x86_64)
    elf_x86 = empacotar_elf64_executavel(res_x86)
    assert struct.unpack_from("<H", elf_x86, 18)[0] == 62

    if sys.platform == "win32":
        caminho_exe = gravar_pe_executavel(res_x86, tmp_path / f"{nome}.exe")
        execucao = subprocess.run([str(caminho_exe)], check=False)
        assert execucao.returncode == codigo_saida_esperado


@pytest.mark.binario
def test_nivel2_funcoes_recursao_condicoes_e_aritmetica(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    FUNÇÃO fatorial(INTEIRO_64 n) -> INTEIRO_64:
        SE n <= 1:
            DEVOLVER 1
        SE_NÃO:
            DEVOLVER n * fatorial(n - 1)

    FUNÇÃO principal() -> INTEIRO_64:
        INTEIRO_64 base = fatorial(5)           ; 120
        INTEIRO_64 resto = (base + 7) % 10      ; 7
        INTEIRO_64 neg = -3
        SE (resto == 7 E NÃO (neg > 0)) OU (base < 0):
            DEVOLVER (base / 4) + resto + 5   ; 30 + 7 + 5 = 42
        DEVOLVER 0
    """
    _compilar_e_executar_ambos(tmp_path, "aritmetica_recursao", codigo, tabela_x86_64, tabela_arm64, 42)


@pytest.mark.binario
def test_nivel2_ciclos_enquanto_e_para_cada(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    FUNÇÃO principal() -> INTEIRO_64:
        INTEIRO_64 soma = 0
        PARA_CADA INTEIRO_64 i EM 1..10:
            soma = soma + i

        INTEIRO_64 extra = 0
        INTEIRO_64 k = 0
        ENQUANTO k < 3:
            extra = extra + 1
            k = k + 1

        DEVOLVER soma + extra   ; 55 + 3 = 58
    """
    _compilar_e_executar_ambos(tmp_path, "ciclos", codigo, tabela_x86_64, tabela_arm64, 58)


@pytest.mark.binario
def test_nivel2_gestao_manual_memoria(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    FUNÇÃO principal() -> INTEIRO_64:
        PONTEIRO bloco = ALOCAR_MEMÓRIA(24)
        bloco[0] = 25
        bloco[1] = 17
        INTEIRO_64 total = bloco[0] + bloco[1]
        LIBERTAR_MEMÓRIA(bloco)
        DEVOLVER total
    """
    _compilar_e_executar_ambos(tmp_path, "memoria_manual", codigo, tabela_x86_64, tabela_arm64, 42)


@pytest.mark.binario
def test_nivel2_assembly_embutido_com_parenteses(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    FUNÇÃO principal() -> INTEIRO_64:
        INTEIRO_64 resultado = 0
        MONTADOR_INÍCIO:
            MOVER_VALOR(ACUMULADOR, 40)
            SOMAR(ACUMULADOR, 2)
            GUARDAR_MEMÓRIA([PONTEIRO_BASE - 8], ACUMULADOR)
        MONTADOR_FIM
        DEVOLVER resultado
    """
    _compilar_e_executar_ambos(tmp_path, "asm_embutido", codigo, tabela_x86_64, tabela_arm64, 42)
