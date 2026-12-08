"""Testes de validação cruzada contra GNU objdump (nativo ou via WSL Ubuntu)."""

from __future__ import annotations

from pathlib import Path

import pytest

from empacotadores.executavel_linux import gravar_elf64_executavel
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
        empilhar(ponteiro_base)
        mover_valor(acumulador, 20)
        mover_valor(contador, 3)
        multiplicar(acumulador, contador)
        dividir(acumulador, contador)
        decrementar(contador)
        comparar(contador, 0)
        saltar_se_diferente(inicio)
        desempilhar(ponteiro_base)
        retornar()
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
        ("carregar_memória(acumulador, [base + contador * 8 + 16])", "mov rax,QWORD PTR [rbx+rcx*8+0x10]"),
        ("carregar_memória(registo_geral_8_64, [registo_geral_9_64 + registo_geral_10_64 * 4])", "mov r8,QWORD PTR [r9+r10*4]"),
        ("guardar_memória([ponteiro_base + contador * 8 - 8], acumulador)", "mov QWORD PTR [rbp+rcx*8-0x8],rax"),
        ("carregar_endereço_efetivo(acumulador, [base + contador * 4 + 32])", "lea rax,[rbx+rcx*4+0x20]"),
        ("mover_valor(registo_acumulador_32, 42)", "mov eax,0x2a"),
        ("mover_valor(registo_geral_8_32, 42)", "mov r8d,0x2a"),
        ("mover_registo(registo_índice_origem_8, registo_acumulador_8)", "mov sil,al"),
        ("mover_decimal(decimal_0, decimal_1)", "movsd xmm0,xmm1"),
        ("somar_decimal(decimal_0, decimal_1)", "addsd xmm0,xmm1"),
        ("somar_decimal(registo_vetor_8_128, registo_vetor_9_128)", "addsd xmm8,xmm9"),
        ("subtrair_decimal(decimal_0, decimal_1)", "subsd xmm0,xmm1"),
        ("multiplicar_decimal(decimal_0, decimal_1)", "mulsd xmm0,xmm1"),
        ("dividir_decimal(decimal_0, decimal_1)", "divsd xmm0,xmm1"),
        ("comparar_decimal(decimal_0, decimal_1)", "ucomisd xmm0,xmm1"),
        ("converter_inteiro_para_decimal(decimal_0, acumulador)", "cvtsi2sd xmm0,rax"),
        ("converter_decimal_para_inteiro(acumulador, decimal_0)", "cvttsd2si rax,xmm0"),
        ("carregar_decimal(decimal_0, [ponteiro_base - 8])", "movsd xmm0,QWORD PTR [rbp-0x8]"),
        ("guardar_decimal([base + contador * 8 + 16], decimal_1)", "movsd QWORD PTR [rbx+rcx*8+0x10],xmm1"),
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
        ("deslocar_esquerda(acumulador, 16)", "shl rax,0x10"),
        ("deslocar_esquerda(registo_geral_8_64, registo_contador_8)", "shl r8,cl"),
        ("deslocar_direita_lógico(acumulador, 4)", "shr rax,0x4"),
        ("deslocar_direita_aritmético(contador, 3)", "sar rcx,0x3"),
        ("rodar_esquerda(acumulador, 5)", "rol rax,0x5"),
        ("rodar_direita(registo_geral_9_64, 7)", "ror r9,0x7"),
        ("inverter_bits(acumulador)", "not rax"),
        ("encontrar_primeiro_bit(acumulador, contador)", "bsf rax,rcx"),
        ("encontrar_último_bit(registo_geral_8_64, registo_geral_9_64)", "bsr r8,r9"),
        ("alvo: saltar_se_acima(alvo)", "ja"),
        ("alvo: saltar_se_acima_ou_igual(alvo)", "jae"),
        ("alvo: saltar_se_abaixo(alvo)", "jb"),
        ("alvo: saltar_se_abaixo_ou_igual(alvo)", "jbe"),
        ("dividir_sem_sinal(acumulador, contador)", "div rcx"),
        ("carregar_octeto_sem_sinal(acumulador, [base])", "movzx rax,BYTE PTR [rbx]"),
        ("carregar_octeto_sem_sinal(acumulador, [ponteiro_base - 4])", "movzx rax,BYTE PTR [rbp-0x4]"),
        ("bits_para_decimal(decimal_0, acumulador)", "movq xmm0,rax"),
        ("decimal_para_bits(acumulador, decimal_0)", "movq rax,xmm0"),
    ]
    saidas = validar_lote_x86_64(casos, tabela_x86_64, tmp_path)
    assert len(saidas) == len(casos)
