"""Empacotador de executáveis ELF64 orientado pelos metadados da tabela."""

from __future__ import annotations

import struct
from pathlib import Path

from empacotadores.abi import ConvencaoChamadaABI, validar_abi_resultado
from nucleo.erros import ErroEmpacotamento
from nucleo.modelo_ir import ResultadoBinario


def empacotar_elf64_executavel(
    resultado: ResultadoBinario,
    ponto_entrada_simbolo: str | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> bytes:
    """Empacota código máquina de 64 bits num executável ELF64 (ET_EXEC)."""
    if not resultado.codigo:
        raise ErroEmpacotamento("Não é possível gerar um executável ELF64 sem código máquina.")
    if abi is not None:
        validar_abi_resultado(resultado, abi)

    cfg_elf = resultado.tabela.formatos_binarios.get("elf")
    if not cfg_elf:
        raise ErroEmpacotamento(
            f"A tabela '{resultado.tabela.metadados.identificador}' não define "
            "metadados para o formato 'elf'."
        )

    classe_bits = int(cfg_elf.get("classe_bits", 0))
    if classe_bits != 64:
        raise ErroEmpacotamento(
            f"Empacotador ELF64 requer classe_bits=64 (obtido {classe_bits})."
        )

    maquina = int(cfg_elf["maquina_e_machine"])
    endereco_base = int(str(cfg_elf.get("endereco_base_padrao", "0x400000")), 16)
    alinhamento_secao = int(cfg_elf.get("alinhamento_secao", 4096))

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

    eh_little = resultado.tabela.ordem_bytes.dados == "little_endian"
    endian = "<" if eh_little else ">"
    ei_data = 1 if eh_little else 2

    tamanho_cabecalhos = 64 + 2 * 56  # Elf64_Ehdr (64) + 2 * Elf64_Phdr (56) = 176 (0xB0)
    tamanho_total = tamanho_cabecalhos + len(resultado.codigo)
    ponto_entrada = endereco_base + tamanho_cabecalhos + offset_entrada

    e_ident = bytes(
        [
            0x7F,
            ord("E"),
            ord("L"),
            ord("F"),
            2,        # ELFCLASS64
            ei_data,  # ELFDATA2LSB ou ELFDATA2MSB
            1,        # EV_CURRENT
            0,        # ELFOSABI_NONE
        ]
    ) + (b"\x00" * 8)

    ehdr = struct.pack(
        f"{endian}16sHHIQQQIHHHHHH",
        e_ident,
        2,                   # e_type: ET_EXEC
        maquina,             # e_machine
        1,                   # e_version: EV_CURRENT
        ponto_entrada,       # e_entry
        64,                  # e_phoff
        0,                   # e_shoff
        0,                   # e_flags
        64,                  # e_ehsize
        56,                  # e_phentsize
        2,                   # e_phnum (PT_LOAD + PT_GNU_STACK)
        64,                  # e_shentsize
        0,                   # e_shnum
        0,                   # e_shstrndx
    )

    phdr_load = struct.pack(
        f"{endian}IIQQQQQQ",
        1,                  # p_type: PT_LOAD
        5,                  # p_flags: PF_R | PF_X
        0,                  # p_offset
        endereco_base,      # p_vaddr
        endereco_base,      # p_paddr
        tamanho_total,      # p_filesz
        tamanho_total,      # p_memsz
        alinhamento_secao,  # p_align
    )

    phdr_gnu_stack = struct.pack(
        f"{endian}IIQQQQQQ",
        0x6474E551,         # p_type: PT_GNU_STACK
        6,                  # p_flags: PF_R | PF_W (pilha não-executável)
        0,                  # p_offset
        0,                  # p_vaddr
        0,                  # p_paddr
        0,                  # p_filesz
        0,                  # p_memsz
        16,                 # p_align
    )

    return ehdr + phdr_load + phdr_gnu_stack + resultado.codigo


def gravar_elf64_executavel(
    resultado: ResultadoBinario,
    caminho_saida: Path,
    ponto_entrada_simbolo: str | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> Path:
    """Grava o executável ELF64 num ficheiro em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(
        empacotar_elf64_executavel(
            resultado, ponto_entrada_simbolo=ponto_entrada_simbolo, abi=abi
        )
    )
    return caminho_saida
