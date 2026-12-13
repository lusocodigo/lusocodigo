"""Leitor de cabeçalhos e secções para executáveis (ELF, PE, Mach-O) e binários puros.

Este módulo extrai, sem dependências externas, os metadados essenciais de qualquer
binário para desmontagem: formato detetado, arquitetura inferida, ponto de entrada,
secções executáveis separadas de secções de dados e símbolos quando presentes.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from nucleo.erros import ErroLusoCodigo


@dataclass(frozen=True)
class RegiaoBinaria:
    """Secção ou segmento extraído de um ficheiro binário ou executável."""

    nome: str
    endereco_virtual: int
    dados: bytes
    executavel: bool


@dataclass(frozen=True)
class ImagemBinaria:
    """Representação uniforme de um executável ou binário puro pronto para desmontagem."""

    formato: str
    arquitetura_inferida: str | None
    ponto_entrada: int
    regioes: tuple[RegiaoBinaria, ...]
    simbolos: dict[str, int] = field(default_factory=dict)

    @property
    def regioes_executaveis(self) -> tuple[RegiaoBinaria, ...]:
        """Devolve apenas as secções ou segmentos marcados como executáveis."""
        return tuple(r for r in self.regioes if r.executavel and r.dados)

    @property
    def regioes_dados(self) -> tuple[RegiaoBinaria, ...]:
        """Devolve as secções de dados não executáveis."""
        return tuple(r for r in self.regioes if not r.executavel and r.dados)


_MAQUINA_ELF_PARA_ARQ: dict[int, str] = {
    62: "x86_64",
    183: "arm64",
    243: "riscv64",
    83: "avr",
}

_MAQUINA_PE_PARA_ARQ: dict[int, str] = {
    0x8664: "x86_64",
    0xAA64: "arm64",
}

_CPUTYPE_MACHO_PARA_ARQ: dict[int, str] = {
    0x01000007: "x86_64",
    0x0100000C: "arm64",
}


def _ler_string_nula(buf: bytes, inicio: int) -> str:
    """Lê uma cadeia de texto terminada por octeto nulo numa tabela de nomes."""
    if inicio < 0 or inicio >= len(buf):
        return ""
    fim = buf.find(b"\x00", inicio)
    fatia = buf[inicio:] if fim == -1 else buf[inicio:fim]
    return fatia.decode("utf-8", errors="replace")


def _ler_elf(dados: bytes) -> ImagemBinaria:
    """Analisa cabeçalhos, secções, segmentos e símbolos de um ficheiro ELF (32 ou 64 bits)."""
    if len(dados) < 52 or dados[:4] != b"\x7fELF":
        raise ErroLusoCodigo("Cabeçalho ELF inválido ou truncado.")

    classe = dados[4]
    ei_data = dados[5]
    endian = "<" if ei_data == 1 else ">"

    if classe == 2:
        if len(dados) < 64:
            raise ErroLusoCodigo("Cabeçalho ELF de 64 bits truncado.")
        (
            _,
            _e_type,
            e_machine,
            _e_version,
            e_entry,
            e_phoff,
            e_shoff,
            _e_flags,
            e_ehsize,
            e_phentsize,
            e_phnum,
            e_shentsize,
            e_shnum,
            e_shstrndx,
        ) = struct.unpack_from(f"{endian}16sHHIQQQIHHHHHH", dados, 0)
    elif classe == 1:
        (
            _,
            _e_type,
            e_machine,
            _e_version,
            e_entry,
            e_phoff,
            e_shoff,
            _e_flags,
            e_ehsize,
            e_phentsize,
            e_phnum,
            e_shentsize,
            e_shnum,
            e_shstrndx,
        ) = struct.unpack_from(f"{endian}16sHHIIIIIHHHHHH", dados, 0)
    else:
        raise ErroLusoCodigo(f"Classe ELF não suportada: {classe}.")

    arq = _MAQUINA_ELF_PARA_ARQ.get(e_machine)
    regioes: list[RegiaoBinaria] = []
    simbolos: dict[str, int] = {}

    # 1. Tenta ler secções (Section Headers) quando disponíveis.
    if e_shoff > 0 and e_shnum > 0 and e_shentsize >= (64 if classe == 2 else 40):
        secoes_raw: list[tuple[int, int, int, int, int, int, int]] = []
        for i in range(e_shnum):
            off = e_shoff + i * e_shentsize
            if off + e_shentsize > len(dados):
                break
            if classe == 2:
                sh_name, sh_type, sh_flags, sh_addr, sh_offset, sh_size, sh_link = struct.unpack_from(
                    f"{endian}IIQQQQI", dados, off
                )
            else:
                sh_name, sh_type, sh_flags, sh_addr, sh_offset, sh_size, sh_link = struct.unpack_from(
                    f"{endian}IIIIIII", dados, off
                )
            secoes_raw.append((sh_name, sh_type, sh_flags, sh_addr, sh_offset, sh_size, sh_link))

        tabela_nomes_sec = b""
        if 0 <= e_shstrndx < len(secoes_raw):
            _, _, _, _, off_str, tam_str, _ = secoes_raw[e_shstrndx]
            tabela_nomes_sec = dados[off_str : off_str + tam_str]

        for sh_name, sh_type, sh_flags, sh_addr, sh_offset, sh_size, sh_link in secoes_raw:
            nome_sec = _ler_string_nula(tabela_nomes_sec, sh_name) or f"secao_0x{sh_addr:X}"
            # SHT_PROGBITS (1) com conteúdo no ficheiro
            if sh_type == 1 and sh_size > 0 and (sh_flags & 0x2):  # SHF_ALLOC
                eh_exec = bool(sh_flags & 0x4)  # SHF_EXECINSTR
                conteudo = dados[sh_offset : sh_offset + sh_size]
                if conteudo:
                    regioes.append(
                        RegiaoBinaria(
                            nome=nome_sec,
                            endereco_virtual=sh_addr,
                            dados=conteudo,
                            executavel=eh_exec,
                        )
                    )
            # SHT_SYMTAB (2) ou SHT_DYNSYM (11)
            elif sh_type in {2, 11} and 0 <= sh_link < len(secoes_raw):
                _, _, _, _, off_symstr, tam_symstr, _ = secoes_raw[sh_link]
                strtab = dados[off_symstr : off_symstr + tam_symstr]
                tam_ent = 24 if classe == 2 else 16
                for pos in range(sh_offset, min(len(dados), sh_offset + sh_size) - tam_ent + 1, tam_ent):
                    if classe == 2:
                        st_name, _st_info, _st_other, _st_shndx, st_value, _st_size = struct.unpack_from(
                            f"{endian}IBBHQQ", dados, pos
                        )
                    else:
                        st_name, st_value, _st_size, _st_info, _st_other, _st_shndx = struct.unpack_from(
                            f"{endian}IIIBBH", dados, pos
                        )
                    nome_simb = _ler_string_nula(strtab, st_name)
                    if nome_simb and st_value > 0:
                        simbolos.setdefault(nome_simb, st_value)

    # 2. Caso o executável não tenha tabela de secções (executáveis mínimos), lê Program Headers (PT_LOAD).
    if not regioes and e_phoff > 0 and e_phnum > 0:
        fim_cabecalhos = e_ehsize + e_phentsize * e_phnum
        for i in range(e_phnum):
            off = e_phoff + i * e_phentsize
            if off + e_phentsize > len(dados):
                break
            if classe == 2:
                p_type, p_flags, p_offset, p_vaddr, _p_paddr, p_filesz, _p_memsz, _p_align = struct.unpack_from(
                    f"{endian}IIQQQQQQ", dados, off
                )
            else:
                p_type, p_offset, p_vaddr, _p_paddr, p_filesz, _p_memsz, p_flags, _p_align = struct.unpack_from(
                    f"{endian}IIIIIIII", dados, off
                )
            if p_type != 1 or p_filesz == 0:  # PT_LOAD
                continue
            eh_exec = bool(p_flags & 0x1)  # PF_X
            inicio_fatia = p_offset
            vaddr_fatia = p_vaddr
            # Se o segmento executável começa no octeto 0 (englobando os cabeçalhos ELF),
            # salta os cabeçalhos para iniciar exatamente no código máquina.
            if eh_exec and p_offset == 0 and fim_cabecalhos < p_filesz:
                inicio_fatia = fim_cabecalhos
                vaddr_fatia = p_vaddr + fim_cabecalhos
            conteudo = dados[inicio_fatia : p_offset + p_filesz]
            if conteudo:
                regioes.append(
                    RegiaoBinaria(
                        nome=".text" if eh_exec else f".dados_{i}",
                        endereco_virtual=vaddr_fatia,
                        dados=conteudo,
                        executavel=eh_exec,
                    )
                )

    if e_entry > 0:
        simbolos.setdefault("_inicio", e_entry)

    return ImagemBinaria(
        formato="elf",
        arquitetura_inferida=arq,
        ponto_entrada=e_entry,
        regioes=tuple(regioes),
        simbolos=simbolos,
    )


def _ler_pe(dados: bytes) -> ImagemBinaria:
    """Analisa cabeçalhos e secções de um executável Windows no formato PE (PE32 / PE32+)."""
    if len(dados) < 0x40 or dados[:2] != b"MZ":
        raise ErroLusoCodigo("Cabeçalho PE inválido.")
    pe_off = struct.unpack_from("<I", dados, 0x3C)[0]
    if pe_off + 24 > len(dados) or dados[pe_off : pe_off + 4] != b"PE\x00\x00":
        raise ErroLusoCodigo("Assinatura PE não encontrada no ficheiro.")

    (
        maquina,
        num_secoes,
        _timestamp,
        _ptr_sym,
        _num_sym,
        tam_opt,
        _caract,
    ) = struct.unpack_from("<HHIIIHH", dados, pe_off + 4)
    arq = _MAQUINA_PE_PARA_ARQ.get(maquina)

    opt_off = pe_off + 24
    image_base = 0
    entry_rva = 0
    if tam_opt >= 28 and opt_off + tam_opt <= len(dados):
        magic_opt = struct.unpack_from("<H", dados, opt_off)[0]
        entry_rva = struct.unpack_from("<I", dados, opt_off + 16)[0]
        if magic_opt == 0x20B and tam_opt >= 32:  # PE32+
            image_base = struct.unpack_from("<Q", dados, opt_off + 24)[0]
        elif magic_opt == 0x10B and tam_opt >= 32:  # PE32
            image_base = struct.unpack_from("<I", dados, opt_off + 28)[0]

    ponto_entrada = image_base + entry_rva
    sec_off = opt_off + tam_opt
    regioes: list[RegiaoBinaria] = []

    for i in range(num_secoes):
        off = sec_off + i * 40
        if off + 40 > len(dados):
            break
        (
            nome_raw,
            vsize,
            vaddr,
            raw_size,
            raw_ptr,
            _rel_ptr,
            _line_ptr,
            _num_rel,
            _num_line,
            caract_sec,
        ) = struct.unpack_from("<8sIIIIIIHHI", dados, off)
        nome_sec = nome_raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace") or f".sec{i}"
        eh_exec = bool(caract_sec & 0x20000000) or bool(caract_sec & 0x00000020)
        tam_util = min(vsize, raw_size) if vsize > 0 else raw_size
        if raw_ptr > 0 and tam_util > 0 and raw_ptr + tam_util <= len(dados):
            regioes.append(
                RegiaoBinaria(
                    nome=nome_sec,
                    endereco_virtual=image_base + vaddr,
                    dados=dados[raw_ptr : raw_ptr + tam_util],
                    executavel=eh_exec,
                )
            )

    simbolos: dict[str, int] = {}
    if ponto_entrada > 0:
        simbolos["_inicio"] = ponto_entrada

    return ImagemBinaria(
        formato="pe",
        arquitetura_inferida=arq,
        ponto_entrada=ponto_entrada,
        regioes=tuple(regioes),
        simbolos=simbolos,
    )


def _ler_macho64(dados: bytes) -> ImagemBinaria:
    """Analisa cabeçalhos, segmentos, secções e símbolos de um executável ou objeto Mach-O de 64 bits."""
    if len(dados) < 32:
        raise ErroLusoCodigo("Cabeçalho Mach-O truncado.")
    magic_le = struct.unpack_from("<I", dados, 0)[0]
    if magic_le == 0xFEEDFACF:
        endian = "<"
    elif magic_le == 0xCFFAEDFE:
        endian = ">"
    else:
        raise ErroLusoCodigo("Assinatura Mach-O de 64 bits não reconhecida.")

    _magic, cputype, _cpusubtype, _filetype, ncmds, _sizeofcmds, _flags, _res = struct.unpack_from(
        f"{endian}IIIIIIII", dados, 0
    )
    arq = _CPUTYPE_MACHO_PARA_ARQ.get(cputype)

    regioes: list[RegiaoBinaria] = []
    simbolos: dict[str, int] = {}
    text_vmaddr = 0
    entryoff: int | None = None

    pos = 32
    for _ in range(ncmds):
        if pos + 8 > len(dados):
            break
        cmd, cmdsize = struct.unpack_from(f"{endian}II", dados, pos)
        if cmdsize < 8 or pos + cmdsize > len(dados):
            break

        # LC_SEGMENT_64 (0x19)
        if cmd == 0x19 and cmdsize >= 72:
            segname_raw, vmaddr, _vmsize, _fileoff, _filesize, _maxprot, initprot, nsects, _sflags = (
                struct.unpack_from(f"{endian}16sQQQQIIII", dados, pos + 8)
            )
            segname = segname_raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace")
            if segname == "__TEXT":
                text_vmaddr = vmaddr
            sec_pos = pos + 72
            for _s in range(nsects):
                if sec_pos + 80 > pos + cmdsize:
                    break
                (
                    sectname_raw,
                    _segname_s,
                    s_addr,
                    s_size,
                    s_offset,
                    _s_align,
                    _s_reloff,
                    _s_nreloc,
                    s_flags,
                    _r1,
                    _r2,
                    _r3,
                ) = struct.unpack_from(f"{endian}16s16sQQIIIIIIII", dados, sec_pos)
                sectname = sectname_raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace")
                eh_exec = (
                    sectname == "__text"
                    or bool(s_flags & 0x80000000)
                    or bool(s_flags & 0x00000400)
                    or bool(initprot & 0x4)
                )
                if s_size > 0 and s_offset + s_size <= len(dados):
                    regioes.append(
                        RegiaoBinaria(
                            nome=f"{segname},{sectname}",
                            endereco_virtual=s_addr,
                            dados=dados[s_offset : s_offset + s_size],
                            executavel=eh_exec,
                        )
                    )
                sec_pos += 80

        # LC_MAIN (0x80000028)
        elif cmd == 0x80000028 and cmdsize >= 24:
            entryoff, _stacksize = struct.unpack_from(f"{endian}QQ", dados, pos + 8)

        # LC_SYMTAB (0x02)
        elif cmd == 0x02 and cmdsize >= 24:
            symoff, nsyms, stroff, strsize = struct.unpack_from(f"{endian}IIII", dados, pos + 8)
            strtab = dados[stroff : stroff + strsize]
            for idx_s in range(nsyms):
                spos = symoff + idx_s * 16
                if spos + 16 > len(dados):
                    break
                n_strx, _n_type, _n_sect, _n_desc, n_value = struct.unpack_from(f"{endian}IBBHQ", dados, spos)
                nome_s = _ler_string_nula(strtab, n_strx)
                if nome_s and n_value > 0:
                    simbolos.setdefault(nome_s.lstrip("_") or nome_s, n_value)

        pos += cmdsize

    ponto_entrada = (text_vmaddr + entryoff) if entryoff is not None else (
        regioes[0].endereco_virtual if regioes else 0
    )
    if ponto_entrada > 0:
        simbolos.setdefault("_inicio", ponto_entrada)

    return ImagemBinaria(
        formato="macho",
        arquitetura_inferida=arq,
        ponto_entrada=ponto_entrada,
        regioes=tuple(regioes),
        simbolos=simbolos,
    )


def ler_imagem_binaria(
    dados: bytes,
    endereco_base_padrao: int = 0,
    formato_forcado: str | None = None,
) -> ImagemBinaria:
    """Deteta automaticamente o formato (ELF, PE, Mach-O ou binário puro) e extrai as suas secções."""
    fmt = (formato_forcado or "").strip().lower()
    if fmt == "bin":
        return ImagemBinaria(
            formato="bin",
            arquitetura_inferida=None,
            ponto_entrada=endereco_base_padrao,
            regioes=(
                RegiaoBinaria(
                    nome=".codigo",
                    endereco_virtual=endereco_base_padrao,
                    dados=dados,
                    executavel=True,
                ),
            ),
            simbolos={},
        )

    if fmt == "elf" or (not fmt and dados[:4] == b"\x7fELF"):
        return _ler_elf(dados)

    if fmt == "pe" or (
        not fmt
        and len(dados) >= 0x40
        and dados[:2] == b"MZ"
        and struct.unpack_from("<I", dados, 0x3C)[0] + 4 <= len(dados)
        and dados[struct.unpack_from("<I", dados, 0x3C)[0] : struct.unpack_from("<I", dados, 0x3C)[0] + 4]
        == b"PE\x00\x00"
    ):
        return _ler_pe(dados)

    if fmt == "macho" or (
        not fmt
        and len(dados) >= 32
        and struct.unpack_from("<I", dados, 0)[0] in {0xFEEDFACF, 0xCFFAEDFE}
    ):
        return _ler_macho64(dados)

    return ImagemBinaria(
        formato="bin",
        arquitetura_inferida=None,
        ponto_entrada=endereco_base_padrao,
        regioes=(
            RegiaoBinaria(
                nome=".codigo",
                endereco_virtual=endereco_base_padrao,
                dados=dados,
                executavel=True,
            ),
        ),
        simbolos={},
    )
