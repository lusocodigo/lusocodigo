"""Testes de compilação e assinatura de pacotes Android (`.apk` / `executavel_android`)."""

from __future__ import annotations

import hashlib
import io
import struct
import zipfile
import zlib
from pathlib import Path

from lusocodigo.empacotadores.executavel_android import (
    empacotar_apk_android,
    verificar_assinatura_apk_v2,
)
from lusocodigo.ferramentas.linha_comandos import executar_cli
from lusocodigo.nucleo.nivel2.gerador_wasm import compilar_programa_n2_para_wasm
from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
from lusocodigo.nucleo.nivel3.tradutor_n3 import traduzir_nivel3_para_nivel2


def _compilar_n3_wasm(codigo: str) -> bytes:
    codigo_n2 = traduzir_nivel3_para_nivel2(codigo, alvo_so="web")
    prog_n2 = analisar_nivel2(codigo_n2)
    return compilar_programa_n2_para_wasm(prog_n2)


def test_apk_android_estrutura_dex_axml_e_assinatura(tmp_path: Path) -> None:
    codigo_2d = """
função principal devolve inteiro_64:
    ponteiro j = sistema_criar_janela("Teste Android 2D", 64, 48, 2)
    se j igual 0:
        devolver 1
    enquanto sistema_janela_ativa(j):
        sistema_limpar_janela(j, 0x102030)
        sistema_desenhar_retângulo(j, 4, 8, 10, 10, 0xFF0000)
        sistema_mostrar_janela(j)
        sistema_esperar_milissegundos(16)
    devolver 0
"""
    wasm_bytes = _compilar_n3_wasm(codigo_2d)

    # PNG mínimo 1x1 válido para testar inclusão de ícone e resources.arsc
    icone_path = tmp_path / "icone.png"
    icone_path.write_bytes(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc`\x00\x02\x00\x00"
        b"\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    apk_bytes = empacotar_apk_android(
        wasm_bytes,
        titulo="Teste Android 2D",
        pacote="org.lusocodigo.app.teste_android",
        caminho_icone=icone_path,
    )

    # 1. Integridade ZIP e ficheiros obrigatórios
    with zipfile.ZipFile(io.BytesIO(apk_bytes), "r") as zf:
        assert zf.testzip() is None
        nomes = set(zf.namelist())
        assert {
            "AndroidManifest.xml",
            "classes.dex",
            "assets/index.html",
            "res/drawable/ic_launcher.png",
            "resources.arsc",
            "META-INF/MANIFEST.MF",
            "META-INF/LUSO.SF",
            "META-INF/LUSO.EC",
        }.issubset(nomes)

        manifest = zf.read("AndroidManifest.xml")
        assert struct.unpack_from("<HH", manifest, 0) == (0x0003, 8)
        assert "org.lusocodigo.app.teste_android".encode("utf-16-le") in manifest
        assert "org.lusocodigo.app.AtividadePrincipal".encode("utf-16-le") in manifest

        dex = zf.read("classes.dex")
        assert dex[:8] == b"dex\n035\x00"
        checksum_lido = struct.unpack_from("<I", dex, 8)[0]
        assert checksum_lido == (zlib.adler32(dex[12:]) & 0xFFFFFFFF)
        assert dex[12:32] == hashlib.sha1(dex[32:]).digest()
        assert b"loadDataWithBaseURL" in dex
        assert b"https://lusocodigo.local/" in dex
        assert struct.pack("<H", 0x053D) in dex

        html_bytes = zf.read("assets/index.html").decode("utf-8")
        assert "WebAssembly.instantiate" in html_bytes

        sf_txt = zf.read("META-INF/LUSO.SF").decode("utf-8")
        assert "X-Android-APK-Signed: 2" in sf_txt

        # Entradas não comprimidas alinhadas a 4 bytes
        for nome_alinhado in ("resources.arsc", "res/drawable/ic_launcher.png"):
            info = zf.getinfo(nome_alinhado)
            assert info.compress_type == zipfile.ZIP_STORED
            n_len, ex_len = struct.unpack_from("<HH", apk_bytes, info.header_offset + 26)
            pos_dados = info.header_offset + 30 + n_len + ex_len
            assert pos_dados % 4 == 0

    # 2. Assinatura APK Signature Scheme v2 válida e sensível a adulteração
    assert verificar_assinatura_apk_v2(apk_bytes) is True
    adulterado = bytearray(apk_bytes)
    adulterado[100] ^= 0xFF
    assert verificar_assinatura_apk_v2(bytes(adulterado)) is False


def test_cli_compilar_formato_executavel_android(tmp_path: Path) -> None:
    fonte = tmp_path / "ola_android.luso"
    fonte.write_text(
        'função principal devolve inteiro_64:\n    escrever_linha("Olá Android!")\n    devolver 0\n',
        encoding="utf-8",
    )
    apk_saida = tmp_path / "ola.apk"
    codigo_retorno = executar_cli(
        ["compilar", str(fonte), "formato", "executavel_android", "saida", str(apk_saida)]
    )
    assert codigo_retorno == 0
    assert apk_saida.is_file()
    apk_bytes = apk_saida.read_bytes()
    assert verificar_assinatura_apk_v2(apk_bytes) is True
    with zipfile.ZipFile(io.BytesIO(apk_bytes), "r") as zf:
        assert zf.testzip() is None
        assert "res/drawable/ic_launcher.png" not in zf.namelist()


def test_apk_android_icone_adaptativo_e_orientacao_sensor(tmp_path: Path) -> None:
    codigo = 'função principal devolve inteiro_64:\n    devolver 0\n'
    wasm_bytes = _compilar_n3_wasm(codigo)
    png_1x1 = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc`\x00\x02\x00\x00"
        b"\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    ico = tmp_path / "ico.png"
    bg = tmp_path / "bg.png"
    fg = tmp_path / "fg.png"
    for p in (ico, bg, fg):
        p.write_bytes(png_1x1)

    apk_bytes = empacotar_apk_android(
        wasm_bytes,
        titulo="Teste Adaptativo",
        pacote="org.lusocodigo.app.adaptativo",
        caminho_icone=ico,
        caminho_icone_fundo=bg,
        caminho_icone_frente=fg,
        url_atualizacao="https://lusocodigo.org/jogos/super-mario-luso/",
    )
    assert verificar_assinatura_apk_v2(apk_bytes) is True
    with zipfile.ZipFile(io.BytesIO(apk_bytes), "r") as zf:
        assert zf.testzip() is None
        nomes = set(zf.namelist())
        assert {
            "res/drawable/ic_launcher.png",
            "res/drawable/ic_launcher_bg.png",
            "res/drawable/ic_launcher_fg.png",
            "res/drawable-v26/ic_launcher.xml",
            "resources.arsc",
        }.issubset(nomes)
        manifest = zf.read("AndroidManifest.xml")
        assert "screenOrientation".encode("utf-16-le") in manifest
        assert "android.permission.INTERNET".encode("utf-16-le") in manifest
        assert b"loadDataWithBaseURL" in zf.read("classes.dex")
        assert b"https://lusocodigo.org/jogos/super-mario-luso/" in zf.read("classes.dex")
        assert "https://lusocodigo.org/jogos/super-mario-luso/" in zf.read("assets/index.html").decode("utf-8")
        adaptive_xml = zf.read("res/drawable-v26/ic_launcher.xml")
        assert struct.unpack_from("<HH", adaptive_xml, 0) == (0x0003, 8)
        assert "adaptive-icon".encode("utf-16-le") in adaptive_xml

