"""Testes de validação cruzada contra GNU objdump (nativo ou via WSL Ubuntu)."""

from __future__ import annotations

from pathlib import Path

import pytest

from empacotadores.elf import gravar_elf64_executavel
from ferramentas.validacao_cruzada import (
    desmontar_binario_x86_64,
    desmontar_elf,
    objdump_disponivel,
    validar_lote_x86_64,
)
from nucleo.montador import montar_codigo_fonte
from nucleo.nivel2 import compilar_ficheiro_nivel2
from nucleo.tabela import TabelaArquitetura

_TEM_OBJDUMP, _ = objdump_disponivel()


@pytest.mark.validacao_cruzada
@pytest.mark.skipif(not _TEM_OBJDUMP, reason="GNU objdump não disponível neste ambiente")
def test_validacao_cruzada_objdump_binario_x86_64(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
    inicio:
        EMPILHAR(PONTEIRO_BASE)
        MOVER_VALOR(ACUMULADOR, 20)
        MOVER_VALOR(CONTADOR, 3)
        MULTIPLICAR(ACUMULADOR, CONTADOR)
        DIVIDIR(ACUMULADOR, CONTADOR)
        DECREMENTAR(CONTADOR)
        COMPARAR(CONTADOR, 0)
        SALTAR_SE_DIFERENTE(inicio)
        DESEMPILHAR(PONTEIRO_BASE)
        RETORNAR()
    """
    res = montar_codigo_fonte(codigo, tabela_x86_64)
    saida = desmontar_binario_x86_64(res.codigo, tmp_path)

    for instrucao_esperada in ("push   rbp", "mov    rax,0x14", "imul   rax,rcx", "cqo", "idiv   rcx", "dec    rcx", "cmp    rcx,0x0", "jne", "pop    rbp", "ret"):
        assert instrucao_esperada in saida


@pytest.mark.validacao_cruzada
@pytest.mark.skipif(not _TEM_OBJDUMP, reason="GNU objdump não disponível neste ambiente")
def test_validacao_cruzada_objdump_elf64_nivel2(
    diretorio_raiz: Path,
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    exemplo = diretorio_raiz / "exemplos" / "nivel2_fatorial.luso"
    res = compilar_ficheiro_nivel2(exemplo, tabela_x86_64)
    caminho_elf = gravar_elf64_executavel(res, tmp_path / "fatorial.elf")
    saida = desmontar_elf(caminho_elf)

    assert "file format elf64-x86-64" in saida
    assert "start address 0x00000000004000b0" in saida

    desmontagem_codigo = desmontar_binario_x86_64(caminho_elf.read_bytes()[176:], tmp_path)
    assert "imul" in desmontagem_codigo
    assert "ret" in desmontagem_codigo


@pytest.mark.validacao_cruzada
@pytest.mark.skipif(not _TEM_OBJDUMP, reason="GNU objdump não disponível neste ambiente")
def test_validacao_cruzada_lote_extensoes_x86_64(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    casos = [
        ("CARREGAR_MEMÓRIA(ACUMULADOR, [BASE + CONTADOR * 8 + 16])", "mov rax,QWORD PTR [rbx+rcx*8+0x10]"),
        ("CARREGAR_MEMÓRIA(REGISTO_R8_64, [REGISTO_R9_64 + REGISTO_R10_64 * 4])", "mov r8,QWORD PTR [r9+r10*4]"),
        ("GUARDAR_MEMÓRIA([PONTEIRO_BASE + CONTADOR * 8 - 8], ACUMULADOR)", "mov QWORD PTR [rbp+rcx*8-0x8],rax"),
        ("CARREGAR_ENDEREÇO_EFETIVO(ACUMULADOR, [BASE + CONTADOR * 4 + 32])", "lea rax,[rbx+rcx*4+0x20]"),
        ("MOVER_VALOR(REGISTO_EAX_32, 42)", "mov eax,0x2a"),
        ("MOVER_VALOR(REGISTO_R8D_32, 42)", "mov r8d,0x2a"),
        ("MOVER_REGISTO(REGISTO_SIL_8, REGISTO_AL_8)", "mov sil,al"),
        ("MOVER_DECIMAL(DECIMAL_0, DECIMAL_1)", "movsd xmm0,xmm1"),
        ("SOMAR_DECIMAL(DECIMAL_0, DECIMAL_1)", "addsd xmm0,xmm1"),
        ("SOMAR_DECIMAL(REGISTO_XMM8_128, REGISTO_XMM9_128)", "addsd xmm8,xmm9"),
        ("SUBTRAIR_DECIMAL(DECIMAL_0, DECIMAL_1)", "subsd xmm0,xmm1"),
        ("MULTIPLICAR_DECIMAL(DECIMAL_0, DECIMAL_1)", "mulsd xmm0,xmm1"),
        ("DIVIDIR_DECIMAL(DECIMAL_0, DECIMAL_1)", "divsd xmm0,xmm1"),
        ("COMPARAR_DECIMAL(DECIMAL_0, DECIMAL_1)", "ucomisd xmm0,xmm1"),
        ("CONVERTER_INTEIRO_PARA_DECIMAL(DECIMAL_0, ACUMULADOR)", "cvtsi2sd xmm0,rax"),
        ("CONVERTER_DECIMAL_PARA_INTEIRO(ACUMULADOR, DECIMAL_0)", "cvttsd2si rax,xmm0"),
        ("CARREGAR_DECIMAL(DECIMAL_0, [PONTEIRO_BASE - 8])", "movsd xmm0,QWORD PTR [rbp-0x8]"),
        ("GUARDAR_DECIMAL([BASE + CONTADOR * 8 + 16], DECIMAL_1)", "movsd QWORD PTR [rbx+rcx*8+0x10],xmm1"),
    ]
    saidas = validar_lote_x86_64(casos, tabela_x86_64, tmp_path)
    assert len(saidas) == len(casos)


@pytest.mark.validacao_cruzada
@pytest.mark.skipif(not _TEM_OBJDUMP, reason="GNU objdump não disponível neste ambiente")
def test_validacao_cruzada_lote_fase2_bits_e_sem_sinal(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    casos = [
        ("DESLOCAR_ESQUERDA(ACUMULADOR, 16)", "shl rax,0x10"),
        ("DESLOCAR_ESQUERDA(REGISTO_R8_64, REGISTO_CL_8)", "shl r8,cl"),
        ("DESLOCAR_DIREITA_LÓGICO(ACUMULADOR, 4)", "shr rax,0x4"),
        ("DESLOCAR_DIREITA_ARITMÉTICO(CONTADOR, 3)", "sar rcx,0x3"),
        ("RODAR_ESQUERDA(ACUMULADOR, 5)", "rol rax,0x5"),
        ("RODAR_DIREITA(REGISTO_R9_64, 7)", "ror r9,0x7"),
        ("INVERTER_BITS(ACUMULADOR)", "not rax"),
        ("ENCONTRAR_PRIMEIRO_BIT(ACUMULADOR, CONTADOR)", "bsf rax,rcx"),
        ("ENCONTRAR_ÚLTIMO_BIT(REGISTO_R8_64, REGISTO_R9_64)", "bsr r8,r9"),
        ("alvo: SALTAR_SE_ACIMA(alvo)", "ja"),
        ("alvo: SALTAR_SE_ACIMA_OU_IGUAL(alvo)", "jae"),
        ("alvo: SALTAR_SE_ABAIXO(alvo)", "jb"),
        ("alvo: SALTAR_SE_ABAIXO_OU_IGUAL(alvo)", "jbe"),
        ("DIVIDIR_SEM_SINAL(ACUMULADOR, CONTADOR)", "div rcx"),
        ("CARREGAR_BYTE_SEM_SINAL(ACUMULADOR, [BASE])", "movzx rax,BYTE PTR [rbx]"),
        ("CARREGAR_BYTE_SEM_SINAL(ACUMULADOR, [PONTEIRO_BASE - 4])", "movzx rax,BYTE PTR [rbp-0x4]"),
        ("BITS_PARA_DECIMAL(DECIMAL_0, ACUMULADOR)", "movq xmm0,rax"),
        ("DECIMAL_PARA_BITS(ACUMULADOR, DECIMAL_0)", "movq rax,xmm0"),
    ]
    saidas = validar_lote_x86_64(casos, tabela_x86_64, tmp_path)
    assert len(saidas) == len(casos)
