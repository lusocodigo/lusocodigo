"""Testes estruturais e de integridade do contrato tabelas_arquitetura/esquema_tabela.json."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from lusocodigo.nucleo.recursos import obter_diretorio_tabelas

pytestmark = pytest.mark.esquema


def _recolher_refs(no: Any) -> list[str]:
    """Percorre recursivamente um objeto JSON e recolhe todos os valores de '$ref'."""
    refs: list[str] = []
    if isinstance(no, dict):
        for chave, valor in no.items():
            if chave == "$ref" and isinstance(valor, str):
                refs.append(valor)
            else:
                refs.extend(_recolher_refs(valor))
    elif isinstance(no, list):
        for item in no:
            refs.extend(_recolher_refs(item))
    return refs


def test_estrutura_diretorios_obrigatoria(diretorio_raiz: Path) -> None:
    """Garante que todas as pastas principais da arquitetura existem."""
    pastas_esperadas = [
        "fonte/lusocodigo/nucleo",
        "fonte/lusocodigo/tabelas_arquitetura",
        "fonte/lusocodigo/empacotadores",
        "fonte/lusocodigo/ferramentas",
        "fonte/lusocodigo/perfis_processador",
        "fonte/lusocodigo/biblioteca",
        "testes",
    ]
    for pasta in pastas_esperadas:
        caminho = diretorio_raiz / pasta
        assert caminho.is_dir(), f"Diretório obrigatório em falta: {caminho}"


def test_esquema_json_valido_e_draft_2020_12(esquema_tabela: dict[str, Any]) -> None:
    """Verifica a versão do JSON Schema e os campos obrigatórios de topo."""
    assert esquema_tabela["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert esquema_tabela["type"] == "object"
    assert esquema_tabela["additionalProperties"] is False

    obrigatorios = set(esquema_tabela["required"])
    esperados = {
        "versao_esquema",
        "metadados",
        "ordem_bytes",
        "registos",
        "instrucoes",
    }
    assert esperados.issubset(obrigatorios)


def test_registos_universais_obrigatorios_definidos(
    esquema_tabela: dict[str, Any],
) -> None:
    """Confirma os 6 registos universais canónicos exigidos pelo modelo híbrido."""
    registos = esquema_tabela["properties"]["registos"]["properties"]
    universais = registos["universais"]

    obrigatorios = set(universais["required"])
    canonicos = {
        "acumulador",
        "base",
        "contador",
        "dados",
        "ponteiro_pilha",
        "ponteiro_base",
    }
    assert canonicos == obrigatorios
    assert universais["additionalProperties"] is False


def test_todos_os_segmentos_de_codificacao_definidos(
    esquema_tabela: dict[str, Any],
) -> None:
    """Garante que os 4 segmentos declarativos de emissão binária estão presentes."""
    defs = esquema_tabela["$defs"]
    uniao_segmentos = defs["segmento_codificacao"]["oneOf"]
    refs = {item["$ref"] for item in uniao_segmentos}

    assert refs == {
        "#/$defs/segmento_constante_bytes",
        "#/$defs/segmento_byte_composto",
        "#/$defs/segmento_palavra_bits",
        "#/$defs/segmento_inteiro",
    }

    tipos_const = {
        defs[nome]["properties"]["tipo"]["const"]
        for nome in (
            "segmento_constante_bytes",
            "segmento_byte_composto",
            "segmento_palavra_bits",
            "segmento_inteiro",
        )
    }
    assert tipos_const == {
        "constante_bytes",
        "byte_composto",
        "palavra_bits",
        "inteiro",
    }


def test_todas_as_referencias_internas_resolvem(
    esquema_tabela: dict[str, Any],
) -> None:
    """Verifica que todos os '$ref' internos apontam para definições existentes em '$defs'."""
    defs = esquema_tabela.get("$defs", {})
    assert isinstance(defs, dict) and len(defs) > 0

    refs = _recolher_refs(esquema_tabela)
    assert len(refs) > 0

    prefixo = "#/$defs/"
    for ref in refs:
        assert ref.startswith(prefixo), f"Referência externa ou inesperada: {ref}"
        nome_def = ref.removeprefix(prefixo)
        assert nome_def in defs, f"Definição referenciada não encontrada em $defs: {nome_def}"


def test_padrao_mnemonicas_aceita_portugues_acentuado(
    esquema_tabela: dict[str, Any],
) -> None:
    """Valida o padrão regex das mnemónicas para Português Clássico."""
    padrao_texto = esquema_tabela["properties"]["instrucoes"]["propertyNames"]["pattern"]
    padrao = re.compile(padrao_texto)

    validas = [
        "mover_valor",
        "nenhuma_operação",
        "saltar_se_não_igual",
        "carregar_memória",
        "chamar_rotina",
    ]
    invalidas = [
        "MOVER_VALOR",
        "123_op",
        "mov-val",
        "_iniciar",
        "",
    ]

    for mnemonica in validas:
        assert padrao.fullmatch(mnemonica) is not None, f"Deveria aceitar: {mnemonica}"
    for mnemonica in invalidas:
        assert padrao.fullmatch(mnemonica) is None, f"Deveria rejeitar: {mnemonica}"


def test_blocos_nativo_e_portatil_no_esquema(esquema_tabela: dict[str, Any]) -> None:
    """Valida a definição dos blocos opcionais 'nativo' e 'portatil' em esquema_tabela.json."""
    defs = esquema_tabela["$defs"]
    instrucao = defs["definicao_instrucao"]

    assert {"required": ["variantes"]} in instrucao["anyOf"]
    assert {"required": ["nativo"]} in instrucao["anyOf"]
    assert {"required": ["portatil"]} in instrucao["anyOf"]

    props_instrucao = instrucao["properties"]
    assert props_instrucao["nativo"]["$ref"] == "#/$defs/bloco_nativo"
    assert props_instrucao["portatil"]["$ref"] == "#/$defs/bloco_portatil"

    bloco_nativo = defs["bloco_nativo"]
    assert bloco_nativo["additionalProperties"] is False
    assert {
        "suportado",
        "mnemonica_metal",
        "requer_modulo",
        "ciclos_estimados",
        "variantes",
    }.issubset(bloco_nativo["properties"].keys())

    bloco_portatil = defs["bloco_portatil"]
    assert bloco_portatil["additionalProperties"] is False
    assert bloco_portatil["required"] == ["estrategia"]
    assert set(bloco_portatil["properties"]["estrategia"]["enum"]) == {
        "nativa_direta",
        "sintese_ciclos",
        "emulacao_subrotina",
        "equivalencia_sequencia",
    }


@pytest.mark.parametrize(
    ("nome_ficheiro", "modulo", "prefixo_reg", "largura_bits", "mnemonicas_esperadas"),
    [
        (
            "vetores_128.json",
            "vetores_128",
            "registo_vetor_",
            128,
            {
                "mover_vetor_128",
                "somar_vetor_128_32",
                "subtrair_vetor_128_32",
                "ou_exclusivo_vetor_128",
            },
        ),
        (
            "vetores_256.json",
            "vetores_256",
            "registo_vetor_largo_",
            256,
            {
                "mover_vetor_256",
                "somar_vetor_256_32",
                "ou_exclusivo_vetor_256",
            },
        ),
    ],
)
def test_extensoes_vetoriais_x86_64_validas(
    diretorio_raiz: Path,
    esquema_tabela: dict[str, Any],
    nome_ficheiro: str,
    modulo: str,
    prefixo_reg: str,
    largura_bits: int,
    mnemonicas_esperadas: set[str],
) -> None:
    """Valida estrutura, blocos nativo/portatil e ortografia de vetores_128.json e vetores_256.json."""
    caminho = obter_diretorio_tabelas() / "x86_64" / nome_ficheiro
    assert caminho.is_file(), f"Extensão em falta: {caminho}"

    with caminho.open("r", encoding="utf-8") as ficheiro:
        dados: dict[str, Any] = json.load(ficheiro)

    assert dados["extensao"]["identificador"] == f"x86_64_{modulo}"
    assert dados["extensao"]["arquitetura_alvo"] == "x86_64"

    registos = dados["registos"]["especificos"]
    assert len(registos) == 16
    for indice in range(16):
        chave_reg = f"{prefixo_reg}{indice}_{largura_bits}"
        assert chave_reg in registos
        assert registos[chave_reg]["codigo_hardware"] == indice
        assert registos[chave_reg]["largura_bits"] == largura_bits
        assert registos[chave_reg]["classe"] == "vetor"

    padrao_mnemonica = re.compile(
        esquema_tabela["properties"]["instrucoes"]["propertyNames"]["pattern"]
    )
    estrategias_validas = set(
        esquema_tabela["$defs"]["bloco_portatil"]["properties"]["estrategia"]["enum"]
    )
    chaves_nativo = set(esquema_tabela["$defs"]["bloco_nativo"]["properties"].keys())
    chaves_portatil = set(esquema_tabela["$defs"]["bloco_portatil"]["properties"].keys())

    instrucoes = dados["instrucoes"]
    assert set(instrucoes.keys()) == mnemonicas_esperadas

    for mnemonica, definicao in instrucoes.items():
        assert padrao_mnemonica.fullmatch(mnemonica) is not None
        assert definicao["categoria"] == "vetor"

        nativo = definicao["nativo"]
        assert set(nativo.keys()).issubset(chaves_nativo)
        assert nativo["suportado"] is True
        assert nativo["requer_modulo"] == modulo
        assert nativo["ciclos_estimados"] >= 1
        assert isinstance(nativo["mnemonica_metal"], str) and nativo["mnemonica_metal"]

        portatil = definicao["portatil"]
        assert set(portatil.keys()).issubset(chaves_portatil)
        assert portatil["estrategia"] in estrategias_validas
        assert portatil["ciclos_sintese"] >= 1
        assert len(portatil["sequencia_equivalente"]) >= 1
        for passo in portatil["sequencia_equivalente"]:
            assert padrao_mnemonica.fullmatch(passo) is not None

        assert len(definicao["variantes"]) >= 1


@pytest.mark.parametrize(
    ("arquitetura", "nome_ficheiro", "modulo"),
    [
        ("x86_64", "multimedia_64.json", "multimedia_64"),
        ("x86_64", "cifra_bloco.json", "cifra_bloco"),
        ("arm64", "vetores_128.json", "vetores_128"),
    ],
)
def test_novos_modulos_extensao_validos(
    diretorio_raiz: Path,
    esquema_tabela: dict[str, Any],
    arquitetura: str,
    nome_ficheiro: str,
    modulo: str,
) -> None:
    """Valida esquema, blocos nativo/portatil e ortografia de multimedia_64, cifra_bloco e vetores_128."""
    caminho = obter_diretorio_tabelas() / arquitetura / nome_ficheiro
    assert caminho.is_file(), f"Módulo de extensão em falta: {caminho}"

    with caminho.open("r", encoding="utf-8") as ficheiro:
        dados: dict[str, Any] = json.load(ficheiro)

    assert dados["extensao"]["identificador"] == f"{arquitetura}_{modulo}"
    assert dados["extensao"]["arquitetura_alvo"] == arquitetura

    registos = dados.get("registos", {}).get("especificos", {})
    assert isinstance(registos, dict)
    for reg in registos.values():
        assert isinstance(reg["codigo_hardware"], int)
        assert reg["largura_bits"] >= 8
        assert isinstance(reg["classe"], str) and reg["classe"]

    padrao_mnemonica = re.compile(
        esquema_tabela["properties"]["instrucoes"]["propertyNames"]["pattern"]
    )
    estrategias_validas = set(
        esquema_tabela["$defs"]["bloco_portatil"]["properties"]["estrategia"]["enum"]
    )
    chaves_nativo = set(esquema_tabela["$defs"]["bloco_nativo"]["properties"].keys())
    chaves_portatil = set(esquema_tabela["$defs"]["bloco_portatil"]["properties"].keys())

    instrucoes = dados["instrucoes"]
    assert len(instrucoes) >= 1

    for mnemonica, definicao in instrucoes.items():
        assert padrao_mnemonica.fullmatch(mnemonica) is not None, (
            f"Mnemónica fora do padrão ortográfico: {mnemonica}"
        )

        nativo = definicao["nativo"]
        assert set(nativo.keys()).issubset(chaves_nativo)
        assert nativo["suportado"] is True
        assert nativo["requer_modulo"] == modulo
        assert nativo["ciclos_estimados"] >= 1
        assert isinstance(nativo["mnemonica_metal"], str) and nativo["mnemonica_metal"]

        portatil = definicao["portatil"]
        assert set(portatil.keys()).issubset(chaves_portatil)
        assert portatil["estrategia"] in estrategias_validas
        if "ciclos_sintese" in portatil:
            assert portatil["ciclos_sintese"] >= 1
        if "sequencia_equivalente" in portatil:
            seq = portatil["sequencia_equivalente"]
            assert isinstance(seq, list)
            if portatil["estrategia"] == "equivalencia_sequencia":
                assert len(seq) >= 1
            for passo in seq:
                assert padrao_mnemonica.fullmatch(passo) is not None

        assert len(definicao["variantes"]) >= 1
