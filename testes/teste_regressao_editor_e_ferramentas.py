"""Testes de regressão do servidor de editor (LSP), raio-x, desmontador e empacotadores."""

from __future__ import annotations

from pathlib import Path
import struct

import pytest

from lusocodigo.empacotadores.binario_puro import empacotar_intel_hex
from lusocodigo.empacotadores.executavel_linux import empacotar_elf64_executavel
from lusocodigo.empacotadores.executavel_macos import empacotar_macho64_objeto
from lusocodigo.empacotadores.objeto_linux import empacotar_elf64_objeto
from lusocodigo.empacotadores.objeto_windows import empacotar_coff64_objeto
from lusocodigo.ferramentas import linha_comandos
from lusocodigo.ferramentas.raio_x import inspecionar_ascendente, inspecionar_descendente
from lusocodigo.ferramentas.servidor_editor import ServidorLSP
from lusocodigo.nucleo.convencao_chamada import inferir_abi_para_formato, validar_abi_resultado
from lusocodigo.nucleo.desmontador import DesmontadorBinario
from lusocodigo.nucleo.erros import ErroEmpacotamento
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas
from lusocodigo.nucleo.representacao_intermedia import RelocacaoObjeto, ResultadoBinario
from lusocodigo.nucleo.tabela import carregar_tabela_arquivo

_DIR_TABELAS = obter_diretorio_tabelas()


def test_desmontador_sib_rsp_r12_arm64_escala8_e_decimal_sse2(
    tabela_arm64: TabelaArquitetura,
) -> None:
    # SIB [RSP] / [R12] x86-64
    res_sib = montar_codigo_fonte(
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_generico\n"
        "carregar_memória registo_acumulador_64, [registo_ponteiro_pilha_64]\n"
        "carregar_memória registo_contador_64, [registo_geral_12_64]\n"
        "carregar_memória registo_acumulador_64, [registo_ponteiro_pilha_64 + 16]\n"
        "carregar_memória registo_contador_64, [registo_geral_12_64 - 8]\n"
    )
    desm_sib = DesmontadorBinario(res_sib.tabela).desmontar(res_sib.codigo)
    assert [(i.mnemonica, i.operandos_texto) for i in desm_sib] == [
        ("carregar_memória", "registo_acumulador_64, [registo_ponteiro_pilha_64]"),
        ("carregar_memória", "registo_contador_64, [registo_geral_12_64]"),
        ("carregar_memória", "registo_acumulador_64, [registo_ponteiro_pilha_64 + 16]"),
        ("carregar_memória", "registo_contador_64, [registo_geral_12_64 - 8]"),
    ]

    # ARM64 indexado escala 8
    res_arm_idx = montar_codigo_fonte(
        ".nível 1\n"
        ".arquitetura arm64\n"
        "carregar_memória [registo_geral_1_64 + registo_geral_2_64 * 8], registo_geral_0_64\n",
        tabela_arm64,
    )
    desm_arm = DesmontadorBinario(tabela_arm64).desmontar(res_arm_idx.codigo)
    assert len(desm_arm) == 1
    assert desm_arm[0].variante_id == "reg64_mem_indexada_escala8"
    assert desm_arm[0].operandos_texto == "registo_geral_0_64, [registo_geral_1_64 + registo_geral_2_64 * 8]"

    # decimal_64 sob x86_64_moderno
    res_dec = montar_codigo_fonte(
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_moderno\n"
        "somar_decimal registo_vetor_0_128, registo_vetor_1_128\n"
        "somar_decimal registo_vetor_8_128, registo_vetor_9_128\n"
    )
    desm_dec = DesmontadorBinario(res_dec.tabela).desmontar(res_dec.codigo)
    assert [(i.mnemonica, i.operandos_texto) for i in desm_dec] == [
        ("somar_decimal", "registo_vetor_0_128, registo_vetor_1_128"),
        ("somar_decimal", "registo_vetor_8_128, registo_vetor_9_128"),
    ]


def test_raio_x_nivel_03_modelo_camada_n1_e_lifting_com_etiquetas(
    tabela_x86_64: TabelaArquitetura,
) -> None:
    rel_03 = inspecionar_descendente(
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_moderno\n"
        "somar_vetor_256_32 registo_vetor_largo_0_256, registo_vetor_largo_1_256, registo_vetor_largo_2_256\n"
        "retornar\n",
        tabela_x86_64,
        nivel="0.3",
    )
    assert "Nível       : 0.3" in rel_03
    assert "0.3: somar_vetor_256_32" in rel_03

    rel_n1 = inspecionar_descendente(
        ".nível 1\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_generico\n"
        "somar_vetor_256_32 registo_vetor_largo_0_256, registo_vetor_largo_1_256, registo_vetor_largo_2_256\n"
        "retornar\n",
        tabela_x86_64,
    )
    assert "--- Camada Intermédia Nível 1 ---" in rel_n1

    res_salto = montar_codigo_fonte(
        ".nível 1\n.arquitetura x86_64\ninicio:\nmover_valor 1, acumulador\nsaltar inicio\n",
        tabela_x86_64,
    )
    rel_asc = inspecionar_ascendente(res_salto.codigo, tabela_x86_64)
    assert "--- Reconstrução Equivalente Nível 1 (0.1 -> 0.2 -> 0.3 -> 1) ---" in rel_asc
    assert "etq_0x0:" in rel_asc
    assert "mover_valor 1, acumulador" in rel_asc
    assert "saltar etq_0x0" in rel_asc


def test_lsp_resiliencia_ciclo_filtragem_diretivas_e_sem_duplicados() -> None:
    servidor = ServidorLSP()
    servidor.processar_mensagem({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

    # Resiliência sem crash a '.', '.modelo', '.nivel 0.3'
    for idx, texto in enumerate((".", ".modelo", ".nivel 0.3"), start=1):
        uri = f"file:///teste/parcial_{idx}.luso"
        res_open = servidor.processar_mensagem(
            {
                "jsonrpc": "2.0",
                "method": "textDocument/didOpen",
                "params": {"textDocument": {"uri": uri, "languageId": "lusocodigo", "version": 1, "text": texto}},
            }
        )
        assert res_open[0]["method"] == "textDocument/publishDiagnostics"
        res_comp = servidor.processar_mensagem(
            {
                "jsonrpc": "2.0",
                "id": 10 + idx,
                "method": "textDocument/completion",
                "params": {"textDocument": {"uri": uri}, "position": {"line": 0, "character": len(texto)}},
            }
        )
        assert isinstance(res_comp[0]["result"], list)

    # Filtragem em Nível 0.3: sem função/dicionário, com registos YMM/MM/V conforme arquitetura/modelo
    uri_03 = "file:///teste/n03_filtros.luso"
    servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": uri_03,
                    "languageId": "lusocodigo",
                    "version": 1,
                    "text": ".modelo x86_64_moderno\n.nível 0.3\norigem 0x100\npalavras 0x1234\nretornar\n",
                }
            },
        }
    )
    res_diags_03 = servidor.diagnosticos_por_uri[uri_03]
    assert not any(
        d.codigo in ("instrucao_ausente_modelo", "instrucao_desativada_modelo")
        for d in res_diags_03
    )

    servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didChange",
            "params": {
                "textDocument": {"uri": uri_03, "version": 2},
                "contentChanges": [{"text": ".modelo x86_64_moderno\n.nível 0.3\norigem 0x100\npalavras 0x1234\nregisto_"}],
            },
        }
    )

    comp_03 = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 20,
            "method": "textDocument/completion",
            "params": {"textDocument": {"uri": uri_03}, "position": {"line": 4, "character": 0}},
        }
    )
    labels_03 = {item["label"] for item in comp_03[0]["result"]}
    assert "função" not in labels_03
    assert "dicionário" not in labels_03
    assert "registo_vetor_largo_0_256" in labels_03

    # Registos MM em x86_64_classico e V em arm64_vetorial
    for modelo, reg_esp in (("x86_64_classico", "registo_multimédia_0_64"), ("arm64_vetorial", "registo_vetor_0_128")):
        uri_reg = f"file:///teste/{modelo}.luso"
        servidor.processar_mensagem(
            {
                "jsonrpc": "2.0",
                "method": "textDocument/didOpen",
                "params": {
                    "textDocument": {
                        "uri": uri_reg,
                        "languageId": "lusocodigo",
                        "version": 1,
                        "text": f".modelo {modelo}\n.nível 0.3\nregisto_",
                    }
                },
            }
        )
        comp_reg = servidor.processar_mensagem(
            {
                "jsonrpc": "2.0",
                "id": 30,
                "method": "textDocument/completion",
                "params": {"textDocument": {"uri": uri_reg}, "position": {"line": 2, "character": 8}},
            }
        )
        assert reg_esp in {item["label"] for item in comp_reg[0]["result"]}

    # Sem diagnósticos duplicados para a mesma linha/código/mensagem
    uri_dup = "file:///teste/dup.luso"
    res_dup = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": uri_dup,
                    "languageId": "lusocodigo",
                    "version": 1,
                    "text": "funcao principal() -> inteiro_64:\n    devolver 0\n",
                }
            },
        }
    )
    diags_dup = res_dup[0]["params"]["diagnostics"]
    chaves = [(d["range"]["start"]["line"], d["range"]["start"]["character"], d["code"], d["message"]) for d in diags_dup]
    assert len(chaves) == len(set(chaves))

    # Ciclo shutdown -> exit
    res_shut = servidor.processar_mensagem({"jsonrpc": "2.0", "id": 99, "method": "shutdown", "params": {}})
    assert res_shut == [{"jsonrpc": "2.0", "id": 99, "result": None}]
    assert servidor.aguardando_exit is True
    res_exit = servidor.processar_mensagem({"jsonrpc": "2.0", "method": "exit", "params": {}})
    assert res_exit == []
    assert servidor.encerrado is True


def test_abi_e_empacotadores_arm64_coff_macho_elf_e_intel_hex(
    diretorio_raiz: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    res_arm64 = montar_codigo_fonte("mover_valor 7, acumulador\nretornar\n", tabela_arm64)
    assert validar_abi_resultado(res_arm64, "aapcs64").identificador == "aapcs64"
    assert inferir_abi_para_formato("elf", "arm64").identificador == "aapcs64"

    # objeto_windows rejeita rel.tipo desconhecido
    res_rel_inv = ResultadoBinario(
        codigo=b"\x90",
        simbolos={"f": 0},
        tabela=tabela_x86_64,
        endereco_base=0,
        relocacoes=(RelocacaoObjeto(offset=0, simbolo="ext", tipo="reloc_invalida"),),
        simbolos_externos=("ext",),
    )
    with pytest.raises(ErroEmpacotamento, match=r"não suportado"):
        empacotar_coff64_objeto(res_rel_inv)

    # empacotar_macho64_objeto (MH_OBJECT = 1) e .rela.debug_line em objeto_linux
    res_x64 = montar_codigo_fonte("mover_valor 7, acumulador\nretornar\n", tabela_x86_64)
    macho_obj = empacotar_macho64_objeto(res_x64, simbolos_globais=["principal"])
    magic, _, _, filetype = struct.unpack_from("<IIII", macho_obj, 0)
    assert magic == 0xFEEDFACF
    assert filetype == 1  # MH_OBJECT

    elf_obj = empacotar_elf64_objeto(res_x64)
    assert b".rela.debug_line" in elf_obj

    # origem 0x0000 em mos6502 (cuja origem padrão é 0x8000) com usar_origem_padrao=False
    tabela_6502 = carregar_tabela_arquivo(obter_diretorio_tabelas() / "mos6502.json")
    res_6502 = montar_codigo_fonte("origem 0x0000\nmover_valor 0x42, registo_acumulador_8\n", tabela_6502)
    ihex = empacotar_intel_hex(res_6502, usar_origem_padrao=False)
    assert ihex.splitlines()[0].startswith(":02000000")


def test_regressao_onda_a_cli_macho_e_origem_explicita_mos6502(
    diretorio_raiz: Path,
    tabela_arm64: TabelaArquitetura,
) -> None:
    assert linha_comandos._resolver_alvo_so(tabela_arm64, "macho") == "macho"
    assert linha_comandos._resolver_alvo_so(tabela_arm64, "macho-obj") == "macho"

    tabela_6502 = carregar_tabela_arquivo(obter_diretorio_tabelas() / "mos6502.json")
    res_6502 = montar_codigo_fonte("origem 0x0000\nmover_valor 0x42, registo_acumulador_8\n", tabela_6502)
    assert res_6502.origem_explicita is True
    ihex = empacotar_intel_hex(res_6502)
    assert ihex.splitlines()[0].startswith(":02000000")
