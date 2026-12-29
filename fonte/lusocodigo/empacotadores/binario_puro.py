"""Empacotador de imagem binária plana (extensão .bin) e formato hexadecimal da Intel (hexadecimal Intel, extensão .hex)."""

from __future__ import annotations

from pathlib import Path

from lusocodigo.nucleo.erros import ErroEmpacotamento
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario


def empacotar_binario_puro(resultado: ResultadoBinario) -> bytes:
    """Devolve diretamente a sequência de octetos da imagem binária plana sem cabeçalhos nem metadados."""
    return resultado.codigo


def empacotar_intel_hex(
    resultado: ResultadoBinario,
    endereco_inicial: int | None = None,
    usar_origem_padrao: bool = True,
) -> str:
    """Serializa o código binário no formato textual hexadecimal da Intel (hexadecimal Intel, variantes I8HEX ou I32HEX)."""
    # Determina o endereço de carregamento inicial: usa o endereço explícito do
    # resultado binário ou, por omissão, a origem predefinida na tabela da arquitetura.
    if endereco_inicial is None:
        if resultado.endereco_base != 0 or resultado.origem_explicita or not usar_origem_padrao:
            endereco_inicial = resultado.endereco_base
        else:
            cfg_bin = resultado.tabela.formatos_binarios.get("binario_puro", {})
            origem_str = str(cfg_bin.get("endereco_origem_padrao", "0x0"))
            endereco_inicial = int(origem_str, 16)

    if endereco_inicial < 0 or endereco_inicial > 0xFFFFFFFF:
        raise ErroEmpacotamento(
            f"Endereço inicial 0x{endereco_inicial:X} fora do intervalo de 32 dígitos binários para o formato hexadecimal da Intel."
        )

    codigo = resultado.codigo
    if endereco_inicial + len(codigo) > 0x100000000:
        raise ErroEmpacotamento(
            "O binário excede o espaço de 4 gigaoctetos binários suportado por registos de endereço linear de 32 dígitos binários."
        )

    linhas: list[str] = []
    # Acima de 64 KiB (0x10000) é necessário emitir registos de endereço linear estendido (I32HEX).
    precisa_i32 = (endereco_inicial + len(codigo)) > 0x10000
    segmento_atual = -1

    deslocamento = 0
    while deslocamento < len(codigo):
        endereco_abs = endereco_inicial + deslocamento
        seg_superior = (endereco_abs >> 16) & 0xFFFF
        # Sempre que muda o segmento de 64 KiB, emite um registo de tipo 04 com os 16 dígitos binários superiores.
        if precisa_i32 and seg_superior != segmento_atual:
            segmento_atual = seg_superior
            soma_ela = 2 + 0 + 0 + 0x04 + ((seg_superior >> 8) & 0xFF) + (seg_superior & 0xFF)
            csum_ela = (-soma_ela) & 0xFF
            linhas.append(f":02000004{seg_superior:04X}{csum_ela:02X}")

        # Cada registo de dados (tipo 00) transporta no máximo 16 octetos sem cruzar a fronteira de 64 KiB.
        endereco = endereco_abs & 0xFFFF
        limite_seg = 0x10000 - endereco
        tam_bloco = min(16, len(codigo) - deslocamento, limite_seg)
        bloco = codigo[deslocamento : deslocamento + tam_bloco]
        tamanho = len(bloco)
        # A soma de verificação (checksum) corresponde ao complemento para dois da soma dos octetos da linha.
        soma = (
            tamanho
            + ((endereco >> 8) & 0xFF)
            + (endereco & 0xFF)
            + 0x00
            + sum(bloco)
        )
        checksum = (-soma) & 0xFF
        dados_hex = "".join(f"{b:02X}" for b in bloco)
        linhas.append(f":{tamanho:02X}{endereco:04X}00{dados_hex}{checksum:02X}")
        deslocamento += tam_bloco

    # Registo final de fim de ficheiro (tipo 01, soma de verificação fixa 0xFF).
    linhas.append(":00000001FF")
    return "\n".join(linhas) + "\n"


def gravar_binario_puro(resultado: ResultadoBinario, caminho_saida: Path) -> Path:
    """Grava a imagem binária plana (extensão .bin) num ficheiro em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(empacotar_binario_puro(resultado))
    return caminho_saida


def gravar_intel_hex(
    resultado: ResultadoBinario,
    caminho_saida: Path,
    endereco_inicial: int | None = None,
    usar_origem_padrao: bool = True,
) -> Path:
    """Grava a representação textual hexadecimal da Intel (hexadecimal Intel, extensão .hex) num ficheiro em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_text(
        empacotar_intel_hex(
            resultado,
            endereco_inicial=endereco_inicial,
            usar_origem_padrao=usar_origem_padrao,
        ),
        encoding="utf-8",
    )
    return caminho_saida
