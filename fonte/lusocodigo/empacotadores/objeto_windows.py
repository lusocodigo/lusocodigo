"""Empacotador de ficheiros objeto relocáveis no Formato Comum de Ficheiros Objeto de 64 dígitos binários (extensão .obj) para Windows."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Iterable

from lusocodigo.nucleo.convencao_chamada import ConvencaoChamadaABI, validar_abi_resultado
from lusocodigo.empacotadores.comum import classificar_simbolos
from lusocodigo.nucleo.erros import ErroEmpacotamento
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario

# Constantes de cabeçalho, secção, relocações e tabela de símbolos do formato objeto do Windows.
_IMAGE_FILE_MACHINE_AMD64 = 0x8664       # Arquitetura de 64 dígitos binários (IMAGE_FILE_MACHINE_AMD64)
_IMAGE_SCN_CNT_CODE = 0x00000020         # A secção contém código executável (IMAGE_SCN_CNT_CODE)
_IMAGE_SCN_ALIGN_16BYTES = 0x00500000    # Alinhamento da secção a 16 octetos (IMAGE_SCN_ALIGN_16BYTES)
_IMAGE_SCN_MEM_EXECUTE = 0x20000000      # Memória executável (IMAGE_SCN_MEM_EXECUTE)
_IMAGE_SCN_MEM_READ = 0x40000000         # Memória legível (IMAGE_SCN_MEM_READ)
_IMAGE_REL_AMD64_ADDR64 = 1              # Relocação absoluta de 64 dígitos binários (IMAGE_REL_AMD64_ADDR64)
_IMAGE_REL_AMD64_REL32 = 4               # Relocação relativa de 32 dígitos binários ao ponteiro de instrução (IMAGE_REL_AMD64_REL32)
_MAPA_RELOCACOES_COFF: dict[str, int] = {
    "pc_rel_32": _IMAGE_REL_AMD64_REL32,
    "abs_64": _IMAGE_REL_AMD64_ADDR64,
}
_IMAGE_SYM_CLASS_EXTERNAL = 2            # Símbolo visível externamente ou indefinido (IMAGE_SYM_CLASS_EXTERNAL)
_IMAGE_SYM_CLASS_STATIC = 3              # Símbolo estático/local à unidade objeto (IMAGE_SYM_CLASS_STATIC)


def empacotar_coff64_objeto(
    resultado: ResultadoBinario,
    simbolos_globais: Iterable[str] | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> bytes:
    """Empacota código máquina de 64 dígitos binários (x86-64) numa unidade objeto no Formato Comum de Ficheiros Objeto (extensão .obj) compatível com os ligadores do Windows (link.exe e lld-link)."""
    if not resultado.codigo:
        raise ErroEmpacotamento("Não é possível gerar um ficheiro objeto COFF sem código máquina.")
    if resultado.tabela.metadados.identificador != "x86_64":
        raise ErroEmpacotamento(
            f"Empacotador COFF64 requer arquitetura 'x86_64' (obtido '{resultado.tabela.metadados.identificador}')."
        )
    if abi is not None:
        validar_abi_resultado(resultado, abi)

    # Os primeiros 4 octetos da tabela de cadeias de texto reservam espaço para o tamanho total em octetos.
    strtab = bytearray(4)
    symtab = bytearray()
    mapa_sym_idx: dict[str, int] = {}

    def _adicionar_simbolo(nome: str, valor: int, secao: int, storage_class: int) -> None:
        nome_b = nome.encode("utf-8")
        # Nomes até 8 octetos são guardados diretamente no registo do símbolo; nomes maiores usam (0, deslocamento) na tabela de cadeias.
        if len(nome_b) <= 8:
            campo_nome = nome_b.ljust(8, b"\x00")
        else:
            off_str = len(strtab)
            strtab.extend(nome_b + b"\x00")
            campo_nome = struct.pack("<II", 0, off_str)
        # Cada entrada na tabela de símbolos tem exatamente 18 octetos; o tipo 0x20 identifica uma função.
        mapa_sym_idx[nome] = len(symtab) // 18
        symtab.extend(
            struct.pack("<8sIHHBB", campo_nome, valor, secao, 0x20, storage_class, 0)
        )

    # Regista símbolos locais (secção 1 = código.text), globais exportados (secção 1) e externos indefinidos (secção 0).
    locais, globais, externos = classificar_simbolos(resultado, simbolos_globais)
    for nome, endereco_abs in locais:
        val_rel = max(0, endereco_abs - resultado.endereco_base)
        _adicionar_simbolo(nome, val_rel, 1, _IMAGE_SYM_CLASS_STATIC)

    for nome, endereco_abs in globais:
        val_rel = max(0, endereco_abs - resultado.endereco_base)
        _adicionar_simbolo(nome, val_rel, 1, _IMAGE_SYM_CLASS_EXTERNAL)

    for nome in externos:
        _adicionar_simbolo(nome, 0, 0, _IMAGE_SYM_CLASS_EXTERNAL)

    if len(resultado.relocacoes) >= 65536:
        raise ErroEmpacotamento(
            f"Número de relocações COFF ({len(resultado.relocacoes)}) excede o limite de 65535."
        )

    # Cada registo de relocação ocupa 10 octetos: deslocamento (4), índice do símbolo (4) e tipo de relocação (2).
    relocs_bytes = bytearray()
    for rel in resultado.relocacoes:
        if rel.simbolo not in mapa_sym_idx:
            raise ErroEmpacotamento(
                f"Símbolo de relocação '{rel.simbolo}' ausente na tabela de símbolos COFF."
            )
        tipo_rel = _MAPA_RELOCACOES_COFF.get(rel.tipo)
        if tipo_rel is None:
            raise ErroEmpacotamento(f"Tipo de relocação COFF não suportado: '{rel.tipo}'.")
        relocs_bytes.extend(
            struct.pack("<IIH", rel.offset, mapa_sym_idx[rel.simbolo], tipo_rel)
        )

    # Atualiza o cabeçalho de 4 octetos da tabela de cadeias de texto com o tamanho final.
    struct.pack_into("<I", strtab, 0, len(strtab))

    # Disposição do ficheiro objeto: cabeçalho principal (20 octetos) + cabeçalho da secção de código (.text, 40 octetos) + código + relocações + símbolos + cadeias.
    off_raw_text = 20 + 40
    off_relocs = off_raw_text + len(resultado.codigo) if relocs_bytes else 0
    off_symtab = off_raw_text + len(resultado.codigo) + len(relocs_bytes)
    num_symbols = len(symtab) // 18

    # Cabeçalho principal do ficheiro objeto (IMAGE_FILE_HEADER, 20 octetos).
    coff_hdr = struct.pack(
        "<HHIIIHH",
        _IMAGE_FILE_MACHINE_AMD64,
        1,
        0,
        off_symtab,
        num_symbols,
        0,
        0,
    )

    # Cabeçalho da secção única de código executável (.text, IMAGE_SECTION_HEADER, 40 octetos).
    sec_text = struct.pack(
        "<8sIIIIIIHHI",
        b".text\x00\x00\x00",
        0,
        0,
        len(resultado.codigo),
        off_raw_text,
        off_relocs,
        0,
        len(resultado.relocacoes),
        0,
        _IMAGE_SCN_CNT_CODE | _IMAGE_SCN_ALIGN_16BYTES | _IMAGE_SCN_MEM_EXECUTE | _IMAGE_SCN_MEM_READ,
    )

    return coff_hdr + sec_text + resultado.codigo + bytes(relocs_bytes) + bytes(symtab) + bytes(strtab)


def gravar_coff64_objeto(
    resultado: ResultadoBinario,
    caminho_saida: Path,
    simbolos_globais: Iterable[str] | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> Path:
    """Grava o ficheiro objeto no Formato Comum de Ficheiros Objeto de 64 dígitos binários (extensão .obj) em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(
        empacotar_coff64_objeto(resultado, simbolos_globais=simbolos_globais, abi=abi)
    )
    return caminho_saida
