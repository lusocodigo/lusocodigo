"""Testes de compilação e execução em WebAssembly (executavel_web e modulo_web)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from lusocodigo.empacotadores.executavel_web import empacotar_html_web, gravar_modulo_web
from lusocodigo.nucleo.nivel2.gerador_wasm import compilar_programa_n2_para_wasm
from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
from lusocodigo.nucleo.nivel3.tradutor_n3 import traduzir_nivel3_para_nivel2


def _compilar_n3_wasm(codigo: str) -> bytes:
    codigo_n2 = traduzir_nivel3_para_nivel2(codigo, alvo_so="web")
    prog_n2 = analisar_nivel2(codigo_n2)
    return compilar_programa_n2_para_wasm(prog_n2)


def test_web_consola_e_2d_v8(tmp_path: Path) -> None:
    # 1. Programa de consola Nível 3 -> .wasm e .html
    codigo_consola = """
função principal devolve inteiro_64:
    escrever_linha("Olá WebAssembly!")
    devolver 42
"""
    wasm_consola = _compilar_n3_wasm(codigo_consola)
    assert wasm_consola.startswith(b"\x00asm\x01\x00\x00\x00")
    html_consola = empacotar_html_web(wasm_consola, titulo="Olá Web")
    assert "<canvas" in html_consola
    assert "WebAssembly.instantiate" in html_consola

    # 2. Programa gráfico 2D Nível 3 -> .wasm com iniciar() e passo()
    codigo_2d = """
função principal devolve inteiro_64:
    ponteiro j = sistema_criar_janela("Teste Web 2D", 64, 48, 2)
    se j igual 0:
        devolver 1
    inteiro_64 x = 4
    enquanto sistema_janela_ativa(j):
        sistema_limpar_janela(j, 0x102030)
        sistema_desenhar_retângulo(j, x, 8, 10, 10, 0xFF0000)
        sistema_mostrar_janela(j)
        sistema_tocar_som(440, 50)
        se sistema_tecla_premida(39):
            x = x + 2
        se sistema_tecla_premida(27):
            quebrar
        sistema_esperar_milissegundos(16)
    devolver 0
"""
    wasm_2d = _compilar_n3_wasm(codigo_2d)
    assert wasm_2d.startswith(b"\x00asm\x01\x00\x00\x00")

    if shutil.which("node") is not None:
        wasm_c_path = gravar_modulo_web(wasm_consola, tmp_path / "consola.wasm")
        wasm_2d_path = gravar_modulo_web(wasm_2d, tmp_path / "jogo2d.wasm")
        script_js = tmp_path / "validar.mjs"
        script_js.write_text(
            f"""
import fs from "node:fs";
import assert from "node:assert/strict";

const cBytes = fs.readFileSync({str(wasm_c_path)!r});
assert.equal(WebAssembly.validate(cBytes), true);
let saida = "";
let memC = null;
const resC = await WebAssembly.instantiate(cBytes, {{
  env: {{
    __web_escrever: (ptr, tam) => {{
      saida += new TextDecoder("utf-8").decode(new Uint8Array(memC.buffer, Number(ptr), Number(tam)));
    }},
    __web_janela_criar: () => 1n,
    __web_janela_ativa: () => 0n,
    __web_janela_apresentar: () => {{}},
    __web_tecla_premida: () => 0n,
    __web_definir_espera: () => {{}},
    __web_som_tocar: () => {{}},
    __web_armazenamento_guardar: () => {{}},
    __web_armazenamento_ler: (_c, p) => p,
  }},
}});
memC = resC.instance.exports.memoria;
assert.equal(resC.instance.exports.principal(), 42n);
assert.equal(saida, "Olá WebAssembly!\\n");

const jBytes = fs.readFileSync({str(wasm_2d_path)!r});
assert.equal(WebAssembly.validate(jBytes), true);
let memJ = null;
let teclas = new Set([39]);
let ultPixels = null;
let tonsTocados = [];
const resJ = await WebAssembly.instantiate(jBytes, {{
  env: {{
    __web_escrever: () => {{}},
    __web_janela_criar: () => 1n,
    __web_janela_ativa: () => 1n,
    __web_janela_apresentar: (ptr, larg, alt) => {{
      const buf = new Uint8Array(memJ.buffer, Number(ptr), Number(larg) * Number(alt) * 4);
      ultPixels = Uint8Array.from(buf);
    }},
    __web_tecla_premida: (c) => (teclas.has(Number(c)) ? 1n : 0n),
    __web_definir_espera: () => {{}},
    __web_som_tocar: (f, d) => {{ tonsTocados.push([Number(f), Number(d)]); }},
    __web_armazenamento_guardar: () => {{}},
    __web_armazenamento_ler: (_c, p) => p,
  }},
}});
memJ = resJ.instance.exports.memoria;
assert.equal(resJ.instance.exports.iniciar(), 1n);
assert.equal(resJ.instance.exports.passo(), 1n);
assert.deepEqual(tonsTocados[0], [440, 50]);
// Fundo em (0, 0) = 0x102030 -> R=0x10, G=0x20, B=0x30
assert.equal(ultPixels[0], 0x10);
assert.equal(ultPixels[1], 0x20);
assert.equal(ultPixels[2], 0x30);
// Retângulo em (4, 8) = 0xFF0000 -> R=0xFF, G=0x00, B=0x00
const offRect = (8 * 64 + 4) * 4;
assert.equal(ultPixels[offRect], 0xFF);
assert.equal(ultPixels[offRect + 1], 0x00);
assert.equal(ultPixels[offRect + 2], 0x00);
// Premir Esc (27) faz passo() devolver 0n
teclas = new Set([27]);
assert.equal(resJ.instance.exports.passo(), 0n);
""",
            encoding="utf-8",
        )
        proc = subprocess.run(["node", str(script_js)], capture_output=True, text=True, check=False)
        assert proc.returncode == 0, f"Node falhou:\n{proc.stdout}\n{proc.stderr}"
