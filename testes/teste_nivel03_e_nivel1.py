"""Testes unitários para diretivas de cabeçalho, perfis de CPU, Nível 0.3 e Nível 1."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest

from lusocodigo.empacotadores.objeto_linux import empacotar_elf64_objeto

from lusocodigo.nucleo.erros import ErroCodificacao, ErroLusoCodigo, ErroSintatico
from lusocodigo.nucleo.montador import (
    extrair_diretivas_cabecalho,
    montar_codigo_fonte,
    resolver_perfil_cpu,
)


def test_diretivas_cabecalho_nivel_arquitetura_e_modelo() -> None:
    fonte = (
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_moderno\n"
        "retornar\n"
    )
    cabecalho, corpo = extrair_diretivas_cabecalho(fonte)
    assert cabecalho.nivel == "0.3"
    assert cabecalho.arquitetura == "x86_64"
    assert cabecalho.modelo == "x86_64_moderno"
    assert cabecalho.linha_nivel == 1
    assert cabecalho.linha_arquitetura == 2
    assert cabecalho.linha_modelo == 3
    assert corpo.strip() == "retornar"

    with pytest.raises(ErroSintatico, match=r"Nível inválido"):
        extrair_diretivas_cabecalho(".nível 9.9\nretornar\n")


def test_resolver_perfil_cpu_heranca_perfis_e_desativacao(tmp_path: Path) -> None:
    generico = resolver_perfil_cpu("x86_64_generico")
    moderno = resolver_perfil_cpu("x86_64_moderno")
    arm64 = resolver_perfil_cpu("arm64_generico")

    assert generico.arquitetura == "x86_64"
    assert "vetores_256" not in generico.modulos_ativos
    assert moderno.arquitetura == "x86_64"
    assert set(generico.modulos_ativos).issubset(set(moderno.modulos_ativos))
    assert "vetores_256" in moderno.modulos_ativos
    assert "somar_vetor_256_32" in moderno.circuitos_extra
    assert arm64.arquitetura == "arm64"

    (tmp_path / "base.json").write_text(
        json.dumps(
            {
                "modelo": "base",
                "arquitetura": "x86_64",
                "modulos_ativos": ["bits"],
                "circuitos_extra": ["somar_vetor_256_32"],
                "circuitos_desativados": [],
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "filho.json").write_text(
        json.dumps(
            {
                "modelo": "filho",
                "arquitetura": "x86_64",
                "herda": "base",
                "modulos_ativos": ["vetores_256"],
                "circuitos_extra": [],
                "circuitos_desativados": ["somar_vetor_256_32"],
            }
        ),
        encoding="utf-8",
    )

    filho = resolver_perfil_cpu("filho", diretorio_perfis=tmp_path)
    assert filho.modulos_ativos == ("vetores_256",)
    assert filho.circuitos_extra == ()
    assert filho.circuitos_desativados == ("somar_vetor_256_32",)


def test_nivel03_aceita_nativa_e_rejeita_ausente_desativada_ou_sem_cabecalho(
    tmp_path: Path,
) -> None:
    codigo_avx2 = (
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_moderno\n"
        "somar_vetor_256_32 registo_vetor_largo_0_256, registo_vetor_largo_1_256, registo_vetor_largo_2_256\n"
        "retornar\n"
    )
    res_nativo = montar_codigo_fonte(codigo_avx2)
    assert res_nativo.codigo.hex().upper() == "C4E175FEC2C3"

    codigo_ausente = (
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_generico\n"
        "somar_vetor_256_32 registo_vetor_largo_0_256, registo_vetor_largo_1_256, registo_vetor_largo_2_256\n"
    )
    with pytest.raises(ErroCodificacao, match=r"proíbe síntese oculta"):
        montar_codigo_fonte(codigo_ausente)

    (tmp_path / "restrito.json").write_text(
        json.dumps(
            {
                "modelo": "restrito",
                "arquitetura": "x86_64",
                "modulos_ativos": ["vetores_256"],
                "circuitos_extra": [],
                "circuitos_desativados": ["somar_vetor_256_32"],
            }
        ),
        encoding="utf-8",
    )
    codigo_desativada = (
        ".nível 0.3\n"
        ".arquitetura x86_64\n"
        ".modelo restrito\n"
        "somar_vetor_256_32 registo_vetor_largo_0_256, registo_vetor_largo_1_256, registo_vetor_largo_2_256\n"
    )
    with pytest.raises(ErroCodificacao, match=r"está desativada no perfil 'restrito'"):
        montar_codigo_fonte(codigo_desativada, diretorio_perfis=tmp_path)

    with pytest.raises(ErroCodificacao, match=r"\.arquitetura"):
        montar_codigo_fonte(".nível 0.3\nretornar\n")

    with pytest.raises(ErroCodificacao, match=r"\.modelo"):
        montar_codigo_fonte(".nível 0.3\n.arquitetura x86_64\nretornar\n")


def test_nivel1_sintese_portatil_avx2_em_perfil_generico() -> None:
    codigo = (
        ".nível 1\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_generico\n"
        "somar_vetor_256_32 registo_vetor_largo_0_256, registo_vetor_largo_1_256, registo_vetor_largo_2_256\n"
        "retornar\n"
    )
    res = montar_codigo_fonte(codigo)
    assert res.codigo.hex().upper() == ("4889C84801D0" * 8) + "C3"


def test_resolver_perfil_cpu_inexistente_falha() -> None:
    with pytest.raises(ErroLusoCodigo):
        resolver_perfil_cpu("modelo_inexistente_xyz")


def test_nivel1_blocos_montagem_e_nativo_aceita_e_preserva_nivel1() -> None:
    codigo = (
        ".nível 1\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_classico\n"
        "montagem\n"
        "mover_vetor_128 registo_vetor_0_128, registo_vetor_1_128\n"
        "fim montagem\n"
        "montagem\n"
        "mover_multimédia_64 registo_multimédia_0_64, registo_multimédia_1_64\n"
        "fim montagem\n"
        "somar_vetor_256_32 registo_vetor_largo_0_256, registo_vetor_largo_1_256, registo_vetor_largo_2_256\n"
        "retornar\n"
    )
    res = montar_codigo_fonte(codigo)
    # 660F6FC1 (MOVDQA) + 0F6FC1 (MOVQ MMX) + síntese SSE2 de AVX2 + C3 (RET)
    assert res.codigo.hex().upper() == "660F6FC1" "0F6FC1" "660F6FC1660FFEC2660F6FC1660FFEC2" "C3"


@pytest.mark.parametrize("bloco_ini,bloco_fim", [("montagem", "fim montagem")])
@pytest.mark.parametrize(
    "instrucao",
    [
        "somar_vetor_256_32 registo_vetor_largo_0_256, registo_vetor_largo_1_256, registo_vetor_largo_2_256",
        "cifrar_bloco_128 registo_vetor_0_128, registo_vetor_1_128",
    ],
)
def test_nivel1_blocos_montagem_e_nativo_rejeicao_estrita(
    bloco_ini: str, bloco_fim: str, instrucao: str
) -> None:
    codigo = (
        ".nível 1\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_classico\n"
        f"{bloco_ini}\n"
        f"{instrucao}\n"
        f"{bloco_fim}\n"
    )
    with pytest.raises(ErroCodificacao, match=r"está desativada no perfil 'x86_64_classico'"):
        montar_codigo_fonte(codigo)


def test_diretivas_global_propagam_para_elf64_stb_global() -> None:
    codigo = (
        ".nível 1\n"
        ".arquitetura x86_64\n"
        ".modelo x86_64_generico\n"
        ".global funcao_publica\n"
        ".global segunda_publica\n"
        "funcao_publica:\n"
        "mover_valor 1 para acumulador\n"
        "retornar\n"
        "auxiliar_local:\n"
        "retornar\n"
        "segunda_publica:\n"
        "retornar\n"
    )
    res = montar_codigo_fonte(codigo)
    assert res.simbolos_globais == ["funcao_publica", "segunda_publica"]

    elf = empacotar_elf64_objeto(res)
    assert elf[:4] == b"\x7fELF"

    e_shoff = struct.unpack_from("<Q", elf, 40)[0]
    e_shentsize, e_shnum, _ = struct.unpack_from("<HHH", elf, 58)
    secoes = [struct.unpack_from("<IIQQQQIIQQ", elf, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    symtab = next(s for s in secoes if s[1] == 2)  # SHT_SYMTAB
    strtab = secoes[symtab[6]]  # sh_link
    str_bytes = elf[strtab[4] : strtab[4] + strtab[5]]
    sym_bytes = elf[symtab[4] : symtab[4] + symtab[5]]

    bindings: dict[str, int] = {}
    for off in range(0, len(sym_bytes), 24):
        st_name, st_info, _, _, _, _ = struct.unpack_from("<IBBHQQ", sym_bytes, off)
        fim = str_bytes.find(b"\x00", st_name)
        nome = str_bytes[st_name:fim].decode("utf-8")
        if nome:
            bindings[nome] = st_info >> 4

    assert bindings["funcao_publica"] == 1  # STB_GLOBAL
    assert bindings["segunda_publica"] == 1  # STB_GLOBAL
    assert bindings["auxiliar_local"] == 0  # STB_LOCAL
