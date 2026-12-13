"""Testes TDD da Fase 1: tabelas modulares, SIB, sub-registos, DECIMAL e MONTADOR_INÍCIO."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from empacotadores.executavel_linux import empacotar_elf64_executavel
from empacotadores.executavel_windows import gravar_pe_executavel
from ferramentas.linha_comandos import executar_cli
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
                "acumulador": "registo_a_16",
                "base": "registo_a_16",
                "contador": "registo_a_16",
                "dados": "registo_a_16",
                "ponteiro_pilha": "registo_a_16",
                "ponteiro_base": "registo_a_16",
            },
            "especificos": {
                "registo_a_16": {"codigo_hardware": 0, "largura_bits": 16, "classe": "geral"},
            },
        },
        "instrucoes": {
            "nenhuma_operação": {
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
            "carregar_direto": {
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
            "nenhuma_operação": {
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
    res = montar_codigo_fonte("nenhuma_operação()\ncarregar_direto(acumulador, [0x2A])", tabela)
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
        ("carregar_memória(acumulador, [base + contador * 8 + 16])", "488B44CB10"),
        ("carregar_memória(registo_geral_8_64, [registo_geral_9_64 + registo_geral_10_64 * 4])", "4F8B0491"),
        ("guardar_memória([ponteiro_base + contador * 8 - 8], acumulador)", "488944CDF8"),
        ("carregar_endereço_efetivo(acumulador, [base + contador * 4 + 32])", "488D448B20"),
        ("mover_valor(registo_acumulador_32, 42)", "B82A000000"),
        ("mover_valor(registo_geral_8_32, 42)", "41B82A000000"),
        ("mover_registo(registo_índice_origem_8, registo_acumulador_8)", "4088C6"),
        ("mover_decimal(decimal_0, decimal_1)", "F20F10C1"),
        ("somar_decimal(decimal_0, decimal_1)", "F20F58C1"),
        ("somar_decimal(registo_vetor_8_128, registo_vetor_9_128)", "F2450F58C1"),
        ("subtrair_decimal(decimal_0, decimal_1)", "F20F5CC1"),
        ("multiplicar_decimal(decimal_0, decimal_1)", "F20F59C1"),
        ("dividir_decimal(decimal_0, decimal_1)", "F20F5EC1"),
        ("comparar_decimal(decimal_0, decimal_1)", "660F2EC1"),
        ("converter_inteiro_para_decimal(decimal_0, acumulador)", "F2480F2AC0"),
        ("converter_decimal_para_inteiro(acumulador, decimal_0)", "F2480F2CC0"),
        ("carregar_decimal(decimal_0, [ponteiro_base - 8])", "F20F1045F8"),
        ("guardar_decimal([base + contador * 8 + 16], decimal_1)", "F20F114CCB10"),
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
        montar_codigo_fonte("carregar_memória(acumulador, [base + ponteiro_pilha * 8])", tabela_x86_64)


@pytest.mark.binario
@pytest.mark.parametrize(
    ("codigo", "hex_esperado"),
    [
        ("carregar_memória(acumulador, [base + contador * 8])", "607A61F8"),
        ("guardar_memória([base + contador], acumulador)", "606A21F8"),
        ("mover_decimal(decimal_0, decimal_1)", "2040601E"),
        ("somar_decimal(decimal_0, decimal_1)", "0028611E"),
        ("subtrair_decimal(decimal_0, decimal_1)", "0038611E"),
        ("multiplicar_decimal(decimal_0, decimal_1)", "0008611E"),
        ("dividir_decimal(decimal_0, decimal_1)", "0018611E"),
        ("comparar_decimal(decimal_0, decimal_1)", "0020611E"),
        ("converter_inteiro_para_decimal(decimal_0, acumulador)", "0000629E"),
        ("converter_decimal_para_inteiro(acumulador, decimal_0)", "0000789E"),
        ("carregar_decimal(decimal_0, [base])", "600240FD"),
        ("guardar_decimal([ponteiro_base - 8], decimal_1)", "A1831FFC"),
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
    função principal() -> inteiro_64:
        inteiro_64 res = 0
        montador_início("x86_64"):
            mover_valor(registo_acumulador_32, 30)
            guardar_memória([ponteiro_base - 8], acumulador)
        montador_fim
        montador_início("arm64"):
            mover_valor(acumulador, 77)
            guardar_memória([ponteiro_base - 8], acumulador)
        montador_fim
        devolver res + 12
    """
    import textwrap
    codigo_limpo = textwrap.dedent(codigo_n2)

    assert detetar_nivel_codigo(codigo_limpo) == 2

    res_x64 = compilar_nivel2(codigo_limpo, tabela_x86_64)
    exe = gravar_pe_executavel(res_x64, tmp_path / "condicional.exe")
    assert exe.read_bytes()[:2] == b"MZ"
    if sys.platform == "win32":
        proc = subprocess.run([str(exe)], capture_output=True, timeout=10, check=False)
        assert proc.returncode == 42

    res_arm = compilar_nivel2(codigo_limpo, tabela_arm64)
    elf = empacotar_elf64_executavel(res_arm)
    assert elf[:4] == b"\x7fELF"


def test_nivel3_preserva_montador_inicio_condicional_e_ortografia() -> None:
    codigo_n3 = """função principal() -> inteiro_64:
    montador_início("x86_64"):
        mover_valor(acumulador, 1)
    montador_fim
    devolver 0
"""
    traduzido = traduzir_nivel3_para_nivel2(codigo_n3)
    assert 'montador_início("x86_64"):' in traduzido
    assert "montador_fim" in traduzido

    vocab = VocabularioLusoCodigo()
    erros = vocab.encontrar_erros_acentuacao(
        'função principal() -> inteiro_64:\n    montador_inicio("x86_64"):\n    montador_fim\n    devolver 0\n'
    )
    assert any(e.sugestao == "montador_início" for e in erros)

    with pytest.raises(ErroLexico, match="montador_início"):
        compilar_nivel2(
            'função principal() -> inteiro_64:\n    montador_inicio("x86_64"):\n    montador_fim\n    devolver 0\n',
            carregar_tabela_arquivo(Path(__file__).resolve().parent.parent / "tabelas_arquitetura" / "x86_64.json"),
        )


def test_cli_extensao_dinamica(tmp_path: Path) -> None:
    ext = tmp_path / "minha_ext.json"
    ext.write_text(
        json.dumps(
            {
                "extensao": {"identificador": "ext_cli_teste", "arquitetura_alvo": "x86_64"},
                "instrucoes": {
                    "nop_duplo": {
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
    fonte.write_text("nop_duplo()\nretornar()\n", encoding="utf-8")
    saida = tmp_path / "prog.bin"

    rc = executar_cli(
        ["compilar", str(fonte), "--alvo", "x86_64", "--formato", "bin", "--extensao", str(ext), "-o", str(saida)]
    )
    assert rc == 0
    assert saida.read_bytes().hex().upper() == "9090C3"
