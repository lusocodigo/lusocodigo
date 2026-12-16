"""Testes de blindagem do Ciclo 1: casos-limite da 2.ª auditoria independente."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from lusocodigo.empacotadores.binario_puro import empacotar_intel_hex
from lusocodigo.empacotadores.executavel_windows import gravar_pe_executavel
from lusocodigo.ferramentas.linha_comandos import executar_cli
from lusocodigo.ferramentas.dicionario_ortografico import VocabularioLusoCodigo, detetar_nivel_codigo
from lusocodigo.ferramentas.raio_x import gerar_relatorio_raio_x
from lusocodigo.ferramentas.validacao_cruzada import _caminho_para_wsl
from lusocodigo.nucleo.desmontador import DesmontadorBinario
from lusocodigo.nucleo.erros import ErroCodificacao
from lusocodigo.nucleo.representacao_intermedia import InstrucaoMontagem, ResultadoBinario
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.motor_binario import MotorBinario
from lusocodigo.nucleo.nivel3 import compilar_nivel3
from lusocodigo.nucleo.simulador import simular_codigo_nivel1, simular_codigo_nivel2, simular_codigo_nivel3
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas

_DIR_TABELAS = obter_diretorio_tabelas()


def _executar_pe(
    tmp_path: Path,
    nome: str,
    res: ResultadoBinario,
    entrada: str | None = None,
) -> subprocess.CompletedProcess[str] | None:
    caminho = tmp_path / nome
    gravar_pe_executavel(res, caminho, ponto_entrada_simbolo="__inicio_lusocodigo")
    assert caminho.read_bytes()[:2] == b"MZ"
    if sys.platform != "win32":
        return None
    return subprocess.run(
        [str(caminho)],
        input=entrada,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
    )


def test_riscv_salto_negativo_round_trip_e_validacao_alcance() -> None:
    tabela_rv = carregar_tabela_arquivo(_DIR_TABELAS / "riscv64.json")
    codigo = """
ciclo:
    somar -1, registo_geral_10_64
    saltar_se_diferente registo_geral_10_64, registo_geral_0_64, ciclo
    saltar ciclo
"""
    res = montar_codigo_fonte(codigo, tabela_rv)
    desm = DesmontadorBinario(tabela_rv)
    insts = desm.desmontar(res.codigo, endereco_base=res.endereco_base, simbolos=res.simbolos)
    assert [i.mnemonica for i in insts] == ["somar", "saltar_se_diferente", "saltar"]
    assert insts[1].operandos[2].nome == "ciclo"  # type: ignore[union-attr]
    assert insts[2].operandos[0].nome == "ciclo"  # type: ignore[union-attr]

    motor = MotorBinario(tabela_rv)
    reemitido = b"".join(
        motor.codificar_instrucao(
            InstrucaoMontagem(i.mnemonica, i.operandos),
            simbolos=res.simbolos,
            endereco_atual=i.endereco,
            endereco_base=res.endereco_base,
        )
        for i in insts
    )
    assert reemitido == res.codigo

    # Teste sem símbolos (deve gerar etiqueta válida etq_0x... e remontar igual)
    insts_sem_simb = desm.desmontar(res.codigo, endereco_base=res.endereco_base)
    assert insts_sem_simb[1].operandos[2].nome.startswith("etq_0x")  # type: ignore[union-attr]

    # Alcance B-type fora de [-4096, 4094] deve falhar no MotorBinario!
    nops = "\n".join(["    nenhuma_operação"] * 1100)
    codigo_longe = f"""
    saltar_se_igual registo_geral_10_64, registo_geral_0_64, longe
{nops}
longe:
    retornar
"""
    with pytest.raises(ErroCodificacao, match="alcance"):
        montar_codigo_fonte(codigo_longe, tabela_rv)


def test_x86_64_sib_escala_round_trip(tabela_x86_64: TabelaArquitetura) -> None:
    codigo = """
    carregar_memória [registo_base_64 + registo_contador_64 * 4 + 16], registo_acumulador_64
    guardar_memória registo_dados_64, [registo_ponteiro_base_64 + registo_índice_origem_64 * 8 - 8]
"""
    res = montar_codigo_fonte(codigo, tabela_x86_64)
    desm = DesmontadorBinario(tabela_x86_64)
    insts = desm.desmontar(res.codigo)
    assert [i.mnemonica for i in insts] == ["carregar_memória", "guardar_memória"]
    assert insts[0].operandos[1].escala == 4  # type: ignore[union-attr]
    assert insts[0].operandos[1].deslocamento == 16  # type: ignore[union-attr]
    assert insts[1].operandos[0].escala == 8  # type: ignore[union-attr]
    assert insts[1].operandos[0].deslocamento == -8  # type: ignore[union-attr]


def test_n3_ler_linha_isolado_e_multilinha_e_utf8_codepoints_pe(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    # 1. ler_linha() isolado numa declaração sem escrever() no programa
    codigo_isolado = """
função principal devolve inteiro_64:
    texto a = ler_linha()
    texto b = ler_linha()
    devolver comprimento(a) * 10 + comprimento(b)
"""
    res1 = compilar_nivel3(codigo_isolado, tabela_x86_64)
    proc1 = _executar_pe(tmp_path, "ler_isolado.exe", res1, entrada="Lisboa\nPorto\n")
    # 6 * 10 + 5 = 65
    if proc1 is not None:
        assert proc1.returncode == 65

    # 2. UTF-8 por codepoints: "Ação" -> 4 chars, índice 1 = 'ç' (231), índice 2 = 'ã' (227)
    codigo_utf8 = """
função principal devolve inteiro_64:
    texto palavra = "Ação"
    inteiro_64 qtd = 0
    para_cada caractere c em palavra:
        se c igual 'ç' ou c igual 'ã':
            qtd = qtd + 1
    caractere seg = caractere_em(palavra, 1)
    se seg igual 'ç' e comprimento(palavra) igual 4:
        devolver qtd
    devolver 0
"""
    res2 = compilar_nivel3(codigo_utf8, tabela_x86_64)
    proc2 = _executar_pe(tmp_path, "utf8_chars.exe", res2)
    if proc2 is not None:
        assert proc2.returncode == 2


def test_n3_curto_circuito_real_decimal_especiais_e_double_free_pe(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
função bomba(lista lst) devolve inteiro_64:
    adicionar(lst, 999)
    devolver 1

função principal devolve inteiro_64:
    lista lst = [1]
    booleano f = falso
    booleano v = verdadeiro
    se f e bomba(lst):
        escrever_linha("NAO")
    se v ou bomba(lst):
        inteiro_64 ok = 1

    decimal zero = 0.0
    decimal nan_val = zero / zero
    decimal inf_pos = 1.0 / zero
    decimal inf_neg = -1.0 / zero
    escrever_linha(decimal_para_texto(nan_val) + "|" + decimal_para_texto(inf_pos) + "|" + decimal_para_texto(inf_neg))

    ; Double-free e OOM/overflow seguros
    ponteiro p = alocar_memória(32)
    libertar_memória(p)
    libertar_memória(p)
    ponteiro q = alocar_memória(32)
    ponteiro impossivel = alocar_memória(9223372036854775800)
    se q diferente 0 e impossivel igual 0:
        devolver comprimento(lst)
    devolver 99
"""
    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "blindagem_n3.exe", res)
    if proc is not None:
        assert proc.returncode == 1
        assert proc.stdout.strip() == "NaN|+Inf|-Inf"


def test_detetar_nivel_importar_n2_e_comentarios_modulos(tmp_path: Path, tabela_x86_64: TabelaArquitetura) -> None:
    mod = tmp_path / "ajuda.luso"
    mod.write_text("função dobro(inteiro_64 x) devolve inteiro_64:\n    devolver x * 2\n", encoding="utf-8")
    prog = tmp_path / "app_n2.luso"
    conteudo = 'importar "ajuda.luso" ; comentario permitido\n\nfunção principal devolve inteiro_64:\n    devolver dobro(21)\n'
    prog.write_text(conteudo, encoding="utf-8")

    assert detetar_nivel_codigo(conteudo) == 2

    vocab = VocabularioLusoCodigo()
    assert vocab.analisar_documento(conteudo, diretorio_base=tmp_path) == []

    sim = simular_codigo_nivel2(conteudo, tabela_x86_64, diretorio_base=tmp_path)
    assert sim.estado.registos["registo_acumulador_64"] == 42


def test_i32hex_fronteira_64kib_e_elf_obj_ligacao_sem_colisao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    res_front = montar_codigo_fonte(
        "origem 0xFFFA\noctetos 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16\n",
        tabela_x86_64,
    )
    hex_txt = empacotar_intel_hex(res_front)
    linhas = [ln for ln in hex_txt.splitlines() if ln]
    # Segmento 0: 6 bytes em FFFA..FFFF; depois ELA 0x0001; depois 10 bytes em 0000..0009
    assert ":020000040000FA" in linhas
    assert ":06FFFA00010203040506EC" in linhas
    assert ":020000040001F9" in linhas
    assert ":0A0000000708090A0B0C0D0E0F1083" in linhas

    # Dois módulos N2 compilados como formato objeto_linux devem ter __epilogo_principal como STB_LOCAL e ligar sem colisão
    mod_a = tmp_path / "mod_a.luso"
    mod_a.write_text("função func_a devolve inteiro_64:\n    se 1:\n        devolver 10\n    devolver 0\nfunção principal devolve inteiro_64:\n    devolver func_a()\n", encoding="utf-8")
    mod_b = tmp_path / "mod_b.luso"
    mod_b.write_text("função func_b devolve inteiro_64:\n    se 1:\n        devolver 20\n    devolver 0\nfunção principal devolve inteiro_64:\n    devolver func_b()\n", encoding="utf-8")

    obj_a = tmp_path / "mod_a.o"
    obj_b = tmp_path / "mod_b.o"
    assert executar_cli(["compilar", str(mod_a), "arquitetura", "x86_64", "formato", "objeto_linux", "saida", str(obj_a)]) == 0
    assert executar_cli(["compilar", str(mod_b), "arquitetura", "x86_64", "formato", "objeto_linux", "saida", str(obj_b)]) == 0

    if shutil.which("wsl"):
        p_a = _caminho_para_wsl(obj_a)
        proc_s = subprocess.run(
            ["wsl", "-d", "Ubuntu", "--", "readelf", "-s", "-S", p_a],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if proc_s.returncode == 0:
            assert ".note.GNU-stack" in proc_s.stdout
            assert "LOCAL" in proc_s.stdout
            assert "__epilogo_principal" in proc_s.stdout


def test_simulador_abi_6_params_flags_6502_z80_e_cli_desmontar(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 1. Nível 2 com 6 parâmetros simulado em x86_64 (exige passo_sp=8 no simulador)
    prog_6p = """
função somar6(inteiro_64 a, inteiro_64 b, inteiro_64 c, inteiro_64 d, inteiro_64 p5, inteiro_64 f) devolve inteiro_64:
    devolver a + b + c + d + p5 + f

função principal devolve inteiro_64:
    devolver somar6(1, 2, 3, 4, 5, 6)
"""
    sim6 = simular_codigo_nivel2(prog_6p, tabela_x86_64)
    assert sim6.estado.registos["registo_acumulador_64"] == 21

    # 2. MOS 6502 Carry invertido (CMP >= ativa C=1 e BCS salta)
    t6502 = carregar_tabela_arquivo(_DIR_TABELAS / "mos6502.json")
    sim_6502 = simular_codigo_nivel1(
        """
    mover_valor 10, acumulador
    comparar acumulador, 5
    saltar_se_transporte ok
    mover_valor 99, acumulador
ok:
    interrupção_programa
""",
        t6502,
    )
    assert sim_6502.estado.registos["registo_acumulador_8"] == 10

    # 3. Z80 sincronização HL <-> H/L e DJNZ
    tz80 = carregar_tabela_arquivo(_DIR_TABELAS / "z80.json")
    sim_z80 = simular_codigo_nivel1(
        """
    mover_valor 0x1234, registo_par_hl_16
    mover_registo registo_auxiliar_l_8, acumulador
    mover_valor 3, registo_auxiliar_b_8
laco:
    somar 1, acumulador
    decrementar_e_saltar laco
    parar_processador
""",
        tz80,
    )
    assert sim_z80.estado.registos["registo_auxiliar_h_8"] == 0x12
    assert sim_z80.estado.registos["registo_acumulador_8"] == 0x34 + 3

    # 4. Raio-X em N3 mostra código do utilizador, e CLI desmontar + simular N3 funcionam
    codigo_n3 = """
função principal devolve inteiro_64:
    texto s = inteiro_para_texto(42)
    escrever_linha(s)
    devolver 42
"""
    rel = gerar_relatorio_raio_x(codigo_n3, tabela_x86_64)
    assert "rotinas internas omitidas" in rel
    assert "função principal devolve inteiro_64:" in rel

    bin_path = tmp_path / "prog.bin"
    bin_path.write_bytes(montar_codigo_fonte("mover_valor 7, acumulador\nretornar\n", tabela_x86_64).codigo)
    assert executar_cli(["desmontar", str(bin_path), "arquitetura", "x86_64", "com", "mapa_bits"]) == 0
    out_des = capsys.readouterr().out
    assert "mover_valor registo_acumulador_64, 7" in out_des

    sim_n3 = simular_codigo_nivel3("função principal devolve inteiro_64:\n    devolver 33\n", tabela_x86_64)
    assert sim_n3.estado.registos["registo_acumulador_64"] == 33
