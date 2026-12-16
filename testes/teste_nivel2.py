"""Testes completos do compilador Nível 2 (LusoCódigo Estruturado) para x86-64 e ARM64."""

from __future__ import annotations

import struct
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from lusocodigo.empacotadores.executavel_linux import empacotar_elf64_executavel
from lusocodigo.empacotadores.executavel_windows import gravar_pe_executavel
from lusocodigo.nucleo.erros import ErroLexico, ErroSintatico, ErroTipo
from lusocodigo.nucleo.nivel2 import compilar_ficheiro_nivel2, compilar_nivel2
from lusocodigo.nucleo.tabela import TabelaArquitetura


@pytest.mark.parametrize(
    ("codigo_errado", "sugestao"),
    [
        ("funcao principal devolve inteiro_64:\n    devolver 0\n", "função"),
        (
            "função principal devolve inteiro_64:\n    se 1:\n        devolver 1\n    se_nao:\n        devolver 0\n",
            "se_não",
        ),
        ("função principal devolve inteiro_64:\n    devolver nao 0\n", "não"),
        ("função principal devolve inteiro_64:\n    ponteiro p = alocar_memoria(8)\n    devolver 0\n", "alocar_memória"),
        ("função principal devolve inteiro_64:\n    montador_inicio\n    montador_fim\n    devolver 0\n", "montador_início"),
    ],
)
def test_nivel2_rigor_ortografico_estrito(codigo_errado: str, sugestao: str, tabela_x86_64: TabelaArquitetura) -> None:
    with pytest.raises(ErroLexico) as info:
        compilar_nivel2(codigo_errado, tabela_x86_64)
    assert "rigor ortográfico" in str(info.value)
    assert sugestao in str(info.value)


def test_nivel2_verificacao_tipos_estatica(tabela_x86_64: TabelaArquitetura) -> None:
    # Overflow em inteiro_8
    with pytest.raises(ErroTipo, match="inteiro_8"):
        compilar_nivel2(
            "função principal devolve inteiro_64:\n    inteiro_8 x = 200\n    devolver 0\n",
            tabela_x86_64,
        )

    # Variável não declarada
    with pytest.raises(ErroTipo, match="antes da declaração"):
        compilar_nivel2(
            "função principal devolve inteiro_64:\n    devolver y\n",
            tabela_x86_64,
        )

    # Incompatibilidade ponteiro vs inteiro_64
    with pytest.raises(ErroTipo, match="Incompatibilidade"):
        compilar_nivel2(
            "função principal devolve inteiro_64:\n    inteiro_64 x = alocar_memória(16)\n    devolver x\n",
            tabela_x86_64,
        )

    # Número errado de argumentos
    with pytest.raises(ErroTipo, match="argumento"):
        compilar_nivel2(
            "função f(inteiro_64 a) devolve inteiro_64:\n    devolver a\n"
            "função principal devolve inteiro_64:\n    devolver f(1, 2)\n",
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
    função fatorial(inteiro_64 n) devolve inteiro_64:
        se n menor_ou_igual 1:
            devolver 1
        se_não:
            devolver n * fatorial(n - 1)

    função principal devolve inteiro_64:
        inteiro_64 base = fatorial(5)           ; 120
        inteiro_64 sobra = (base + 7) resto 10      ; 7
        inteiro_64 neg = -3
        se (sobra igual 7 e não (neg maior_que 0)) ou (base menor_que 0):
            devolver (base / 4) + sobra + 5   ; 30 + 7 + 5 = 42
        devolver 0
    """
    _compilar_e_executar_ambos(tmp_path, "aritmetica_recursao", codigo, tabela_x86_64, tabela_arm64, 42)


@pytest.mark.binario
def test_nivel2_ciclos_enquanto_e_para_cada(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    função principal devolve inteiro_64:
        inteiro_64 soma = 0
        para_cada inteiro_64 i de 1 até 10:
            soma = soma + i

        inteiro_64 extra = 0
        inteiro_64 k = 0
        enquanto k menor_que 3:
            extra = extra + 1
            k = k + 1

        devolver soma + extra   ; 55 + 3 = 58
    """
    _compilar_e_executar_ambos(tmp_path, "ciclos", codigo, tabela_x86_64, tabela_arm64, 58)


@pytest.mark.binario
def test_nivel2_gestao_manual_memoria(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    função principal devolve inteiro_64:
        ponteiro bloco = alocar_memória(24)
        bloco[0] = 25
        bloco[1] = 17
        inteiro_64 total = bloco[0] + bloco[1]
        libertar_memória(bloco)
        devolver total
    """
    _compilar_e_executar_ambos(tmp_path, "memoria_manual", codigo, tabela_x86_64, tabela_arm64, 42)


@pytest.mark.binario
def test_nivel2_assembly_embutido_sem_parenteses(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
    função principal devolve inteiro_64:
        inteiro_64 resultado = 0
        montador_início:
            mover_valor 40 para acumulador
            somar 2 em acumulador
            guardar_memória acumulador em [ponteiro_base - 8]
        montador_fim
        devolver resultado
    """
    _compilar_e_executar_ambos(tmp_path, "asm_embutido", codigo, tabela_x86_64, tabela_arm64, 42)


def test_nivel2_e_3_rejeitam_simbolos_antigos(tabela_x86_64: TabelaArquitetura) -> None:
    from lusocodigo.nucleo.nivel3 import compilar_nivel3

    casos_lexicos = [
        "função principal -> inteiro_64:\n    devolver 0\n",
        "função principal devolve inteiro_64:\n    para_cada inteiro_64 i em 1..5:\n        devolver i\n    devolver 0\n",
        "função principal devolve inteiro_64:\n    se 1 == 1:\n        devolver 0\n    devolver 1\n",
        "função principal devolve inteiro_64:\n    se 1 != 2:\n        devolver 0\n    devolver 1\n",
        "função principal devolve inteiro_64:\n    se 1 < 2:\n        devolver 0\n    devolver 1\n",
        "função principal devolve inteiro_64:\n    se 2 > 1:\n        devolver 0\n    devolver 1\n",
        "função principal devolve inteiro_64:\n    se 1 <= 2:\n        devolver 0\n    devolver 1\n",
        "função principal devolve inteiro_64:\n    se 2 >= 1:\n        devolver 0\n    devolver 1\n",
        "função principal devolve inteiro_64:\n    devolver 10 % 3\n",
        "função principal devolve inteiro_64:\n    devolver 3 & 1\n",
        "função principal devolve inteiro_64:\n    devolver 2 | 1\n",
        "função principal devolve inteiro_64:\n    devolver 3 ^ 1\n",
        "função principal devolve inteiro_64:\n    devolver ~1\n",
        "função principal devolve inteiro_64:\n    devolver 1 << 2\n",
        "função principal devolve inteiro_64:\n    devolver 4 >> 1\n",
        "# comentário estilo hash\nfunção principal devolve inteiro_64:\n    devolver 0\n",
        "// comentário estilo C\nfunção principal devolve inteiro_64:\n    devolver 0\n",
        'função principal devolve inteiro_64:\n    montador_início("x86_64"):\n        retornar\n    montador_fim\n    devolver 0\n',
    ]
    for src in casos_lexicos:
        with pytest.raises(ErroLexico):
            compilar_nivel2(src, tabela_x86_64)
        with pytest.raises(ErroLexico):
            compilar_nivel3(src, tabela_x86_64)

    with pytest.raises(ErroSintatico):
        compilar_nivel2("função principal() devolve inteiro_64:\n    devolver 0\n", tabela_x86_64)
    with pytest.raises(ErroSintatico):
        compilar_nivel3("função principal() devolve inteiro_64:\n    devolver 0\n", tabela_x86_64)
