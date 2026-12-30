"""Testes de regressão de tabelas de arquitetura, esquemas JSON e perfis."""

from __future__ import annotations

import importlib
import json
import re
from pathlib import Path
from typing import Any

import pytest

from lusocodigo.nucleo.desmontador import DesmontadorBinario
from lusocodigo.nucleo.erros import ErroCodificacao
from lusocodigo.nucleo.montador import montar_codigo_fonte, resolver_perfil_cpu
from lusocodigo.nucleo.recursos import obter_diretorio_perfis, obter_diretorio_tabelas
from lusocodigo.nucleo.tabela import carregar_tabela_arquivo

_DIR_TABELAS = obter_diretorio_tabelas()
_DIR_PERFIS = obter_diretorio_perfis()

_TABELAS_BASE: tuple[str, ...] = ("x86_64", "arm64", "avr", "riscv64", "mos6502", "z80")
_TODOS_PERFIS: tuple[str, ...] = (
    "x86_64_generico",
    "x86_64_moderno",
    "x86_64_classico",
    "arm64_generico",
    "arm64_vetorial",
    "avr_generico",
    "riscv64_generico",
    "mos6502_generico",
    "z80_generico",
)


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


def test_avx2_vex_ymm0_a_ymm15_e_desmontagem_3_de_3() -> None:
    fonte = (
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_moderno\n"
        "mover_vetor_256 registo_vetor_largo_0_256, registo_vetor_largo_1_256\n"
        "somar_vetor_256_32 registo_vetor_largo_0_256, registo_vetor_largo_1_256, registo_vetor_largo_2_256\n"
        "somar_vetor_256_32 registo_vetor_largo_8_256, registo_vetor_largo_9_256, registo_vetor_largo_10_256\n"
        "ou_exclusivo_vetor_256 registo_vetor_largo_8_256, registo_vetor_largo_9_256, registo_vetor_largo_10_256\n"
        "somar_vetor_256_32 registo_vetor_largo_15_256, registo_vetor_largo_14_256, registo_vetor_largo_13_256\n"
    )
    res = montar_codigo_fonte(fonte)
    assert res.codigo.hex().upper().startswith("C4E17D6FC1C4E175FEC2C44135FEC2C44135EFC2")

    desm = DesmontadorBinario(res.tabela).desmontar(res.codigo)
    assert [(i.mnemonica, i.operandos_texto) for i in desm] == [
        ("mover_vetor_256", "registo_vetor_largo_0_256, registo_vetor_largo_1_256"),
        ("somar_vetor_256_32", "registo_vetor_largo_0_256, registo_vetor_largo_1_256, registo_vetor_largo_2_256"),
        ("somar_vetor_256_32", "registo_vetor_largo_8_256, registo_vetor_largo_9_256, registo_vetor_largo_10_256"),
        ("ou_exclusivo_vetor_256", "registo_vetor_largo_8_256, registo_vetor_largo_9_256, registo_vetor_largo_10_256"),
        ("somar_vetor_256_32", "registo_vetor_largo_15_256, registo_vetor_largo_14_256, registo_vetor_largo_13_256"),
    ]


@pytest.mark.parametrize("modelo", ["x86_64_classico", "x86_64_moderno"])
def test_somar_decimal_e_somar_vetor_128_32_em_pentium4_e_moderno(modelo: str) -> None:
    fonte = (
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        f".modelo {modelo}\n"
        "somar_decimal registo_vetor_0_128, registo_vetor_1_128\n"
        "somar_vetor_128_32 registo_vetor_2_128, registo_vetor_3_128\n"
        "retornar\n"
    )
    res = montar_codigo_fonte(fonte)
    assert res.codigo.hex().upper() == "F20F58C1660FFED3C3"


def test_rejeicao_registos_incompativeis_mm0_x86_64_e_af16_z80() -> None:
    fonte_mm0 = (
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_classico\n"
        "somar registo_acumulador_64, registo_multimédia_0_64\n"
    )
    with pytest.raises(ErroCodificacao):
        montar_codigo_fonte(fonte_mm0)

    for inst in (
        "mover_valor registo_par_acumulador_estado_16, 0x1234",
        "incrementar registo_par_acumulador_estado_16",
        "decrementar registo_par_acumulador_estado_16",
    ):
        fonte_z80 = f".nível 0.3\n.arquitetura z80\n.modelo z80_generico\n{inst}\n"
        with pytest.raises(ErroCodificacao):
            montar_codigo_fonte(fonte_z80)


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

    # Todos os 9 perfis em perfis_processador/
    esquema_perfil = json.loads((_DIR_PERFIS / "esquema_perfil.json").read_text(encoding="utf-8"))
    arquivos_perfis = sorted(p.stem for p in _DIR_PERFIS.glob("*.json") if p.name != "esquema_perfil.json")
    assert set(arquivos_perfis) == set(_TODOS_PERFIS)
    for nome_perfil in _TODOS_PERFIS:
        dados_p = json.loads((_DIR_PERFIS / f"{nome_perfil}.json").read_text(encoding="utf-8"))
        _validar_json_com_schema(dados_p, esquema_perfil, f"perfil {nome_perfil}")
        perfil_res = resolver_perfil_cpu(nome_perfil)
        assert perfil_res.modelo == nome_perfil

    # Todos os fragmentos base modulares em tabelas_arquitetura/*/base/*.json
    fragmentos_base = sorted(_DIR_TABELAS.glob("*/base/*.json"))
    assert len(fragmentos_base) >= 18
    for frag_base_path in fragmentos_base:
        frag_base = json.loads(frag_base_path.read_text(encoding="utf-8"))
        assert "instrucoes" in frag_base
        _validar_json_com_schema(
            frag_base["instrucoes"],
            props_tabela["instrucoes"],
            f"{frag_base_path.parent.parent.name}/base/{frag_base_path.name}.instrucoes",
            raiz=esquema_tabela,
        )


def test_rigor_nivel_03_e_niveis_01_02() -> None:
    # carregar_memória aceite no arm64_generico em Nível 0.3
    res_arm = montar_codigo_fonte(
        ".nível 0.3\n"
        ".arquitetura arm64\n"
        ".modelo arm64_generico\n"
        "carregar_memória registo_geral_0_64, [registo_geral_1_64]\n"
        "retornar\n"
    )
    assert len(res_arm.codigo) == 8

    # dividir / resto_divisão / dividir_sem_sinal rejeitados no Nível 0.3 e aceites no Nível 1
    for mnem in ("dividir", "resto_divisão", "dividir_sem_sinal"):
        with pytest.raises(ErroCodificacao, match=r"Nível 0\.3"):
            montar_codigo_fonte(
                f".nível 0.3\n.arquitetura x86_64\n.modelo x86_64_generico\n{mnem} registo_acumulador_64, registo_contador_64\n"
            )
        res_n1 = montar_codigo_fonte(
            f".nível 1\n.arquitetura x86_64\n.modelo x86_64_generico\n{mnem} registo_contador_64, registo_acumulador_64\n"
        )
        assert len(res_n1.codigo) > 0

    # Registos universais (acumulador) rejeitados no Nível 0.3
    with pytest.raises(ErroCodificacao, match=r"Registo universal abstrato 'acumulador'"):
        montar_codigo_fonte(
            ".nível 0.3\n.arquitetura x86_64\n.modelo x86_64_generico\nmover_valor acumulador, 1\n"
        )

    # .nível 0.1 (bits) e .nível 0.2 (hexadecimal) funcionais
    res_01 = montar_codigo_fonte(".nível 0.1\n10010000 11000011\n")
    assert res_01.codigo == b"\x90\xc3"

    res_02 = montar_codigo_fonte(".nível 0.2\n48 C7 C0 2A 00 00 00 C3\n")
    assert res_02.codigo == bytes.fromhex("48C7C02A000000C3")
