"""Testes do Ciclo 3: regressões da 4.ª auditoria, FFI C real com libc, COFF .obj, PE ASLR, DWARF, IR/Otimizador, Módulos/LSP e round-trip das 6 ISAs."""

from __future__ import annotations

import shutil
import struct
import subprocess
from pathlib import Path

import pytest

from empacotadores.objeto_coff import empacotar_coff64_objeto
from empacotadores.pe import empacotar_pe_executavel, gravar_pe_executavel
from ferramentas.cli import executar_cli
from ferramentas.lsp_servidor import ServidorLSP
from nucleo.desmontador import DesmontadorBinario
from nucleo.erros import ErroTipo
from nucleo.modulos import resolver_importacoes_com_origem
from nucleo.montador import montar_codigo_fonte
from nucleo.nivel2 import compilar_ficheiro_nivel2, compilar_nivel2
from nucleo.nivel2.ir_otimizador import (
    alocar_registos_linear_scan,
    construir_ir_tres_enderecos,
    otimizar_programa_n2,
)
from nucleo.nivel2.sintatico_n2 import analisar_nivel2
from nucleo.nivel3 import compilar_ficheiro_nivel3, compilar_nivel3
from nucleo.nivel3.sintatico_n3 import analisar_nivel3
from nucleo.nivel3.verificador_n3 import verificar_tipos_nivel3
from nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo

_RAIZ = Path(__file__).resolve().parents[1]
_DIR_TABELAS = _RAIZ / "tabelas_arquitetura"


def _wsl_disponivel() -> bool:
    if shutil.which("wsl") is None:
        return False
    try:
        r = subprocess.run(
            ["wsl", "-d", "Ubuntu", "--", "sh", "-c", "command -v ld >/dev/null && command -v readelf >/dev/null"],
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


def _executar_pe(tmp_path: Path, nome: str, res) -> subprocess.CompletedProcess[str]:
    exe = tmp_path / nome
    gravar_pe_executavel(res, exe, ponto_entrada_simbolo="__inicio_lusocodigo")
    return subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)


def test_regressao_heap_overflow_slab_coalesce_e_virtualfree(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
FUNÇÃO principal() -> INTEIRO_64:
    PONTEIRO o1 = ALOCAR_MEMÓRIA(9223372036854775801)
    PONTEIRO o2 = ALOCAR_MEMÓRIA(9223372036854775807)
    SE o1 != 0 OU o2 != 0:
        DEVOLVER 1
    PONTEIRO a = ALOCAR_MEMÓRIA(64)
    PONTEIRO b = ALOCAR_MEMÓRIA(64)
    SE a == 0 OU b == 0:
        DEVOLVER 2
    a[0] = 30
    b[0] = 12
    LIBERTAR_MEMÓRIA(b)
    LIBERTAR_MEMÓRIA(a)
    PONTEIRO c = ALOCAR_MEMÓRIA(120)
    SE c == 0:
        DEVOLVER 3
    c[0] = 42
    LIBERTAR_MEMÓRIA(c)
    DEVOLVER 42
"""
    res = compilar_nivel2(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "heap_seguro.exe", res)
    assert proc.returncode == 42


def test_escopo_tipos_atribuicao_indice_para_cada_e_decimal(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo_n2 = """
FUNÇÃO identidade(INTEIRO_64 v) -> INTEIRO_64:
    DEVOLVER v

FUNÇÃO principal() -> INTEIRO_64:
    INTEIRO_64 x = 300
    SE x > 0:
        INTEIRO_8 x = 127
        x = x + 1
    x = x + 5
    PONTEIRO arr = ALOCAR_MEMÓRIA(16)
    arr[0] = identidade(10)
    INTEIRO_64 soma = 0
    PARA_CADA INTEIRO_8 i EM 1..3:
        soma = soma + i
    INTEIRO_64 r = (x - 305) + arr[0] + soma
    LIBERTAR_MEMÓRIA(arr)
    DEVOLVER r
"""
    res_n2 = compilar_nivel2(codigo_n2, tabela_x86_64)
    proc_n2 = _executar_pe(tmp_path, "escopos.exe", res_n2)
    # (305 - 305) + 10 + (1+2+3) = 16
    assert proc_n2.returncode == 16

    codigo_n3 = """
FUNÇÃO principal() -> INTEIRO_64:
    DECIMAL d1 = 9999990000000000.0
    DECIMAL d2 = 0.00001
    escrever_linha(decimal_para_texto(d1))
    escrever_linha(decimal_para_texto(d2))
    DEVOLVER 0
"""
    res_n3 = compilar_nivel3(codigo_n3, tabela_x86_64)
    proc_n3 = _executar_pe(tmp_path, "dec_extremos.exe", res_n3)
    assert proc_n3.returncode == 0
    linhas = proc_n3.stdout.strip().splitlines()
    assert linhas[0] == "1.0e+16"
    assert linhas[1] == "1.0e-5"


def test_fraco_rejeita_primitivo_e_aceita_nulo_em_atribuicao() -> None:
    prog_invalido = analisar_nivel3(
        """
ESTRUTURA Mau:
    FRACO INTEIRO_64 n

FUNÇÃO principal() -> INTEIRO_64:
    DEVOLVER 0
"""
    )
    with pytest.raises(ErroTipo, match="FRACO"):
        verificar_tipos_nivel3(prog_invalido)

    prog_valido = analisar_nivel3(
        """
ESTRUTURA No:
    INTEIRO_64 v
    FRACO No prox

FUNÇÃO principal() -> INTEIRO_64:
    No a = No(1, 0)
    a.prox = a
    a.prox = 0
    DEVOLVER 0
"""
    )
    info = verificar_tipos_nivel3(prog_valido)
    assert "No" in info.estruturas


def test_pe_aslr_reloc_e_coff_obj(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    res_n3 = compilar_nivel3(
        'FUNÇÃO principal() -> INTEIRO_64:\n    escrever_linha("ASLR OK")\n    DEVOLVER 0\n',
        tabela_x86_64,
    )
    pe_bytes = empacotar_pe_executavel(res_n3)
    e_lfanew = struct.unpack_from("<I", pe_bytes, 60)[0]
    dll_chars = struct.unpack_from("<H", pe_bytes, e_lfanew + 24 + 70)[0]
    assert (dll_chars & 0x0160) == 0x0160
    reloc_rva, reloc_sz = struct.unpack_from("<II", pe_bytes, e_lfanew + 24 + 112 + 5 * 8)
    assert reloc_rva > 0 and reloc_sz >= 12
    proc = _executar_pe(tmp_path, "aslr.exe", res_n3)
    assert proc.returncode == 0
    assert "ASLR OK" in proc.stdout

    # COFF64 .obj via CLI --formato coff
    src_app = tmp_path / "coff_app.luso"
    src_app.write_text(
        """
EXTERNO FUNÇÃO externa_c(INTEIRO_64 x) -> INTEIRO_64

FUNÇÃO principal() -> INTEIRO_64:
    DEVOLVER externa_c(21)
""",
        encoding="utf-8",
    )
    out_obj = tmp_path / "coff_app.obj"
    assert executar_cli(["compilar", str(src_app), "--alvo", "x86_64", "--formato", "coff", "-o", str(out_obj)]) == 0
    coff = out_obj.read_bytes()
    machine, nsec, _ts, ptr_sym, nsym, _opt, _chars = struct.unpack_from("<HHIIIHH", coff, 0)
    assert machine == 0x8664
    assert nsec == 1
    assert ptr_sym > 60 and nsym >= 2
    n_relocs = struct.unpack_from("<H", coff, 20 + 32)[0]
    assert n_relocs == 1
    assert empacotar_coff64_objeto(compilar_ficheiro_nivel2(src_app, tabela_x86_64, alvo_so="windows_pe")) == coff


@pytest.mark.skipif(not _wsl_disponivel(), reason="WSL Ubuntu com ld/readelf não disponível")
def test_wsl_biblioteca_n3_n2_heap_libc_e_dwarf_debug_line(tmp_path: Path) -> None:
    # 1. Biblioteca N3 com TEXTO + LISTA ligada a app N3 no WSL
    bib_n3 = tmp_path / "bib_n3.luso"
    bib_n3.write_text(
        """
FUNÇÃO tamanho_lista_texto(TEXTO t) -> INTEIRO_64:
    LISTA lst = [comprimento(t), 10]
    DEVOLVER somar_lista(lst)
""",
        encoding="utf-8",
    )
    app_n3 = tmp_path / "app_n3.luso"
    app_n3.write_text(
        """
EXTERNO FUNÇÃO tamanho_lista_texto(TEXTO t) -> INTEIRO_64

FUNÇÃO principal() -> INTEIRO_64:
    DEVOLVER tamanho_lista_texto("Luso")
""",
        encoding="utf-8",
    )
    bib_n3_o = tmp_path / "bib_n3.o"
    app_n3_o = tmp_path / "app_n3.o"
    app_n3_elf = tmp_path / "app_n3.elf"
    assert executar_cli(["compilar", str(bib_n3), "--alvo", "x86_64", "--formato", "obj", "--biblioteca", "-o", str(bib_n3_o)]) == 0
    assert executar_cli(["compilar", str(app_n3), "--alvo", "x86_64", "--formato", "obj", "-o", str(app_n3_o)]) == 0

    r_n3 = subprocess.run(
        ["wsl", "-d", "Ubuntu", "--", "sh", "-c",
         f"ld -e __inicio_lusocodigo '{_caminho_wsl(app_n3_o)}' '{_caminho_wsl(bib_n3_o)}' -o '{_caminho_wsl(app_n3_elf)}' && '{_caminho_wsl(app_n3_elf)}'"],
        capture_output=True, text=True, timeout=15,
    )
    assert r_n3.returncode == 14

    # 2. Biblioteca N2 com ALOCAR_MEMÓRIA ligada a app N2 sem ALOCAR_MEMÓRIA
    bib_n2 = tmp_path / "bib_n2.luso"
    bib_n2.write_text(
        """
FUNÇÃO alocar_e_somar(INTEIRO_64 v) -> INTEIRO_64:
    PONTEIRO p = ALOCAR_MEMÓRIA(16)
    p[0] = v + 5
    INTEIRO_64 r = p[0]
    LIBERTAR_MEMÓRIA(p)
    DEVOLVER r
""",
        encoding="utf-8",
    )
    app_n2 = tmp_path / "app_n2.luso"
    app_n2.write_text(
        """
EXTERNO FUNÇÃO alocar_e_somar(INTEIRO_64 v) -> INTEIRO_64

FUNÇÃO principal() -> INTEIRO_64:
    DEVOLVER alocar_e_somar(37)
""",
        encoding="utf-8",
    )
    bib_n2_o = tmp_path / "bib_n2.o"
    app_n2_o = tmp_path / "app_n2.o"
    app_n2_elf = tmp_path / "app_n2.elf"
    assert executar_cli(["compilar", str(bib_n2), "--alvo", "x86_64", "--formato", "obj", "--biblioteca", "-o", str(bib_n2_o)]) == 0
    assert executar_cli(["compilar", str(app_n2), "--alvo", "x86_64", "--formato", "obj", "-o", str(app_n2_o)]) == 0

    r_n2 = subprocess.run(
        ["wsl", "-d", "Ubuntu", "--", "sh", "-c",
         f"ld -e __inicio_lusocodigo '{_caminho_wsl(app_n2_o)}' '{_caminho_wsl(bib_n2_o)}' -o '{_caminho_wsl(app_n2_elf)}' && '{_caminho_wsl(app_n2_elf)}'"],
        capture_output=True, text=True, timeout=15,
    )
    assert r_n2.returncode == 42

    # 3. FFI C real contra libc.so.6 (puts, fflush, strlen, abs) + DWARF .debug_line
    app_libc = tmp_path / "app_libc.luso"
    app_libc.write_text(
        """
EXTERNO FUNÇÃO puts(PONTEIRO s) -> INTEIRO_64
EXTERNO FUNÇÃO fflush(PONTEIRO stream) -> INTEIRO_64
EXTERNO FUNÇÃO strlen(PONTEIRO s) -> INTEIRO_64
EXTERNO FUNÇÃO abs(INTEIRO_64 x) -> INTEIRO_64

FUNÇÃO principal() -> INTEIRO_64:
    PONTEIRO p = ALOCAR_MEMÓRIA(16)
    p[0] = 2405874830338518095
    p[1] = 0
    puts(p)
    fflush(0)
    INTEIRO_64 n = strlen(p) + abs(-12)
    LIBERTAR_MEMÓRIA(p)
    DEVOLVER n
""",
        encoding="utf-8",
    )
    app_libc_o = tmp_path / "app_libc.o"
    app_libc_elf = tmp_path / "app_libc.elf"
    assert executar_cli(["compilar", str(app_libc), "--alvo", "x86_64", "--formato", "obj", "-o", str(app_libc_o)]) == 0

    r_libc = subprocess.run(
        ["wsl", "-d", "Ubuntu", "--", "sh", "-c",
         f"readelf --debug-dump=decodedline '{_caminho_wsl(app_libc_o)}' && ld -dynamic-linker /lib64/ld-linux-x86-64.so.2 -e __inicio_lusocodigo '{_caminho_wsl(app_libc_o)}' /lib/x86_64-linux-gnu/libc.so.6 -o '{_caminho_wsl(app_libc_elf)}' && '{_caminho_wsl(app_libc_elf)}'"],
        capture_output=True, text=True, encoding="utf-8", timeout=15,
    )
    assert "CU: modulo.luso:" in r_libc.stdout
    assert "OlaLibc!" in r_libc.stdout
    assert r_libc.returncode == 20  # strlen("OlaLibc!")=8 + abs(-12)=12


def test_ir_otimizador_linear_scan_modulos_e_lsp_utf16(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    # 1. Otimizador AST + IR 3-Endereços + Linear Scan
    codigo = """
FUNÇÃO principal() -> INTEIRO_64:
    INTEIRO_64 a = 10 + 20 * 2
    SE 0:
        a = 999
    DEVOLVER a + 0
    a = 12345
"""
    prog = analisar_nivel2(codigo)
    prog_otim, stats = otimizar_programa_n2(prog)
    assert stats.constantes_dobradas >= 3
    assert stats.ramos_eliminados >= 1
    assert stats.instrucoes_mortas_eliminadas >= 1

    res_sem = compilar_nivel2(codigo, tabela_x86_64, otimizar=False)
    res_com = compilar_nivel2(codigo, tabela_x86_64, otimizar=True)
    assert len(res_com.codigo) < len(res_sem.codigo)

    ir_fns = construir_ir_tres_enderecos(prog_otim)
    mapa_regs, _spills = alocar_registos_linear_scan(ir_fns[0], ["RAX", "RCX", "RDX"])
    assert "a" in mapa_regs

    # 2. Módulos com COMO alias e MapaOrigem exato
    mod_a = tmp_path / "mod_a.luso"
    mod_a.write_text("FUNÇÃO calc(INTEIRO_64 x) -> INTEIRO_64:\n    DEVOLVER x + 1\n", encoding="utf-8")
    mod_b = tmp_path / "mod_b.luso"
    mod_b.write_text("FUNÇÃO calc(INTEIRO_64 x) -> INTEIRO_64:\n    DEVOLVER x + 2\n", encoding="utf-8")
    main_luso = tmp_path / "main.luso"
    main_luso.write_text(
        'IMPORTAR "mod_a.luso" COMO a\nIMPORTAR "mod_b.luso" COMO b\nFUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER a.calc(10) + b.calc(10)\n',
        encoding="utf-8",
    )
    res_ns = compilar_ficheiro_nivel2(main_luso, tabela_x86_64)
    assert _executar_pe(tmp_path, "ns.exe", res_ns).returncode == 23

    mod_err = tmp_path / "mod_err.luso"
    mod_err.write_text("FUNÇÃO f() -> INTEIRO_64:\n    INTEIRO_64 x = 1\n    DEVOLVER nao_existe\n", encoding="utf-8")
    main_err = tmp_path / "main_err.luso"
    main_err.write_text('IMPORTAR "mod_err.luso"\nFUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER 0\n', encoding="utf-8")
    with pytest.raises(ErroTipo, match=r"\[mod_err\.luso:3\]"):
        compilar_ficheiro_nivel2(main_err, tabela_x86_64)
    _, mapa = resolver_importacoes_com_origem(main_err.read_text(encoding="utf-8"), tmp_path, main_err)
    assert mapa.mapear(3)[0] == mod_err.resolve()

    # 3. LSP UTF-16 + cross-module textDocument/definition
    srv = ServidorLSP()
    uri_main = main_luso.as_uri()
    txt_utf16 = '; 🚀 emoji fora do BMP\n; 🚀\nIMPORTAR "mod_a.luso"\nFUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER calc(1)\n'
    srv.processar_mensagem({"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {"textDocument": {"uri": uri_main, "text": txt_utf16}}})
    # Linha 4: "    DEVOLVER calc(1)" -> col 13 é 'c' de 'calc'; com emoji na linha 0 testamos também hover após emoji
    linha_emoji = "TEXTO s = \"🚀\" ; FUNÇÃO"
    uri_u16 = (tmp_path / "u16.luso").as_uri()
    srv.processar_mensagem({"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {"textDocument": {"uri": uri_u16, "text": linha_emoji}}})
    # '🚀' ocupa 2 unidades UTF-16 -> "FUNÇÃO" começa em UTF-16 col 16
    resp_hover = srv.processar_mensagem({"jsonrpc": "2.0", "id": 1, "method": "textDocument/hover", "params": {"textDocument": {"uri": uri_u16}, "position": {"line": 0, "character": 17}}})
    assert "FUNÇÃO" in resp_hover[0]["result"]["contents"]["value"]

    resp_def = srv.processar_mensagem({"jsonrpc": "2.0", "id": 2, "method": "textDocument/definition", "params": {"textDocument": {"uri": uri_main}, "position": {"line": 4, "character": 14}}})
    assert resp_def[0]["result"]["uri"] == mod_a.resolve().as_uri()


def test_desmontador_roundtrip_seis_arquiteturas() -> None:
    casos = [
        ("x86_64.json", "MOVER_VALOR(ACUMULADOR, 42)\nSOMAR(ACUMULADOR, 8)\nRETORNAR\n"),
        ("arm64.json", "MOVER_VALOR(ACUMULADOR, 42)\nDESLOCAR_ESQUERDA(ACUMULADOR, 3)\nRETORNAR\n"),
        ("riscv64.json", "MOVER_VALOR(ACUMULADOR, 42)\nRETORNAR\n"),
        ("avr.json", "MOVER_VALOR(REGISTO_R16_8, 7)\nDORMIR_PROCESSADOR\n"),
        ("mos6502.json", "MOVER_VALOR(ACUMULADOR, 10)\nINTERRUPÇÃO_SOFTWARE\n"),
        ("z80.json", "MOVER_VALOR(ACUMULADOR, 20)\nPARAR_PROCESSADOR\n"),
    ]
    for arq, asm in casos:
        tabela = carregar_tabela_arquivo(_DIR_TABELAS / arq)
        res = montar_codigo_fonte(asm, tabela)
        insts = DesmontadorBinario(tabela).desmontar(res.codigo)
        assert len(insts) >= 2, f"Falha round-trip em {arq}"
        re_asm = "\n".join(f"{i.mnemonica}({i.operandos_texto})" if i.operandos_texto else i.mnemonica for i in insts)
        res2 = montar_codigo_fonte(re_asm, tabela)
        assert res2.codigo == res.codigo, f"Bytes divergentes em round-trip de {arq}"
