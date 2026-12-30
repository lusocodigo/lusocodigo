"""Empacotador de executáveis e objetos no Formato de Objeto Mach de 64 dígitos binários (formato macOS 64-bit, para macOS x86-64 e ARM64) orientado pela tabela."""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path
from typing import Iterable

from lusocodigo.nucleo.convencao_chamada import ConvencaoChamadaABI, validar_abi_resultado
from lusocodigo.empacotadores.comum import alinhar, classificar_simbolos
from lusocodigo.nucleo.erros import ErroEmpacotamento
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario

# Constantes do cabeçalho principal, tipos de processador e bandeiras de ficheiro do formato de objeto Mach de 64 dígitos binários.
_MH_MAGIC_64 = 0xFEEDFACF                 # Assinatura mágica de 64 dígitos binários (MH_MAGIC_64)
_MH_OBJECT = 1                            # Ficheiro objeto relocável (MH_OBJECT)
_MH_EXECUTE = 2                           # Ficheiro executável (MH_EXECUTE)
_CPU_TYPE_X86_64 = 16777223               # Processador de 64 dígitos binários (CPU_TYPE_X86_64)
_CPU_TYPE_ARM64 = 16777228                # Processador ARM de 64 dígitos binários (CPU_TYPE_ARM64)
_MH_NOUNDEFS = 0x1                        # Sem referências indefinidas pendentes (MH_NOUNDEFS)
_MH_DYLDLINK = 0x4                        # Preparado para o ligador dinâmico do macOS (MH_DYLDLINK)
_MH_TWOLEVEL = 0x80                       # Espaço de nomes a dois níveis (MH_TWOLEVEL)
_MH_PIE = 0x200000                        # Executável independente de posição (MH_PIE)

# Identificadores dos comandos de carregamento que estruturam segmentos, símbolos e arranque.
_LC_SEGMENT_64 = 0x19                     # Mapeamento de segmento de 64 dígitos binários (LC_SEGMENT_64)
_LC_SYMTAB = 0x02                         # Tabela de símbolos estática (LC_SYMTAB)
_LC_DYSYMTAB = 0x0B                       # Tabela de símbolos dinâmica (LC_DYSYMTAB)
_LC_LOAD_DYLIB = 0x0C                     # Dependência de biblioteca dinâmica (LC_LOAD_DYLIB)
_LC_LOAD_DYLINKER = 0x0E                  # Caminho do ligador dinâmico (LC_LOAD_DYLINKER)
_LC_CODE_SIGNATURE = 0x1D                 # Localização da assinatura de código (LC_CODE_SIGNATURE)
_LC_BUILD_VERSION = 0x32                  # Plataforma e versão mínima de construção (LC_BUILD_VERSION)
_LC_MAIN = 0x80000028                     # Deslocamento do ponto de entrada principal (LC_MAIN)
_LC_DYLD_EXPORTS_TRIE = 0x80000033        # Árvore de símbolos exportados (LC_DYLD_EXPORTS_TRIE)
_LC_DYLD_CHAINED_FIXUPS = 0x80000034      # Tabela encadeada de correções de ligação (LC_DYLD_CHAINED_FIXUPS)

# Atributos de secção e classificações de entradas da tabela de símbolos (n_type).
_S_ATTR_PURE_INSTRUCTIONS = 0x80000000    # A secção contém apenas instruções de máquina
_S_ATTR_SOME_INSTRUCTIONS = 0x00000400    # A secção contém instruções executáveis

_N_UNDF = 0x00                            # Símbolo indefinido (N_UNDF)
_N_SECT = 0x0E                            # Símbolo definido numa secção (N_SECT)
_N_EXT = 0x01                             # Símbolo visível externamente (N_EXT)

# Mapeamento entre (tipo de processador, tipo interno de relocação) e (r_type, r_pcrel, r_length) do formato formato macOS.
_MAPA_RELOCACOES_MACHO: dict[tuple[int, str], tuple[int, int, int]] = {
    (_CPU_TYPE_X86_64, "pc_rel_32"): (2, 1, 2),   # Ramificação relativa de 64 dígitos binários (x86-64, X86_64_RELOC_BRANCH)
    (_CPU_TYPE_X86_64, "abs_64"): (0, 0, 3),      # Endereço absoluto de 64 dígitos binários (x86-64, X86_64_RELOC_UNSIGNED)
    (_CPU_TYPE_ARM64, "call_26"): (2, 1, 2),      # Ramificação de 26 dígitos binários (ARM64, ARM64_RELOC_BRANCH26)
    (_CPU_TYPE_ARM64, "abs_64"): (0, 0, 3),       # Endereço absoluto de 64 dígitos binários (ARM64, ARM64_RELOC_UNSIGNED)
}

# Constantes da assinatura digital local exigida pelo macOS em arquitetura ARM de 64 dígitos binários (ARM64 / Apple Silicon).
_CSMAGIC_EMBEDDED_SIGNATURE = 0xFADE0CC0
_CSMAGIC_CODEDIRECTORY = 0xFADE0C02
_CS_ADHOC = 0x00000002
_CS_LINKER_SIGNED = 0x00020000
_CS_EXECSEG_MAIN_BINARY = 0x1


def _construir_assinatura_adhoc(
    dados_binario: bytes,
    ident: bytes = b"lusocodigo\x00",
    exec_seg_limit: int = 0,
) -> bytes:
    """Constrói um superbloco de assinatura digital local (SuperBlob LC_CODE_SIGNATURE) com resumos criptográficos por página (versão 0x20400)."""
    # Divide todo o executável anterior à assinatura em páginas de 4 KiB e calcula um resumo criptográfico por página.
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

    # O diretório de código (CodeDirectory) e o superbloco envolvente (SuperBlob) usam sempre ordem grande-endian.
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
        32,   # Tamanho do resumo criptográfico em octetos (hashSize, SHA-256)
        2,    # Algoritmo do resumo criptográfico (hashType: CS_HASHTYPE_SHA256)
        0,    # Identificador de plataforma (platform)
        12,   # Tamanho de página em potência de dois: 2^12 = 4096 octetos (pageSize)
        0,    # Campo reservado (spare2)
        0,    # Deslocamento da tabela de dispersão, não usada (scatterOffset)
        0,    # Deslocamento do identificador de equipa, não usado (teamOffset)
        0,    # Campo reservado (spare3)
        0,    # Limite de código em 64 dígitos binários, não usado (codeLimit64)
        0,    # Base do segmento executável (execSegBase)
        exec_seg_limit,
        _CS_EXECSEG_MAIN_BINARY,
    )
    cd = cd_header + ident + bytes(hashes)
    super_len = 12 + 8 + len(cd)
    super_hdr = struct.pack(">III", _CSMAGIC_EMBEDDED_SIGNATURE, super_len, 1)
    blob_idx = struct.pack(">II", 0, 20)
    super_blob = super_hdr + blob_idx + cd
    return super_blob.ljust(alinhar(len(super_blob), 16), b"\x00")


_DYLD_CHAINED_PTR_64 = 2
_MARCADOR_MACHO_DATA = 0x4C55534F4D414300  # "LUSOMAC\0"


def _construir_chained_fixups_grafico(
    alinhamento_pagina: int,
    vmsize_text: int,
) -> tuple[bytes, bytes]:
    """Constrói LC_DYLD_CHAINED_FIXUPS e o conteúdo inicial do segmento __DATA para gráficos 2D no macOS."""
    # 18 símbolos importados: (ordinal da biblioteca 1..4, nome C)
    importacoes: list[tuple[int, bytes]] = [
        (1, b"_usleep\x00"),
        (2, b"_objc_getClass\x00"),
        (2, b"_sel_registerName\x00"),
        (2, b"_objc_msgSend\x00"),
        (3, b"_CGColorSpaceCreateDeviceRGB\x00"),
        (3, b"_CGDataProviderCreateWithData\x00"),
        (3, b"_CGImageCreate\x00"),
        (3, b"_CGContextDrawImage\x00"),
        (3, b"_CGImageRelease\x00"),
        (3, b"_CGDataProviderRelease\x00"),
        (1, b"_gettimeofday\x00"),
        (1, b"_open\x00"),
        (1, b"_read\x00"),
        (1, b"_write\x00"),
        (1, b"_close\x00"),
        (1, b"_mkdir\x00"),
        (1, b"_getenv\x00"),
        (1, b"__NSGetExecutablePath\x00"),
    ]

    # Segmento __DATA (1 página): as primeiras 18 entradas de 8 octetos contêm ponteiros encadeados de ligação.
    data_bytes = bytearray(alinhamento_pagina)
    for idx in range(len(importacoes)):
        nxt = 2 if idx < len(importacoes) - 1 else 0
        # dyld_chained_ptr_64_bind: bit63=1 (bind), bits51..62=next, bits0..23=ordinal
        val = (1 << 63) | (nxt << 51) | idx
        struct.pack_into("<Q", data_bytes, idx * 8, val)

    # Tabela de nomes de símbolos e entradas dyld_chained_import (4 octetos cada).
    syms_pool = bytearray()
    imports_tbl = bytearray()
    for lib_ord, nome in importacoes:
        name_off = len(syms_pool)
        syms_pool.extend(nome)
        # lib_ordinal (8 bits) | weak_import (1 bit) | name_offset (23 bits)
        entry = (lib_ord & 0xFF) | ((name_off & 0x7FFFFF) << 9)
        imports_tbl.extend(struct.pack("<I", entry))

    # dyld_chained_starts_in_segment para __DATA (24 octetos + 2 octetos de page_start)
    seg_data_hdr = struct.pack(
        "<IHHQIIHH",
        24,                 # size
        alinhamento_pagina, # page_size
        _DYLD_CHAINED_PTR_64,
        vmsize_text,        # segment_offset
        0,                  # max_valid_pointer
        1,                  # page_count
        0,                  # page_start[0] = offset 0
        0,                  # padding
    )
    seg_starts_blob = bytearray(struct.pack("<IIIII", 4, 0, 0, 20, 0)) + seg_data_hdr
    # Alinha starts_blob a 4 octetos
    while len(seg_starts_blob) % 4 != 0:
        seg_starts_blob.append(0)

    starts_offset = 28
    imports_offset = starts_offset + len(seg_starts_blob)
    symbols_offset = imports_offset + len(imports_tbl)

    header = struct.pack(
        "<7I",
        0,              # fixups_version
        starts_offset,
        imports_offset,
        symbols_offset,
        len(importacoes),
        1,              # DYLD_CHAINED_IMPORT
        0,              # symbols_format
    )
    fixups = header + bytes(seg_starts_blob) + bytes(imports_tbl) + bytes(syms_pool)
    while len(fixups) % 8 != 0:
        fixups += b"\x00"
    return fixups, bytes(data_bytes)


def empacotar_macho64_executavel(
    resultado: ResultadoBinario,
    ponto_entrada_simbolo: str | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
    com_importacoes_graficas: bool | None = None,
) -> bytes:
    """Empacota código máquina de 64 dígitos binários num executável no Formato de Objeto Mach (macOS) de 64 dígitos binários."""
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

    # Deteta automaticamente se o programa usa janela 2D nativa (AppKit e CoreGraphics).
    if com_importacoes_graficas is None:
        com_importacoes_graficas = (
            "__janela_criar" in resultado.simbolos
            or "__tecla_premida" in resultado.simbolos
            or "__esperar_milissegundos" in resultado.simbolos
            or "__armazenamento_guardar" in resultado.simbolos
            or "__armazenamento_ler" in resultado.simbolos
        )

    # Caminhos do ligador dinâmico e das bibliotecas do sistema no macOS.
    dyld_path = b"/usr/lib/dyld\x00"
    dylinker_size = alinhar(12 + len(dyld_path), 8)  # 32 octetos alinhados a 8

    dylibs_paths: list[bytes] = [b"/usr/lib/libSystem.B.dylib\x00"]
    if com_importacoes_graficas:
        dylibs_paths.extend(
            [
                b"/usr/lib/libobjc.A.dylib\x00",
                b"/System/Library/Frameworks/CoreGraphics.framework/Versions/A/CoreGraphics\x00",
                b"/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit\x00",
            ]
        )
    dylib_cmds = bytearray()
    for p_dylib in dylibs_paths:
        sz_d = alinhar(24 + len(p_dylib), 8)
        dylib_cmds.extend(
            (struct.pack("<IIIIII", _LC_LOAD_DYLIB, sz_d, 24, 2, 0x05210000, 0x00010000) + p_dylib).ljust(sz_d, b"\x00")
        )

    alinhamento_pagina = 16384 if resultado.tabela.metadados.identificador == "arm64" else 4096

    if com_importacoes_graficas:
        # 16 comandos: __PAGEZERO (72) + __TEXT (152) + __DATA (152) + __LINKEDIT (72) + ... + 4 LC_LOAD_DYLIB
        ncmds = 12 + (len(dylibs_paths) - 1) + 1
        sizeofcmds = 72 + 152 + 152 + 72 + 16 + 16 + 24 + 80 + dylinker_size + len(dylib_cmds) + 24 + 24 + 16
    else:
        ncmds = 12
        sizeofcmds = 72 + 152 + 72 + 16 + 16 + 24 + 80 + dylinker_size + len(dylib_cmds) + 24 + 24 + 16

    offset_codigo = alinhar(32 + sizeofcmds, 16)
    codigo_bytes = bytearray(resultado.codigo)
    tamanho_codigo = len(codigo_bytes)
    vmsize_text = alinhar(offset_codigo + tamanho_codigo, alinhamento_pagina)

    if com_importacoes_graficas:
        offset_data = vmsize_text
        vmsize_data = alinhamento_pagina
        vmaddr_data = vmaddr_base + vmsize_text
        # Substitui movabs rax, _MARCADOR_MACHO_DATA (48 B8 <imm64>) por lea rax, [rip + disp32] + 3x NOP (compatível com PIE/ASLR).
        marcador_bytes = struct.pack("<Q", _MARCADOR_MACHO_DATA)
        pos_m = codigo_bytes.find(marcador_bytes)
        while pos_m != -1:
            if pos_m >= 2 and codigo_bytes[pos_m - 2] == 0x48 and codigo_bytes[pos_m - 1] == 0xB8:
                inst_off = pos_m - 2
                disp32 = vmsize_text - (offset_codigo + inst_off + 7)
                codigo_bytes[inst_off : inst_off + 10] = (
                    b"\x48\x8d\x05" + struct.pack("<i", disp32) + b"\x90\x90\x90"
                )
            else:
                struct.pack_into("<Q", codigo_bytes, pos_m, vmaddr_data)
            pos_m = codigo_bytes.find(marcador_bytes, pos_m + 8)
        offset_linkedit = offset_data + vmsize_data
        chained_fixups_bytes, data_bytes = _construir_chained_fixups_grafico(
            alinhamento_pagina, vmsize_text
        )
    else:
        offset_data = 0
        vmsize_data = 0
        vmaddr_data = 0
        data_bytes = b""
        offset_linkedit = vmsize_text
        chained_fixups_bytes = struct.pack(
            "<7I4I",
            0, 28, 44, 44, 0, 1, 0, 3, 0, 0, 0,
        ).ljust(48, b"\x00")

    exports_trie_bytes = b"\x00" * 16

    offset_chained = offset_linkedit
    offset_exports = offset_chained + len(chained_fixups_bytes)
    offset_codesig = alinhar(offset_exports + len(exports_trie_bytes), 16)

    # Calcula previamente o tamanho da assinatura digital para fechar os limites do segmento de ligação (__LINKEDIT).
    ident_sig = b"lusocodigo\x00"
    n_slots_sig = max(1, (offset_codesig + 4095) // 4096)
    tamanho_codesig_bruto = 12 + 8 + 88 + len(ident_sig) + n_slots_sig * 32
    tamanho_codesig = alinhar(tamanho_codesig_bruto, 16)
    filesize_linkedit = (offset_codesig - offset_linkedit) + tamanho_codesig
    vmsize_linkedit = alinhar(filesize_linkedit, alinhamento_pagina)

    # Cabeçalho principal do executável (mach_header_64, 32 octetos).
    mach_header = struct.pack(
        "<IiiIIIII",
        _MH_MAGIC_64,
        tipo_cpu,
        subtipo_cpu,
        _MH_EXECUTE,
        ncmds,
        sizeofcmds,
        _MH_NOUNDEFS | _MH_DYLDLINK | _MH_TWOLEVEL | _MH_PIE,
        0,
    )

    # Segmento de página nula (__PAGEZERO): região não mapeada a partir do endereço 0 para intercetar desreferências de ponteiros nulos.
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

    # Segmento de código (__TEXT): mapeia cabeçalhos e código máquina com permissões de leitura e execução (r-x).
    seg_text = struct.pack(
        "<II16sQQQQiiII",
        _LC_SEGMENT_64,
        152,
        b"__TEXT".ljust(16, b"\x00"),
        vmaddr_base,
        vmsize_text,
        0,
        vmsize_text,
        5,              # Proteção máxima: leitura e execução (r-x)
        5,              # Proteção inicial: leitura e execução (r-x)
        1,
        0,
    )

    # Secção de instruções (__text) contida no segmento de código (__TEXT): guarda exclusivamente as instruções compiladas.
    sec_text = struct.pack(
        "<16s16sQQIIIIIIII",
        b"__text".ljust(16, b"\x00"),
        b"__TEXT".ljust(16, b"\x00"),
        vmaddr_base + offset_codigo,
        tamanho_codigo,
        offset_codigo,
        4,              # Alinhamento em potência de dois: 2^4 = 16 octetos (align)
        0,
        0,
        _S_ATTR_PURE_INSTRUCTIONS | _S_ATTR_SOME_INSTRUCTIONS,
        0,
        0,
        0,
    )

    # Segmento de dados (__DATA) opcional para importações gráficas e estado de teclas.
    seg_data_cmd = b""
    if com_importacoes_graficas:
        seg_data = struct.pack(
            "<II16sQQQQiiII",
            _LC_SEGMENT_64,
            152,
            b"__DATA".ljust(16, b"\x00"),
            vmaddr_data,
            vmsize_data,
            offset_data,
            vmsize_data,
            3,              # Proteção: leitura e escrita (rw-)
            3,
            1,
            0,
        )
        sec_got = struct.pack(
            "<16s16sQQIIIIIIII",
            b"__got".ljust(16, b"\x00"),
            b"__DATA".ljust(16, b"\x00"),
            vmaddr_data,
            88,
            offset_data,
            3,              # 2^3 = 8 octetos
            0,
            0,
            0,
            0,
            0,
            0,
        )
        seg_data_cmd = seg_data + sec_got

    # Segmento de ligação (__LINKEDIT): dados de ligação e assinatura apenas de leitura (r--), sempre alinhado a página.
    seg_linkedit = struct.pack(
        "<II16sQQQQiiII",
        _LC_SEGMENT_64,
        72,
        b"__LINKEDIT".ljust(16, b"\x00"),
        vmaddr_base + vmsize_text + vmsize_data,
        vmsize_linkedit,
        offset_linkedit,
        filesize_linkedit,
        1,              # Proteção máxima: apenas leitura (r--)
        1,              # Proteção inicial: apenas leitura (r--)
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

    lc_build_ver = struct.pack(
        "<IIIIII",
        _LC_BUILD_VERSION,
        24,
        1,              # Plataforma de destino: macOS (PLATFORM_MACOS)
        0x000E0000,     # Versão mínima suportada do sistema operativo: macOS 14.0 (minos)
        0x000E0000,     # Versão do conjunto de desenvolvimento de software: macOS 14.0 (SDK)
        0,              # Número de ferramentas registadas no cabeçalho (ntools)
    )

    # Ponto de entrada relativo ao início do segmento de código (__TEXT, correspondendo no ficheiro a offset_codigo + offset_entrada).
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

    # Constrói o binário completo com preenchimento nulo entre blocos e anexa no fim a assinatura sobre os octetos anteriores.
    buf = bytearray()
    buf.extend(mach_header)
    buf.extend(seg_pagezero)
    buf.extend(seg_text)
    buf.extend(sec_text)
    if seg_data_cmd:
        buf.extend(seg_data_cmd)
    buf.extend(seg_linkedit)
    buf.extend(lc_chained)
    buf.extend(lc_exports)
    buf.extend(lc_symtab)
    buf.extend(lc_dysymtab)
    buf.extend(lc_dylinker)
    buf.extend(dylib_cmds)
    buf.extend(lc_build_ver)
    buf.extend(lc_main)
    buf.extend(lc_code_sig)
    buf.extend(b"\x00" * (offset_codigo - len(buf)))
    buf.extend(codigo_bytes)
    if com_importacoes_graficas:
        buf.extend(b"\x00" * (offset_data - len(buf)))
        buf.extend(data_bytes)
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
    com_importacoes_graficas: bool | None = None,
) -> Path:
    """Grava o executável no Formato de Objeto Mach de 64 dígitos binários (formato macOS 64-bit) num ficheiro em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(
        empacotar_macho64_executavel(
            resultado,
            ponto_entrada_simbolo=ponto_entrada_simbolo,
            abi=abi,
            com_importacoes_graficas=com_importacoes_graficas,
        )
    )
    return caminho_saida


def empacotar_macho64_objeto(
    resultado: ResultadoBinario,
    simbolos_globais: Iterable[str] | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> bytes:
    """Empacota código máquina numa unidade objeto relocável no Formato de Objeto Mach de 64 dígitos binários (formato macOS 64-bit, tipo MH_OBJECT)."""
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

    # Tabela de nomes de símbolos (strtab) e tabela de entradas de 16 octetos (nlist_64).
    strtab = bytearray(b"\x00")
    symtab = bytearray()
    mapa_sym_idx: dict[str, int] = {}

    def _adicionar_nlist(nome: str, n_type: int, n_sect: int, n_value: int) -> None:
        n_strx = len(strtab)
        strtab.extend(nome.encode("utf-8") + b"\x00")
        mapa_sym_idx[nome] = len(symtab) // 16
        symtab.extend(struct.pack("<IBBHQ", n_strx, n_type, n_sect, 0, n_value))

    # Regista símbolos locais (secção 1), globais exportados (N_EXT, secção 1) e externos indefinidos (N_UNDF | N_EXT).
    locais, globais, externos = classificar_simbolos(resultado, simbolos_globais)
    for nome, endereco_abs in locais:
        _adicionar_nlist(nome, _N_SECT, 1, max(0, endereco_abs - resultado.endereco_base))
    for nome, endereco_abs in globais:
        _adicionar_nlist(
            nome, _N_SECT | _N_EXT, 1, max(0, endereco_abs - resultado.endereco_base)
        )
    for nome in externos:
        _adicionar_nlist(nome, _N_UNDF | _N_EXT, 0, 0)

    # Cada relocação (relocation_info, 8 octetos) empacota o índice do símbolo, o modo relativo ao contador de programa, o comprimento e o tipo em r_info.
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
            | (1 << 27)  # Referência externa baseada em índice de símbolo (r_extern = 1)
            | ((r_type & 0xF) << 28)
        )
        relocs_bytes.extend(struct.pack("<iI", rel.offset, r_info))

    # Alinha a tabela de nomes a 4 octetos conforme exigido pelos ligadores do macOS.
    while len(strtab) % 4 != 0:
        strtab.append(0)

    # Os ficheiros objeto têm apenas 2 comandos de carregamento: um segmento anónimo (LC_SEGMENT_64 com __text) e a tabela de símbolos (LC_SYMTAB).
    sizeofcmds = 152 + 24  # Comando de segmento de 64 dígitos binários (LC_SEGMENT_64: 72 + 80 octetos) + tabela de símbolos (LC_SYMTAB: 24 octetos)
    offset_codigo = alinhar(32 + sizeofcmds, 16)
    tamanho_codigo = len(resultado.codigo)
    nreloc = len(resultado.relocacoes)
    offset_relocs = alinhar(offset_codigo + tamanho_codigo, 4) if nreloc > 0 else 0
    fim_relocs = (offset_relocs + len(relocs_bytes)) if nreloc > 0 else (offset_codigo + tamanho_codigo)
    offset_symtab = alinhar(fim_relocs, 8)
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
        7,  # Proteção máxima: leitura, escrita e execução (maxprot: rwx)
        7,  # Proteção inicial: leitura, escrita e execução (initprot: rwx)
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
        4,  # Alinhamento em potência de dois: 2^4 = 16 octetos (align)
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
    """Grava o ficheiro objeto relocável no Formato de Objeto Mach de 64 dígitos binários (macOS, extensão .o) em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(
        empacotar_macho64_objeto(
            resultado, simbolos_globais=simbolos_globais, abi=abi
        )
    )
    return caminho_saida
