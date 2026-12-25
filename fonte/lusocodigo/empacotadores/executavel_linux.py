"""Empacotador de executáveis no Formato Executável e Ligável de 64 dígitos binários orientado pelos metadados da tabela."""

from __future__ import annotations

import struct
from pathlib import Path

from lusocodigo.nucleo.convencao_chamada import ConvencaoChamadaABI, validar_abi_resultado
from lusocodigo.nucleo.erros import ErroEmpacotamento
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario


VA_LINUX_DADOS_JANELA = 0x600000


def empacotar_elf64_executavel(
    resultado: ResultadoBinario,
    ponto_entrada_simbolo: str | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
    com_dados_janela: bool | None = None,
) -> bytes:
    """Empacota código máquina de 64 dígitos binários num executável no Formato Executável e Ligável de 64 dígitos binários (executável Linux de 64 dígitos binários, tipo ET_EXEC)."""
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

    # Lê da tabela de arquitetura o código da máquina, o endereço virtual base e o alinhamento de página.
    maquina = int(cfg_elf["maquina_e_machine"])
    endereco_base = int(str(cfg_elf.get("endereco_base_padrao", "0x400000")), 16)
    alinhamento_secao = int(cfg_elf.get("alinhamento_secao", 4096))

    # Calcula o deslocamento do símbolo inicial dentro do código máquina, se indicado.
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

    # Determina a ordenação dos octetos: pequeno-endian ou grande-endian.
    eh_little = resultado.tabela.ordem_bytes.dados == "little_endian"
    endian = "<" if eh_little else ">"
    ei_data = 1 if eh_little else 2

    # Deteta automaticamente se o programa usa janela 2D nativa (tabela de estado de teclas em 0x600000).
    if com_dados_janela is None:
        com_dados_janela = (
            "__janela_criar" in resultado.simbolos
            or "__tecla_premida" in resultado.simbolos
        )

    # Disposição do executável em ficheiro e memória:
    # [Cabeçalho principal (64 octetos)] + [2 ou 3 cabeçalhos de segmento] + [Código máquina].
    num_ph = 3 if com_dados_janela else 2
    tamanho_cabecalhos = 64 + num_ph * 56
    tamanho_total = tamanho_cabecalhos + len(resultado.codigo)
    ponto_entrada = endereco_base + tamanho_cabecalhos + offset_entrada

    # Identificação fixa de 16 octetos do cabeçalho: sequência mágica 0x7F 'E' 'L' 'F', classe, ordenação e preenchimento.
    e_ident = bytes(
        [
            0x7F,
            ord("E"),
            ord("L"),
            ord("F"),
            2,        # Classe de 64 dígitos binários (ELFCLASS64)
            ei_data,  # Ordem de octetos: pequeno-endian (ELFDATA2LSB) ou grande-endian (ELFDATA2MSB)
            1,        # Versão atual da especificação (EV_CURRENT)
            0,        # Convenção genérica do sistema operativo (ELFOSABI_NONE)
        ]
    ) + (b"\x00" * 8)

    # Cabeçalho principal do executável (Elf64_Ehdr, 64 octetos).
    ehdr = struct.pack(
        f"{endian}16sHHIQQQIHHHHHH",
        e_ident,
        2,                   # Tipo de ficheiro: executável estático (e_type: ET_EXEC)
        maquina,             # Identificador da arquitetura de destino (e_machine)
        1,                   # Versão do formato (e_version: EV_CURRENT)
        ponto_entrada,       # Endereço virtual do ponto de entrada (e_entry)
        64,                  # Deslocamento no ficheiro para a tabela de segmentos (e_phoff)
        0,                   # Deslocamento para a tabela de secções (e_shoff, omitida em executáveis mínimos)
        0,                   # Bandeiras específicas da arquitetura (e_flags)
        64,                  # Tamanho deste cabeçalho principal em octetos (e_ehsize)
        56,                  # Tamanho de cada cabeçalho de segmento em octetos (e_phentsize)
        num_ph,              # Número de cabeçalhos de segmento (e_phnum: PT_LOAD + PT_GNU_STACK [+ PT_LOAD rw-])
        64,                  # Tamanho nominal de cada cabeçalho de secção (e_shentsize)
        0,                   # Número de cabeçalhos de secção (e_shnum)
        0,                   # Índice da tabela de nomes de secções (e_shstrndx)
    )

    # Primeiro segmento: mapeia todo o ficheiro (cabeçalhos + código) em memória com leitura e execução.
    phdr_load = struct.pack(
        f"{endian}IIQQQQQQ",
        1,                  # Tipo de segmento carregável em memória (p_type: PT_LOAD)
        5,                  # Permissões: leitura e execução (p_flags: PF_R | PF_X)
        0,                  # Deslocamento inicial no ficheiro (p_offset)
        endereco_base,      # Endereço virtual em memória (p_vaddr)
        endereco_base,      # Endereço físico nominal (p_paddr)
        tamanho_total,      # Tamanho ocupado no ficheiro (p_filesz)
        tamanho_total,      # Tamanho ocupado em memória (p_memsz)
        alinhamento_secao,  # Alinhamento do segmento em página (p_align)
    )

    # Segundo segmento: indica ao núcleo do sistema operativo que a pilha não deve ser executável.
    phdr_gnu_stack = struct.pack(
        f"{endian}IIQQQQQQ",
        0x6474E551,         # Tipo de segmento de controlo da pilha (p_type: PT_GNU_STACK)
        6,                  # Permissões: leitura e escrita apenas, pilha não executável (p_flags: PF_R | PF_W)
        0,                  # Deslocamento no ficheiro (p_offset)
        0,                  # Endereço virtual (p_vaddr)
        0,                  # Endereço físico (p_paddr)
        0,                  # Tamanho em ficheiro (p_filesz)
        0,                  # Tamanho em memória (p_memsz)
        16,                 # Alinhamento mínimo da pilha em octetos (p_align)
    )

    if com_dados_janela:
        phdr_dados = struct.pack(
            f"{endian}IIQQQQQQ",
            1,                      # PT_LOAD
            6,                      # PF_R | PF_W
            0,                      # p_offset
            VA_LINUX_DADOS_JANELA,  # p_vaddr
            VA_LINUX_DADOS_JANELA,  # p_paddr
            0,                      # p_filesz (BSS zerada pelo núcleo)
            alinhamento_secao,      # p_memsz (4096 octetos)
            alinhamento_secao,      # p_align
        )
        return ehdr + phdr_load + phdr_dados + phdr_gnu_stack + resultado.codigo

    return ehdr + phdr_load + phdr_gnu_stack + resultado.codigo


def gravar_elf64_executavel(
    resultado: ResultadoBinario,
    caminho_saida: Path,
    ponto_entrada_simbolo: str | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
    com_dados_janela: bool | None = None,
) -> Path:
    """Grava o executável no Formato Executável e Ligável de 64 dígitos binários num ficheiro em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(
        empacotar_elf64_executavel(
            resultado,
            ponto_entrada_simbolo=ponto_entrada_simbolo,
            abi=abi,
            com_dados_janela=com_dados_janela,
        )
    )
    return caminho_saida
