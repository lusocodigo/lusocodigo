"""Empacotador de executáveis nativos do Windows no Formato Executável Portátil de 64 bits (PE32+, extensão .exe) orientado pela tabela."""

from __future__ import annotations

import struct
from pathlib import Path

from empacotadores.convencao_chamada import ConvencaoChamadaABI, validar_abi_resultado
from nucleo.erros import ErroEmpacotamento
from nucleo.representacao_intermedia import ResultadoBinario

# Endereços virtuais (VA) fixos na Tabela de Endereços de Importação (IAT) para funções da biblioteca do sistema (KERNEL32.dll),
# calculados a partir da base predefinida 0x140000000 + RVA de .idata (0x1000) + deslocamento inicial da tabela (0x28).
VA_IAT_GET_STD_HANDLE = 0x140001028
VA_IAT_WRITE_FILE = 0x140001030
VA_IAT_EXIT_PROCESS = 0x140001038
VA_IAT_READ_FILE = 0x140001040
VA_IAT_VIRTUAL_ALLOC = 0x140001048
VA_IAT_VIRTUAL_FREE = 0x140001050


def _alinhar(valor: int, alinhamento: int) -> int:
    """Arredonda um valor por excesso para o múltiplo mais próximo de ``alinhamento``."""
    if alinhamento <= 0:
        raise ErroEmpacotamento(f"Alinhamento inválido: {alinhamento}.")
    resto = valor % alinhamento
    return valor if resto == 0 else valor + (alinhamento - resto)


def _construir_secao_idata(rva_idata: int, tamanho_raw: int) -> tuple[bytearray, int]:
    """Constrói uma secção de dados de importação (.idata) determinística para a biblioteca dinâmica do sistema (KERNEL32.dll)."""
    buf = bytearray(tamanho_raw)

    # Disposição interna da secção de importações (.idata):
    # - 0x00..0x27: Tabela de Diretório de Importação (IDT, 20 bytes) + terminador nulo (20 bytes)
    # - 0x28..0x67: Tabela de Endereços de Importação (IAT, 6 entradas x 8 bytes + terminador nulo de 8 bytes)
    # - 0x68..0xA7: Tabela de Pesquisa de Importação (ILT, cópia paralela usada pelo carregador do sistema)
    # - 0xA8..    : Nome da biblioteca e entradas de nome/dica (Hint/Name) alinhadas a 2 bytes
    rva_iat = rva_idata + 0x28
    rva_ilt = rva_idata + 0x68
    rva_dll = rva_idata + 0xA8

    # Descritor de importação (IMAGE_IMPORT_DESCRIPTOR): aponta para a tabela de pesquisa de importação (ILT), o nome da biblioteca e a tabela de endereços de importação (IAT).
    struct.pack_into("<IIIII", buf, 0x00, rva_ilt, 0, 0, rva_dll, rva_iat)

    dll_bytes = b"KERNEL32.dll\x00"
    if 0xA8 + len(dll_bytes) > tamanho_raw:
        raise ErroEmpacotamento(
            f"Secção .idata insuficiente ({tamanho_raw} bytes) para o cabeçalho de importações."
        )
    buf[0xA8 : 0xA8 + len(dll_bytes)] = dll_bytes
    cursor = 0xA8 + len(dll_bytes)
    if cursor % 2 != 0:
        cursor += 1

    # Cada função importada recebe uma entrada de nome/índice (Hint/Name: 2 bytes de índice sugestivo + nome terminado em '\x00'),
    # alinhada a fronteira par (2 bytes), cujo endereço virtual relativo (RVA) é gravado na tabela de endereços (IAT) e na tabela de pesquisa (ILT).
    nomes = [b"GetStdHandle", b"WriteFile", b"ExitProcess", b"ReadFile", b"VirtualAlloc", b"VirtualFree"]
    rvas_hints: list[int] = []
    for nome in nomes:
        fim_entrada = cursor + 2 + len(nome) + 1
        if fim_entrada > tamanho_raw:
            raise ErroEmpacotamento(
                f"Secção .idata excede o tamanho raw ({fim_entrada} > {tamanho_raw})."
            )
        rvas_hints.append(rva_idata + cursor)
        struct.pack_into("<H", buf, cursor, 0)
        cursor += 2
        buf[cursor : cursor + len(nome) + 1] = nome + b"\x00"
        cursor += len(nome) + 1
        if cursor % 2 != 0:
            cursor += 1
        if cursor > tamanho_raw:
            raise ErroEmpacotamento(
                f"Secção .idata excede o tamanho raw após alinhamento ({cursor} > {tamanho_raw})."
            )

    # Preenche a tabela de endereços de importação (IAT, sobrescrita em tempo de carregamento com os endereços reais) e a tabela de pesquisa (ILT, mantida como referência).
    for idx, rva_hint in enumerate(rvas_hints):
        struct.pack_into("<Q", buf, 0x28 + idx * 8, rva_hint)
        struct.pack_into("<Q", buf, 0x68 + idx * 8, rva_hint)

    return buf, cursor


def empacotar_pe_executavel(
    resultado: ResultadoBinario,
    ponto_entrada_simbolo: str | None = None,
    com_importacoes_console: bool | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> bytes:
    """Empacota código máquina de 64 bits num executável válido no Formato Executável Portátil de 64 bits (PE32+, extensão .exe)."""
    if not resultado.codigo:
        raise ErroEmpacotamento("Não é possível gerar um executável PE sem código máquina.")
    if abi is not None:
        validar_abi_resultado(resultado, abi)

    cfg_pe = resultado.tabela.formatos_binarios.get("pe")
    if not cfg_pe:
        raise ErroEmpacotamento(
            f"A tabela '{resultado.tabela.metadados.identificador}' não define "
            "metadados para o formato 'pe'."
        )

    # Lê o código de máquina, o subsistema (3 = consola), o endereço base da imagem e os alinhamentos em memória e em disco.
    maquina = int(cfg_pe["maquina"])
    subsistema = int(cfg_pe.get("subsistema_padrao", 3))
    image_base = int(str(cfg_pe.get("endereco_base_padrao", "0x140000000")), 16)
    alinhamento_secao = int(cfg_pe.get("alinhamento_secao", 4096))
    alinhamento_ficheiro = int(cfg_pe.get("alinhamento_ficheiro", 512))

    # Deteta automaticamente se o código usa rotinas auxiliares que chamam funções importadas da biblioteca do sistema (KERNEL32.dll).
    if com_importacoes_console is None:
        com_importacoes_console = (
            "__escrever_stdout_pe" in resultado.simbolos
            or "__ler_stdin_pe" in resultado.simbolos
            or "__alocar_memoria" in resultado.simbolos
        )

    # Calcula o deslocamento (offset) do ponto de entrada relativamente ao início da secção de código (.text).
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

    # Deslocamento no ficheiro onde começa a assinatura PE ("PE\x00\x00"), logo após o cabeçalho legado de 128 bytes.
    e_lfanew = 0x80
    tamanho_codigo = len(resultado.codigo)
    tamanho_raw_text = _alinhar(tamanho_codigo, alinhamento_ficheiro)

    # Quando existem importações, a secção de importações (.idata) ocupa o primeiro bloco virtual (0x1000) e a secção de código (.text) o seguinte (0x2000).
    # Procura carregamentos imediatos de 64 bits (0x48 0xB8 = mov rax, imm64) que apontem para endereços da tabela de importação (VA_IAT_*) para gerar relocações de base.
    rvas_reloc_dir64: list[int] = []
    if com_importacoes_console:
        rva_idata = alinhamento_secao
        tamanho_raw_idata = alinhamento_ficheiro
        rva_text = rva_idata + alinhamento_secao
        vas_iat = {
            VA_IAT_GET_STD_HANDLE,
            VA_IAT_WRITE_FILE,
            VA_IAT_EXIT_PROCESS,
            VA_IAT_READ_FILE,
            VA_IAT_VIRTUAL_ALLOC,
            VA_IAT_VIRTUAL_FREE,
        }
        codigo_b = resultado.codigo
        for pos in range(0, max(0, len(codigo_b) - 9)):
            if codigo_b[pos] == 0x48 and codigo_b[pos + 1] == 0xB8:
                val64 = struct.unpack_from("<Q", codigo_b, pos + 2)[0]
                if val64 in vas_iat:
                    rvas_reloc_dir64.append(rva_text + pos + 2)
    else:
        rva_idata = 0
        tamanho_raw_idata = 0
        rva_text = alinhamento_secao

    # Constrói os blocos da secção de relocações (.reloc) agrupados por página de 4 KiB (tipo 10 = IMAGE_REL_BASED_DIR64).
    # Cada bloco termina com número par de entradas de 16 bits para manter alinhamento a 32 bits.
    bytes_reloc = bytearray()
    if rvas_reloc_dir64:
        por_pagina: dict[int, list[tuple[int, int]]] = {}
        for rva_r in rvas_reloc_dir64:
            por_pagina.setdefault(rva_r & ~0xFFF, []).append((10, rva_r & 0xFFF))
        for pg in sorted(por_pagina):
            entradas = por_pagina[pg]
            if len(entradas) % 2 == 1:
                entradas.append((0, 0))
            blk_sz = 8 + len(entradas) * 2
            bytes_reloc.extend(struct.pack("<II", pg, blk_sz))
            for tipo_r, off_r in entradas:
                bytes_reloc.extend(struct.pack("<H", (tipo_r << 12) | off_r))

    # Calcula o número de secções e o tamanho total dos cabeçalhos alinhado ao tamanho de setor em disco (512 bytes).
    tem_reloc = len(bytes_reloc) > 0
    num_secoes = (2 if com_importacoes_console else 1) + (1 if tem_reloc else 0)
    tamanho_cabecalhos_bruto = e_lfanew + 4 + 20 + 240 + (num_secoes * 40)
    size_of_headers = _alinhar(tamanho_cabecalhos_bruto, alinhamento_ficheiro)

    if com_importacoes_console:
        ptr_raw_idata = size_of_headers
        ptr_raw_text = ptr_raw_idata + tamanho_raw_idata
        bytes_idata, vsize_idata = _construir_secao_idata(rva_idata, tamanho_raw_idata)
    else:
        ptr_raw_text = size_of_headers
        bytes_idata = bytearray()
        vsize_idata = 0

    if tem_reloc:
        rva_reloc = rva_text + _alinhar(max(1, tamanho_codigo), alinhamento_secao)
        tamanho_raw_reloc = _alinhar(len(bytes_reloc), alinhamento_ficheiro)
        ptr_raw_reloc = ptr_raw_text + tamanho_raw_text
        size_of_image = _alinhar(rva_reloc + len(bytes_reloc), alinhamento_secao)
        size_of_init_data = tamanho_raw_idata + tamanho_raw_reloc
    else:
        rva_reloc = 0
        tamanho_raw_reloc = 0
        ptr_raw_reloc = 0
        size_of_image = _alinhar(rva_text + tamanho_codigo, alinhamento_secao)
        size_of_init_data = tamanho_raw_idata

    # 1. Cabeçalho mínimo do sistema de disco (MS-DOS): assinatura "MZ" e ponteiro do cabeçalho portátil (e_lfanew) no byte 60.
    cabecalho_dos = bytearray(e_lfanew)
    cabecalho_dos[0:2] = b"MZ"
    struct.pack_into("<I", cabecalho_dos, 60, e_lfanew)

    # 2. Assinatura de 4 bytes que identifica o formato executável portátil (PE) do Windows.
    assinatura_pe = b"PE\x00\x00"

    # 3. Cabeçalho comum de ficheiro objeto (COFF, 20 bytes): máquina, contagem de secções, tamanho do cabeçalho opcional (240) e características (0x0022).
    cabecalho_coff = struct.pack(
        "<HHIIIHH",
        maquina,
        num_secoes,
        0,
        0,
        0,
        240,
        0x0022,
    )

    # 4. Diretórios de dados (16 entradas x 8 bytes = 128 bytes): tabela de importação (índice 1), relocações de base (índice 5) e tabela de endereços de importação (IAT, índice 12).
    diretorios = bytearray(128)
    if com_importacoes_console:
        struct.pack_into("<II", diretorios, 1 * 8, rva_idata, 40)
        struct.pack_into("<II", diretorios, 12 * 8, rva_idata + 0x28, 56)
    if tem_reloc:
        struct.pack_into("<II", diretorios, 5 * 8, rva_reloc, len(bytes_reloc))

    # Bandeiras de segurança da imagem: endereçamento de alta entropia, base dinâmica e compatibilidade com proteção contra execução (HIGH_ENTROPY_VA | DYNAMIC_BASE | NX_COMPAT),
    # ativando aleatorização da disposição de endereços (ASLR) e prevenção de execução de dados (DEP) quando o código é independente de posição (PIC) ou inclui secção de relocações (.reloc).
    dll_chars = 0x0160 if (tem_reloc or not com_importacoes_console) else 0x0100

    # 5. Cabeçalho opcional de 64 bits (PE32+, código mágico 0x020B, 112 bytes fixos + 128 bytes de diretórios = 240 bytes).
    cabecalho_opcional = (
        struct.pack(
            "<HBBIIIIIQIIHHHHHHIIIIHHQQQQII",
            0x020B,
            1,
            0,
            tamanho_raw_text,
            size_of_init_data,
            0,
            rva_text + offset_entrada,
            rva_text,
            image_base,
            alinhamento_secao,
            alinhamento_ficheiro,
            6,
            0,
            0,
            0,
            6,
            0,
            0,
            size_of_image,
            size_of_headers,
            0,
            subsistema,
            dll_chars,
            0x100000,
            0x1000,
            0x100000,
            0x1000,
            0,
            16,
        )
        + bytes(diretorios)
    )

    # 6. Montagem sequencial: cabeçalhos principais + tabela de cabeçalhos de secção (40 bytes cada) + preenchimento de alinhamento (padding) + dados das secções.
    buffer = bytearray()
    buffer.extend(cabecalho_dos)
    buffer.extend(assinatura_pe)
    buffer.extend(cabecalho_coff)
    buffer.extend(cabecalho_opcional)

    if com_importacoes_console:
        # Secção de importações (.idata): dados inicializados com permissão de leitura e escrita (0xC0000040) para o carregador preencher a tabela de endereços (IAT).
        secao_idata = struct.pack(
            "<8sIIIIIIHHI",
            b".idata\x00\x00",
            vsize_idata,
            rva_idata,
            tamanho_raw_idata,
            ptr_raw_idata,
            0,
            0,
            0,
            0,
            0xC0000040,
        )
        buffer.extend(secao_idata)

    # Secção de código (.text): código executável com permissão de leitura e execução (0x60000020).
    secao_text = struct.pack(
        "<8sIIIIIIHHI",
        b".text\x00\x00\x00",
        tamanho_codigo,
        rva_text,
        tamanho_raw_text,
        ptr_raw_text,
        0,
        0,
        0,
        0,
        0x60000020,
    )
    buffer.extend(secao_text)

    if tem_reloc:
        # Secção de relocações (.reloc): dados inicializados descartáveis após o carregamento, apenas de leitura (0x42000040).
        secao_reloc = struct.pack(
            "<8sIIIIIIHHI",
            b".reloc\x00\x00",
            len(bytes_reloc),
            rva_reloc,
            tamanho_raw_reloc,
            ptr_raw_reloc,
            0,
            0,
            0,
            0,
            0x42000040,
        )
        buffer.extend(secao_reloc)

    # Preenchimento (padding) até ao início da primeira secção em disco, seguido dos conteúdos alinhados.
    buffer.extend(b"\x00" * (size_of_headers - len(buffer)))
    if com_importacoes_console:
        buffer.extend(bytes_idata)

    buffer.extend(resultado.codigo)
    buffer.extend(b"\x00" * (tamanho_raw_text - tamanho_codigo))
    if tem_reloc:
        buffer.extend(bytes_reloc)
        buffer.extend(b"\x00" * (tamanho_raw_reloc - len(bytes_reloc)))
    return bytes(buffer)


def gravar_pe_executavel(
    resultado: ResultadoBinario,
    caminho_saida: Path,
    ponto_entrada_simbolo: str | None = None,
    com_importacoes_console: bool | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
) -> Path:
    """Grava o executável no Formato Executável Portátil de 64 bits (PE32+, extensão .exe) num ficheiro em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(
        empacotar_pe_executavel(
            resultado,
            ponto_entrada_simbolo=ponto_entrada_simbolo,
            com_importacoes_console=com_importacoes_console,
            abi=abi,
        )
    )
    return caminho_saida
