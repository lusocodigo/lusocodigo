"""Testes estruturais e de herança dos perfis de processador em perfis_processador/."""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from lusocodigo.nucleo.recursos import obter_diretorio_perfis

pytestmark = pytest.mark.esquema

PERFIS_ESPERADOS = (
    "x86_64_generico",
    "x86_64_moderno",
    "x86_64_classico",
    "arm64_generico",
    "arm64_vetorial",
    "riscv64_generico",
    "avr_generico",
    "z80_generico",
    "mos6502_generico",
)


def _carregar_json(caminho: Path) -> dict[str, Any]:
    with caminho.open("r", encoding="utf-8") as ficheiro:
        dados: dict[str, Any] = json.load(ficheiro)
    return dados


def test_esquema_perfil_valido_e_draft_2020_12() -> None:
    """Verifica a conformidade do contrato perfis_processador/esquema_perfil.json."""
    caminho = obter_diretorio_perfis() / "esquema_perfil.json"
    assert caminho.is_file(), f"Esquema de perfil em falta: {caminho}"

    esquema = _carregar_json(caminho)
    assert esquema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert esquema["type"] == "object"
    assert esquema["additionalProperties"] is False
    assert set(esquema["required"]) == {"versao_esquema", "modelo", "arquitetura"}
    assert {
        "versao_esquema",
        "modelo",
        "nome_completo",
        "descricao",
        "arquitetura",
        "herda_de",
        "modulos_ativos",
        "circuitos_extra",
        "circuitos_desativados",
    } == set(esquema["properties"].keys())


@pytest.mark.parametrize("nome_perfil", PERFIS_ESPERADOS)
def test_perfil_cpu_conforme_com_esquema(nome_perfil: str) -> None:
    """Valida cada perfil de processador face às regras de perfis_processador/esquema_perfil.json."""
    pasta_perfis = obter_diretorio_perfis()
    esquema = _carregar_json(pasta_perfis / "esquema_perfil.json")
    perfil = _carregar_json(pasta_perfis / f"{nome_perfil}.json")

    props = esquema["properties"]
    for obrigatorio in esquema["required"]:
        assert obrigatorio in perfil

    assert set(perfil.keys()).issubset(props.keys())
    assert perfil["modelo"] == nome_perfil

    for campo in ("versao_esquema", "modelo", "arquitetura"):
        padrao = re.compile(props[campo]["pattern"])
        assert padrao.fullmatch(perfil[campo]) is not None

    padrao_circuito = re.compile(props["circuitos_extra"]["items"]["pattern"])
    for lista_campo in ("circuitos_extra", "circuitos_desativados"):
        if lista_campo in perfil:
            assert isinstance(perfil[lista_campo], list)
            for item in perfil[lista_campo]:
                assert padrao_circuito.fullmatch(item) is not None


def test_heranca_e_modulos_perfis_cpu() -> None:
    """Valida a árvore de herança sem ciclos e os módulos/circuitos vetoriais."""
    pasta_perfis = obter_diretorio_perfis()
    perfis = {nome: _carregar_json(pasta_perfis / f"{nome}.json") for nome in PERFIS_ESPERADOS}

    assert perfis["x86_64_generico"]["herda_de"] is None
    assert perfis["arm64_generico"]["herda_de"] is None
    assert perfis["x86_64_moderno"]["herda_de"] == "x86_64_generico"

    for nome, perfil in perfis.items():
        visitados = {nome}
        atual = perfil
        while atual.get("herda_de") is not None:
            pai_nome = atual["herda_de"]
            assert pai_nome in perfis, f"Perfil pai inexistente: {pai_nome}"
            assert pai_nome not in visitados, f"Ciclo de herança detetado em {nome}"
            visitados.add(pai_nome)
            pai = perfis[pai_nome]
            assert pai["arquitetura"] == atual["arquitetura"]
            atual = pai

    moderno = perfis["x86_64_moderno"]
    assert {"multimedia_64", "vetores_128", "vetores_256", "cifra_bloco"}.issubset(
        set(moderno["modulos_ativos"])
    )
    assert {
        "mover_vetor_128",
        "somar_vetor_128_32",
        "subtrair_vetor_128_32",
        "ou_exclusivo_vetor_128",
        "mover_vetor_256",
        "somar_vetor_256_32",
        "ou_exclusivo_vetor_256",
    }.issubset(set(moderno["circuitos_extra"]))

    classico = perfis["x86_64_classico"]
    assert classico["herda_de"] == "x86_64_generico"
    assert {"multimedia_64", "vetores_128", "decimal_64"}.issubset(
        set(classico["modulos_ativos"])
    )
    desativados = set(classico.get("circuitos_desativados", []))
    assert {"mover_vetor_256", "somar_vetor_256_32", "ou_exclusivo_vetor_256"}.issubset(
        desativados
    )
    assert any("bloco" in circuito for circuito in desativados)
