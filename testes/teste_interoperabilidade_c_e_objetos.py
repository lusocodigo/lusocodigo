"""Testes do Ciclo 3: regressões da 4.ª auditoria, FFI C real com libc, COFF .obj, PE ASLR, DWARF, IR/Otimizador, Módulos/LSP e round-trip das 6 ISAs."""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from lusocodigo.empacotadores.objeto_windows import empacotar_coff64_objeto
from lusocodigo.empacotadores.executavel_windows import empacotar_pe_executavel, gravar_pe_executavel
from lusocodigo.ferramentas.linha_comandos import executar_cli
from lusocodigo.ferramentas.servidor_editor import ServidorLSP
from lusocodigo.nucleo.desmontador import DesmontadorBinario
from lusocodigo.nucleo.erros import ErroTipo
from lusocodigo.nucleo.modulos import resolver_importacoes_com_origem
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.nivel2 import compilar_ficheiro_nivel2, compilar_nivel2
from lusocodigo.nucleo.nivel2.otimizador_n2 import (
    alocar_registos_linear_scan,
    construir_ir_tres_enderecos,
    otimizar_programa_n2,
)
from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
from lusocodigo.nucleo.nivel3 import compilar_ficheiro_nivel3, compilar_nivel3
from lusocodigo.nucleo.nivel3.sintatico_n3 import analisar_nivel3
from lusocodigo.nucleo.nivel3.verificador_n3 import verificar_tipos_nivel3
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas

_RAIZ = Path(__file__).resolve().parents[1]
_DIR_TABELAS = obter_diretorio_tabelas()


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


def _executar_pe(tmp_path: Path, nome: str, res: ResultadoBinario) -> subprocess.CompletedProcess[str] | None:
    exe = tmp_path / nome
    gravar_pe_executavel(res, exe, ponto_entrada_simbolo="__inicio_lusocodigo")
    assert exe.read_bytes()[:2] == b"MZ"
    if sys.platform != "win32":
        return None
    return subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)


def test_regressao_heap_overflow_slab_coalesce_e_virtualfree(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
função principal devolve inteiro_64:
    ponteiro o1 = alocar_memória(9223372036854775801)
    ponteiro o2 = alocar_memória(9223372036854775807)
    se o1 diferente 0 ou o2 diferente 0:
        devolver 1
    ponteiro a = alocar_memória(64)
    ponteiro b = alocar_memória(64)
    se a igual 0 ou b igual 0:
        devolver 2
    a[0] = 30
    b[0] = 12
    libertar_memória(b)
    libertar_memória(a)
    ponteiro c = alocar_memória(120)
    se c igual 0:
        devolver 3
    c[0] = 42
    libertar_memória(c)
    devolver 42
"""
    res = compilar_nivel2(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "heap_seguro.exe", res)
    if proc is not None:
        assert proc.returncode == 42


def test_escopo_tipos_atribuicao_indice_para_cada_e_decimal(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo_n2 = """
função identidade(inteiro_64 v) devolve inteiro_64:
    devolver v

função principal devolve inteiro_64:
    inteiro_64 x = 300
    se x maior_que 0:
        inteiro_8 x = 127
        x = x + 1
    x = x + 5
    ponteiro arr = alocar_memória(16)
    arr[0] = identidade(10)
    inteiro_64 soma = 0
    para_cada inteiro_8 i de 1 até 3:
        soma = soma + i
    inteiro_64 r = (x - 305) + arr[0] + soma
    libertar_memória(arr)
    devolver r
"""
    res_n2 = compilar_nivel2(codigo_n2, tabela_x86_64)
    proc_n2 = _executar_pe(tmp_path, "escopos.exe", res_n2)
    # (305 - 305) + 10 + (1+2+3) = 16
    if proc_n2 is not None:
        assert proc_n2.returncode == 16

    codigo_n3 = """
função principal devolve inteiro_64:
    decimal d1 = 9999990000000000.0
    decimal d2 = 0.00001
    escrever_linha(decimal_para_texto(d1))
    escrever_linha(decimal_para_texto(d2))
    devolver 0
"""
    res_n3 = compilar_nivel3(codigo_n3, tabela_x86_64)
    proc_n3 = _executar_pe(tmp_path, "dec_extremos.exe", res_n3)
    if proc_n3 is not None:
        assert proc_n3.returncode == 0
        linhas = proc_n3.stdout.strip().splitlines()
        assert linhas[0] == "1.0e+16"
        assert linhas[1] == "1.0e-5"


def test_fraco_rejeita_primitivo_e_aceita_nulo_em_atribuicao() -> None:
    prog_invalido = analisar_nivel3(
        """
estrutura Mau:
    fraco inteiro_64 n

função principal devolve inteiro_64:
    devolver 0
"""
    )
    with pytest.raises(ErroTipo, match="fraco"):
        verificar_tipos_nivel3(prog_invalido)

    prog_valido = analisar_nivel3(
        """
estrutura No:
    inteiro_64 v
    fraco No prox

função principal devolve inteiro_64:
    No a = No(1, 0)
    a.prox = a
    a.prox = 0
    devolver 0
"""
    )
    info = verificar_tipos_nivel3(prog_valido)
    assert "No" in info.estruturas


def test_fraco_alvo_destruido_e_reatribuicao_em_execucao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
estrutura Alvo:
    inteiro_64 valor

estrutura Recipiente:
    fraco Alvo destino

função principal devolve inteiro_64:
    Alvo a = Alvo(42)
    Recipiente r = Recipiente(a)
    inteiro_64 vivo = r.destino.valor
    inteiro_64 dentro = 0
    se 1:
        Alvo temporario = Alvo(99)
        r.destino = temporario
        dentro = r.destino.valor
    inteiro_64 depois = r.destino.valor
    Alvo b = Alvo(77)
    r.destino = b
    inteiro_64 novo = r.destino.valor
    r.destino = 0
    inteiro_64 nulo = r.destino.valor
    devolver vivo + dentro + depois + novo + nulo
"""
    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "fraco_seguro.exe", res)
    if proc is not None:
        # 42 + 99 + 0 (expirado) + 77 + 0 (nulo explícito) = 218
        assert proc.returncode == 218


def test_fraco_autoreferencia_em_ciclo_sem_libertacao_dupla(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
estrutura No:
    inteiro_64 v
    fraco No prox

função principal devolve inteiro_64:
    inteiro_64 soma = 0
    para_cada inteiro_64 i de 1 até 10:
        No n = No(i, 0)
        n.prox = n
        soma = soma + n.prox.v
    devolver soma
"""
    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "fraco_ciclo.exe", res)
    if proc is not None:
        # 1 + 2 + ... + 10 = 55
        assert proc.returncode == 55


def test_lista_generica_texto_e_estrutura_com_arc_em_execucao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
estrutura Item:
    inteiro_64 codigo
    texto nome

função principal devolve inteiro_64:
    lista[texto] palavras = ["Luso", "Código"]
    adicionar(palavras, "2026")
    palavras[1] = "Portugal"
    inteiro_64 comp_pal = comprimento(palavras)
    inteiro_64 comp_txt = comprimento(palavras[1])

    lista[Item] itens = []
    Item a = Item(10, "Alfa")
    Item b = Item(25, "Beta")
    adicionar(itens, a)
    adicionar(itens, b)
    itens[0] = Item(30, "Gama")
    inteiro_64 v0 = itens[0].codigo
    Item ult = remover_último(itens)
    inteiro_64 v1 = ult.codigo
    devolver comp_pal + comp_txt + v0 + v1
"""
    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "lista_generica.exe", res)
    if proc is not None:
        # comp_pal (3) + comp_txt ("Portugal"=8) + v0 (30) + v1 (25) = 66
        assert proc.returncode == 66


def test_pe_aslr_reloc_e_coff_obj(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    res_n3 = compilar_nivel3(
        'função principal devolve inteiro_64:\n    escrever_linha("ASLR OK")\n    devolver 0\n',
        tabela_x86_64,
    )
    pe_bytes = empacotar_pe_executavel(res_n3)
    e_lfanew = struct.unpack_from("<I", pe_bytes, 60)[0]
    dll_chars = struct.unpack_from("<H", pe_bytes, e_lfanew + 24 + 70)[0]
    assert (dll_chars & 0x0160) == 0x0160
    reloc_rva, reloc_sz = struct.unpack_from("<II", pe_bytes, e_lfanew + 24 + 112 + 5 * 8)
    assert reloc_rva > 0 and reloc_sz >= 12
    proc = _executar_pe(tmp_path, "aslr.exe", res_n3)
    if proc is not None:
        assert proc.returncode == 0
        assert "ASLR OK" in proc.stdout

    # COFF64 .obj via CLI formato objeto_windows
    src_app = tmp_path / "coff_app.luso"
    src_app.write_text(
        """
externo função externa_c(inteiro_64 x) devolve inteiro_64

função principal devolve inteiro_64:
    devolver externa_c(21)
""",
        encoding="utf-8",
    )
    out_obj = tmp_path / "coff_app.obj"
    assert executar_cli(["compilar", str(src_app), "arquitetura", "x86_64", "formato", "objeto_windows", "saida", str(out_obj)]) == 0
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
    # 1. Biblioteca N3 com texto + lista ligada a app N3 no WSL
    bib_n3 = tmp_path / "bib_n3.luso"
    bib_n3.write_text(
        """
função tamanho_lista_texto(texto t) devolve inteiro_64:
    lista lst = [comprimento(t), 10]
    devolver somar_lista(lst)
""",
        encoding="utf-8",
    )
    app_n3 = tmp_path / "app_n3.luso"
    app_n3.write_text(
        """
externo função tamanho_lista_texto(texto t) devolve inteiro_64

função principal devolve inteiro_64:
    devolver tamanho_lista_texto("Luso")
""",
        encoding="utf-8",
    )
    bib_n3_o = tmp_path / "bib_n3.o"
    app_n3_o = tmp_path / "app_n3.o"
    app_n3_elf = tmp_path / "app_n3.elf"
    assert executar_cli(["compilar", str(bib_n3), "arquitetura", "x86_64", "formato", "objeto_linux", "com", "biblioteca", "saida", str(bib_n3_o)]) == 0
    assert executar_cli(["compilar", str(app_n3), "arquitetura", "x86_64", "formato", "objeto_linux", "saida", str(app_n3_o)]) == 0

    r_n3 = subprocess.run(
        ["wsl", "-d", "Ubuntu", "--", "sh", "-c",
         f"ld -e __inicio_lusocodigo '{_caminho_wsl(app_n3_o)}' '{_caminho_wsl(bib_n3_o)}' -o '{_caminho_wsl(app_n3_elf)}' && '{_caminho_wsl(app_n3_elf)}'"],
        capture_output=True, text=True, timeout=15,
    )
    assert r_n3.returncode == 14

    # 2. Biblioteca N2 com alocar_memória ligada a app N2 sem alocar_memória
    bib_n2 = tmp_path / "bib_n2.luso"
    bib_n2.write_text(
        """
função alocar_e_somar(inteiro_64 v) devolve inteiro_64:
    ponteiro p = alocar_memória(16)
    p[0] = v + 5
    inteiro_64 r = p[0]
    libertar_memória(p)
    devolver r
""",
        encoding="utf-8",
    )
    app_n2 = tmp_path / "app_n2.luso"
    app_n2.write_text(
        """
externo função alocar_e_somar(inteiro_64 v) devolve inteiro_64

função principal devolve inteiro_64:
    devolver alocar_e_somar(37)
""",
        encoding="utf-8",
    )
    bib_n2_o = tmp_path / "bib_n2.o"
    app_n2_o = tmp_path / "app_n2.o"
    app_n2_elf = tmp_path / "app_n2.elf"
    assert executar_cli(["compilar", str(bib_n2), "arquitetura", "x86_64", "formato", "objeto_linux", "com", "biblioteca", "saida", str(bib_n2_o)]) == 0
    assert executar_cli(["compilar", str(app_n2), "arquitetura", "x86_64", "formato", "objeto_linux", "saida", str(app_n2_o)]) == 0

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
externo função puts(ponteiro s) devolve inteiro_64
externo função fflush(ponteiro stream) devolve inteiro_64
externo função strlen(ponteiro s) devolve inteiro_64
externo função abs(inteiro_64 x) devolve inteiro_64

função principal devolve inteiro_64:
    ponteiro p = alocar_memória(16)
    p[0] = 2405874830338518095
    p[1] = 0
    puts(p)
    fflush(0)
    inteiro_64 n = strlen(p) + abs(-12)
    libertar_memória(p)
    devolver n
""",
        encoding="utf-8",
    )
    app_libc_o = tmp_path / "app_libc.o"
    app_libc_elf = tmp_path / "app_libc.elf"
    assert executar_cli(["compilar", str(app_libc), "arquitetura", "x86_64", "formato", "objeto_linux", "saida", str(app_libc_o)]) == 0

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
função principal devolve inteiro_64:
    inteiro_64 a = 10 + 20 * 2
    se 0:
        a = 999
    devolver a + 0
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
    mapa_regs, _spills = alocar_registos_linear_scan(ir_fns[0], ["registo_acumulador_64", "registo_contador_64", "registo_dados_64"])
    assert "a" in mapa_regs

    # 2. Módulos com como alias e MapaOrigem exato
    mod_a = tmp_path / "mod_a.luso"
    mod_a.write_text("função calc(inteiro_64 x) devolve inteiro_64:\n    devolver x + 1\n", encoding="utf-8")
    mod_b = tmp_path / "mod_b.luso"
    mod_b.write_text("função calc(inteiro_64 x) devolve inteiro_64:\n    devolver x + 2\n", encoding="utf-8")
    main_luso = tmp_path / "main.luso"
    main_luso.write_text(
        'importar "mod_a.luso" como a\nimportar "mod_b.luso" como b\nfunção principal devolve inteiro_64:\n    devolver a.calc(10) + b.calc(10)\n',
        encoding="utf-8",
    )
    res_ns = compilar_ficheiro_nivel2(main_luso, tabela_x86_64)
    proc_ns = _executar_pe(tmp_path, "ns.exe", res_ns)
    if proc_ns is not None:
        assert proc_ns.returncode == 23

    mod_err = tmp_path / "mod_err.luso"
    mod_err.write_text("função f devolve inteiro_64:\n    inteiro_64 x = 1\n    devolver nao_existe\n", encoding="utf-8")
    main_err = tmp_path / "main_err.luso"
    main_err.write_text('importar "mod_err.luso"\nfunção principal devolve inteiro_64:\n    devolver 0\n', encoding="utf-8")
    with pytest.raises(ErroTipo, match=r"\[mod_err\.luso:3\]"):
        compilar_ficheiro_nivel2(main_err, tabela_x86_64)
    _, mapa = resolver_importacoes_com_origem(main_err.read_text(encoding="utf-8"), tmp_path, main_err)
    assert mapa.mapear(3)[0] == mod_err.resolve()

    # 3. LSP UTF-16 + cross-module textDocument/definition
    srv = ServidorLSP()
    uri_main = main_luso.as_uri()
    txt_utf16 = '; 🚀 emoji fora do BMP\n; 🚀\nimportar "mod_a.luso"\nfunção principal devolve inteiro_64:\n    devolver calc(1)\n'
    srv.processar_mensagem({"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {"textDocument": {"uri": uri_main, "text": txt_utf16}}})
    # Linha 4: "    devolver calc(1)" -> col 13 é 'c' de 'calc'; com emoji na linha 0 testamos também hover após emoji
    linha_emoji = "texto s = \"🚀\" ; função"
    uri_u16 = (tmp_path / "u16.luso").as_uri()
    srv.processar_mensagem({"jsonrpc": "2.0", "method": "textDocument/didOpen", "params": {"textDocument": {"uri": uri_u16, "text": linha_emoji}}})
    # '🚀' ocupa 2 unidades UTF-16 -> "função" começa em UTF-16 col 16
    resp_hover = srv.processar_mensagem({"jsonrpc": "2.0", "id": 1, "method": "textDocument/hover", "params": {"textDocument": {"uri": uri_u16}, "position": {"line": 0, "character": 17}}})
    assert "função" in resp_hover[0]["result"]["contents"]["value"]

    resp_def = srv.processar_mensagem({"jsonrpc": "2.0", "id": 2, "method": "textDocument/definition", "params": {"textDocument": {"uri": uri_main}, "position": {"line": 4, "character": 14}}})
    assert resp_def[0]["result"]["uri"] == mod_a.resolve().as_uri()


def test_desmontador_roundtrip_seis_arquiteturas() -> None:
    from lusocodigo.nucleo.tradutor_classico import formatar_instrucao_luso_nivel

    casos = [
        ("x86_64.json", "mover_valor 42, acumulador\nsomar 8, acumulador\nretornar\n"),
        ("arm64.json", "mover_valor 42, acumulador\ndeslocar_esquerda 3, acumulador\nretornar\n"),
        ("riscv64.json", "mover_valor 42, acumulador\nretornar\n"),
        ("avr.json", "mover_valor 7, registo_geral_16_8\ndormir_processador\n"),
        ("mos6502.json", "mover_valor 10, acumulador\ninterrupção_programa\n"),
        ("z80.json", "mover_valor 20, acumulador\nparar_processador\n"),
    ]
    for arq, asm in casos:
        tabela = carregar_tabela_arquivo(_DIR_TABELAS / arq)
        res = montar_codigo_fonte(asm, tabela)
        insts = DesmontadorBinario(tabela).desmontar(res.codigo)
        assert len(insts) >= 2, f"Falha round-trip em {arq}"
        re_asm = "\n".join(formatar_instrucao_luso_nivel(i, tabela, nivel="1") for i in insts)
        res2 = montar_codigo_fonte(re_asm, tabela)
        assert res2.codigo == res.codigo, f"Bytes divergentes em round-trip de {arq}"


def test_lista_arc_adicionar_nao_retem_antes_de_realocar() -> None:
    from lusocodigo.nucleo.nivel3.execucao_n3 import _RUNTIME_ARC_E_STDLIB_N2

    inicio = _RUNTIME_ARC_E_STDLIB_N2.index("função __lista_arc_adicionar(")
    fim = _RUNTIME_ARC_E_STDLIB_N2.index("função __lista_arc_obter(", inicio)
    corpo = _RUNTIME_ARC_E_STDLIB_N2[inicio:fim]
    pos_falha = corpo.index("se novos igual 0:")
    pos_reter = corpo.index("__arc_reter(val)")
    assert pos_reter > pos_falha


def test_lista_arc_crescimento_repetido_e_substituicao_em_execucao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
estrutura Item:
    inteiro_64 valor
    texto etiqueta

função principal devolve inteiro_64:
    lista[Item] itens = []
    para_cada inteiro_64 i de 1 até 20:
        adicionar(itens, Item(i, "x"))
    itens[0] = Item(50, "novo")
    Item ultimo = remover_último(itens)
    devolver comprimento(itens) + itens[0].valor + ultimo.valor
"""
    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "lista_crescimento.exe", res)
    if proc is not None:
        # comprimento(itens)=19 + itens[0].valor=50 + ultimo.valor=20 = 89
        assert proc.returncode == 89
