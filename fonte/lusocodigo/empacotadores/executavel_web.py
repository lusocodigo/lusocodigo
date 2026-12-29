"""Empacotador WebAssembly para navegador (`.wasm` e `.html` autónomo) do LusoCódigo."""

from __future__ import annotations

import base64
from functools import lru_cache
import hashlib
import html
from pathlib import Path

from lusocodigo.nucleo.erros import ErroEmpacotamento
from lusocodigo.nucleo.recursos import obter_diretorio_recurso


@lru_cache(maxsize=1)
def _carregar_modelo_html_web() -> str:
    """Carrega o modelo HTML5 do executor WebAssembly a partir dos recursos do pacote."""
    caminho = obter_diretorio_recurso("empacotadores/modelos") / "executor_web.html"
    return caminho.read_text(encoding="utf-8")


def empacotar_html_web(
    wasm_bytes: bytes,
    titulo: str = "LusoCódigo Web",
    url_atualizacao: str = "",
    versao_wasm: str = "",
) -> str:
    """Empacota um módulo WebAssembly num documento HTML5 autónomo pronto a abrir no navegador."""
    if not wasm_bytes.startswith(b"\x00asm"):
        raise ErroEmpacotamento("Os octetos fornecidos não formam um módulo WebAssembly válido.")
    modelo_html = _carregar_modelo_html_web()
    wasm_b64 = base64.b64encode(wasm_bytes).decode("ascii")
    titulo_seguro = html.escape(titulo)
    url_norm = url_atualizacao.strip()
    if url_norm and not url_norm.endswith("/"):
        url_norm += "/"
    versao_final = versao_wasm or hashlib.sha256(wasm_bytes + modelo_html.encode("utf-8")).hexdigest()[:16]
    return (
        modelo_html.replace("__TITULO_HTML__", titulo_seguro)
        .replace("__WASM_BASE64__", wasm_b64)
        .replace("__URL_ATUALIZACAO__", html.escape(url_norm))
        .replace("__VERSAO_WASM__", html.escape(versao_final))
    )


def gravar_executavel_web(
    wasm_bytes: bytes,
    caminho_saida: Path,
    titulo: str = "LusoCódigo Web",
    url_atualizacao: str = "",
    versao_wasm: str = "",
) -> Path:
    """Grava o executável Web autónomo (``.html`` com WebAssembly embutido) em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_text(
        empacotar_html_web(
            wasm_bytes,
            titulo=titulo,
            url_atualizacao=url_atualizacao,
            versao_wasm=versao_wasm,
        ),
        encoding="utf-8",
    )
    return caminho_saida


def gravar_modulo_web(wasm_bytes: bytes, caminho_saida: Path) -> Path:
    """Grava o módulo binário WebAssembly puro (``.wasm``) em disco."""
    if not wasm_bytes.startswith(b"\x00asm"):
        raise ErroEmpacotamento("Os octetos fornecidos não formam um módulo WebAssembly válido.")
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(wasm_bytes)
    return caminho_saida
