"""Empacotador nativo Android (`.apk` assinado v1 e v2) do LusoCódigo."""

from __future__ import annotations

import base64
import hashlib
import re
import zipfile
from pathlib import Path

from lusocodigo.empacotadores.android.assinatura_v2 import (
    _aplicar_assinatura_apk_v2,
    _construir_zip_alinhado,
    verificar_assinatura_apk_v2,
)
from lusocodigo.empacotadores.android.criptografia import (
    _construir_certificado_x509,
    _construir_pkcs7_luso_ec,
    _gerar_par_chaves_p256,
)
from lusocodigo.empacotadores.android.dex import _gerar_classes_dex
from lusocodigo.empacotadores.android.recursos_binarios import (
    _construir_adaptive_icon_axml,
    _construir_manifest_axml,
    _construir_resources_arsc,
)
from lusocodigo.empacotadores.executavel_web import empacotar_html_web
from lusocodigo.nucleo.erros import ErroEmpacotamento

def _normalizar_nome_pacote(titulo: str, pacote: str | None) -> str:
    """Deriva um identificador de pacote Android válido (`org.lusocodigo.app.<slug>`)."""
    if pacote is not None:
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+", pacote):
            raise ErroEmpacotamento(f"Nome de pacote Android inválido: '{pacote}'.")
        return pacote
    slug = re.sub(r"[^a-z0-9]+", "_", titulo.lower()).strip("_") or "programa"
    if slug[0].isdigit():
        slug = f"app_{slug}"
    return f"org.lusocodigo.app.{slug}"


def _construir_manifest_mf_e_sf(entradas: list[tuple[str, bytes, int]]) -> tuple[bytes, bytes]:
    """Gera os ficheiros `META-INF/MANIFEST.MF` e `META-INF/LUSO.SF` com resumos SHA-256."""
    mf_linhas = ["Manifest-Version: 1.0", "Created-By: LusoCodigo", ""]
    sf_entradas: list[str] = []

    for nome, conteudo, _ in entradas:
        digest_b64 = base64.b64encode(hashlib.sha256(conteudo).digest()).decode("ascii")
        bloco_mf = f"Name: {nome}\r\nSHA-256-Digest: {digest_b64}\r\n\r\n"
        mf_linhas.append(bloco_mf.rstrip("\r\n"))
        bloco_hash_b64 = base64.b64encode(
            hashlib.sha256(bloco_mf.encode("utf-8")).digest()
        ).decode("ascii")
        sf_entradas.append(f"Name: {nome}\r\nSHA-256-Digest: {bloco_hash_b64}\r\n\r\n")

    mf_bytes = ("\r\n".join(mf_linhas) + "\r\n").encode("utf-8")
    mf_digest_b64 = base64.b64encode(hashlib.sha256(mf_bytes).digest()).decode("ascii")
    sf_cabecalho = (
        "Signature-Version: 1.0\r\n"
        "Created-By: LusoCodigo\r\n"
        "X-Android-APK-Signed: 2\r\n"
        f"SHA-256-Digest-Manifest: {mf_digest_b64}\r\n\r\n"
    )
    sf_bytes = (sf_cabecalho + "".join(sf_entradas)).encode("utf-8")
    return mf_bytes, sf_bytes


def empacotar_apk_android(
    wasm_bytes: bytes,
    titulo: str = "LusoCódigo Android",
    pacote: str | None = None,
    caminho_icone: Path | None = None,
    chave_privada_int: int | None = None,
    caminho_icone_fundo: Path | None = None,
    caminho_icone_frente: Path | None = None,
    url_atualizacao: str = "",
) -> bytes:
    """Empacota um módulo WebAssembly num ficheiro `.apk` Android assinado (v1 e v2)."""
    if not wasm_bytes.startswith(b"\x00asm"):
        raise ErroEmpacotamento("Os octetos fornecidos não formam um módulo WebAssembly válido.")

    pacote_norm = _normalizar_nome_pacote(titulo, pacote)
    icone_bytes: bytes | None = None
    if caminho_icone is not None and caminho_icone.is_file():
        icone_bytes = caminho_icone.read_bytes()

    fundo_bytes: bytes | None = None
    frente_bytes: bytes | None = None
    if (
        caminho_icone_fundo is not None
        and caminho_icone_fundo.is_file()
        and caminho_icone_frente is not None
        and caminho_icone_frente.is_file()
    ):
        fundo_bytes = caminho_icone_fundo.read_bytes()
        frente_bytes = caminho_icone_frente.read_bytes()
    adaptativo = icone_bytes is not None and fundo_bytes is not None and frente_bytes is not None

    html_str = empacotar_html_web(
        wasm_bytes,
        titulo=titulo,
        url_atualizacao=url_atualizacao,
    ).replace(
        '<html lang="pt">',
        '<html lang="pt" class="modo-app-android">',
        1,
    )
    html_web = html_str.encode("utf-8")
    manifest_axml = _construir_manifest_axml(
        pacote_norm,
        titulo,
        tem_icone=icone_bytes is not None,
        permitir_internet=bool(url_atualizacao.strip()),
    )
    url_base = url_atualizacao.strip() or "https://lusocodigo.local/"
    if not url_base.endswith("/"):
        url_base += "/"
    classes_dex = _gerar_classes_dex(url_base=url_base)

    entradas: list[tuple[str, bytes, int]] = [
        ("AndroidManifest.xml", manifest_axml, zipfile.ZIP_DEFLATED),
        ("classes.dex", classes_dex, zipfile.ZIP_DEFLATED),
        ("assets/index.html", html_web, zipfile.ZIP_DEFLATED),
    ]
    if icone_bytes is not None:
        entradas.append(("res/drawable/ic_launcher.png", icone_bytes, zipfile.ZIP_STORED))
        if adaptativo and fundo_bytes is not None and frente_bytes is not None:
            entradas.append(("res/drawable/ic_launcher_bg.png", fundo_bytes, zipfile.ZIP_STORED))
            entradas.append(("res/drawable/ic_launcher_fg.png", frente_bytes, zipfile.ZIP_STORED))
            entradas.append(
                ("res/drawable-v26/ic_launcher.xml", _construir_adaptive_icon_axml(), zipfile.ZIP_DEFLATED)
            )
        entradas.append(
            ("resources.arsc", _construir_resources_arsc(pacote_norm, adaptativo=adaptativo), zipfile.ZIP_STORED)
        )

    d, pub_bytes = _gerar_par_chaves_p256(chave_privada_int)
    cert_der, issuer_der, serial = _construir_certificado_x509(d, pub_bytes)
    mf_bytes, sf_bytes = _construir_manifest_mf_e_sf(entradas)
    ec_bytes = _construir_pkcs7_luso_ec(d, cert_der, issuer_der, serial, sf_bytes)

    todas_entradas = entradas + [
        ("META-INF/MANIFEST.MF", mf_bytes, zipfile.ZIP_DEFLATED),
        ("META-INF/LUSO.SF", sf_bytes, zipfile.ZIP_DEFLATED),
        ("META-INF/LUSO.EC", ec_bytes, zipfile.ZIP_DEFLATED),
    ]
    zip_alinhado = _construir_zip_alinhado(todas_entradas)
    return _aplicar_assinatura_apk_v2(zip_alinhado, d, pub_bytes, cert_der)


def gravar_executavel_android(
    wasm_bytes: bytes,
    caminho_saida: Path,
    titulo: str = "LusoCódigo Android",
    pacote: str | None = None,
    caminho_icone: Path | None = None,
    chave_privada_int: int | None = None,
    caminho_icone_fundo: Path | None = None,
    caminho_icone_frente: Path | None = None,
    url_atualizacao: str = "",
) -> Path:
    """Grava o pacote Android `.apk` assinado em disco."""
    apk_bytes = empacotar_apk_android(
        wasm_bytes,
        titulo=titulo,
        pacote=pacote,
        caminho_icone=caminho_icone,
        chave_privada_int=chave_privada_int,
        caminho_icone_fundo=caminho_icone_fundo,
        caminho_icone_frente=caminho_icone_frente,
        url_atualizacao=url_atualizacao,
    )
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(apk_bytes)
    return caminho_saida


__all__ = [
    "empacotar_apk_android",
    "gravar_executavel_android",
    "verificar_assinatura_apk_v2",
]
