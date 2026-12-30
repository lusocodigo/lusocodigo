"""Empacotador de executáveis nativos do Windows no Formato Executável Portátil de 64 dígitos binários (PE32+, extensão.exe) orientado pela tabela."""

from __future__ import annotations

import struct
from pathlib import Path

from lusocodigo.empacotadores.comum import alinhar
from lusocodigo.nucleo.convencao_chamada import ConvencaoChamadaABI, validar_abi_resultado
from lusocodigo.nucleo.erros import ErroEmpacotamento
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario

# Endereços virtuais (VA) fixos na Tabela de Endereços de Importação para funções da biblioteca do sistema (KERNEL32.dll),
# calculados a partir da base predefinida 0x140000000 + RVA de.idata (0x1000) + deslocamento inicial da tabela (0x28).
VA_IAT_GET_STD_HANDLE = 0x140001028
VA_IAT_WRITE_FILE = 0x140001030
VA_IAT_EXIT_PROCESS = 0x140001038
VA_IAT_READ_FILE = 0x140001040
VA_IAT_VIRTUAL_ALLOC = 0x140001048
VA_IAT_VIRTUAL_FREE = 0x140001050
VA_IAT_SLEEP = 0x140001058

# Endereços virtuais (VA) para gráficos 2D nativos (USER32.dll e GDI32.dll) quando o modo gráfico está ativo.
VA_IAT_CREATE_WINDOW_EX_A = 0x140001068
VA_IAT_PEEK_MESSAGE_A = 0x140001070
VA_IAT_TRANSLATE_MESSAGE = 0x140001078
VA_IAT_DISPATCH_MESSAGE_A = 0x140001080
VA_IAT_IS_WINDOW = 0x140001088
VA_IAT_GET_DC = 0x140001090
VA_IAT_RELEASE_DC = 0x140001098
VA_IAT_GET_ASYNC_KEY_STATE = 0x1400010A0
VA_IAT_REGISTER_CLASS_EX_A = 0x1400010A8
VA_IAT_DEF_WINDOW_PROC_A = 0x1400010B0
VA_IAT_STRETCH_DI_BITS = 0x1400010C0
VA_AUDIO_ESTADO = 0x140001000
VA_IAT_MIDI_OUT_OPEN = 0x1400010D0
VA_IAT_MIDI_OUT_SHORT_MSG = 0x1400010D8
VA_IAT_MIDI_OUT_RESET = 0x1400010E0
VA_IAT_MIDI_OUT_CLOSE = 0x1400010E8
VA_IAT_TIME_BEGIN_PERIOD = 0x1400010F0
VA_IAT_TIME_GET_TIME = 0x1400010F8
VA_IAT_CREATE_FILE_A = 0x140001108
VA_IAT_CLOSE_HANDLE = 0x140001110
VA_IAT_CREATE_DIRECTORY_A = 0x140001118
VA_IAT_GET_ENVIRONMENT_VARIABLE_A = 0x140001120
VA_IAT_GET_MODULE_FILE_NAME_A = 0x140001128

_VAS_IAT_TODAS: frozenset[int] = frozenset(
    {
        VA_IAT_GET_STD_HANDLE,
        VA_IAT_WRITE_FILE,
        VA_IAT_EXIT_PROCESS,
        VA_IAT_READ_FILE,
        VA_IAT_VIRTUAL_ALLOC,
        VA_IAT_VIRTUAL_FREE,
        VA_IAT_SLEEP,
        VA_IAT_CREATE_WINDOW_EX_A,
        VA_IAT_PEEK_MESSAGE_A,
        VA_IAT_TRANSLATE_MESSAGE,
        VA_IAT_DISPATCH_MESSAGE_A,
        VA_IAT_IS_WINDOW,
        VA_IAT_GET_DC,
        VA_IAT_RELEASE_DC,
        VA_IAT_GET_ASYNC_KEY_STATE,
        VA_IAT_REGISTER_CLASS_EX_A,
        VA_IAT_DEF_WINDOW_PROC_A,
        VA_IAT_STRETCH_DI_BITS,
        VA_AUDIO_ESTADO,
        VA_IAT_MIDI_OUT_OPEN,
        VA_IAT_MIDI_OUT_SHORT_MSG,
        VA_IAT_MIDI_OUT_RESET,
        VA_IAT_MIDI_OUT_CLOSE,
        VA_IAT_TIME_BEGIN_PERIOD,
        VA_IAT_TIME_GET_TIME,
        VA_IAT_CREATE_FILE_A,
        VA_IAT_CLOSE_HANDLE,
        VA_IAT_CREATE_DIRECTORY_A,
        VA_IAT_GET_ENVIRONMENT_VARIABLE_A,
        VA_IAT_GET_MODULE_FILE_NAME_A,
    }
)


def _construir_secao_idata(rva_idata: int, tamanho_raw: int) -> tuple[bytearray, int]:
    """Constrói uma secção de dados de importação (.idata) determinística para a biblioteca dinâmica do sistema (KERNEL32.dll)."""
    buf = bytearray(tamanho_raw)

    # Disposição interna da secção de importações (.idata):
    # - 0x00..0x27: Tabela de Diretório de Importação (IDT, 20 octetos) + terminador nulo (20 octetos)
    # - 0x28..0x67: Tabela de Endereços de Importação (IAT, 6 entradas x 8 octetos + terminador nulo de 8 octetos)
    # - 0x68..0xA7: Tabela de Pesquisa de Importação (ILT, cópia paralela usada pelo carregador do sistema)
    # - 0xA8..: Nome da biblioteca e entradas de nome/dica (Hint/Name) alinhadas a 2 octetos
    rva_iat = rva_idata + 0x28
    rva_ilt = rva_idata + 0x68
    rva_dll = rva_idata + 0xA8

    # Descritor de importação (IMAGE_IMPORT_DESCRIPTOR): aponta para a tabela de pesquisa de importação (ILT), o nome da biblioteca e a tabela de endereços de importação.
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

    # Cada função importada recebe uma entrada de nome/índice (Hint/Name: 2 octetos de índice sugestivo + nome terminado em '\x00'),
    # alinhada a fronteira par (2 octetos), cujo endereço virtual relativo é gravado na tabela de endereços e na tabela de pesquisa (ILT).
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


def _construir_secao_idata_grafica(rva_idata: int, tamanho_raw: int) -> tuple[bytearray, int]:
    """Constrói a secção .idata com importações de KERNEL32.dll, USER32.dll, GDI32.dll e WINMM.dll para gráficos e áudio 2D nativos."""
    buf = bytearray(tamanho_raw)

    # Disposição interna da secção de importações gráfica (.idata, 2048 octetos):
    # - 0x028..0x137: IAT contígua (KERNEL32: 7+1, USER32: 10+1, GDI32: 1+1, WINMM: 6+1, KERNEL32 armazenamento: 5+1)
    # - 0x140..0x1B7: IDT com 5 descritores + 1 terminador nulo (120 octetos)
    # - 0x1C0..0x2CF: ILT (cópia paralela da IAT)
    # - 0x2E0..: Nomes das bibliotecas e entradas Hint/Name alinhadas a 2 octetos
    grupos: list[tuple[bytes, int, list[bytes]]] = [
        (
            b"KERNEL32.dll\x00",
            0x28,
            [
                b"GetStdHandle",
                b"WriteFile",
                b"ExitProcess",
                b"ReadFile",
                b"VirtualAlloc",
                b"VirtualFree",
                b"Sleep",
            ],
        ),
        (
            b"USER32.dll\x00",
            0x68,
            [
                b"CreateWindowExA",
                b"PeekMessageA",
                b"TranslateMessage",
                b"DispatchMessageA",
                b"IsWindow",
                b"GetDC",
                b"ReleaseDC",
                b"GetAsyncKeyState",
                b"RegisterClassExA",
                b"DefWindowProcA",
            ],
        ),
        (
            b"GDI32.dll\x00",
            0xC0,
            [
                b"StretchDIBits",
            ],
        ),
        (
            b"WINMM.dll\x00",
            0xD0,
            [
                b"midiOutOpen",
                b"midiOutShortMsg",
                b"midiOutReset",
                b"midiOutClose",
                b"timeBeginPeriod",
                b"timeGetTime",
            ],
        ),
        (
            b"KERNEL32.dll\x00",
            0x108,
            [
                b"CreateFileA",
                b"CloseHandle",
                b"CreateDirectoryA",
                b"GetEnvironmentVariableA",
                b"GetModuleFileNameA",
            ],
        ),
    ]

    cursor = 0x2E0
    for idx_dll, (dll_bytes, off_iat, nomes) in enumerate(grupos):
        if cursor + len(dll_bytes) > tamanho_raw:
            raise ErroEmpacotamento(f"Secção .idata gráfica insuficiente ({tamanho_raw} octetos).")
        rva_dll = rva_idata + cursor
        buf[cursor : cursor + len(dll_bytes)] = dll_bytes
        cursor += len(dll_bytes)
        if cursor % 2 != 0:
            cursor += 1

        off_ilt = 0x1C0 + (off_iat - 0x28)
        struct.pack_into("<IIIII", buf, 0x140 + idx_dll * 20, rva_idata + off_ilt, 0, 0, rva_dll, rva_idata + off_iat)

        for idx_fn, nome in enumerate(nomes):
            fim_entrada = cursor + 2 + len(nome) + 1
            if fim_entrada > tamanho_raw:
                raise ErroEmpacotamento(f"Secção .idata gráfica excede {tamanho_raw} octetos.")
            rva_hint = rva_idata + cursor
            struct.pack_into("<H", buf, cursor, 0)
            cursor += 2
            buf[cursor : cursor + len(nome) + 1] = nome + b"\x00"
            cursor += len(nome) + 1
            if cursor % 2 != 0:
                cursor += 1
            struct.pack_into("<Q", buf, off_iat + idx_fn * 8, rva_hint)
            struct.pack_into("<Q", buf, off_ilt + idx_fn * 8, rva_hint)

    return buf, cursor


def empacotar_pe_executavel(
    resultado: ResultadoBinario,
    ponto_entrada_simbolo: str | None = None,
    com_importacoes_console: bool | None = None,
    abi: str | ConvencaoChamadaABI | None = None,
    com_importacoes_graficas: bool | None = None,
) -> bytes:
    """Empacota código máquina de 64 dígitos binários num executável válido no Formato Executável Portátil de 64 dígitos binários (PE32+, extensão.exe)."""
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

    # Deteta automaticamente se o código usa rotinas gráficas 2D nativas (USER32.dll / GDI32.dll).
    if com_importacoes_graficas is None:
        com_importacoes_graficas = (
            "__janela_criar" in resultado.simbolos
            or "__tecla_premida" in resultado.simbolos
            or "__esperar_milissegundos" in resultado.simbolos
            or "__som_tocar" in resultado.simbolos
            or "__armazenamento_guardar" in resultado.simbolos
            or "__armazenamento_ler" in resultado.simbolos
        )
    if "__janela_criar" in resultado.simbolos:
        subsistema = 2

    # Deteta automaticamente se o código usa rotinas auxiliares que chamam funções importadas da biblioteca do sistema (KERNEL32.dll).
    if com_importacoes_console is None:
        com_importacoes_console = (
            com_importacoes_graficas
            or "__escrever_stdout_pe" in resultado.simbolos
            or "__ler_stdin_pe" in resultado.simbolos
            or "__alocar_memoria" in resultado.simbolos
        )
    elif com_importacoes_graficas:
        com_importacoes_console = True

    # Calcula o deslocamento do ponto de entrada relativamente ao início da secção de código (.text).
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

    # Deslocamento no ficheiro onde começa a assinatura do executável Windows ("PE\x00\x00"), logo após o cabeçalho inicial de 128 octetos.
    e_lfanew = 0x80
    tamanho_codigo = len(resultado.codigo)
    tamanho_raw_text = alinhar(tamanho_codigo, alinhamento_ficheiro)

    # Quando existem importações, a secção de importações (.idata) ocupa o primeiro bloco virtual (0x1000) e a secção de código (.text) o seguinte (0x2000).
    # Procura carregamentos imediatos de 64 dígitos binários (0x48 0xB8 = mov rax, imm64) que apontem para endereços da tabela de importação (VA_IAT_*) para gerar relocações de base.
    rvas_reloc_dir64: list[int] = []
    if com_importacoes_console:
        rva_idata = alinhamento_secao
        tamanho_raw_idata = 2048 if com_importacoes_graficas else alinhamento_ficheiro
        rva_text = rva_idata + alinhamento_secao
        vas_iat = _VAS_IAT_TODAS if com_importacoes_graficas else {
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
    # Cada bloco termina com número par de entradas de 16 dígitos binários para manter alinhamento a 32 dígitos binários.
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

    # Calcula o número de secções e o tamanho total dos cabeçalhos alinhado ao tamanho de setor em disco (512 octetos).
    tem_reloc = len(bytes_reloc) > 0
    num_secoes = (2 if com_importacoes_console else 1) + (1 if tem_reloc else 0)
    tamanho_cabecalhos_bruto = e_lfanew + 4 + 20 + 240 + (num_secoes * 40)
    size_of_headers = alinhar(tamanho_cabecalhos_bruto, alinhamento_ficheiro)

    if com_importacoes_console:
        ptr_raw_idata = size_of_headers
        ptr_raw_text = ptr_raw_idata + tamanho_raw_idata
        if com_importacoes_graficas:
            bytes_idata, vsize_idata = _construir_secao_idata_grafica(rva_idata, tamanho_raw_idata)
        else:
            bytes_idata, vsize_idata = _construir_secao_idata(rva_idata, tamanho_raw_idata)
    else:
        ptr_raw_text = size_of_headers
        bytes_idata = bytearray()
        vsize_idata = 0

    if tem_reloc:
        rva_reloc = rva_text + alinhar(max(1, tamanho_codigo), alinhamento_secao)
        tamanho_raw_reloc = alinhar(len(bytes_reloc), alinhamento_ficheiro)
        ptr_raw_reloc = ptr_raw_text + tamanho_raw_text
        size_of_image = alinhar(rva_reloc + len(bytes_reloc), alinhamento_secao)
        size_of_init_data = tamanho_raw_idata + tamanho_raw_reloc
    else:
        rva_reloc = 0
        tamanho_raw_reloc = 0
        ptr_raw_reloc = 0
        size_of_image = alinhar(rva_text + tamanho_codigo, alinhamento_secao)
        size_of_init_data = tamanho_raw_idata

    # 1. Cabeçalho mínimo do sistema de disco (MS-DOS): assinatura "MZ" e ponteiro do cabeçalho portátil (e_lfanew) no octeto 60.
    cabecalho_dos = bytearray(e_lfanew)
    cabecalho_dos[0:2] = b"MZ"
    struct.pack_into("<I", cabecalho_dos, 60, e_lfanew)

    # 2. Assinatura de 4 octetos que identifica o formato executável portátil do Windows.
    assinatura_pe = b"PE\x00\x00"

    # 3. Cabeçalho comum de ficheiro objeto (cabeçalho comum de objeto Windows, 20 octetos): máquina, contagem de secções, tamanho do cabeçalho opcional (240) e características (0x0022).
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

    # 4. Diretórios de dados (16 entradas x 8 octetos = 128 octetos): tabela de importação (índice 1), relocações de base (índice 5) e tabela de endereços de importação (IAT, índice 12).
    diretorios = bytearray(128)
    if com_importacoes_console:
        if com_importacoes_graficas:
            struct.pack_into("<II", diretorios, 1 * 8, rva_idata + 0x140, 120)
            struct.pack_into("<II", diretorios, 12 * 8, rva_idata + 0x28, 0x110)
        else:
            struct.pack_into("<II", diretorios, 1 * 8, rva_idata, 40)
            struct.pack_into("<II", diretorios, 12 * 8, rva_idata + 0x28, 56)
    if tem_reloc:
        struct.pack_into("<II", diretorios, 5 * 8, rva_reloc, len(bytes_reloc))

    # Bandeiras de segurança da imagem: endereçamento de alta entropia, base dinâmica e compatibilidade com proteção contra execução (HIGH_ENTROPY_VA | DYNAMIC_BASE | NX_COMPAT),
    # ativando aleatorização da disposição de endereços (ASLR) e prevenção de execução de dados (DEP) quando o código é independente de posição (PIC) ou inclui secção de relocações (.reloc).
    dll_chars = 0x0160 if (tem_reloc or not com_importacoes_console) else 0x0100

    # 5. Cabeçalho opcional de 64 dígitos binários (PE32+, código mágico 0x020B, 112 octetos fixos + 128 octetos de diretórios = 240 octetos).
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

    # 6. Montagem sequencial: cabeçalhos principais + tabela de cabeçalhos de secção (40 octetos cada) + preenchimento de alinhamento + dados das secções.
    buffer = bytearray()
    buffer.extend(cabecalho_dos)
    buffer.extend(assinatura_pe)
    buffer.extend(cabecalho_coff)
    buffer.extend(cabecalho_opcional)

    if com_importacoes_console:
        # Secção de importações (.idata): dados inicializados com permissão de leitura e escrita (0xC0000040) para o carregador preencher a tabela de endereços.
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

    # Preenchimento até ao início da primeira secção em disco, seguido dos conteúdos alinhados.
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
    com_importacoes_graficas: bool | None = None,
) -> Path:
    """Grava o executável no Formato Executável Portátil de 64 dígitos binários (PE32+, extensão.exe) num ficheiro em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(
        empacotar_pe_executavel(
            resultado,
            ponto_entrada_simbolo=ponto_entrada_simbolo,
            com_importacoes_console=com_importacoes_console,
            abi=abi,
            com_importacoes_graficas=com_importacoes_graficas,
        )
    )
    return caminho_saida
