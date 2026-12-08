"""Empacotador de executáveis Mach-O 64-bit (macOS x86-64 / ARM64) orientado pela tabela."""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path
from typing import Iterable

from empacotadores.abi import ConvencaoChamadaABI, validar_abi_resultado
from empacotadores.objeto_elf import _classificar_simbolos
from nucleo.erros import ErroEmpacotamento
from nucleo.modelo_ir import ResultadoBinario

_MH_MAGIC_64 = 0xFEEDFACF
_MH_OBJECT = 1
_MH_EXECUTE = 2
_CPU_TYPE_X86_64 = 16777223
_CPU_TYPE_ARM64 = 16777228
_MH_NOUNDEFS = 0x1
_MH_DYLDLINK = 0x4
_MH_TWOLEVEL = 0x80
_MH_PIE = 0x200000
_LC_SEGMENT_64 = 0x19
_LC_SYMTAB = 0x02
_LC_DYSYMTAB = 0x0B
_LC_LOAD_DYLIB = 0x0C
_LC_LOAD_DYLINKER = 0x0E
_LC_CODE_SIGNATURE = 0x1D
_LC_BUILD_VERSION = 0x32
_LC_MAIN = 0x80000028
_LC_DYLD_EXPORTS_TRIE = 0x80000033
_LC_DYLD_CHAINED_FIXUPS = 0x80000034
_S_ATTR_PURE_INSTRUCTIONS = 0x80000000
_S_ATTR_SOME_INSTRUCTIONS = 0x00000400

_N_UNDF = 0x00
_N_SECT = 0x0E
_N_EXT = 0x01

_MAPA_RELOCACOES_MACHO: dict[tuple[int, str], tuple[int, int, int]] = {
    (_CPU_TYPE_X86_64, "pc_rel_32"): (2, 1, 2),   # X86_64_RELOC_BRANCH
    (_CPU_TYPE_X86_64, "abs_64"): (0, 0, 3),      # X86_64_RELOC_UNSIGNED
    (_CPU_TYPE_ARM64, "call_26"): (2, 1, 2),      # ARM64_RELOC_BRANCH26
    (_CPU_TYPE_ARM64, "abs_64"): (0, 0, 3),       # ARM64_RELOC_UNSIGNED
}

_CSMAGIC_EMBEDDED_SIGNATURE = 0xFADE0CC0
_CSMAGIC_CODEDIRECTORY = 0xFADE0C02
_CS_ADHOC = 0x00000002
_CS_LINKER_SIGNED = 0x00020000
_CS_EXECSEG_MAIN_BINARY = 0x1


def _alinhar(valor: int, alinhamento: int) -> int:
    resto = valor % alinhamento
    return valor if resto == 0 else valor + (alinhamento - resto)


def _construir_assinatura_adhoc(
    dados_binario: bytes,
    ident: bytes = b"lusocodigo\x00",
    exec_seg_limit: int = 0,
) -> bytes:
    """Constrói um SuperBlob LC_CODE_SIGNATURE ad-hoc com hashes SHA-256 por página (v0x20400)."""
    code_limit = len(dados_binario)
    page_size = 4096
    n_code_slots = max(1, (code_limit + page_size - 1) // page_size)
    ident_offset = 88
    hash_offset = ident_offset + len(ident)
    cd_length = hash_offset + n_code_slots * 32

    hashes = bytearray()
    for idx in range(n_code_slots):
        inicio = idx * page_size
        fim = min(inicio + page_size, code_limit)
        hashes.extend(hashlib.sha256(dados_binario[inicio:fim]).digest())

    cd_header = struct.pack(
        ">IIIIIIIIIBBBBIIIIQQQQ",
        _CSMAGIC_CODEDIRECTORY,
        cd_length,
        0x00020400,
        _CS_ADHOC | _CS_LINKER_SIGNED,
        hash_offset,
        ident_offset,
        0,
        n_code_slots,
        code_limit,
        32,   # hashSize (SHA-256)
        2,    # hashType (CS_HASHTYPE_SHA256)
        0,    # platform
        12,   # pageSize (2^12 = 4096)
        0,    # spare2
        0,    # scatterOffset
        0,    # teamOffset
        0,    # spare3
        0,    # codeLimit64
        0,    # execSegBase
        exec_seg_limit,
        _CS_EXECSEG_MAIN_BINARY,
    )
    cd = cd_header + ident + bytes(hashes)
    super_len = 12 + 8 + len(cd)
    super_hdr = struct.pack(">III", _CSMAGIC_EMBEDDED_SIGNATURE, super_len, 1)
    blob_idx = struct.pack(">II", 0, 20)
    super_blob = super_hdr + blob_idx + cd
    return super_blob.ljust(_alinhar(len(super_blob), 16), b"\x00")


def empacotar_macho64_executavel(
    resultado: ResultadoBinario,
    ponto_entrada_simbolo: str | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> bytes:
    """Empacota código máquina de 64 bits num executável Mach-O 64-bit compatível com macOS."""
    if not resultado.codigo:
        raise ErroEmpacotamento("Não é possível gerar um executável Mach-O sem código máquina.")
    if abi is not None:
        validar_abi_resultado(resultado, abi)

    cfg_macho = resultado.tabela.formatos_binarios.get("macho")
    if not cfg_macho:
        raise ErroEmpacotamento(
            f"A tabela '{resultado.tabela.metadados.identificador}' não define "
            "metadados para o formato 'macho'."
        )

    tipo_cpu = int(cfg_macho["tipo_cpu"])
    subtipo_cpu = int(cfg_macho["subtipo_cpu"])
    vmaddr_base = int(str(cfg_macho.get("endereco_base_padrao", "0x100000000")), 16)

    offset_entrada = 0
    if ponto_entrada_simbolo is not None:
        if ponto_entrada_simbolo not in resultado.simbolos:
            raise ErroEmpacotamento(
                f"Símbolo de ponto de entrada '{ponto_entrada_simbolo}' não encontrado."
            )
        offset_entrada = resultado.simbolos[ponto_entrada_simbolo] - resultado.endereco_base
        if offset_entrada < 0 or offset_entrada >= len(resultado.codigo):
            raise ErroEmpacotamento(
                f"Deslocamento inválido ({offset_entrada}) para '{ponto_entrada_simbolo}'."
            )

    dyld_path = b"/usr/lib/dyld\x00"
    dylinker_size = _alinhar(12 + len(dyld_path), 8)  # 32
    dylib_path = b"/usr/lib/libSystem.B.dylib\x00"
    dylib_size = _alinhar(24 + len(dylib_path), 8)    # 56

    # 12 load commands compatíveis com dyld4 (macOS 12+ / Apple Silicon):
    # __PAGEZERO (72) + __TEXT (152) + __LINKEDIT (72) + LC_DYLD_CHAINED_FIXUPS (16)
    # + LC_DYLD_EXPORTS_TRIE (16) + LC_SYMTAB (24) + LC_DYSYMTAB (80)
    # + LC_LOAD_DYLINKER (32) + LC_LOAD_DYLIB (56) + LC_BUILD_VERSION (24)
    # + LC_MAIN (24) + LC_CODE_SIGNATURE (16) = 584
    sizeofcmds = 72 + 152 + 72 + 16 + 16 + 24 + 80 + dylinker_size + dylib_size + 24 + 24 + 16
    offset_codigo = _alinhar(32 + sizeofcmds, 16)  # 624 (0x270)
    tamanho_codigo = len(resultado.codigo)
    alinhamento_pagina = 16384 if resultado.tabela.metadados.identificador == "arm64" else 4096
    offset_linkedit = _alinhar(offset_codigo + tamanho_codigo, alinhamento_pagina)
    vmsize_text = offset_linkedit

    chained_fixups_bytes = struct.pack(
        "<7I4I",
        0,   # fixups_version
        28,  # starts_offset
        44,  # imports_offset
        44,  # symbols_offset
        0,   # imports_count
        1,   # imports_format (DYLD_CHAINED_IMPORT)
        0,   # symbols_format
        3,   # seg_count (__PAGEZERO, __TEXT, __LINKEDIT)
        0,
        0,
        0,
    ).ljust(48, b"\x00")
    exports_trie_bytes = b"\x00" * 16

    offset_chained = offset_linkedit
    offset_exports = offset_chained + len(chained_fixups_bytes)
    offset_codesig = _alinhar(offset_exports + len(exports_trie_bytes), 16)

    ident_sig = b"lusocodigo\x00"
    n_slots_sig = max(1, (offset_codesig + 4095) // 4096)
    tamanho_codesig_bruto = 12 + 8 + 88 + len(ident_sig) + n_slots_sig * 32
    tamanho_codesig = _alinhar(tamanho_codesig_bruto, 16)
    filesize_linkedit = (offset_codesig - offset_linkedit) + tamanho_codesig
    vmsize_linkedit = _alinhar(filesize_linkedit, alinhamento_pagina)

    mach_header = struct.pack(
        "<IiiIIIII",
        _MH_MAGIC_64,
        tipo_cpu,
        subtipo_cpu,
        _MH_EXECUTE,
        12,
        sizeofcmds,
        _MH_NOUNDEFS | _MH_DYLDLINK | _MH_TWOLEVEL | _MH_PIE,
        0,
    )

    seg_pagezero = struct.pack(
        "<II16sQQQQiiII",
        _LC_SEGMENT_64,
        72,
        b"__PAGEZERO".ljust(16, b"\x00"),
        0,
        vmaddr_base,
        0,
        0,
        0,
        0,
        0,
        0,
    )

    seg_text = struct.pack(
        "<II16sQQQQiiII",
        _LC_SEGMENT_64,
        152,
        b"__TEXT".ljust(16, b"\x00"),
        vmaddr_base,
        vmsize_text,
        0,
        offset_linkedit,
        5,              # r-x
        5,              # r-x
        1,
        0,
    )

    sec_text = struct.pack(
        "<16s16sQQIIIIIIII",
        b"__text".ljust(16, b"\x00"),
        b"__TEXT".ljust(16, b"\x00"),
        vmaddr_base + offset_codigo,
        tamanho_codigo,
        offset_codigo,
        4,              # align 2^4 = 16
        0,
        0,
        _S_ATTR_PURE_INSTRUCTIONS | _S_ATTR_SOME_INSTRUCTIONS,
        0,
        0,
        0,
    )

    seg_linkedit = struct.pack(
        "<II16sQQQQiiII",
        _LC_SEGMENT_64,
        72,
        b"__LINKEDIT".ljust(16, b"\x00"),
        vmaddr_base + vmsize_text,
        vmsize_linkedit,
        offset_linkedit,
        filesize_linkedit,
        1,              # r--
        1,              # r--
        0,
        0,
    )

    lc_chained = struct.pack(
        "<IIII", _LC_DYLD_CHAINED_FIXUPS, 16, offset_chained, len(chained_fixups_bytes)
    )
    lc_exports = struct.pack(
        "<IIII", _LC_DYLD_EXPORTS_TRIE, 16, offset_exports, len(exports_trie_bytes)
    )
    lc_symtab = struct.pack("<IIIIII", _LC_SYMTAB, 24, 0, 0, 0, 0)
    lc_dysymtab = struct.pack("<II", _LC_DYSYMTAB, 80) + (b"\x00" * 72)

    lc_dylinker = (
        struct.pack("<III", _LC_LOAD_DYLINKER, dylinker_size, 12) + dyld_path
    ).ljust(dylinker_size, b"\x00")

    lc_dylib = (
        struct.pack("<IIIIII", _LC_LOAD_DYLIB, dylib_size, 24, 2, 0x05210000, 0x00010000)
        + dylib_path
    ).ljust(dylib_size, b"\x00")

    lc_build_ver = struct.pack(
        "<IIIIII",
        _LC_BUILD_VERSION,
        24,
        1,              # PLATFORM_MACOS
        0x000E0000,     # macOS 14.0
        0x000E0000,     # SDK 14.0
        0,              # ntools
    )

    lc_main = struct.pack(
        "<IIQQ",
        _LC_MAIN,
        24,
        offset_codigo + offset_entrada,
        0,
    )

    lc_code_sig = struct.pack(
        "<IIII",
        _LC_CODE_SIGNATURE,
        16,
        offset_codesig,
        tamanho_codesig,
    )

    buf = bytearray()
    buf.extend(mach_header)
    buf.extend(seg_pagezero)
    buf.extend(seg_text)
    buf.extend(sec_text)
    buf.extend(seg_linkedit)
    buf.extend(lc_chained)
    buf.extend(lc_exports)
    buf.extend(lc_symtab)
    buf.extend(lc_dysymtab)
    buf.extend(lc_dylinker)
    buf.extend(lc_dylib)
    buf.extend(lc_build_ver)
    buf.extend(lc_main)
    buf.extend(lc_code_sig)
    buf.extend(b"\x00" * (offset_codigo - len(buf)))
    buf.extend(resultado.codigo)
    buf.extend(b"\x00" * (offset_linkedit - len(buf)))
    buf.extend(chained_fixups_bytes)
    buf.extend(exports_trie_bytes)
    buf.extend(b"\x00" * (offset_codesig - len(buf)))
    assinatura = _construir_assinatura_adhoc(
        bytes(buf), ident=ident_sig, exec_seg_limit=vmsize_text
    )
    buf.extend(assinatura)
    return bytes(buf)


def gravar_macho64_executavel(
    resultado: ResultadoBinario,
    caminho_saida: Path,
    ponto_entrada_simbolo: str | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> Path:
    """Grava o executável Mach-O 64-bit num ficheiro em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(
        empacotar_macho64_executavel(
            resultado, ponto_entrada_simbolo=ponto_entrada_simbolo, abi=abi
        )
    )
    return caminho_saida


def empacotar_macho64_objeto(
    resultado: ResultadoBinario,
    simbolos_globais: Iterable[str] | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> bytes:
    """Empacota código máquina numa unidade objeto relocável Mach-O 64-bit (MH_OBJECT)."""
    if not resultado.codigo:
        raise ErroEmpacotamento("Não é possível gerar um ficheiro objeto Mach-O sem código máquina.")
    if abi is not None:
        validar_abi_resultado(resultado, abi)

    cfg_macho = resultado.tabela.formatos_binarios.get("macho")
    if not cfg_macho:
        raise ErroEmpacotamento(
            f"A tabela '{resultado.tabela.metadados.identificador}' não define "
            "metadados para o formato 'macho'."
        )

    tipo_cpu = int(cfg_macho["tipo_cpu"])
    subtipo_cpu = int(cfg_macho["subtipo_cpu"])

    strtab = bytearray(b"\x00")
    symtab = bytearray()
    mapa_sym_idx: dict[str, int] = {}

    def _adicionar_nlist(nome: str, n_type: int, n_sect: int, n_value: int) -> None:
        n_strx = len(strtab)
        strtab.extend(nome.encode("utf-8") + b"\x00")
        mapa_sym_idx[nome] = len(symtab) // 16
        symtab.extend(struct.pack("<IBBHQ", n_strx, n_type, n_sect, 0, n_value))

    locais, globais, externos = _classificar_simbolos(resultado, simbolos_globais)
    for nome, endereco_abs in locais:
        _adicionar_nlist(nome, _N_SECT, 1, max(0, endereco_abs - resultado.endereco_base))
    for nome, endereco_abs in globais:
        _adicionar_nlist(
            nome, _N_SECT | _N_EXT, 1, max(0, endereco_abs - resultado.endereco_base)
        )
    for nome in externos:
        _adicionar_nlist(nome, _N_UNDF | _N_EXT, 0, 0)

    relocs_bytes = bytearray()
    for rel in resultado.relocacoes:
        if rel.simbolo not in mapa_sym_idx:
            raise ErroEmpacotamento(
                f"Símbolo de relocação '{rel.simbolo}' ausente na tabela de símbolos Mach-O."
            )
        info_rel = _MAPA_RELOCACOES_MACHO.get((tipo_cpu, rel.tipo))
        if info_rel is None:
            raise ErroEmpacotamento(
                f"Relocação Mach-O não suportada: cpu={tipo_cpu}, tipo='{rel.tipo}'."
            )
        r_type, r_pcrel, r_length = info_rel
        r_symbolnum = mapa_sym_idx[rel.simbolo]
        r_info = (
            (r_symbolnum & 0xFFFFFF)
            | ((r_pcrel & 0x1) << 24)
            | ((r_length & 0x3) << 25)
            | (1 << 27)  # r_extern = 1
            | ((r_type & 0xF) << 28)
        )
        relocs_bytes.extend(struct.pack("<iI", rel.offset, r_info))

    while len(strtab) % 4 != 0:
        strtab.append(0)

    sizeofcmds = 152 + 24  # LC_SEGMENT_64 (72 + 80) + LC_SYMTAB (24)
    offset_codigo = _alinhar(32 + sizeofcmds, 16)
    tamanho_codigo = len(resultado.codigo)
    nreloc = len(resultado.relocacoes)
    offset_relocs = _alinhar(offset_codigo + tamanho_codigo, 4) if nreloc > 0 else 0
    fim_relocs = (offset_relocs + len(relocs_bytes)) if nreloc > 0 else (offset_codigo + tamanho_codigo)
    offset_symtab = _alinhar(fim_relocs, 8)
    num_syms = len(symtab) // 16
    offset_strtab = offset_symtab + len(symtab)

    mach_header = struct.pack(
        "<IiiIIIII",
        _MH_MAGIC_64,
        tipo_cpu,
        subtipo_cpu,
        _MH_OBJECT,
        2,
        sizeofcmds,
        0,
        0,
    )

    seg_cmd = struct.pack(
        "<II16sQQQQiiII",
        _LC_SEGMENT_64,
        152,
        b"".ljust(16, b"\x00"),
        0,
        tamanho_codigo,
        offset_codigo,
        tamanho_codigo,
        7,  # maxprot: rwx
        7,  # initprot: rwx
        1,
        0,
    )

    sec_text = struct.pack(
        "<16s16sQQIIIIIIII",
        b"__text".ljust(16, b"\x00"),
        b"__TEXT".ljust(16, b"\x00"),
        0,
        tamanho_codigo,
        offset_codigo,
        4,  # align 2^4 = 16
        offset_relocs,
        nreloc,
        _S_ATTR_PURE_INSTRUCTIONS | _S_ATTR_SOME_INSTRUCTIONS,
        0,
        0,
        0,
    )

    lc_symtab = struct.pack(
        "<IIIIII",
        _LC_SYMTAB,
        24,
        offset_symtab,
        num_syms,
        offset_strtab,
        len(strtab),
    )

    buf = bytearray()
    buf.extend(mach_header)
    buf.extend(seg_cmd)
    buf.extend(sec_text)
    buf.extend(lc_symtab)
    buf.extend(b"\x00" * (offset_codigo - len(buf)))
    buf.extend(resultado.codigo)
    if nreloc > 0:
        buf.extend(b"\x00" * (offset_relocs - len(buf)))
        buf.extend(relocs_bytes)
    buf.extend(b"\x00" * (offset_symtab - len(buf)))
    buf.extend(symtab)
    buf.extend(strtab)
    return bytes(buf)


def gravar_macho64_objeto(
    resultado: ResultadoBinario,
    caminho_saida: Path,
    simbolos_globais: Iterable[str] | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> Path:
    """Grava o ficheiro objeto relocável Mach-O 64-bit (.o) em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(
        empacotar_macho64_objeto(
            resultado, simbolos_globais=simbolos_globais, abi=abi
        )
    )
    return caminho_saida
