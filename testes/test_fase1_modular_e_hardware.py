"""Testes TDD da Fase 1: tabelas modulares, SIB, sub-registos, DECIMAL e MONTADOR_INÍCIO."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from empacotadores.elf import empacotar_elf64_executavel
from empacotadores.pe import gravar_pe_executavel
from ferramentas.cli import executar_cli
from ferramentas.dicionario_ortografico import VocabularioLusoCodigo, detetar_nivel_codigo
from nucleo.erros import ErroCodificacao, ErroLexico, ErroTabelaArquitetura
from nucleo.montador import montar_codigo_fonte
from nucleo.nivel2 import compilar_nivel2
from nucleo.nivel3 import traduzir_nivel3_para_nivel2
from nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo


@pytest.mark.esquema
def test_tabelas_modulares_estende_extensoes_e_extras(tmp_path: Path) -> None:
    base = {
        "versao_esquema": "1.0.0",
        "metadados": {
            "identificador": "chip_teste",
            "nome_completo": "Chip Teste",
            "familia": "outra",
            "largura_palavra_bits": 16,
            "largura_endereco_bits": 16,
            "largura_instrucao_modo": "fixa",
            "largura_instrucao_minima_bytes": 2,
            "largura_instrucao_maxima_bytes": 2,
            "alinhamento_instrucao_bytes": 2,
            "alinhamento_pilha_bytes": 2,
            "unidade_enderecamento_codigo": "byte",
        },
        "ordem_bytes": {"dados": "little_endian", "instrucoes": "little_endian"},
        "registos": {
            "universais": {
                "ACUMULADOR": "REGISTO_A_16",
                "BASE": "REGISTO_A_16",
                "CONTADOR": "REGISTO_A_16",
                "DADOS": "REGISTO_A_16",
                "PONTEIRO_PILHA": "REGISTO_A_16",
                "PONTEIRO_BASE": "REGISTO_A_16",
            },
            "especificos": {
                "REGISTO_A_16": {"codigo_hardware": 0, "largura_bits": 16, "classe": "geral"},
            },
        },
        "instrucoes": {
            "NENHUMA_OPERAÇÃO": {
                "categoria": "sistema",
                "descricao": "NOP.",
                "variantes": [
                    {
                        "identificador": "nop",
                        "operandos": [],
                        "segmentos": [{"tipo": "constante_bytes", "bytes": ["00", "00"]}],
                    }
                ],
            }
        },
    }
    ext_extra = {
        "extensao": {"identificador": "extra_zp", "arquitetura_alvo": "chip_teste"},
        "instrucoes": {
            "CARREGAR_DIRETO": {
                "categoria": "memoria",
                "descricao": "Carrega de endereço direto.",
                "variantes": [
                    {
                        "identificador": "a_mem_dir",
                        "operandos": [
                            {"nome": "destino", "tipo": "registo", "largura_bits": 16},
                            {"nome": "mem", "tipo": "memoria_direta", "largura_bits": 8},
                        ],
                        "segmentos": [
                            {"tipo": "constante_bytes", "bytes": ["A5"]},
                            {"tipo": "inteiro", "operando": "mem", "propriedade_operando": "endereco", "largura_bytes": 1},
                        ],
                    }
                ],
            }
        },
    }
    derivada = {
        "estende": "base.json",
        "extensoes": ["extra.json"],
        "instrucoes": {
            "NENHUMA_OPERAÇÃO": {
                "mesclar_variantes": True,
                "posicao_variantes": "inicio",
                "substituir_variantes": True,
                "variantes": [
                    {
                        "identificador": "nop",
                        "operandos": [],
                        "segmentos": [{"tipo": "constante_bytes", "bytes": ["EA", "EA"]}],
                    }
                ],
            }
        },
    }
    p_base = tmp_path / "base.json"
    p_ext = tmp_path / "extra.json"
    p_der = tmp_path / "derivada.json"
    p_base.write_text(json.dumps(base), encoding="utf-8")
    p_ext.write_text(json.dumps(ext_extra), encoding="utf-8")
    p_der.write_text(json.dumps(derivada), encoding="utf-8")

    tabela = carregar_tabela_arquivo(p_der)
    assert tabela.extensoes_carregadas == ("extra_zp",)
    res = montar_codigo_fonte("NENHUMA_OPERAÇÃO()\nCARREGAR_DIRETO(ACUMULADOR, [0x2A])", tabela)
    assert res.codigo.hex().upper() == "EAEAA52A"


@pytest.mark.esquema
def test_tabelas_modulares_erros_ciclo_alvo_e_duplicado(tmp_path: Path) -> None:
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps({"estende": "b.json"}), encoding="utf-8")
    b.write_text(json.dumps({"estende": "a.json"}), encoding="utf-8")
    with pytest.raises(ErroTabelaArquitetura, match="Ciclo"):
        carregar_tabela_arquivo(a)

    ext_errada = tmp_path / "ext_arm.json"
    ext_errada.write_text(
        json.dumps({"extensao": {"identificador": "x", "arquitetura_alvo": "arm64"}}),
        encoding="utf-8",
    )
    raiz = Path(__file__).resolve().parent.parent / "tabelas_arquitetura" / "x86_64.json"
    with pytest.raises(ErroTabelaArquitetura, match="incompatível"):
        carregar_tabela_arquivo(raiz, extensoes_extras=[ext_errada])


@pytest.mark.binario
@pytest.mark.parametrize(
    ("codigo", "hex_esperado"),
    [
        ("CARREGAR_MEMÓRIA(ACUMULADOR, [BASE + CONTADOR * 8 + 16])", "488B44CB10"),
        ("CARREGAR_MEMÓRIA(REGISTO_R8_64, [REGISTO_R9_64 + REGISTO_R10_64 * 4])", "4F8B0491"),
        ("GUARDAR_MEMÓRIA([PONTEIRO_BASE + CONTADOR * 8 - 8], ACUMULADOR)", "488944CDF8"),
        ("CARREGAR_ENDEREÇO_EFETIVO(ACUMULADOR, [BASE + CONTADOR * 4 + 32])", "488D448B20"),
        ("MOVER_VALOR(REGISTO_EAX_32, 42)", "B82A000000"),
        ("MOVER_VALOR(REGISTO_R8D_32, 42)", "41B82A000000"),
        ("MOVER_REGISTO(REGISTO_SIL_8, REGISTO_AL_8)", "4088C6"),
        ("MOVER_DECIMAL(DECIMAL_0, DECIMAL_1)", "F20F10C1"),
        ("SOMAR_DECIMAL(DECIMAL_0, DECIMAL_1)", "F20F58C1"),
        ("SOMAR_DECIMAL(REGISTO_XMM8_128, REGISTO_XMM9_128)", "F2450F58C1"),
        ("SUBTRAIR_DECIMAL(DECIMAL_0, DECIMAL_1)", "F20F5CC1"),
        ("MULTIPLICAR_DECIMAL(DECIMAL_0, DECIMAL_1)", "F20F59C1"),
        ("DIVIDIR_DECIMAL(DECIMAL_0, DECIMAL_1)", "F20F5EC1"),
        ("COMPARAR_DECIMAL(DECIMAL_0, DECIMAL_1)", "660F2EC1"),
        ("CONVERTER_INTEIRO_PARA_DECIMAL(DECIMAL_0, ACUMULADOR)", "F2480F2AC0"),
        ("CONVERTER_DECIMAL_PARA_INTEIRO(ACUMULADOR, DECIMAL_0)", "F2480F2CC0"),
        ("CARREGAR_DECIMAL(DECIMAL_0, [PONTEIRO_BASE - 8])", "F20F1045F8"),
        ("GUARDAR_DECIMAL([BASE + CONTADOR * 8 + 16], DECIMAL_1)", "F20F114CCB10"),
    ],
)
def test_x86_64_extensoes_byte_a_byte(
    codigo: str,
    hex_esperado: str,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    res = montar_codigo_fonte(codigo, tabela_x86_64)
    assert res.codigo.hex().upper() == hex_esperado


@pytest.mark.binario
def test_x86_64_rejeita_rsp_como_indice_sib(tabela_x86_64: TabelaArquitetura) -> None:
    with pytest.raises(ErroCodificacao, match="Nenhuma variante compatível"):
        montar_codigo_fonte("CARREGAR_MEMÓRIA(ACUMULADOR, [BASE + PONTEIRO_PILHA * 8])", tabela_x86_64)


@pytest.mark.binario
@pytest.mark.parametrize(
    ("codigo", "hex_esperado"),
    [
        ("CARREGAR_MEMÓRIA(ACUMULADOR, [BASE + CONTADOR * 8])", "607A61F8"),
        ("GUARDAR_MEMÓRIA([BASE + CONTADOR], ACUMULADOR)", "606A21F8"),
        ("MOVER_DECIMAL(DECIMAL_0, DECIMAL_1)", "2040601E"),
        ("SOMAR_DECIMAL(DECIMAL_0, DECIMAL_1)", "0028611E"),
        ("SUBTRAIR_DECIMAL(DECIMAL_0, DECIMAL_1)", "0038611E"),
        ("MULTIPLICAR_DECIMAL(DECIMAL_0, DECIMAL_1)", "0008611E"),
        ("DIVIDIR_DECIMAL(DECIMAL_0, DECIMAL_1)", "0018611E"),
        ("COMPARAR_DECIMAL(DECIMAL_0, DECIMAL_1)", "0020611E"),
        ("CONVERTER_INTEIRO_PARA_DECIMAL(DECIMAL_0, ACUMULADOR)", "0000629E"),
        ("CONVERTER_DECIMAL_PARA_INTEIRO(ACUMULADOR, DECIMAL_0)", "0000789E"),
        ("CARREGAR_DECIMAL(DECIMAL_0, [BASE])", "600240FD"),
        ("GUARDAR_DECIMAL([PONTEIRO_BASE - 8], DECIMAL_1)", "A1831FFC"),
    ],
)
def test_arm64_extensoes_byte_a_byte(
    codigo: str,
    hex_esperado: str,
    tabela_arm64: TabelaArquitetura,
) -> None:
    res = montar_codigo_fonte(codigo, tabela_arm64)
    assert res.codigo.hex().upper() == hex_esperado


def test_montador_inicio_condicional_multi_arquitetura(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo_n2 = """
    FUNÇÃO principal() -> INTEIRO_64:
        INTEIRO_64 res = 0
        MONTADOR_INÍCIO("x86_64"):
            MOVER_VALOR(REGISTO_EAX_32, 30)
            GUARDAR_MEMÓRIA([PONTEIRO_BASE - 8], ACUMULADOR)
        MONTADOR_FIM
        MONTADOR_INÍCIO("arm64"):
            MOVER_VALOR(ACUMULADOR, 77)
            GUARDAR_MEMÓRIA([PONTEIRO_BASE - 8], ACUMULADOR)
        MONTADOR_FIM
        DEVOLVER res + 12
    """
    import textwrap
    codigo_limpo = textwrap.dedent(codigo_n2)

    assert detetar_nivel_codigo(codigo_limpo) == 2

    res_x64 = compilar_nivel2(codigo_limpo, tabela_x86_64)
    exe = gravar_pe_executavel(res_x64, tmp_path / "condicional.exe")
    proc = subprocess.run([str(exe)], capture_output=True, timeout=10, check=False)
    assert proc.returncode == 42

    res_arm = compilar_nivel2(codigo_limpo, tabela_arm64)
    elf = empacotar_elf64_executavel(res_arm)
    assert elf[:4] == b"\x7fELF"


def test_nivel3_preserva_montador_inicio_condicional_e_ortografia() -> None:
    codigo_n3 = """FUNÇÃO principal() -> INTEIRO_64:
    MONTADOR_INÍCIO("x86_64"):
        MOVER_VALOR(ACUMULADOR, 1)
    MONTADOR_FIM
    DEVOLVER 0
"""
    traduzido = traduzir_nivel3_para_nivel2(codigo_n3)
    assert 'MONTADOR_INÍCIO("x86_64"):' in traduzido
    assert "MONTADOR_FIM" in traduzido

    vocab = VocabularioLusoCodigo()
    erros = vocab.encontrar_erros_acentuacao(
        'FUNÇÃO principal() -> INTEIRO_64:\n    MONTADOR_INICIO("x86_64"):\n    MONTADOR_FIM\n    DEVOLVER 0\n'
    )
    assert any(e.sugestao == "MONTADOR_INÍCIO" for e in erros)

    with pytest.raises(ErroLexico, match="MONTADOR_INÍCIO"):
        compilar_nivel2(
            'FUNÇÃO principal() -> INTEIRO_64:\n    MONTADOR_INICIO("x86_64"):\n    MONTADOR_FIM\n    DEVOLVER 0\n',
            carregar_tabela_arquivo(Path(__file__).resolve().parent.parent / "tabelas_arquitetura" / "x86_64.json"),
        )


def test_cli_extensao_dinamica(tmp_path: Path) -> None:
    ext = tmp_path / "minha_ext.json"
    ext.write_text(
        json.dumps(
            {
                "extensao": {"identificador": "ext_cli_teste", "arquitetura_alvo": "x86_64"},
                "instrucoes": {
                    "NOP_DUPLO": {
                        "categoria": "sistema",
                        "descricao": "Dois NOPs.",
                        "variantes": [
                            {
                                "identificador": "nop2",
                                "operandos": [],
                                "segmentos": [{"tipo": "constante_bytes", "bytes": ["90", "90"]}],
                            }
                        ],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    fonte = tmp_path / "prog.luso"
    fonte.write_text("NOP_DUPLO()\nRETORNAR()\n", encoding="utf-8")
    saida = tmp_path / "prog.bin"

    rc = executar_cli(
        ["compilar", str(fonte), "--alvo", "x86_64", "--formato", "bin", "--extensao", str(ext), "-o", str(saida)]
    )
    assert rc == 0
    assert saida.read_bytes().hex().upper() == "9090C3"
