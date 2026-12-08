"""Empacotador de ficheiros objeto relocáveis no Formato Executável e Ligável de 64 bits (ELF64, extensão.o, tipo ET_REL)."""

from __future__ import annotations

import re
import struct
from pathlib import Path
from typing import Iterable

from empacotadores.convencao_chamada import ConvencaoChamadaABI, validar_abi_resultado
from nucleo.erros import ErroEmpacotamento
from nucleo.representacao_intermedia import ResultadoBinario


def _alinhar(valor: int, alinhamento: int) -> int:
    """Arredonda ``valor`` por excesso até ao múltiplo mais próximo de ``alinhamento``."""
    resto = valor % alinhamento
    return valor if resto == 0 else valor + (alinhamento - resto)


# Prefixos de etiquetas internas geradas pelo compilador (fluxo de controlo, gestor de memória e arranque)
# que permanecem locais ao ficheiro objeto salvo indicação explícita em contrário.
_PREFIXOS_LOCAIS_INTERNOS = (
    "__se_",
    "__senao_",
    "__fim_se_",
    "__enquanto_",
    "__para_",
    "__epilogo_",
    "__alocar_tam_ok",
    "__alocar_fl_",
    "__alocar_bump",
    "__alocar_slab",
    "__alocar_sem_",
    "__alocar_esgotado",
    "__libertar_check_",
    "__libertar_inserir",
    "__libertar_sem_",
    "__libertar_fim",
    "__libertar_slabs_",
    "__lit_texto_",
    "__bool_",
    "__e_",
    "__ou_",
    "__nao_",
    "__cmp_",
    "__cmpd_",
    "__arranque_",
)


def _eh_simbolo_interno(nome: str) -> bool:
    """Indica se o símbolo corresponde a uma etiqueta interna gerada pelo compilador."""
    return nome.startswith(_PREFIXOS_LOCAIS_INTERNOS)


_PADRAO_DIRETIVA_GLOBAL = re.compile(r"^\s*\.(?:global|globl)\s+(.+)$")


def extrair_simbolos_globais(codigo_fonte: str) -> tuple[str, ...]:
    """Extrai nomes de símbolos exportados através da diretiva `.global`."""
    vistos: set[str] = set()
    resultado: list[str] = []
    for linha in codigo_fonte.splitlines():
        # Ignora comentários de linha iniciados por ';' ou '#' antes de procurar a diretiva.
        sem_comentario = linha.split(";", 1)[0].split("#", 1)[0].strip()
        if not sem_comentario:
            continue
        m = _PADRAO_DIRETIVA_GLOBAL.match(sem_comentario)
        if not m:
            continue
        for parte in m.group(1).split(","):
            simbolo = parte.strip()
            if simbolo and simbolo not in vistos:
                vistos.add(simbolo)
                resultado.append(simbolo)
    return tuple(resultado)


def _classificar_simbolos(
    resultado: ResultadoBinario,
    simbolos_globais: Iterable[str] | None = None,
) -> tuple[list[tuple[str, int]], list[tuple[str, int]], list[str]]:
    """Classifica os símbolos em locais, globais exportados e externos indefinidos.

    A ordenação garante que todos os símbolos locais precedam os globais na tabela
    de símbolos (.symtab), conforme exigido pela especificação do formato objeto.
    """
    ordenados = sorted(resultado.simbolos.items(), key=lambda kv: kv[1])
    if simbolos_globais is not None:
        globais_explicitos: set[str] | None = set(simbolos_globais)
    else:
        attr_globais = getattr(resultado, "simbolos_globais", None)
        globais_explicitos = set(attr_globais) if attr_globais else None

    if globais_explicitos is not None:
        locais = [(n, a) for n, a in ordenados if n not in globais_explicitos]
        globais = [(n, a) for n, a in ordenados if n in globais_explicitos]
    else:
        locais = [(n, a) for n, a in ordenados if _eh_simbolo_interno(n)]
        globais = [(n, a) for n, a in ordenados if not _eh_simbolo_interno(n)]

    externos = [
        n for n in sorted(set(resultado.simbolos_externos))
        if n not in resultado.simbolos
    ]
    return locais, globais, externos


def _uleb128(valor: int) -> bytes:
    """Codifica um inteiro sem sinal no formato de comprimento variável em base 128 (ULEB128)."""
    out = bytearray()
    while True:
        b = valor & 0x7F
        valor >>= 7
        if valor != 0:
            b |= 0x80
        out.append(b)
        if valor == 0:
            break
    return bytes(out)


def _sleb128(valor: int) -> bytes:
    """Codifica um inteiro com sinal no formato de comprimento variável em base 128 (SLEB128)."""
    out = bytearray()
    while True:
        b = valor & 0x7F
        valor >>= 7
        sinal = (b & 0x40) != 0
        if (valor == 0 and not sinal) or (valor == -1 and sinal):
            out.append(b)
            break
        out.append(b | 0x80)
    return bytes(out)


def _construir_dwarf_debug_line(
    mapa_linhas: tuple[tuple[int, int], ...],
    tamanho_codigo: int,
    endian: str,
) -> bytes:
    """Constrói uma secção de depuração de números de linha (DWARF v4, secção.debug_line) válida para depuradores (gdb) e inspetores binários (readelf)."""
    # Prólogo do programa de linhas: parâmetros de codificação e tabela com um ficheiro fonte único ("modulo.luso").
    prologo = bytearray()
    prologo.extend(struct.pack(f"{endian}BBBBB", 1, 1, 1, 0xFB, 14))  # Comprimento mínimo, linha inicial e parâmetros de linha (line_base=-5, line_range=14)
    prologo.append(13)  # Primeiro código de operação especial (opcode_base)
    prologo.extend(bytes([0, 1, 1, 1, 1, 0, 0, 0, 1, 0, 0, 1]))  # Comprimentos em argumentos dos códigos padrão (standard_opcode_lengths)
    prologo.append(0)  # Lista de diretórios de inclusão vazia (include_directories)
    prologo.extend(b"modulo.luso\x00\x00\x00\x00\x00")  # Tabela de nomes de ficheiro: uma entrada + terminador nulo (file_names)

    # Programa da máquina de estados de linhas: define o endereço inicial e emite avanços de endereço/linha.
    prog = bytearray()
    prog.extend(b"\x00\x09\x02")
    prog.extend(struct.pack(f"{endian}Q", 0))  # Código estendido de endereço base de 64 bits (DW_LNE_set_address(0)), alvo de relocação
    pc_atual = 0
    linha_atual = 1
    for off, num_linha in mapa_linhas:
        d_pc = off - pc_atual
        if d_pc > 0:
            prog.append(0x02)  # Avança o contador de programa em octetos (DW_LNS_advance_pc)
            prog.extend(_uleb128(d_pc))
            pc_atual = off
        d_ln = num_linha - linha_atual
        if d_ln != 0:
            prog.append(0x03)  # Avança o número de linha no código fonte (DW_LNS_advance_line)
            prog.extend(_sleb128(d_ln))
            linha_atual = num_linha
        prog.append(0x01)  # Regista uma nova linha na matriz endereço->linha (DW_LNS_copy)
    if tamanho_codigo > pc_atual:
        prog.append(0x02)
        prog.extend(_uleb128(tamanho_codigo - pc_atual))
    prog.extend(b"\x00\x01\x01")  # Termina a sequência do programa de linhas (DW_LNE_end_sequence)

    # Cabeçalho da unidade de compilação de linhas: tamanho total, versão (4) e comprimento do prólogo.
    header_len = len(prologo)
    unit_len = 2 + 4 + header_len + len(prog)
    return struct.pack(f"{endian}IHI", unit_len, 4, header_len) + bytes(prologo) + bytes(prog)


def empacotar_elf64_objeto(
    resultado: ResultadoBinario,
    simbolos_globais: Iterable[str] | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> bytes:
    """Empacota código máquina numa unidade objeto relocável no Formato Executável e Ligável de 64 bits (ELF64, extensão.o, tipo ET_REL)."""
    if not resultado.codigo:
        raise ErroEmpacotamento("Não é possível gerar um ficheiro objeto ELF64 sem código máquina.")
    if abi is not None:
        validar_abi_resultado(resultado, abi)

    cfg_elf = resultado.tabela.formatos_binarios.get("elf")
    if not cfg_elf:
        raise ErroEmpacotamento(
            f"A tabela '{resultado.tabela.metadados.identificador}' não define "
            "metadados para o formato 'elf'."
        )

    classe_bits = cfg_elf.get("classe_bits")
    if classe_bits is not None and int(classe_bits) != 64:
        raise ErroEmpacotamento(f"Empacotador ELF64 requer classe_bits=64 (obtido {classe_bits}).")

    maquina_raw = cfg_elf.get("maquina_e_machine", cfg_elf.get("maquina"))
    if maquina_raw is None:
        raise ErroEmpacotamento("Metadado ELF sem 'maquina_e_machine'.")
    maquina = int(maquina_raw)
    endian = "<" if resultado.tabela.ordem_bytes.dados == "little_endian" else ">"

    # Tabela de nomes das secções (.shstrtab), começando sempre com o octeto nulo (índice 0).
    tem_relocs = bool(resultado.relocacoes)
    tem_debug_line = bool(resultado.mapa_linhas)
    shstrtab = bytearray(b"\x00")

    def _adicionar_nome_secao(nome: bytes) -> int:
        idx = len(shstrtab)
        shstrtab.extend(nome + b"\x00")
        return idx

    idx_sh_text = _adicionar_nome_secao(b".text")
    idx_sh_symtab = _adicionar_nome_secao(b".symtab")
    idx_sh_strtab = _adicionar_nome_secao(b".strtab")
    idx_sh_shstrtab = _adicionar_nome_secao(b".shstrtab")
    idx_sh_gnustack = _adicionar_nome_secao(b".note.GNU-stack")
    idx_sh_relatex = _adicionar_nome_secao(b".rela.text") if tem_relocs else 0
    idx_sh_debugline = _adicionar_nome_secao(b".debug_line") if tem_debug_line else 0
    idx_sh_reladebugline = _adicionar_nome_secao(b".rela.debug_line") if tem_debug_line else 0

    # Tabela de símbolos (.symtab, 24 octetos por entrada) e respetiva tabela de nomes (.strtab).
    # O índice 0 da tabela de símbolos é obrigatoriamente o símbolo nulo reservado (STN_UNDEF).
    strtab = bytearray(b"\x00")
    symtab = bytearray(struct.pack(f"{endian}IBBHQQ", 0, 0, 0, 0, 0, 0))  # Entrada reservada nula (STN_UNDEF)
    mapa_sym_idx: dict[str, int] = {}

    idx_sym_secao_text = 0
    if tem_debug_line:
        idx_sym_secao_text = len(symtab) // 24
        # Símbolo de secção local para o código (.text): ligação local (STB_LOCAL=0) e tipo secção (STT_SECTION=3) -> 0x03, índice da secção (st_shndx=1).
        symtab.extend(struct.pack(f"{endian}IBBHQQ", 0, 0x03, 0, 1, 0, 0))

    locais, globais, externos = _classificar_simbolos(resultado, simbolos_globais)

    for nome, endereco_abs in locais:
        st_name = len(strtab)
        strtab.extend(nome.encode("utf-8") + b"\x00")
        st_value = max(0, endereco_abs - resultado.endereco_base)
        mapa_sym_idx[nome] = len(symtab) // 24
        # Símbolo de função local: ligação local (STB_LOCAL=0) e tipo função (STT_FUNC=2) -> 0x02.
        symtab.extend(struct.pack(f"{endian}IBBHQQ", st_name, 0x02, 0, 1, st_value, 0))

    # O cabeçalho da tabela de símbolos (.symtab) guarda no campo de informação adicional (sh_info) o índice do primeiro símbolo não local.
    primeiro_global_idx = len(symtab) // 24

    for nome, endereco_abs in globais:
        st_name = len(strtab)
        strtab.extend(nome.encode("utf-8") + b"\x00")
        st_value = max(0, endereco_abs - resultado.endereco_base)
        mapa_sym_idx[nome] = len(symtab) // 24
        # Símbolo de função exportada: ligação global (STB_GLOBAL=1) e tipo função (STT_FUNC=2) -> 0x12.
        symtab.extend(struct.pack(f"{endian}IBBHQQ", st_name, 0x12, 0, 1, st_value, 0))

    for nome in externos:
        st_name = len(strtab)
        strtab.extend(nome.encode("utf-8") + b"\x00")
        mapa_sym_idx[nome] = len(symtab) // 24
        # Símbolo externo indefinido: ligação global (STB_GLOBAL=1), sem tipo (STT_NOTYPE=0) -> 0x10 e secção indefinida (SHN_UNDEF=0).
        symtab.extend(struct.pack(f"{endian}IBBHQQ", st_name, 0x10, 0, 0, 0, 0))

    # Tabela de relocações da secção de código (.rela.text, registos Elf64_Rela de 24 octetos com adenda explícita).
    rela_bytes = bytearray()
    if tem_relocs:
        mapa_rtipo = {
            "pc_rel_32": 4,   # Chamada/salto relativo de 32 bits em arquitetura de 64 bits (x86-64, R_X86_64_PLT32)
            "call_26": 283,   # Chamada relativa de 26 bits em arquitetura ARM de 64 bits (ARM64, R_AARCH64_CALL26)
            "jal_20": 17,     # Salto e ligação de 20 bits em arquitetura RISC-V de 64 bits (RISC-V, R_RISCV_JAL)
        }
        for rel in resultado.relocacoes:
            if rel.simbolo not in mapa_sym_idx:
                raise ErroEmpacotamento(
                    f"Símbolo de relocação '{rel.simbolo}' ausente na tabela de símbolos."
                )
            r_type = mapa_rtipo.get(rel.tipo)
            if r_type is None:
                raise ErroEmpacotamento(f"Tipo de relocação não suportado: '{rel.tipo}'.")
            r_info = (mapa_sym_idx[rel.simbolo] << 32) | r_type
            rela_bytes.extend(struct.pack(f"{endian}QQq", rel.offset, r_info, rel.addend))

    # Informação opcional de depuração de linhas (.debug_line) e respetiva relocação do endereço base da secção de código (.text) em (.rela.debug_line).
    debug_line_bytes = b""
    rela_debug_bytes = b""
    if tem_debug_line:
        debug_line_bytes = _construir_dwarf_debug_line(
            resultado.mapa_linhas, len(resultado.codigo), endian
        )
        header_len = struct.unpack_from(f"{endian}I", debug_line_bytes, 6)[0]
        offset_set_address = 10 + header_len + 3
        mapa_abs64 = {
            62: 1,     # Endereço absoluto de 64 bits em arquitetura x86 de 64 bits (x86-64, R_X86_64_64)
            183: 257,  # Endereço absoluto de 64 bits em arquitetura ARM de 64 bits (ARM64, R_AARCH64_ABS64)
            243: 2,    # Endereço absoluto de 64 bits em arquitetura RISC-V de 64 bits (RISC-V, R_RISCV_64)
        }
        r_type_abs64 = mapa_abs64.get(maquina)
        if r_type_abs64 is None:
            raise ErroEmpacotamento(
                f"Arquitetura ELF e_machine={maquina} sem relocação absoluta 64-bit para .debug_line."
            )
        r_info_dbg = (idx_sym_secao_text << 32) | r_type_abs64
        rela_debug_bytes = struct.pack(f"{endian}QQq", offset_set_address, r_info_dbg, 0)

    # Calcula os deslocamentos (deslocamentos) alinhados de cada secção e da tabela final de cabeçalhos de secção.
    off_text = 64
    off_symtab = _alinhar(off_text + len(resultado.codigo), 8)
    off_strtab = off_symtab + len(symtab)
    off_shstrtab = off_strtab + len(strtab)
    off_relatex = _alinhar(off_shstrtab + len(shstrtab), 8)
    off_debugline = off_relatex + len(rela_bytes)
    off_reladebugline = _alinhar(off_debugline + len(debug_line_bytes), 8)
    off_shdr = _alinhar(off_reladebugline + len(rela_debug_bytes), 8)
    idx_secao_debug_line = 6 + (1 if tem_relocs else 0)
    num_secoes = 6 + (1 if tem_relocs else 0) + (2 if tem_debug_line else 0)

    # Cabeçalho principal do ficheiro objeto relocável (Elf64_Ehdr, 64 octetos).
    ei_data = 1 if endian == "<" else 2
    e_ident = bytes([0x7F, 0x45, 0x4C, 0x46, 2, ei_data, 1, 0]) + b"\x00" * 8
    ehdr = e_ident + struct.pack(
        f"{endian}HHIQQQIHHHHHH",
        1,          # Tipo de ficheiro: objeto relocável (e_type = ET_REL)
        maquina,    # Identificador da arquitetura (e_machine)
        1,          # Versão do formato (e_version)
        0,          # Sem ponto de entrada em ficheiros objeto (e_entry)
        0,          # Sem tabela de segmentos de programa (e_phoff)
        off_shdr,   # Deslocamento para a tabela de cabeçalhos de secção (e_shoff)
        0,          # Bandeiras específicas da arquitetura (e_flags)
        64,         # Tamanho do cabeçalho principal em octetos (e_ehsize)
        0,          # Tamanho de entrada de segmento, não usado (e_phentsize)
        0,          # Contagem de segmentos, não usada (e_phnum)
        64,         # Tamanho de cada cabeçalho de secção em octetos (e_shentsize)
        num_secoes, # Número total de secções (e_shnum)
        4,          # Índice da secção de nomes de secções (.shstrtab, campo e_shstrndx)
    )

    # Cabeçalhos fixos das primeiras 6 secções (Elf64_Shdr, 64 octetos cada):
    # 0=nula, 1=código (.text), 2=símbolos (.symtab), 3=nomes de símbolos (.strtab), 4=nomes de secções (.shstrtab), 5=pilha não executável (.note.GNU-pilha).
    sh_null = struct.pack(f"{endian}IIQQQQIIQQ", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    sh_text = struct.pack(
        f"{endian}IIQQQQIIQQ",
        idx_sh_text, 1, 0x6, 0, off_text, len(resultado.codigo), 0, 0, 16, 0
    )
    sh_symtab = struct.pack(
        f"{endian}IIQQQQIIQQ",
        idx_sh_symtab, 2, 0, 0, off_symtab, len(symtab), 3, primeiro_global_idx, 8, 24
    )
    sh_strtab = struct.pack(
        f"{endian}IIQQQQIIQQ",
        idx_sh_strtab, 3, 0, 0, off_strtab, len(strtab), 0, 0, 1, 0
    )
    sh_shstrtab = struct.pack(
        f"{endian}IIQQQQIIQQ",
        idx_sh_shstrtab, 3, 0, 0, off_shstrtab, len(shstrtab), 0, 0, 1, 0
    )
    sh_gnustack = struct.pack(
        f"{endian}IIQQQQIIQQ",
        idx_sh_gnustack, 1, 0, 0, off_shstrtab + len(shstrtab), 0, 0, 0, 1, 0
    )

    # Monta o ficheiro binário completo inserindo preenchimento nulo entre blocos alinhados.
    buf = bytearray(ehdr)
    buf.extend(resultado.codigo)
    buf.extend(b"\x00" * (off_symtab - len(buf)))
    buf.extend(symtab)
    buf.extend(strtab)
    buf.extend(shstrtab)
    if tem_relocs:
        buf.extend(b"\x00" * (off_relatex - len(buf)))
        buf.extend(rela_bytes)
    if tem_debug_line:
        buf.extend(b"\x00" * (off_debugline - len(buf)))
        buf.extend(debug_line_bytes)
        buf.extend(b"\x00" * (off_reladebugline - len(buf)))
        buf.extend(rela_debug_bytes)
    buf.extend(b"\x00" * (off_shdr - len(buf)))
    buf.extend(sh_null)
    buf.extend(sh_text)
    buf.extend(sh_symtab)
    buf.extend(sh_strtab)
    buf.extend(sh_shstrtab)
    buf.extend(sh_gnustack)
    if tem_relocs:
        sh_relatex = struct.pack(
            f"{endian}IIQQQQIIQQ",
            idx_sh_relatex, 4, 0x40, 0, off_relatex, len(rela_bytes), 2, 1, 8, 24
        )
        buf.extend(sh_relatex)
    if tem_debug_line:
        sh_debugline = struct.pack(
            f"{endian}IIQQQQIIQQ",
            idx_sh_debugline, 1, 0, 0, off_debugline, len(debug_line_bytes), 0, 0, 1, 0
        )
        sh_reladebugline = struct.pack(
            f"{endian}IIQQQQIIQQ",
            idx_sh_reladebugline, 4, 0x40, 0, off_reladebugline, len(rela_debug_bytes), 2, idx_secao_debug_line, 8, 24
        )
        buf.extend(sh_debugline)
        buf.extend(sh_reladebugline)
    return bytes(buf)


def gravar_elf64_objeto(
    resultado: ResultadoBinario,
    caminho_saida: Path,
    simbolos_globais: Iterable[str] | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> Path:
    """Grava o ficheiro objeto no Formato Executável e Ligável de 64 bits (ELF64, extensão.o) em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(
        empacotar_elf64_objeto(resultado, simbolos_globais=simbolos_globais, abi=abi)
    )
    return caminho_saida
