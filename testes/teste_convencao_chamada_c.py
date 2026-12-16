"""Testes unitários de interoperabilidade C: símbolos .global (.o/.obj), ABI e ortografia."""

from __future__ import annotations

import struct

import pytest

from lusocodigo.nucleo.convencao_chamada import (
    CONVENCOES_ABI,
    calcular_reserva_pilha,
    inferir_abi_para_formato,
    validar_alinhamento_pilha,
    validar_quadro_chamada,
)
from lusocodigo.empacotadores.objeto_windows import empacotar_coff64_objeto
from lusocodigo.empacotadores.objeto_linux import empacotar_elf64_objeto, extrair_simbolos_globais
from lusocodigo.ferramentas.dicionario_ortografico import VocabularioLusoCodigo
from lusocodigo.nucleo.erros import ErroEmpacotamento
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.tabela import TabelaArquitetura


def _ler_simbolos_elf64(elf_bytes: bytes) -> tuple[int, dict[str, tuple[int, int, int, int]]]:
    """Extrai sh_info de .symtab e mapa {nome: (st_bind, st_type, st_shndx, st_value)}."""
    e_shoff, _, _, _, _, e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<QIHHHHHH", elf_bytes, 40)
    secoes = [
        struct.unpack_from("<IIQQQQIIQQ", elf_bytes, e_shoff + i * e_shentsize)
        for i in range(e_shnum)
    ]
    shstr_off, shstr_size = secoes[e_shstrndx][4], secoes[e_shstrndx][5]
    shstrtab = elf_bytes[shstr_off : shstr_off + shstr_size]

    def _nome_secao(sh_name: int) -> str:
        fim = shstrtab.index(b"\x00", sh_name)
        return shstrtab[sh_name:fim].decode("utf-8")

    por_nome = {_nome_secao(s[0]): s for s in secoes}
    sym_hdr = por_nome[".symtab"]
    str_hdr = por_nome[".strtab"]
    symtab = elf_bytes[sym_hdr[4] : sym_hdr[4] + sym_hdr[5]]
    strtab = elf_bytes[str_hdr[4] : str_hdr[4] + str_hdr[5]]
    primeiro_global = sym_hdr[7]

    simbolos: dict[str, tuple[int, int, int, int]] = {}
    for off in range(0, len(symtab), 24):
        st_name, st_info, _, st_shndx, st_value, _ = struct.unpack_from("<IBBHQQ", symtab, off)
        if st_name == 0:
            continue
        fim = strtab.index(b"\x00", st_name)
        nome = strtab[st_name:fim].decode("utf-8")
        simbolos[nome] = (st_info >> 4, st_info & 0xF, st_shndx, st_value)
    return primeiro_global, simbolos


def _ler_simbolos_coff64(coff_bytes: bytes) -> dict[str, tuple[int, int, int]]:
    """Extrai mapa {nome: (value, section_number, storage_class)} de um ficheiro COFF .obj."""
    machine, num_sec, _, off_symtab, num_syms, _, _ = struct.unpack_from("<HHIIIHH", coff_bytes, 0)
    assert machine == 0x8664
    assert num_sec == 1

    off_strtab = off_symtab + num_syms * 18
    strtab_size = struct.unpack_from("<I", coff_bytes, off_strtab)[0]
    strtab = coff_bytes[off_strtab : off_strtab + strtab_size]

    simbolos: dict[str, tuple[int, int, int]] = {}
    for i in range(num_syms):
        campo_nome, valor, secao, tipo, storage_class, _ = struct.unpack_from(
            "<8sIHHBB", coff_bytes, off_symtab + i * 18
        )
        assert tipo == 0x20
        zeros, off_nome = struct.unpack_from("<II", campo_nome, 0)
        if zeros == 0:
            fim = strtab.index(b"\x00", off_nome)
            nome = strtab[off_nome:fim].decode("utf-8")
        else:
            nome = campo_nome.rstrip(b"\x00").decode("utf-8")
        simbolos[nome] = (valor, secao, storage_class)
    return simbolos


@pytest.mark.binario
def test_emissao_simbolos_global_elf64_o(tabela_x86_64: TabelaArquitetura) -> None:
    globais = extrair_simbolos_globais(".global soma_c, funcao_exportada_c\n")
    assert globais == ("soma_c", "funcao_exportada_c")

    fonte = (
        "helper_local:\n"
        "    nenhuma_operação\n"
        "soma_c:\n"
        "    mover_valor 7, acumulador\n"
        "funcao_exportada_c:\n"
        "    retornar\n"
    )
    res = montar_codigo_fonte(fonte, tabela_x86_64)
    elf_obj = empacotar_elf64_objeto(res, simbolos_globais=globais, abi="system_v_amd64")

    assert elf_obj[:4] == b"\x7fELF"
    assert struct.unpack_from("<H", elf_obj, 16)[0] == 1  # ET_REL

    primeiro_global, simbolos = _ler_simbolos_elf64(elf_obj)
    assert primeiro_global == 3  # STN_UNDEF (0) + símbolo local de secção .text para .rela.debug_line + auxiliar_local
    assert simbolos["helper_local"][0] == 0  # STB_LOCAL
    assert simbolos["soma_c"][0] == 1        # STB_GLOBAL
    assert simbolos["soma_c"][2] == 1        # secção .text
    assert simbolos["funcao_exportada_c"][0] == 1  # STB_GLOBAL
    assert simbolos["funcao_exportada_c"][3] == res.simbolos["funcao_exportada_c"]


@pytest.mark.binario
def test_emissao_simbolos_global_coff64_obj(tabela_x86_64: TabelaArquitetura) -> None:
    globais = extrair_simbolos_globais(".global soma_c\n.global funcao_exportada_c\n")
    fonte = (
        "helper_local:\n"
        "    nenhuma_operação\n"
        "soma_c:\n"
        "    mover_valor 42, acumulador\n"
        "funcao_exportada_c:\n"
        "    retornar\n"
    )
    res = montar_codigo_fonte(fonte, tabela_x86_64)
    coff_obj = empacotar_coff64_objeto(res, simbolos_globais=globais, abi="win64")

    simbolos = _ler_simbolos_coff64(coff_obj)
    assert simbolos["helper_local"] == (res.simbolos["helper_local"], 1, 3)  # IMAGE_SYM_CLASS_STATIC
    assert simbolos["soma_c"] == (res.simbolos["soma_c"], 1, 2)              # IMAGE_SYM_CLASS_EXTERNAL
    assert simbolos["funcao_exportada_c"] == (res.simbolos["funcao_exportada_c"], 1, 2)


@pytest.mark.binario
def test_abi_system_v_amd64_win64_e_aapcs64_validos_e_violacoes(
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    assert inferir_abi_para_formato("elf", "x86_64").identificador == "system_v_amd64"
    assert inferir_abi_para_formato("coff", "x86_64").identificador == "win64"
    assert inferir_abi_para_formato("elf", "aarch64").identificador == "aapcs64"

    # System V AMD64: 6 registos inteiros, alinhamento 16, sem espaço sombra
    assert CONVENCOES_ABI["system_v_amd64"].registos_argumentos_inteiros == (
        "registo_índice_destino_64",
        "registo_índice_origem_64",
        "registo_dados_64",
        "registo_contador_64",
        "registo_geral_8_64",
        "registo_geral_9_64",
    )
    assert validar_alinhamento_pilha(32, "system_v_amd64")
    assert not validar_alinhamento_pilha(24, "system_v_amd64")
    validar_quadro_chamada(
        "system_v_amd64",
        tamanho_quadro=32,
        registos_alterados=("registo_base_64", "registo_geral_12_64"),
        registos_preservados_guardados=("registo_base_64", "registo_geral_12_64"),
    )
    with pytest.raises(ErroEmpacotamento, match="desalinhado"):
        validar_quadro_chamada("system_v_amd64", tamanho_quadro=24)
    with pytest.raises(ErroEmpacotamento, match="registo_geral_12_64"):
        validar_quadro_chamada(
            "system_v_amd64",
            tamanho_quadro=32,
            registos_alterados=("registo_base_64", "registo_geral_12_64"),
            registos_preservados_guardados=("registo_base_64",),
        )

    # Win64: 4 registos inteiros, alinhamento 16, espaço sombra obrigatório de 32 bytes
    assert CONVENCOES_ABI["win64"].espaco_sombra == 32
    assert calcular_reserva_pilha(0, "win64", num_argumentos=4) == 32
    assert calcular_reserva_pilha(8, "win64", num_argumentos=5) == 48
    validar_quadro_chamada(
        "win64",
        tamanho_quadro=48,
        espaco_sombra_alocado=32,
        registos_alterados=("registo_índice_origem_64", "registo_índice_destino_64"),
        registos_preservados_guardados=("registo_índice_origem_64", "registo_índice_destino_64"),
    )
    with pytest.raises(ErroEmpacotamento, match="Espaço sombra insuficiente"):
        validar_quadro_chamada("win64", tamanho_quadro=32, espaco_sombra_alocado=16)
    with pytest.raises(ErroEmpacotamento, match="registo_índice_origem_64"):
        validar_quadro_chamada(
            "win64",
            tamanho_quadro=32,
            espaco_sombra_alocado=32,
            registos_alterados=("registo_índice_origem_64",),
            registos_preservados_guardados=(),
        )

    # AAPCS64: 8 registos inteiros (x0..x7), alinhamento 16, x19..x30 preservados
    assert len(CONVENCOES_ABI["aapcs64"].registos_argumentos_inteiros) == 8
    validar_quadro_chamada(
        "aapcs64",
        tamanho_quadro=32,
        registos_alterados=("registo_geral_19_64", "registo_geral_30_64"),
        registos_preservados_guardados=("registo_geral_19_64", "registo_geral_30_64"),
    )
    with pytest.raises(ErroEmpacotamento, match="desalinhado"):
        validar_quadro_chamada("aapcs64", tamanho_quadro=8)
    with pytest.raises(ErroEmpacotamento, match="registo_geral_19_64"):
        validar_quadro_chamada(
            "aapcs64",
            tamanho_quadro=16,
            registos_alterados=("registo_geral_19_64",),
            registos_preservados_guardados=(),
        )

    # Incompatibilidade arquitetura <-> ABI no empacotamento
    res_x86 = montar_codigo_fonte("retornar\n", tabela_x86_64)
    res_arm = montar_codigo_fonte("retornar\n", tabela_arm64)
    with pytest.raises(ErroEmpacotamento, match="aarch64"):
        empacotar_elf64_objeto(res_x86, abi="aapcs64")
    with pytest.raises(ErroEmpacotamento, match="x86_64"):
        empacotar_elf64_objeto(res_arm, abi="win64")


def test_dicionario_ortografico_termos_ffi_e_acentuacao() -> None:
    vocab = VocabularioLusoCodigo()
    for termo in ("externo", "função", "devolver", "inteiro_64", "ponteiro"):
        assert vocab.obter_entrada(termo) is not None

    codigo_valido = (
        "externo função abs(x: inteiro_64) devolve inteiro_64\n"
        "função principal devolve inteiro_64:\n"
        "    devolver abs(-42)\n"
    )
    assert vocab.encontrar_erros_acentuacao(codigo_valido, nivel=3) == []

    erros = vocab.encontrar_erros_acentuacao("nenhuma_operacao\nretornar\n", nivel=1)
    assert len(erros) == 1
    assert erros[0].sugestao == "nenhuma_operação"


def test_fronteiras_arquiteturais_e_compatibilidade_modulos() -> None:
    """Garante sentido único de dependências e compatibilidade retroativa das re-exportações."""
    import ast
    from pathlib import Path

    import lusocodigo.empacotadores.leitor_binarios as compat_leitor
    import lusocodigo.nucleo.representacao_intermedia as nucleo_ri

    assert compat_leitor.ImagemBinaria is nucleo_ri.ImagemBinaria
    assert compat_leitor.RegiaoBinaria is nucleo_ri.RegiaoBinaria

    raiz = Path(__file__).resolve().parent.parent
    pacote_dir = raiz / "fonte" / "lusocodigo"
    violacoes: list[str] = []

    for ficheiro in sorted((pacote_dir / "nucleo").rglob("*.py")):
        arvore = ast.parse(ficheiro.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                for alias in no.names:
                    if alias.name.startswith(("lusocodigo.empacotadores", "empacotadores")):
                        violacoes.append(f"{ficheiro.relative_to(raiz)}: import {alias.name}")
            elif isinstance(no, ast.ImportFrom) and no.module and no.module.startswith(("lusocodigo.empacotadores", "empacotadores")):
                violacoes.append(f"{ficheiro.relative_to(raiz)}: from {no.module}")
            if ficheiro.name == "desmontador.py":
                if isinstance(no, ast.ImportFrom) and no.module and "tradutor_classico" in no.module:
                    violacoes.append(f"{ficheiro.relative_to(raiz)}: from {no.module}")
                elif isinstance(no, ast.Import):
                    for alias in no.names:
                        if "tradutor_classico" in alias.name:
                            violacoes.append(f"{ficheiro.relative_to(raiz)}: import {alias.name}")

    for rel in ("empacotadores/executavel_macos.py", "empacotadores/objeto_windows.py"):
        arvore = ast.parse((pacote_dir / rel).read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if isinstance(no, ast.ImportFrom) and no.module and "objeto_linux" in no.module:
                violacoes.append(f"{rel}: from {no.module}")

    assert violacoes == [], f"Violações de fronteira arquitetural: {violacoes}"
