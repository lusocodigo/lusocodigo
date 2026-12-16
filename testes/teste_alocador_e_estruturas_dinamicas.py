"""Testes do Ciclo 4: correção dos 4 bugs da 5.ª auditoria e alocação de registos Linear Scan integrada."""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from lusocodigo.empacotadores.objeto_linux import empacotar_elf64_objeto
from lusocodigo.empacotadores.executavel_windows import VA_IAT_VIRTUAL_ALLOC, empacotar_pe_executavel, gravar_pe_executavel
from lusocodigo.ferramentas.servidor_editor import ServidorLSP
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario
from lusocodigo.nucleo.modulos import _aplicar_namespace_modulo
from lusocodigo.nucleo.nivel2 import compilar_nivel2
from lusocodigo.nucleo.nivel2.otimizador_n2 import (
    FuncaoIR,
    InstrucaoIR,
    alocar_registos_linear_scan,
    otimizar_programa_n2,
)
from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
from lusocodigo.nucleo.nivel3 import compilar_nivel3
from lusocodigo.nucleo.tabela import TabelaArquitetura


def _wsl_disponivel() -> bool:
    if shutil.which("wsl") is None:
        return False
    try:
        r = subprocess.run(
            ["wsl", "-d", "Ubuntu", "--", "sh", "-c", "command -v ld >/dev/null"],
            capture_output=True,
            timeout=15,
        )
        return r.returncode == 0
    except Exception:
        return False


def _caminho_wsl(p: Path) -> str:
    drive = p.drive[0].lower()
    resto = p.as_posix().split(":", 1)[1]
    return f"/mnt/{drive}{resto}"


def test_pe_reloc_offset_zero_de_pagina(tabela_x86_64: TabelaArquitetura) -> None:
    # Força uma instrução 48 B8 <VA_IAT_VIRTUAL_ALLOC> exatamente no offset 0x1000 - 2 da secção .text,
    # de modo que o campo de 8 bytes comece no offset 0 da página seguinte (rva & 0xFFF == 0).
    codigo = bytearray(b"\x90" * (4096 - 2))
    codigo.extend(b"\x48\xB8" + struct.pack("<Q", VA_IAT_VIRTUAL_ALLOC))
    codigo.extend(b"\xC3")

    res = ResultadoBinario(
        codigo=bytes(codigo),
        simbolos={"__alocar_memoria": 0},
        tabela=tabela_x86_64,
    )
    pe = empacotar_pe_executavel(res)
    e_lfanew = struct.unpack_from("<I", pe, 60)[0]
    reloc_rva, reloc_sz = struct.unpack_from("<II", pe, e_lfanew + 24 + 112 + 5 * 8)
    assert reloc_rva > 0 and reloc_sz == 12
    # Localiza o bloco .reloc nos dados brutos (última secção)
    num_sec = struct.unpack_from("<H", pe, e_lfanew + 6)[0]
    off_sec_reloc = e_lfanew + 24 + 240 + (num_sec - 1) * 40
    ptr_raw_reloc = struct.unpack_from("<I", pe, off_sec_reloc + 20)[0]
    page_rva, blk_sz, entrada0, entrada1 = struct.unpack_from("<IIHH", pe, ptr_raw_reloc)
    assert (page_rva & 0xFFF) == 0
    assert blk_sz == 12
    assert entrada0 == 0xA000  # IMAGE_REL_BASED_DIR64 no offset 0 da página!
    assert entrada1 == 0x0000  # padding


@pytest.mark.skipif(not _wsl_disponivel(), reason="WSL Ubuntu com ld não disponível")
def test_elf_obj_comparacoes_decimais_sem_colisao_cmpd(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    # Dois ficheiros .o com comparações DECIMAL não podem colidir em __cmpd_*
    res_a = compilar_nivel2(
        "função cmp_a(decimal x, decimal y) devolve inteiro_64:\n    se x menor_que y:\n        devolver 1\n    devolver 0\n",
        tabela_x86_64,
        alvo_so="linux_x86_64",
        emitir_arranque=False,
    )
    res_b = compilar_nivel2(
        "externo função cmp_a(decimal x, decimal y) devolve inteiro_64\nfunção principal devolve inteiro_64:\n    decimal a = 1.5\n    decimal b = 2.5\n    se a menor_que b:\n        devolver cmp_a(a, b) + 41\n    devolver 0\n",
        tabela_x86_64,
        alvo_so="linux_x86_64",
        emitir_arranque=True,
    )
    obj_a = tmp_path / "cmp_a.o"
    obj_b = tmp_path / "cmp_b.o"
    elf = tmp_path / "cmp_ab.elf"
    obj_a.write_bytes(empacotar_elf64_objeto(res_a))
    obj_b.write_bytes(empacotar_elf64_objeto(res_b))

    r = subprocess.run(
        [
            "wsl",
            "-d",
            "Ubuntu",
            "--",
            "sh",
            "-c",
            f"ld -e __inicio_lusocodigo '{_caminho_wsl(obj_b)}' '{_caminho_wsl(obj_a)}' -o '{_caminho_wsl(elf)}' && '{_caminho_wsl(elf)}'",
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert r.returncode == 42


def test_divisao_i64_exata_e_linear_scan_backedges_e_integracao_gerador(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    # 1. Divisão inteira > 2^53 sem perda de precisão float64
    prog = analisar_nivel2(
        "função principal devolve inteiro_64:\n    devolver 9007199254740993 / 3\n"
    )
    prog_otim, _ = otimizar_programa_n2(prog)
    # 9007199254740993 // 3 = 3002399751580331 exato (float64 daria ...330)
    assert prog_otim.funcoes[0].corpo[0].valor.valor == 3002399751580331  # type: ignore[union-attr]

    # 2. Extensão de intervalos de vida por backedges de ciclos e exclusão de falsas variáveis
    fn_ir = FuncaoIR(
        nome="loop",
        parametros=("x",),
        instrucoes=(
            InstrucaoIR("CONST_DEC", destino="d", arg1="1.5"),
            InstrucaoIR("ETIQUETA", arg1="L_ini"),
            InstrucaoIR("MOVER", destino="w", arg1="y"),
            InstrucaoIR("CHAMAR", destino="r", arg1="func_ext", extra=("x",)),
            InstrucaoIR("SALTAR", arg1="L_ini"),
            InstrucaoIR("MOVER", destino="z", arg1="w"),
        ),
    )
    mapa, spills = alocar_registos_linear_scan(fn_ir, ("registo_geral_12_64", "registo_geral_13_64", "registo_geral_14_64"), ignorar_temporarios=True)
    assert "func_ext" not in mapa and "1.5" not in mapa
    assert "x" in mapa and "w" in mapa and not spills
    assert mapa["x"] != mapa["w"]  # x estendido até L_ini..backedge colide com w dentro do ciclo

    # 3. Execução nativa PE usando variáveis reais alocadas em R12..R15 (incluindo loop PARA_CADA e chamada)
    codigo = """
função somar_ciclo(inteiro_64 n) devolve inteiro_64:
    inteiro_64 acc = 0
    para_cada inteiro_64 i de 1 até n:
        acc = acc + i
    devolver acc

função principal devolve inteiro_64:
    devolver somar_ciclo(9)
"""
    res = compilar_nivel2(codigo, tabela_x86_64)
    exe = tmp_path / "reg_alloc.exe"
    gravar_pe_executavel(res, exe, ponto_entrada_simbolo="__inicio_lusocodigo")
    assert exe.read_bytes()[:2] == b"MZ"
    if sys.platform == "win32":
        proc = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
        assert proc.returncode == 45

    # Regressão específica de para_cada com 5 variáveis vivas (2*10 + 20 + 30 + 40 = 110)
    codigo_para = """
função bug_para_cada devolve inteiro_64:
    inteiro_64 a = 10
    inteiro_64 b = 20
    inteiro_64 c = 30
    inteiro_64 d = 40
    inteiro_64 r = 0
    para_cada inteiro_64 i de 1 até 2:
        r = r + a
    devolver r + b + c + d

função principal devolve inteiro_64:
    devolver bug_para_cada()
"""
    res_para = compilar_nivel2(codigo_para, tabela_x86_64)
    exe_para = tmp_path / "bug_para_cada.exe"
    gravar_pe_executavel(res_para, exe_para, ponto_entrada_simbolo="__inicio_lusocodigo")
    assert exe_para.read_bytes()[:2] == b"MZ"
    if sys.platform == "win32":
        proc_para = subprocess.run([str(exe_para)], capture_output=True, text=True, timeout=15)
        assert proc_para.returncode == 110

    # 4. Nível 3 completo compilado com Linear Scan ativo
    res_n3 = compilar_nivel3(
        'função principal devolve inteiro_64:\n    lista l = [10, 20, 12]\n    devolver somar_lista(l)\n',
        tabela_x86_64,
    )
    exe_n3 = tmp_path / "reg_alloc_n3.exe"
    gravar_pe_executavel(res_n3, exe_n3, ponto_entrada_simbolo="__inicio_lusocodigo")
    assert exe_n3.read_bytes()[:2] == b"MZ"
    if sys.platform == "win32":
        assert subprocess.run([str(exe_n3)], capture_output=True, timeout=15).returncode == 42


def test_lsp_utf16_completo_e_namespace_seguro(tmp_path: Path) -> None:
    # 1. Namespace não altera strings, comentários nem montador_início
    mod_txt = (
        'função calc(inteiro_64 x) devolve inteiro_64:\n'
        '    ; comentário sobre calc\n'
        '    devolver x + 1\n'
        'função texto_teste devolve texto:\n'
        '    devolver "calc"\n'
    )
    ns = _aplicar_namespace_modulo(mod_txt, "m")
    assert "função m__calc(" in ns
    assert "; comentário sobre calc" in ns
    assert '"calc"' in ns

    # 2. LSP codeAction, formatting e documentSymbol em UTF-16 após emoji 🚀
    srv = ServidorLSP()
    uri = (tmp_path / "u16_all.luso").as_uri()
    txt = 'texto e = "🚀"\n; 🚀\nfunção func_ok devolve inteiro_64:\n    devolver 1\n'
    srv.processar_mensagem(
        {"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {"textDocument": {"uri": uri, "text": txt}}}
    )
    syms = srv.processar_mensagem(
        {"jsonrpc": "2.0", "id": 1, "method": "textDocument/documentSymbol", "params": {"textDocument": {"uri": uri}}}
    )[0]["result"]
    assert syms[0]["name"] == "func_ok"

    txt_fmt = 'função principal devolve inteiro_64:\n    texto x = "🚀" + inteiro_para_texto(maximo(1, 2))\n    devolver 1\n'
    uri_fmt = (tmp_path / "u16_fmt.luso").as_uri()
    srv.processar_mensagem(
        {"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {"textDocument": {"uri": uri_fmt, "text": txt_fmt}}}
    )
    edicoes = srv.processar_mensagem(
        {"jsonrpc": "2.0", "id": 2, "method": "textDocument/formatting", "params": {"textDocument": {"uri": uri_fmt}}}
    )[0]["result"]
    # '    TEXTO x = "🚀" + inteiro_para_texto(' -> 39 chars Py, 🚀 ocupa 2 UTF-16 units -> col UTF-16 = 40!
    assert len(edicoes) == 1
    assert edicoes[0]["range"]["start"]["character"] == 40
    assert edicoes[0]["newText"] == "máximo"
