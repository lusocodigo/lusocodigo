"""Testes de regressão TDD para todos os defeitos P0 da auditoria independente."""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from empacotadores.elf import empacotar_elf64_executavel
from empacotadores.macho import empacotar_macho64_executavel
from empacotadores.pe import empacotar_pe_executavel, gravar_pe_executavel
from ferramentas.cli import executar_cli
from ferramentas.dicionario_ortografico import VocabularioLusoCodigo, detetar_nivel_codigo
from nucleo.erros import ErroCodificacao, ErroLexico
from nucleo.modelo_ir import DefinicaoEtiqueta, InstrucaoMontagem, OperandoEtiqueta
from nucleo.montador import montar_codigo_fonte
from nucleo.motor_binario import MotorBinario
from nucleo.nivel2 import compilar_nivel2
from nucleo.nivel3 import compilar_nivel3
from nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo


def _wsl_disponivel() -> bool:
    wsl = shutil.which("wsl")
    if not wsl:
        return False
    try:
        proc = subprocess.run(
            [wsl, "-d", "Ubuntu", "--", "true"],
            capture_output=True,
            timeout=8,
            check=False,
        )
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def test_motor_rejeita_salto_fora_de_alcance_em_palavra_bits(
    diretorio_raiz: Path,
    tabela_arm64: TabelaArquitetura,
) -> None:
    tabela_avr = carregar_tabela_arquivo(diretorio_raiz / "tabelas_arquitetura" / "avr.json")
    # AVR BRNE tem alcance de -64..+63 palavras; 70 NOPs excedem +63
    itens_avr = [InstrucaoMontagem("SALTAR_SE_DIFERENTE", (OperandoEtiqueta("longe"),), linha=1)]
    itens_avr.extend(InstrucaoMontagem("NENHUMA_OPERAÇÃO", (), linha=i + 2) for i in range(70))
    itens_avr.append(DefinicaoEtiqueta("longe", linha=80))
    with pytest.raises(ErroCodificacao, match="fora do alcance"):
        MotorBinario(tabela_avr).codificar_programa(itens_avr)

    # ARM64 B.EQ fora de alcance (> 1 MiB) — não deve truncar silenciosamente
    with pytest.raises(ErroCodificacao, match="fora do alcance"):
        montar_codigo_fonte(
            "SALTAR_SE_IGUAL(alvo)\n" + ("NENHUMA_OPERAÇÃO()\n" * 262200) + "alvo:\n",
            tabela_arm64,
        )


def test_arm64_rejeita_sp_como_xzr_e_x16_em_resto_divisao(
    tabela_arm64: TabelaArquitetura,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    with pytest.raises(ErroCodificacao, match="Nenhuma variante compatível"):
        montar_codigo_fonte("MULTIPLICAR(PONTEIRO_PILHA, ACUMULADOR)", tabela_arm64)
    with pytest.raises(ErroCodificacao, match="Nenhuma variante compatível"):
        montar_codigo_fonte("RESTO_DIVISÃO(ACUMULADOR, REGISTO_X16_64)", tabela_arm64)

    # Paridade ARM64/x86-64: deslocamento por 0 e sub-largura 8-bit sem sinal 0xFF
    assert len(montar_codigo_fonte("DESLOCAR_ESQUERDA(ACUMULADOR, 0)", tabela_arm64).codigo) == 4
    res_u8 = montar_codigo_fonte("MOVER_VALOR(REGISTO_AL_8, 0xFF)", tabela_x86_64)
    assert res_u8.codigo.hex().upper() == "40B0FF"


def test_empacotadores_sem_deslocamento_duplo_e_macho_arm64_16kib(
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    res_x64 = montar_codigo_fonte("NENHUMA_OPERAÇÃO()\ninicio: RETORNAR()", tabela_x86_64, endereco_base=0x1000)
    assert res_x64.simbolos["inicio"] == 0x1001

    pe_bytes = empacotar_pe_executavel(res_x64, ponto_entrada_simbolo="inicio")
    e_lfanew = struct.unpack_from("<I", pe_bytes, 60)[0]
    ep_pe = struct.unpack_from("<I", pe_bytes, e_lfanew + 40)[0]
    assert ep_pe == 0x1001

    elf_bytes = empacotar_elf64_executavel(res_x64, ponto_entrada_simbolo="inicio")
    ep_elf = struct.unpack_from("<Q", elf_bytes, 24)[0]
    assert ep_elf == 0x400000 + 176 + 1

    res_arm = montar_codigo_fonte("NENHUMA_OPERAÇÃO()\ninicio: RETORNAR()", tabela_arm64, endereco_base=0x2000)
    macho_bytes = empacotar_macho64_executavel(res_arm, ponto_entrada_simbolo="inicio")
    # __TEXT vmsize em offset 32 (header) + 72 (__PAGEZERO) + 32 = 136
    vmsize_text = struct.unpack_from("<Q", macho_bytes, 136)[0]
    assert vmsize_text % 16384 == 0


@pytest.mark.skipif(not _wsl_disponivel(), reason="WSL Ubuntu não disponível neste ambiente")
def test_execucao_real_elf64_linux_x86_64_nivel2_e_nivel3_via_wsl(tmp_path: Path) -> None:
    src_n2 = tmp_path / "teste_n2.luso"
    src_n2.write_text(
        "FUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER 42\n",
        encoding="utf-8",
    )
    elf_n2 = tmp_path / "teste_n2.elf"
    assert executar_cli(["compilar", str(src_n2), "--alvo", "x86_64", "--formato", "elf", "-o", str(elf_n2)]) == 0

    src_n3 = tmp_path / "teste_n3.luso"
    src_n3.write_text(
        'FUNÇÃO principal() -> INTEIRO_64:\n    escrever_linha("Olá Linux ELF64!")\n    DEVOLVER 7\n',
        encoding="utf-8",
    )
    elf_n3 = tmp_path / "teste_n3.elf"
    assert executar_cli(["compilar", str(src_n3), "--alvo", "x86_64", "--formato", "elf", "-o", str(elf_n3)]) == 0

    # Copiar para /tmp dentro do WSL para garantir permissão +x
    p2_wsl = f"/mnt/{elf_n2.drive[0].lower()}{elf_n2.as_posix().split(':', 1)[1]}"
    p3_wsl = f"/mnt/{elf_n3.drive[0].lower()}{elf_n3.as_posix().split(':', 1)[1]}"

    r2 = subprocess.run(
        ["wsl", "-d", "Ubuntu", "--", "sh", "-c", f"cp '{p2_wsl}' /tmp/luso_n2 && chmod +x /tmp/luso_n2 && /tmp/luso_n2"],
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert r2.returncode == 42

    r3 = subprocess.run(
        ["wsl", "-d", "Ubuntu", "--", "sh", "-c", f"cp '{p3_wsl}' /tmp/luso_n3 && chmod +x /tmp/luso_n3 && /tmp/luso_n3"],
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert r3.returncode == 7
    assert r3.stdout.decode("utf-8") == "Olá Linux ELF64!\n"


def test_alocador_real_arc_sem_uaf_estruturas_grandes_lista_e_dicionario(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    # Testa: 1) ciclo com 200 concatenações de texto (liberta memória real na free-list + testa UAF corrigido);
    # 2) LISTA cresce dinamicamente além de 8 (30 itens);
    # 3) DICIONÁRIO distingue 97 de "a" e cresce além da capacidade inicial;
    # 4) ESTRUTURA com 6 campos (incluindo TEXTO) + destrutor ARC;
    # 5) ALOCAR_MEMÓRIA(-16) devolve 0 com segurança.
    codigo = textwrap.dedent(
        """
        ESTRUTURA Ficha:
            TEXTO nome
            INTEIRO_64 a
            INTEIRO_64 b
            INTEIRO_64 c
            INTEIRO_64 d
            INTEIRO_64 e

        FUNÇÃO somar_ate_retorno(LISTA lst) -> INTEIRO_64:
            PARA_CADA INTEIRO_64 x EM [10, 20]:
                DEVOLVER x + comprimento(lst)
            DEVOLVER 0

        FUNÇÃO principal() -> INTEIRO_64:
            PONTEIRO nulo = ALOCAR_MEMÓRIA(-16)
            SE nulo != 0:
                DEVOLVER 1

            INTEIRO_64 i = 0
            ENQUANTO i < 200:
                TEXTO tmp = "Luso" + "Código"
                i = i + 1

            LISTA nums = [1]
            INTEIRO_64 k = 2
            ENQUANTO k <= 30:
                adicionar(nums, k)
                k = k + 1

            DICIONÁRIO mapa = {"a": 10}
            mapa[97] = 20
            INTEIRO_64 m = 0
            ENQUANTO m < 15:
                mapa[1000 + m] = m
                m = m + 1

            Ficha f = Ficha("Porto", 1, 2, 3, 4, 5)
            INTEIRO_64 s_ficha = f.a + f.e
            INTEIRO_64 s_ret = somar_ate_retorno(nums)

            SE comprimento(nums) == 30 E mapa["a"] == 10 E mapa[97] == 20 E s_ficha == 6 E s_ret == 40:
                DEVOLVER 42
            DEVOLVER 0
        """
    )
    res_arm = compilar_nivel3(codigo, tabela_arm64)
    assert empacotar_elf64_executavel(res_arm)[:4] == b"\x7fELF"

    res_x64 = compilar_nivel3(codigo, tabela_x86_64)
    if sys.platform == "win32":
        exe = gravar_pe_executavel(res_x64, tmp_path / "p0_mem_arc.exe")
        proc = subprocess.run([str(exe)], capture_output=True, timeout=10, check=False)
        assert proc.returncode == 42


def test_arm64_literais_grandes_e_nan_ieee754(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo_int = textwrap.dedent(
        """
        FUNÇÃO principal() -> INTEIRO_64:
            INTEIRO_64 grande = 1000000
            INTEIRO_64 neg = -1000000
            DEVOLVER (grande + neg) + 42
        """
    )
    res_arm = compilar_nivel2(codigo_int, tabela_arm64)
    assert empacotar_elf64_executavel(res_arm)[:4] == b"\x7fELF"

    codigo_nan = textwrap.dedent(
        """
        FUNÇÃO principal() -> INTEIRO_64:
            DECIMAL zero = 0.0
            DECIMAL nan = zero / zero
            INTEIRO_64 ok = 1
            SE nan == nan:
                ok = 0
            SE nan < 1.0:
                ok = 0
            SE nan <= 1.0:
                ok = 0
            SE nan > 1.0:
                ok = 0
            SE nan >= 1.0:
                ok = 0
            SE NÃO (nan != nan):
                ok = 0
            DEVOLVER ok
        """
    )
    assert empacotar_elf64_executavel(compilar_nivel2(codigo_nan, tabela_arm64))[:4] == b"\x7fELF"
    res_nan = compilar_nivel2(codigo_nan, tabela_x86_64)
    if sys.platform == "win32":
        exe = gravar_pe_executavel(res_nan, tmp_path / "p0_nan.exe")
        proc = subprocess.run([str(exe)], capture_output=True, timeout=10, check=False)
        assert proc.returncode == 1


def test_lexico_e_ferramentas_sem_falsos_positivos(tabela_x86_64: TabelaArquitetura) -> None:
    # Variáveis minúsculas (funcao, nao, dicionario) e '\t' dentro de string não devem falhar
    codigo = textwrap.dedent(
        """
        FUNÇÃO principal() -> INTEIRO_64:
            INTEIRO_64 funcao = 10
            INTEIRO_64 nao = 20
            INTEIRO_64 dicionario = 12
            TEXTO t = "a\tb"
            DEVOLVER funcao + nao + dicionario
        """
    )
    assert compilar_nivel3(codigo, tabela_x86_64).codigo

    # 0x vazio deve lançar ErroLexico (não ValueError)
    with pytest.raises(ErroLexico, match="inválido"):
        compilar_nivel2("FUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER 0x\n", tabela_x86_64)

    # Comentários não devem enganar detetar_nivel_codigo
    codigo_n1 = "; Calcula o máximo usando escrever\nMOVER_VALOR(ACUMULADOR, 1)\nRETORNAR()\n"
    assert detetar_nivel_codigo(codigo_n1) == 1

    # corrigir_texto_completo em Nível 1/2 não deve alterar etiqueta/variável 'maximo'
    vocab = VocabularioLusoCodigo()
    codigo_n2 = "FUNCAO principal() -> INTEIRO_64:\n    INTEIRO_64 maximo = 1\n    DEVOLVER maximo\n"
    corrigido = vocab.corrigir_texto_completo(codigo_n2)
    assert "FUNÇÃO principal()" in corrigido
    assert "INTEIRO_64 maximo = 1" in corrigido
