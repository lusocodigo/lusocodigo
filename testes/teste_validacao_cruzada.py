"""Testes de validação cruzada contra GNU objdump (nativo ou via WSL Ubuntu)."""

from __future__ import annotations

from pathlib import Path

import pytest

from lusocodigo.empacotadores.executavel_linux import gravar_elf64_executavel
from lusocodigo.ferramentas.validacao_cruzada import (
    desmontar_binario_arquitetura,
    desmontar_binario_x86_64,
    desmontar_elf,
    objdump_arquitetura_disponivel,
    objdump_disponivel,
    validar_lote_x86_64,
)
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.nivel2 import compilar_ficheiro_nivel2
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo

_TEM_OBJDUMP, _ = objdump_disponivel()


@pytest.mark.validacao_cruzada
@pytest.mark.skipif(not _TEM_OBJDUMP, reason="GNU objdump não disponível neste ambiente")
def test_validacao_cruzada_objdump_binario_x86_64(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
    inicio:
        empilhar ponteiro_base
        mover_valor 20, acumulador
        mover_valor 3, contador
        multiplicar contador, acumulador
        dividir contador, acumulador
        decrementar contador
        comparar contador, 0
        saltar_se_diferente inicio
        desempilhar ponteiro_base
        retornar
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
        ("carregar_memória [base + contador * 8 + 16], acumulador", "mov rax,QWORD PTR [rbx+rcx*8+0x10]"),
        ("carregar_memória [registo_geral_9_64 + registo_geral_10_64 * 4], registo_geral_8_64", "mov r8,QWORD PTR [r9+r10*4]"),
        ("guardar_memória acumulador, [ponteiro_base + contador * 8 - 8]", "mov QWORD PTR [rbp+rcx*8-0x8],rax"),
        ("carregar_endereço_efetivo [base + contador * 4 + 32], acumulador", "lea rax,[rbx+rcx*4+0x20]"),
        ("mover_valor 42, registo_acumulador_32", "mov eax,0x2a"),
        ("mover_valor 42, registo_geral_8_32", "mov r8d,0x2a"),
        ("mover_registo registo_acumulador_8, registo_índice_origem_8", "mov sil,al"),
        ("mover_decimal decimal_1, decimal_0", "movsd xmm0,xmm1"),
        ("somar_decimal decimal_1, decimal_0", "addsd xmm0,xmm1"),
        ("somar_decimal registo_vetor_9_128, registo_vetor_8_128", "addsd xmm8,xmm9"),
        ("subtrair_decimal decimal_1, decimal_0", "subsd xmm0,xmm1"),
        ("multiplicar_decimal decimal_1, decimal_0", "mulsd xmm0,xmm1"),
        ("dividir_decimal decimal_1, decimal_0", "divsd xmm0,xmm1"),
        ("comparar_decimal decimal_0, decimal_1", "ucomisd xmm0,xmm1"),
        ("converter_inteiro_para_decimal acumulador, decimal_0", "cvtsi2sd xmm0,rax"),
        ("converter_decimal_para_inteiro decimal_0, acumulador", "cvttsd2si rax,xmm0"),
        ("carregar_decimal [ponteiro_base - 8], decimal_0", "movsd xmm0,QWORD PTR [rbp-0x8]"),
        ("guardar_decimal decimal_1, [base + contador * 8 + 16]", "movsd QWORD PTR [rbx+rcx*8+0x10],xmm1"),
    ]
    saidas = validar_lote_x86_64(casos, tabela_x86_64, tmp_path)
    assert len(saidas) == len(casos)


@pytest.mark.validacao_cruzada
@pytest.mark.parametrize(
    ("arquitetura", "codigo_luso", "esperado_mnemonica"),
    [
        ("arm64", "mover_valor 42, acumulador\nretornar\n", "ret"),
        ("riscv64", "mover_valor 42, acumulador\nretornar\n", "ret"),
        ("avr", "mover_valor 42, acumulador\nretornar\n", "ret"),
    ],
)
def test_validacao_cruzada_multi_arquitetura(
    tmp_path: Path,
    arquitetura: str,
    codigo_luso: str,
    esperado_mnemonica: str,
) -> None:
    disponivel, _ = objdump_arquitetura_disponivel(arquitetura)
    if not disponivel:
        pytest.skip(f"Desmontador externo não disponível para '{arquitetura}'.")
    tabela = carregar_tabela_arquivo(obter_diretorio_tabelas() / f"{arquitetura}.json")
    res = montar_codigo_fonte(codigo_luso, tabela)
    saida = desmontar_binario_arquitetura(res.codigo, arquitetura, tmp_path)
    assert esperado_mnemonica in saida.lower()


@pytest.mark.validacao_cruzada
@pytest.mark.skipif(not _TEM_OBJDUMP, reason="GNU objdump não disponível neste ambiente")
def test_validacao_cruzada_lote_fase2_bits_e_sem_sinal(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    casos = [
        ("deslocar_esquerda 16, acumulador", "shl rax,0x10"),
        ("deslocar_esquerda registo_contador_8, registo_geral_8_64", "shl r8,cl"),
        ("deslocar_direita_lógico 4, acumulador", "shr rax,0x4"),
        ("deslocar_direita_aritmético 3, contador", "sar rcx,0x3"),
        ("rodar_esquerda 5, acumulador", "rol rax,0x5"),
        ("rodar_direita 7, registo_geral_9_64", "ror r9,0x7"),
        ("inverter_bits acumulador", "not rax"),
        ("encontrar_primeiro_bit contador, acumulador", "bsf rax,rcx"),
        ("encontrar_último_bit registo_geral_9_64, registo_geral_8_64", "bsr r8,r9"),
        ("alvo: saltar_se_acima alvo", "ja"),
        ("alvo: saltar_se_acima_ou_igual alvo", "jae"),
        ("alvo: saltar_se_abaixo alvo", "jb"),
        ("alvo: saltar_se_abaixo_ou_igual alvo", "jbe"),
        ("dividir_sem_sinal contador, acumulador", "div rcx"),
        ("carregar_octeto_sem_sinal [base], acumulador", "movzx rax,BYTE PTR [rbx]"),
        ("carregar_octeto_sem_sinal [ponteiro_base - 4], acumulador", "movzx rax,BYTE PTR [rbp-0x4]"),
        ("bits_para_decimal acumulador, decimal_0", "movq xmm0,rax"),
        ("decimal_para_bits decimal_0, acumulador", "movq rax,xmm0"),
    ]
    saidas = validar_lote_x86_64(casos, tabela_x86_64, tmp_path)
    assert len(saidas) == len(casos)


@pytest.mark.validacao_cruzada
@pytest.mark.parametrize(
    ("arquitetura", "codigo_luso", "esperado_mnemonica"),
    [
        ("arm64", "mover_valor 42, acumulador\nretornar\n", "ret"),
        ("riscv64", "mover_valor 42, acumulador\nretornar\n", "ret"),
        ("avr", "mover_valor 42, acumulador\nretornar\n", "ret"),
    ],
)
def test_validacao_cruzada_multi_arquitetura(
    tmp_path: Path,
    arquitetura: str,
    codigo_luso: str,
    esperado_mnemonica: str,
) -> None:
    disponivel, _ = objdump_arquitetura_disponivel(arquitetura)
    if not disponivel:
        pytest.skip(f"Desmontador externo não disponível para '{arquitetura}'.")
    tabela = carregar_tabela_arquivo(obter_diretorio_tabelas() / f"{arquitetura}.json")
    res = montar_codigo_fonte(codigo_luso, tabela)
    saida = desmontar_binario_arquitetura(res.codigo, arquitetura, tmp_path)
    assert esperado_mnemonica in saida.lower()
