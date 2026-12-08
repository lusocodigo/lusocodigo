"""Suíte de auditoria consolidada validando todas as correções de compilador, ISA, ferramentas, empacotadores e N2/N3."""

from __future__ import annotations

import importlib
import json
import re
import struct
from pathlib import Path
from typing import Any

import pytest

from empacotadores.abi import inferir_abi_para_formato, validar_abi_resultado
from empacotadores.binario_puro import empacotar_intel_hex
from empacotadores.elf import empacotar_elf64_executavel
from empacotadores.macho import empacotar_macho64_objeto
from empacotadores.objeto_coff import empacotar_coff64_objeto
from empacotadores.objeto_elf import empacotar_elf64_objeto
from ferramentas import cli
from ferramentas.lsp_servidor import ServidorLSP
from ferramentas.raio_x import inspecionar_ascendente, inspecionar_descendente
from nucleo.desmontador import DesmontadorBinario
from nucleo.erros import (
    ErroCodificacao,
    ErroEmpacotamento,
    ErroLexico,
    ErroTipo,
)
from nucleo.modelo_ir import RelocacaoObjeto, ResultadoBinario
from nucleo.montador import montar_codigo_fonte, resolver_perfil_cpu
from nucleo.nivel2 import ast_n2, compilar_nivel2
from nucleo.nivel2.sintatico_n2 import analisar_nivel2
from nucleo.nivel3 import ast_n3, compilar_nivel3, traduzir_nivel3_para_nivel2
from nucleo.nivel3.sintatico_n3 import analisar_nivel3
from nucleo.simulador import simular_codigo_nivel2, simular_codigo_nivel3
from nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo

_RAIZ = Path(__file__).resolve().parent.parent
_DIR_TABELAS = _RAIZ / "tabelas_arquitetura"
_DIR_PERFIS = _RAIZ / "perfis_cpu"

_TABELAS_BASE: tuple[str, ...] = ("x86_64", "arm64", "avr", "riscv64", "mos6502", "z80")
_TODOS_PERFIS: tuple[str, ...] = (
    "x86_64_generico",
    "x86_64_moderno",
    "x86_pentium4",
    "arm64_generico",
    "arm64_neon",
    "avr_generico",
    "riscv64_generico",
    "mos6502_generico",
    "z80_generico",
)


# ---------------------------------------------------------------------------
# Validador JSON Schema Draft 2020-12 (usa jsonschema se presente + núcleo puro)
# ---------------------------------------------------------------------------


def _resolver_ref_json(esquema_raiz: dict[str, Any], ref: str) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise AssertionError(f"Referência $ref externa não suportada: {ref}")
    atual: Any = esquema_raiz
    for parte in ref[2:].split("/"):
        atual = atual[parte]
    assert isinstance(atual, dict)
    return atual


def _tipo_json_compativel(valor: Any, tipo_esp: str) -> bool:
    if tipo_esp == "object":
        return isinstance(valor, dict)
    if tipo_esp == "array":
        return isinstance(valor, list)
    if tipo_esp == "string":
        return isinstance(valor, str)
    if tipo_esp == "integer":
        return isinstance(valor, int) and not isinstance(valor, bool)
    if tipo_esp == "number":
        return isinstance(valor, (int, float)) and not isinstance(valor, bool)
    if tipo_esp == "boolean":
        return isinstance(valor, bool)
    if tipo_esp == "null":
        return valor is None
    return True


def _validar_no_schema(
    instancia: Any,
    subesquema: dict[str, Any],
    raiz: dict[str, Any],
    caminho: str = "$",
) -> list[str]:
    erros: list[str] = []
    if "$ref" in subesquema:
        alvo = _resolver_ref_json(raiz, str(subesquema["$ref"]))
        erros.extend(_validar_no_schema(instancia, alvo, raiz, caminho))
        return erros

    if "oneOf" in subesquema:
        ramos_ok = 0
        for ramo in subesquema["oneOf"]:
            if not _validar_no_schema(instancia, ramo, raiz, caminho):
                ramos_ok += 1
        if ramos_ok != 1:
            erros.append(f"{caminho}: esperado exatamente 1 ramo oneOf válido (obtido {ramos_ok})")
        return erros

    if "anyOf" in subesquema:
        if not any(not _validar_no_schema(instancia, ramo, raiz, caminho) for ramo in subesquema["anyOf"]):
            erros.append(f"{caminho}: nenhum ramo anyOf satisfeito")
        return erros

    if "type" in subesquema:
        tipos = subesquema["type"]
        lista_tipos = tipos if isinstance(tipos, list) else [tipos]
        if not any(_tipo_json_compativel(instancia, t) for t in lista_tipos):
            erros.append(f"{caminho}: tipo inválido (esperado {lista_tipos}, obtido {type(instancia).__name__})")
            return erros

    if "enum" in subesquema and instancia not in subesquema["enum"]:
        erros.append(f"{caminho}: valor {instancia!r} fora do enum {subesquema['enum']}")

    if isinstance(instancia, str):
        if "minLength" in subesquema and len(instancia) < int(subesquema["minLength"]):
            erros.append(f"{caminho}: string menor que minLength={subesquema['minLength']}")
        if "pattern" in subesquema and re.search(subesquema["pattern"], instancia) is None:
            erros.append(f"{caminho}: string {instancia!r} não casa com pattern {subesquema['pattern']!r}")

    if isinstance(instancia, (int, float)) and not isinstance(instancia, bool):
        if "minimum" in subesquema and instancia < subesquema["minimum"]:
            erros.append(f"{caminho}: {instancia} < minimum {subesquema['minimum']}")
        if "maximum" in subesquema and instancia > subesquema["maximum"]:
            erros.append(f"{caminho}: {instancia} > maximum {subesquema['maximum']}")

    if isinstance(instancia, list):
        if "minItems" in subesquema and len(instancia) < int(subesquema["minItems"]):
            erros.append(f"{caminho}: lista menor que minItems={subesquema['minItems']}")
        if "items" in subesquema and isinstance(subesquema["items"], dict):
            for idx, elem in enumerate(instancia):
                erros.extend(_validar_no_schema(elem, subesquema["items"], raiz, f"{caminho}[{idx}]"))

    if isinstance(instancia, dict):
        for req in subesquema.get("required", []):
            if req not in instancia:
                erros.append(f"{caminho}: chave obrigatória ausente '{req}'")
        props = subesquema.get("properties", {})
        pat_props = subesquema.get("patternProperties", {})
        add_props = subesquema.get("additionalProperties", True)
        for chave, valor in instancia.items():
            if chave in props:
                erros.extend(_validar_no_schema(valor, props[chave], raiz, f"{caminho}.{chave}"))
                continue
            casou_pat = False
            for padrao, regra_pat in pat_props.items():
                if re.search(padrao, chave) is not None:
                    casou_pat = True
                    erros.extend(_validar_no_schema(valor, regra_pat, raiz, f"{caminho}.{chave}"))
            if casou_pat:
                continue
            if add_props is False:
                erros.append(f"{caminho}: propriedade adicional não permitida '{chave}'")
            elif isinstance(add_props, dict):
                erros.extend(_validar_no_schema(valor, add_props, raiz, f"{caminho}.{chave}"))

    return erros


def _validar_json_com_schema(
    instancia: Any,
    esquema: dict[str, Any],
    contexto: str,
    raiz: dict[str, Any] | None = None,
) -> None:
    raiz_efetiva = raiz or esquema
    if raiz is None:
        try:
            jsonschema_mod = importlib.import_module("jsonschema")
            jsonschema_mod.validate(instance=instancia, schema=esquema)
        except ModuleNotFoundError:
            pass
    erros = _validar_no_schema(instancia, esquema, raiz_efetiva)
    assert not erros, f"Falha na validação JSON Schema ({contexto}): " + "; ".join(erros[:10])


# ---------------------------------------------------------------------------
# 1. AVX2 VEX (YMM0..YMM15) e desmontagem 3/3
# ---------------------------------------------------------------------------


def test_avx2_vex_ymm0_a_ymm15_e_desmontagem_3_de_3() -> None:
    fonte = (
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_moderno\n"
        "MOVER_VETOR_256 REGISTO_YMM0_256, REGISTO_YMM1_256\n"
        "SOMAR_VETOR_256_32 REGISTO_YMM0_256, REGISTO_YMM1_256, REGISTO_YMM2_256\n"
        "SOMAR_VETOR_256_32 REGISTO_YMM8_256, REGISTO_YMM9_256, REGISTO_YMM10_256\n"
        "OU_EXCLUSIVO_VETOR_256 REGISTO_YMM8_256, REGISTO_YMM9_256, REGISTO_YMM10_256\n"
        "SOMAR_VETOR_256_32 REGISTO_YMM15_256, REGISTO_YMM14_256, REGISTO_YMM13_256\n"
    )
    res = montar_codigo_fonte(fonte)
    assert res.codigo.hex().upper().startswith("C4E17D6FC1C4E175FEC2C44135FEC2C44135EFC2")

    desm = DesmontadorBinario(res.tabela).desmontar(res.codigo)
    assert [(i.mnemonica, i.operandos_texto) for i in desm] == [
        ("MOVER_VETOR_256", "REGISTO_YMM0_256, REGISTO_YMM1_256"),
        ("SOMAR_VETOR_256_32", "REGISTO_YMM0_256, REGISTO_YMM1_256, REGISTO_YMM2_256"),
        ("SOMAR_VETOR_256_32", "REGISTO_YMM8_256, REGISTO_YMM9_256, REGISTO_YMM10_256"),
        ("OU_EXCLUSIVO_VETOR_256", "REGISTO_YMM8_256, REGISTO_YMM9_256, REGISTO_YMM10_256"),
        ("SOMAR_VETOR_256_32", "REGISTO_YMM15_256, REGISTO_YMM14_256, REGISTO_YMM13_256"),
    ]


# ---------------------------------------------------------------------------
# 2. SOMAR_DECIMAL + SOMAR_VETOR_128_32 em x86_pentium4 e x86_64_moderno
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("modelo", ["x86_pentium4", "x86_64_moderno"])
def test_somar_decimal_e_somar_vetor_128_32_em_pentium4_e_moderno(modelo: str) -> None:
    fonte = (
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        f".modelo {modelo}\n"
        "SOMAR_DECIMAL REGISTO_XMM0_128, REGISTO_XMM1_128\n"
        "SOMAR_VETOR_128_32 REGISTO_XMM2_128, REGISTO_XMM3_128\n"
        "RETORNAR\n"
    )
    res = montar_codigo_fonte(fonte)
    assert res.codigo.hex().upper() == "F20F58C1660FFED3C3"


# ---------------------------------------------------------------------------
# 3. Rejeição de registos incompatíveis (MM0 em GPR x86_64, AF_16 em Z80)
# ---------------------------------------------------------------------------


def test_rejeicao_registos_incompativeis_mm0_x86_64_e_af16_z80() -> None:
    fonte_mm0 = (
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_pentium4\n"
        "SOMAR REGISTO_RAX_64, REGISTO_MM0_64\n"
    )
    with pytest.raises(ErroCodificacao):
        montar_codigo_fonte(fonte_mm0)

    for inst in (
        "MOVER_VALOR REGISTO_AF_16, 0x1234",
        "INCREMENTAR REGISTO_AF_16",
        "DECREMENTAR REGISTO_AF_16",
    ):
        fonte_z80 = f".nível 0.3\n.arquitetura z80\n.modelo z80_generico\n{inst}\n"
        with pytest.raises(ErroCodificacao):
            montar_codigo_fonte(fonte_z80)


# ---------------------------------------------------------------------------
# 4. Validação JSON Schema de tabelas base, sub-módulos e 9 perfis CPU
# ---------------------------------------------------------------------------


def test_validacao_json_schema_tabelas_base_submodulos_e_todos_9_perfis(
    esquema_tabela: dict[str, Any],
) -> None:
    # 6 tabelas base
    for nome_arq in _TABELAS_BASE:
        caminho = _DIR_TABELAS / f"{nome_arq}.json"
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        _validar_json_com_schema(dados, esquema_tabela, f"tabela base {nome_arq}")
        tabela = carregar_tabela_arquivo(caminho)
        assert tabela.metadados.identificador == nome_arq

    # Todos os sub-módulos JSON em subpastas de tabelas_arquitetura/
    submodulos = sorted(_DIR_TABELAS.glob("*/*.json"))
    assert len(submodulos) >= 15
    props_tabela = esquema_tabela["properties"]
    for sub in submodulos:
        frag = json.loads(sub.read_text(encoding="utf-8"))
        assert "extensao" in frag, f"Sub-módulo {sub} deve declarar bloco 'extensao'"
        _validar_json_com_schema(
            frag["extensao"],
            props_tabela["extensao"],
            f"{sub.name}.extensao",
            raiz=esquema_tabela,
        )
        if "registos" in frag:
            if "especificos" in frag["registos"]:
                _validar_json_com_schema(
                    frag["registos"]["especificos"],
                    props_tabela["registos"]["properties"]["especificos"],
                    f"{sub.name}.registos.especificos",
                    raiz=esquema_tabela,
                )
        if "instrucoes" in frag:
            # Campos opcionais de mesclagem (mesclar_variantes, etc.) antes de validar contra instrucoes
            insts_limpas: dict[str, Any] = {}
            for mnem, definicao in frag["instrucoes"].items():
                copia = {
                    k: v
                    for k, v in definicao.items()
                    if k not in {"mesclar_variantes", "posicao_variantes", "substituir_variantes"}
                }
                if "categoria" in copia and "descricao" in copia:
                    insts_limpas[mnem] = copia
                else:
                    # Sub-módulo que mescla variantes em instrução existente da base
                    for idx_v, var in enumerate(copia.get("variantes", [])):
                        erros_v = _validar_no_schema(
                            var,
                            {"$ref": "#/$defs/variante_instrucao"},
                            esquema_tabela,
                            f"{sub.name}.{mnem}.variantes[{idx_v}]",
                        )
                        assert not erros_v, "; ".join(erros_v)
            if insts_limpas:
                _validar_json_com_schema(
                    insts_limpas,
                    props_tabela["instrucoes"],
                    f"{sub.name}.instrucoes",
                    raiz=esquema_tabela,
                )

    # Todos os 9 perfis em perfis_cpu/
    esquema_perfil = json.loads((_DIR_PERFIS / "esquema_perfil.json").read_text(encoding="utf-8"))
    arquivos_perfis = sorted(p.stem for p in _DIR_PERFIS.glob("*.json") if p.name != "esquema_perfil.json")
    assert set(arquivos_perfis) == set(_TODOS_PERFIS)
    for nome_perfil in _TODOS_PERFIS:
        dados_p = json.loads((_DIR_PERFIS / f"{nome_perfil}.json").read_text(encoding="utf-8"))
        _validar_json_com_schema(dados_p, esquema_perfil, f"perfil {nome_perfil}")
        perfil_res = resolver_perfil_cpu(nome_perfil)
        assert perfil_res.modelo == nome_perfil


# ---------------------------------------------------------------------------
# 5. Rigor Nível 0.3 e funcionamento de .nível 0.1 / .nível 0.2
# ---------------------------------------------------------------------------


def test_rigor_nivel_03_e_niveis_01_02() -> None:
    # CARREGAR_MEMÓRIA aceite no arm64_generico em Nível 0.3
    res_arm = montar_codigo_fonte(
        ".nível 0.3\n"
        ".arquitetura arm64\n"
        ".modelo arm64_generico\n"
        "CARREGAR_MEMÓRIA REGISTO_X0_64, [REGISTO_X1_64]\n"
        "RETORNAR\n"
    )
    assert len(res_arm.codigo) == 8

    # DIVIDIR / RESTO_DIVISÃO / DIVIDIR_SEM_SINAL rejeitados no Nível 0.3 e aceites no Nível 1
    for mnem in ("DIVIDIR", "RESTO_DIVISÃO", "DIVIDIR_SEM_SINAL"):
        with pytest.raises(ErroCodificacao, match=r"Nível 0\.3"):
            montar_codigo_fonte(
                f".nível 0.3\n.arquitetura x86_64\n.modelo x86_64_generico\n{mnem} REGISTO_RAX_64, REGISTO_RCX_64\n"
            )
        res_n1 = montar_codigo_fonte(
            f".nível 1\n.arquitetura x86_64\n.modelo x86_64_generico\n{mnem} REGISTO_RAX_64, REGISTO_RCX_64\n"
        )
        assert len(res_n1.codigo) > 0

    # Registos universais (ACUMULADOR) rejeitados no Nível 0.3
    with pytest.raises(ErroCodificacao, match=r"Registo universal abstrato 'ACUMULADOR'"):
        montar_codigo_fonte(
            ".nível 0.3\n.arquitetura x86_64\n.modelo x86_64_generico\nMOVER_VALOR ACUMULADOR, 1\n"
        )

    # .nível 0.1 (bits) e .nível 0.2 (hexadecimal) funcionais
    res_01 = montar_codigo_fonte(".nível 0.1\n10010000 11000011\n")
    assert res_01.codigo == b"\x90\xc3"

    res_02 = montar_codigo_fonte(".nível 0.2\n48 C7 C0 2A 00 00 00 C3\n")
    assert res_02.codigo == bytes.fromhex("48C7C02A000000C3")


# ---------------------------------------------------------------------------
# 6. Desmontador: SIB [RSP]/[R12], ARM64 indexado escala 8, decimal_sse2
# ---------------------------------------------------------------------------


def test_desmontador_sib_rsp_r12_arm64_escala8_e_decimal_sse2(
    tabela_arm64: TabelaArquitetura,
) -> None:
    # SIB [RSP] / [R12] x86-64
    res_sib = montar_codigo_fonte(
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_generico\n"
        "CARREGAR_MEMÓRIA REGISTO_RAX_64, [REGISTO_RSP_64]\n"
        "CARREGAR_MEMÓRIA REGISTO_RCX_64, [REGISTO_R12_64]\n"
        "CARREGAR_MEMÓRIA REGISTO_RAX_64, [REGISTO_RSP_64 + 16]\n"
        "CARREGAR_MEMÓRIA REGISTO_RCX_64, [REGISTO_R12_64 - 8]\n"
    )
    desm_sib = DesmontadorBinario(res_sib.tabela).desmontar(res_sib.codigo)
    assert [(i.mnemonica, i.operandos_texto) for i in desm_sib] == [
        ("CARREGAR_MEMÓRIA", "REGISTO_RAX_64, [REGISTO_RSP_64]"),
        ("CARREGAR_MEMÓRIA", "REGISTO_RCX_64, [REGISTO_R12_64]"),
        ("CARREGAR_MEMÓRIA", "REGISTO_RAX_64, [REGISTO_RSP_64 + 16]"),
        ("CARREGAR_MEMÓRIA", "REGISTO_RCX_64, [REGISTO_R12_64 - 8]"),
    ]

    # ARM64 indexado escala 8
    res_arm_idx = montar_codigo_fonte(
        ".nível 1\n"
        ".arquitetura arm64\n"
        "CARREGAR_MEMÓRIA REGISTO_X0_64, [REGISTO_X1_64 + REGISTO_X2_64 * 8]\n",
        tabela_arm64,
    )
    desm_arm = DesmontadorBinario(tabela_arm64).desmontar(res_arm_idx.codigo)
    assert len(desm_arm) == 1
    assert desm_arm[0].variante_id == "reg64_mem_indexada_escala8"
    assert desm_arm[0].operandos_texto == "REGISTO_X0_64, [REGISTO_X1_64 + REGISTO_X2_64 * 8]"

    # decimal_sse2 sob x86_64_moderno
    res_dec = montar_codigo_fonte(
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_moderno\n"
        "SOMAR_DECIMAL REGISTO_XMM0_128, REGISTO_XMM1_128\n"
        "SOMAR_DECIMAL REGISTO_XMM8_128, REGISTO_XMM9_128\n"
    )
    desm_dec = DesmontadorBinario(res_dec.tabela).desmontar(res_dec.codigo)
    assert [(i.mnemonica, i.operandos_texto) for i in desm_dec] == [
        ("SOMAR_DECIMAL", "REGISTO_XMM0_128, REGISTO_XMM1_128"),
        ("SOMAR_DECIMAL", "REGISTO_XMM8_128, REGISTO_XMM9_128"),
    ]


# ---------------------------------------------------------------------------
# 7. Raio-X: nivel="0.3", .modelo no desmontador, camada Nível 1, lifting 0.3->1
# ---------------------------------------------------------------------------


def test_raio_x_nivel_03_modelo_camada_n1_e_lifting_com_etiquetas(
    tabela_x86_64: TabelaArquitetura,
) -> None:
    rel_03 = inspecionar_descendente(
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_moderno\n"
        "SOMAR_VETOR_256_32 REGISTO_YMM0_256, REGISTO_YMM1_256, REGISTO_YMM2_256\n"
        "RETORNAR\n",
        tabela_x86_64,
        nivel="0.3",
    )
    assert "Nível       : 0.3" in rel_03
    assert "0.3: SOMAR_VETOR_256_32" in rel_03

    rel_n1 = inspecionar_descendente(
        ".nível 1\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_generico\n"
        "SOMAR_VETOR_256_32 REGISTO_YMM0_256, REGISTO_YMM1_256, REGISTO_YMM2_256\n"
        "RETORNAR\n",
        tabela_x86_64,
    )
    assert "--- Camada Intermédia Nível 1 ---" in rel_n1

    res_salto = montar_codigo_fonte(
        ".nível 1\n.arquitetura x86_64\ninicio:\nMOVER_VALOR ACUMULADOR, 1\nSALTAR inicio\n",
        tabela_x86_64,
    )
    rel_asc = inspecionar_ascendente(res_salto.codigo, tabela_x86_64)
    assert "--- Reconstrução Equivalente Nível 1 (0.1 -> 0.2 -> 0.3 -> 1) ---" in rel_asc
    assert "etq_0x0:" in rel_asc
    assert "MOVER_VALOR(ACUMULADOR, 1)" in rel_asc
    assert "SALTAR(etq_0x0)" in rel_asc


# ---------------------------------------------------------------------------
# 8. LSP: resiliência, shutdown->exit, filtragem 0.3, YMM/MM/V, ORIGEM/PALAVRAS, sem duplicados
# ---------------------------------------------------------------------------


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

    # Filtragem em Nível 0.3: sem FUNÇÃO/DICIONÁRIO, com registos YMM/MM/V conforme arquitetura/modelo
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
                    "text": ".modelo x86_64_moderno\n.nível 0.3\nORIGEM 0x100\nPALAVRAS 0x1234\nRETORNAR\n",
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
                "contentChanges": [{"text": ".modelo x86_64_moderno\n.nível 0.3\nORIGEM 0x100\nPALAVRAS 0x1234\nREGISTO_"}],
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
    assert "FUNÇÃO" not in labels_03
    assert "DICIONÁRIO" not in labels_03
    assert "REGISTO_YMM0_256" in labels_03

    # Registos MM em pentium4 e V em arm64_neon
    for modelo, reg_esp in (("x86_pentium4", "REGISTO_MM0_64"), ("arm64_neon", "REGISTO_V0_128")):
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
                        "text": f".modelo {modelo}\n.nível 0.3\nREGISTO_",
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
                    "text": "FUNCAO principal() -> INTEIRO_64:\n    DEVOLVER 0\n",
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


# ---------------------------------------------------------------------------
# 9. ABI / Empacotadores
# ---------------------------------------------------------------------------


def test_abi_e_empacotadores_arm64_coff_macho_elf_e_intel_hex(
    diretorio_raiz: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    res_arm64 = montar_codigo_fonte("MOVER_VALOR ACUMULADOR, 7\nRETORNAR\n", tabela_arm64)
    assert validar_abi_resultado(res_arm64, "aapcs64").identificador == "aapcs64"
    assert inferir_abi_para_formato("elf", "arm64").identificador == "aapcs64"

    # objeto_coff rejeita rel.tipo desconhecido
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

    # empacotar_macho64_objeto (MH_OBJECT = 1) e .rela.debug_line em objeto_elf
    res_x64 = montar_codigo_fonte("MOVER_VALOR ACUMULADOR, 7\nRETORNAR\n", tabela_x86_64)
    macho_obj = empacotar_macho64_objeto(res_x64, simbolos_globais=["principal"])
    magic, _, _, filetype = struct.unpack_from("<IIII", macho_obj, 0)
    assert magic == 0xFEEDFACF
    assert filetype == 1  # MH_OBJECT

    elf_obj = empacotar_elf64_objeto(res_x64)
    assert b".rela.debug_line" in elf_obj

    # ORIGEM 0x0000 em mos6502 (cuja origem padrão é 0x8000) com usar_origem_padrao=False
    tabela_6502 = carregar_tabela_arquivo(diretorio_raiz / "tabelas_arquitetura" / "mos6502.json")
    res_6502 = montar_codigo_fonte("ORIGEM 0x0000\nMOVER_VALOR REGISTO_A_8, 0x42\n", tabela_6502)
    ihex = empacotar_intel_hex(res_6502, usar_origem_padrao=False)
    assert ihex.splitlines()[0].startswith(":02000000")


# ---------------------------------------------------------------------------
# 10. N2 / N3: shadowing, PARA_CADA BOOLEANO, a.b.c, PONTEIRO, FRACO==0, 1e2, ';', macho, DECIMAL ABI C
# ---------------------------------------------------------------------------


def test_nivel2_e_nivel3_correcoes_completas(
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    # SE VERDADEIRO: com shadowing (N2 e N3)
    src_shadow_n2 = (
        "FUNÇÃO principal() -> INTEIRO_64:\n"
        "    INTEIRO_64 x = 10\n"
        "    SE VERDADEIRO:\n"
        "        INTEIRO_64 x = 20\n"
        "        DEVOLVER x\n"
        "    DEVOLVER x\n"
    )
    assert len(compilar_nivel2(src_shadow_n2, tabela_x86_64).codigo) > 0

    src_shadow_n3 = (
        "FUNÇÃO principal() -> INTEIRO_64:\n"
        "    INTEIRO_64 x = 10\n"
        "    SE VERDADEIRO:\n"
        "        INTEIRO_64 x = 20\n"
        "        DEVOLVER x\n"
        "    DEVOLVER x\n"
    )
    assert len(compilar_nivel3(src_shadow_n3, tabela_x86_64).codigo) > 0

    # PARA_CADA BOOLEANO rejeitado (N2 e N3)
    src_para_bool_n2 = (
        "FUNÇÃO principal() -> INTEIRO_64:\n"
        "    PARA_CADA BOOLEANO b EM 0..1:\n"
        "        DEVOLVER 1\n"
        "    DEVOLVER 0\n"
    )
    with pytest.raises(ErroTipo, match=r"BOOLEANO"):
        compilar_nivel2(src_para_bool_n2, tabela_x86_64)

    src_para_bool_n3 = (
        "FUNÇÃO principal() -> INTEIRO_64:\n"
        "    PARA_CADA BOOLEANO b EM 0..1:\n"
        "        DEVOLVER 1\n"
        "    DEVOLVER 0\n"
    )
    with pytest.raises(ErroTipo, match=r"BOOLEANO"):
        compilar_nivel3(src_para_bool_n3, tabela_x86_64)

    # a.b.c + campo PONTEIRO em ESTRUTURA + FRACO == 0 + notação científica 1e2 + alvo_so="macho" + DECIMAL ABI C
    src_n3_completo = (
        "; Comentário com ponto e vírgula preservado;\n"
        "ESTRUTURA Folha:\n"
        "    INTEIRO_64 valor\n"
        "    PONTEIRO bruto\n\n"
        "ESTRUTURA Ramo:\n"
        "    Folha c\n"
        "    FRACO Ramo pai\n\n"
        "ESTRUTURA Raiz:\n"
        "    Ramo b\n\n"
        "EXTERNO FUNÇÃO calc_c(DECIMAL x, DECIMAL y) -> DECIMAL\n\n"
        "FUNÇÃO dobrar_dec(DECIMAL v) -> DECIMAL:\n"
        "    DEVOLVER v + v\n\n"
        "FUNÇÃO principal() -> INTEIRO_64:\n"
        "    Folha f = Folha(42, 0)\n"
        "    Ramo r = Ramo(f, 0)\n"
        "    Raiz a = Raiz(r)\n"
        "    DECIMAL d1 = 1e2\n"
        "    DECIMAL d2 = dobrar_dec(d1)\n"
        '    escrever_linha("macho")\n'
        "    SE r.pai == 0 E d2 > 100.0:\n"
        "        DEVOLVER a.b.c.valor\n"
        "    DEVOLVER 0\n"
    )
    n2_macho = traduzir_nivel3_para_nivel2(src_n3_completo, alvo_so="macho")
    assert "__escrever_stdout_macho" in n2_macho
    res_n3_macho = compilar_nivel3(src_n3_completo, tabela_x86_64, alvo_so="macho")
    assert len(res_n3_macho.codigo) > 0
    res_n3_arm = compilar_nivel3(src_n3_completo, tabela_arm64, alvo_so="linux_arm64")
    assert len(res_n3_arm.codigo) > 0

    # Delimitador ';' estilo C rejeitado sem quebrar '; comentário'
    src_semi_c = (
        "; Comentário inicial válido;\n"
        "FUNÇÃO principal() -> INTEIRO_64:\n"
        "    DEVOLVER 0;\n"
    )
    with pytest.raises(ErroLexico, match=r"Delimitador ';'"):
        compilar_nivel3(src_semi_c, tabela_x86_64)

    # DECIMAL ABI C em N2 (definição e chamada com argumento DECIMAL em XMM0 / D0)
    src_dec_abi_n2 = (
        "EXTERNO FUNÇÃO ext_dec(DECIMAL a, DECIMAL b) -> DECIMAL\n"
        "FUNÇÃO minha_dec(DECIMAL x, DECIMAL y) -> DECIMAL:\n"
        "    DEVOLVER ext_dec(x, y)\n"
        "FUNÇÃO principal() -> INTEIRO_64:\n"
        "    DECIMAL r = minha_dec(1.5, 2.5)\n"
        "    DEVOLVER para_inteiro(r)\n"
    )
    rel_dec_x64 = inspecionar_descendente(src_dec_abi_n2, tabela_x86_64, nivel="2", alvo_so="linux_x86_64")
    assert "BITS_PARA_DECIMAL(REGISTO_XMM0_128, REGISTO_RAX_64)" in rel_dec_x64
    assert "DECIMAL_PARA_BITS(REGISTO_RAX_64, REGISTO_XMM0_128)" in rel_dec_x64
    assert len(compilar_nivel2(src_dec_abi_n2, tabela_x86_64, alvo_so="linux_x86_64").codigo) > 0
    assert len(compilar_nivel2(src_dec_abi_n2, tabela_arm64, alvo_so="linux_arm64").codigo) > 0


# ---------------------------------------------------------------------------
# 11. Regressão Onda A: CLI macho, ORIGEM 0x0000, -(-2^63), N3 encadeado, RV64
# ---------------------------------------------------------------------------


def test_regressao_onda_a_cli_macho_e_origem_explicita_mos6502(
    diretorio_raiz: Path,
    tabela_arm64: TabelaArquitetura,
) -> None:
    assert cli._resolver_alvo_so(tabela_arm64, "macho") == "macho"
    assert cli._resolver_alvo_so(tabela_arm64, "macho-obj") == "macho"

    tabela_6502 = carregar_tabela_arquivo(diretorio_raiz / "tabelas_arquitetura" / "mos6502.json")
    res_6502 = montar_codigo_fonte("ORIGEM 0x0000\nMOVER_VALOR REGISTO_A_8, 0x42\n", tabela_6502)
    assert res_6502.origem_explicita is True
    ihex = empacotar_intel_hex(res_6502)
    assert ihex.splitlines()[0].startswith(":02000000")


def test_regressao_onda_a_negacao_min_int64_ast_n2_e_n3() -> None:
    src = (
        "FUNÇÃO principal() -> INTEIRO_64:\n"
        "    DEVOLVER -(-9223372036854775808)\n"
    )

    prog_n2 = analisar_nivel2(src)
    inst_n2 = prog_n2.funcoes[0].corpo[0]
    assert isinstance(inst_n2, ast_n2.InstrucaoDevolver)
    assert isinstance(inst_n2.valor, ast_n2.ExpressaoUnaria)
    assert inst_n2.valor.operador == "-"
    assert isinstance(inst_n2.valor.operando, ast_n2.LiteralInteiro)
    assert inst_n2.valor.operando.valor == -9223372036854775808

    prog_n3 = analisar_nivel3(src)
    inst_n3 = prog_n3.funcoes[0].corpo[0]
    assert isinstance(inst_n3, ast_n3.InstrucaoDevolver)
    assert isinstance(inst_n3.valor, ast_n3.ExpressaoUnaria)
    assert inst_n3.valor.operador == "-"
    assert isinstance(inst_n3.valor.operando, ast_n3.LiteralInteiro)
    assert inst_n3.valor.operando.valor == -9223372036854775808


def test_regressao_onda_a_atribuicao_encadeada_n3_simulada(
    tabela_x86_64: TabelaArquitetura,
) -> None:
    src_n3 = (
        "ESTRUTURA Folha:\n"
        "    INTEIRO_64 c\n\n"
        "ESTRUTURA Raiz:\n"
        "    Folha b\n"
        "    LISTA lista\n\n"
        "FUNÇÃO principal() -> INTEIRO_64:\n"
        "    Folha f = Folha(1)\n"
        "    Raiz a = Raiz(f, [10, 20])\n"
        "    a.b.c = 99\n"
        "    a.lista[0] = 42\n"
        "    DEVOLVER a.b.c + a.lista[0]\n"
    )
    res_bin = compilar_nivel3(src_n3, tabela_x86_64)
    assert len(res_bin.codigo) > 0

    sim = simular_codigo_nivel3(src_n3, tabela_x86_64)
    assert sim.parou_normalmente is True
    assert sim.estado.registos["REGISTO_RAX_64"] == 141


def test_regressao_onda_a_riscv64_n2_n3_simulacao_e_elf64(
    diretorio_raiz: Path,
) -> None:
    tabela_rv = carregar_tabela_arquivo(diretorio_raiz / "tabelas_arquitetura" / "riscv64.json")

    src_n2 = (
        "FUNÇÃO fatorial(INTEIRO_64 n) -> INTEIRO_64:\n"
        "    SE n <= 1:\n"
        "        DEVOLVER 1\n"
        "    DEVOLVER n * fatorial(n - 1)\n\n"
        "FUNÇÃO principal() -> INTEIRO_64:\n"
        "    INTEIRO_64 fat = fatorial(5)\n"
        "    INTEIRO_64 soma = 0\n"
        "    PARA_CADA INTEIRO_64 i EM 1..5:\n"
        "        soma = soma + i\n"
        "    PONTEIRO buf = ALOCAR_MEMÓRIA(16)\n"
        "    buf[0] = 7\n"
        "    buf[1] = 8\n"
        "    INTEIRO_64 mem_soma = buf[0] + buf[1]\n"
        "    LIBERTAR_MEMÓRIA(buf)\n"
        "    DEVOLVER fat + soma + mem_soma\n"
    )
    res_n2 = compilar_nivel2(src_n2, tabela_rv, alvo_so="linux_riscv64")
    assert len(res_n2.codigo) > 0
    elf_n2 = empacotar_elf64_executavel(res_n2)
    assert elf_n2[0:4] == b"\x7fELF"
    e_type_n2, e_machine_n2 = struct.unpack_from("<HH", elf_n2, 16)
    assert e_type_n2 == 2
    assert e_machine_n2 == 243

    sim_n2 = simular_codigo_nivel2(src_n2, tabela_rv, alvo_so="linux_riscv64")
    assert sim_n2.parou_normalmente is True
    assert sim_n2.estado.registos["REGISTO_X10_64"] == 150

    src_n3 = (
        "ESTRUTURA Ponto:\n"
        "    INTEIRO_64 x\n"
        "    INTEIRO_64 y\n\n"
        "FUNÇÃO principal() -> INTEIRO_64:\n"
        "    Ponto p = Ponto(12, 30)\n"
        "    LISTA valores = [1, 2, 3]\n"
        "    adicionar(valores, 4)\n"
        '    TEXTO msg = "RV64-" + "OK"\n'
        "    escrever_linha(msg)\n"
        "    DEVOLVER p.x + p.y + somar_lista(valores) + comprimento(msg)\n"
    )
    res_n3 = compilar_nivel3(src_n3, tabela_rv, alvo_so="linux_riscv64")
    assert len(res_n3.codigo) > 0
    elf_n3 = empacotar_elf64_executavel(res_n3)
    assert elf_n3[0:4] == b"\x7fELF"
    e_type_n3, e_machine_n3 = struct.unpack_from("<HH", elf_n3, 16)
    assert e_type_n3 == 2
    assert e_machine_n3 == 243

    sim_n3 = simular_codigo_nivel3(src_n3, tabela_rv, alvo_so="linux_riscv64")
    assert sim_n3.parou_normalmente is True
    # 12 + 30 + (1+2+3+4) + 7 = 59
    assert sim_n3.estado.registos["REGISTO_X10_64"] == 59
