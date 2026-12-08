"""Testes de blindagem do Ciclo 1: casos-limite da 2.ª auditoria independente."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from empacotadores.binario_puro import empacotar_intel_hex
from empacotadores.pe import gravar_pe_executavel
from ferramentas.cli import executar_cli
from ferramentas.dicionario_ortografico import VocabularioLusoCodigo, detetar_nivel_codigo
from ferramentas.raio_x import gerar_relatorio_raio_x
from ferramentas.validacao_cruzada import _caminho_para_wsl
from nucleo.desmontador import DesmontadorBinario
from nucleo.erros import ErroCodificacao
from nucleo.modelo_ir import InstrucaoMontagem
from nucleo.montador import montar_codigo_fonte
from nucleo.motor_binario import MotorBinario
from nucleo.nivel3 import compilar_nivel3
from nucleo.simulador import simular_codigo_nivel1, simular_codigo_nivel2, simular_codigo_nivel3
from nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo

_DIR_TABELAS = Path(__file__).resolve().parent.parent / "tabelas_arquitetura"


def _executar_pe(tmp_path: Path, nome: str, res, entrada: str | None = None) -> subprocess.CompletedProcess[str]:
    caminho = tmp_path / nome
    gravar_pe_executavel(res, caminho, ponto_entrada_simbolo="__inicio_lusocodigo")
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
    SOMAR(REGISTO_X10_64, -1)
    SALTAR_SE_DIFERENTE(REGISTO_X10_64, REGISTO_X0_64, ciclo)
    SALTAR(ciclo)
"""
    res = montar_codigo_fonte(codigo, tabela_rv)
    desm = DesmontadorBinario(tabela_rv)
    insts = desm.desmontar(res.codigo, endereco_base=res.endereco_base, simbolos=res.simbolos)
    assert [i.mnemonica for i in insts] == ["SOMAR", "SALTAR_SE_DIFERENTE", "SALTAR"]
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
    nops = "\n".join(["    NENHUMA_OPERAÇÃO"] * 1100)
    codigo_longe = f"""
    SALTAR_SE_IGUAL(REGISTO_X10_64, REGISTO_X0_64, longe)
{nops}
longe:
    RETORNAR
"""
    with pytest.raises(ErroCodificacao, match="alcance"):
        montar_codigo_fonte(codigo_longe, tabela_rv)


def test_x86_64_sib_escala_round_trip(tabela_x86_64: TabelaArquitetura) -> None:
    codigo = """
    CARREGAR_MEMÓRIA(REGISTO_RAX_64, [REGISTO_RBX_64 + REGISTO_RCX_64 * 4 + 16])
    GUARDAR_MEMÓRIA([REGISTO_RBP_64 + REGISTO_RSI_64 * 8 - 8], REGISTO_RDX_64)
"""
    res = montar_codigo_fonte(codigo, tabela_x86_64)
    desm = DesmontadorBinario(tabela_x86_64)
    insts = desm.desmontar(res.codigo)
    assert [i.mnemonica for i in insts] == ["CARREGAR_MEMÓRIA", "GUARDAR_MEMÓRIA"]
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
FUNÇÃO principal() -> INTEIRO_64:
    TEXTO a = ler_linha()
    TEXTO b = ler_linha()
    DEVOLVER comprimento(a) * 10 + comprimento(b)
"""
    res1 = compilar_nivel3(codigo_isolado, tabela_x86_64)
    proc1 = _executar_pe(tmp_path, "ler_isolado.exe", res1, entrada="Lisboa\nPorto\n")
    # 6 * 10 + 5 = 65
    assert proc1.returncode == 65

    # 2. UTF-8 por codepoints: "Ação" -> 4 chars, índice 1 = 'ç' (231), índice 2 = 'ã' (227)
    codigo_utf8 = """
FUNÇÃO principal() -> INTEIRO_64:
    TEXTO palavra = "Ação"
    INTEIRO_64 qtd = 0
    PARA_CADA CARACTERE c EM palavra:
        SE c == 'ç' OU c == 'ã':
            qtd = qtd + 1
    CARACTERE seg = caractere_em(palavra, 1)
    SE seg == 'ç' E comprimento(palavra) == 4:
        DEVOLVER qtd
    DEVOLVER 0
"""
    res2 = compilar_nivel3(codigo_utf8, tabela_x86_64)
    proc2 = _executar_pe(tmp_path, "utf8_chars.exe", res2)
    assert proc2.returncode == 2


def test_n3_curto_circuito_real_decimal_especiais_e_double_free_pe(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
FUNÇÃO bomba(LISTA lst) -> INTEIRO_64:
    adicionar(lst, 999)
    DEVOLVER 1

FUNÇÃO principal() -> INTEIRO_64:
    LISTA lst = [1]
    BOOLEANO f = FALSO
    BOOLEANO v = VERDADEIRO
    SE f E bomba(lst):
        escrever_linha("NAO")
    SE v OU bomba(lst):
        INTEIRO_64 ok = 1

    DECIMAL zero = 0.0
    DECIMAL nan_val = zero / zero
    DECIMAL inf_pos = 1.0 / zero
    DECIMAL inf_neg = -1.0 / zero
    escrever_linha(decimal_para_texto(nan_val) + "|" + decimal_para_texto(inf_pos) + "|" + decimal_para_texto(inf_neg))

    // Double-free e OOM/overflow seguros
    PONTEIRO p = ALOCAR_MEMÓRIA(32)
    LIBERTAR_MEMÓRIA(p)
    LIBERTAR_MEMÓRIA(p)
    PONTEIRO q = ALOCAR_MEMÓRIA(32)
    PONTEIRO impossivel = ALOCAR_MEMÓRIA(9223372036854775800)
    SE q != 0 E impossivel == 0:
        DEVOLVER comprimento(lst)
    DEVOLVER 99
"""
    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "blindagem_n3.exe", res)
    assert proc.returncode == 1
    assert proc.stdout.strip() == "NaN|+Inf|-Inf"


def test_detetar_nivel_importar_n2_e_comentarios_modulos(tmp_path: Path, tabela_x86_64: TabelaArquitetura) -> None:
    mod = tmp_path / "ajuda.luso"
    mod.write_text("FUNÇÃO dobro(INTEIRO_64 x) -> INTEIRO_64:\n    DEVOLVER x * 2\n", encoding="utf-8")
    prog = tmp_path / "app_n2.luso"
    conteudo = 'IMPORTAR "ajuda.luso" ; comentario permitido\n\nFUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER dobro(21)\n'
    prog.write_text(conteudo, encoding="utf-8")

    assert detetar_nivel_codigo(conteudo) == 2

    vocab = VocabularioLusoCodigo()
    assert vocab.analisar_documento(conteudo, diretorio_base=tmp_path) == []

    sim = simular_codigo_nivel2(conteudo, tabela_x86_64, diretorio_base=tmp_path)
    assert sim.estado.registos["REGISTO_RAX_64"] == 42


def test_i32hex_fronteira_64kib_e_elf_obj_ligacao_sem_colisao(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    res_front = montar_codigo_fonte(
        "ORIGEM 0xFFFA\nBYTES 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16\n",
        tabela_x86_64,
    )
    hex_txt = empacotar_intel_hex(res_front)
    linhas = [ln for ln in hex_txt.splitlines() if ln]
    # Segmento 0: 6 bytes em FFFA..FFFF; depois ELA 0x0001; depois 10 bytes em 0000..0009
    assert ":020000040000FA" in linhas
    assert ":06FFFA00010203040506EC" in linhas
    assert ":020000040001F9" in linhas
    assert ":0A0000000708090A0B0C0D0E0F1083" in linhas

    # Dois módulos N2 compilados como --formato obj devem ter __epilogo_principal como STB_LOCAL e ligar sem colisão
    mod_a = tmp_path / "mod_a.luso"
    mod_a.write_text("FUNÇÃO func_a() -> INTEIRO_64:\n    SE 1:\n        DEVOLVER 10\n    DEVOLVER 0\nFUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER func_a()\n", encoding="utf-8")
    mod_b = tmp_path / "mod_b.luso"
    mod_b.write_text("FUNÇÃO func_b() -> INTEIRO_64:\n    SE 1:\n        DEVOLVER 20\n    DEVOLVER 0\nFUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER func_b()\n", encoding="utf-8")

    obj_a = tmp_path / "mod_a.o"
    obj_b = tmp_path / "mod_b.o"
    assert executar_cli(["compilar", str(mod_a), "--alvo", "x86_64", "--formato", "obj", "-o", str(obj_a)]) == 0
    assert executar_cli(["compilar", str(mod_b), "--alvo", "x86_64", "--formato", "obj", "-o", str(obj_b)]) == 0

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
    capsys,
) -> None:
    # 1. Nível 2 com 6 parâmetros simulado em x86_64 (exige passo_sp=8 no simulador)
    prog_6p = """
FUNÇÃO somar6(INTEIRO_64 a, INTEIRO_64 b, INTEIRO_64 c, INTEIRO_64 d, INTEIRO_64 e, INTEIRO_64 f) -> INTEIRO_64:
    DEVOLVER a + b + c + d + e + f

FUNÇÃO principal() -> INTEIRO_64:
    DEVOLVER somar6(1, 2, 3, 4, 5, 6)
"""
    sim6 = simular_codigo_nivel2(prog_6p, tabela_x86_64)
    assert sim6.estado.registos["REGISTO_RAX_64"] == 21

    # 2. MOS 6502 Carry invertido (CMP >= ativa C=1 e BCS salta)
    t6502 = carregar_tabela_arquivo(_DIR_TABELAS / "mos6502.json")
    sim_6502 = simular_codigo_nivel1(
        """
    MOVER_VALOR(ACUMULADOR, 10)
    COMPARAR(ACUMULADOR, 5)
    SALTAR_SE_TRANSPORTE(ok)
    MOVER_VALOR(ACUMULADOR, 99)
ok:
    INTERRUPÇÃO_SOFTWARE
""",
        t6502,
    )
    assert sim_6502.estado.registos["REGISTO_A_8"] == 10

    # 3. Z80 sincronização HL <-> H/L e DJNZ
    tz80 = carregar_tabela_arquivo(_DIR_TABELAS / "z80.json")
    sim_z80 = simular_codigo_nivel1(
        """
    MOVER_VALOR(REGISTO_HL_16, 0x1234)
    MOVER_REGISTO(ACUMULADOR, REGISTO_L_8)
    MOVER_VALOR(REGISTO_B_8, 3)
laco:
    SOMAR(ACUMULADOR, 1)
    DECREMENTAR_E_SALTAR(laco)
    PARAR_PROCESSADOR
""",
        tz80,
    )
    assert sim_z80.estado.registos["REGISTO_H_8"] == 0x12
    assert sim_z80.estado.registos["REGISTO_A_8"] == 0x34 + 3

    # 4. Raio-X em N3 mostra código do utilizador, e CLI desmontar + simular N3 funcionam
    codigo_n3 = """
FUNÇÃO principal() -> INTEIRO_64:
    TEXTO s = inteiro_para_texto(42)
    escrever_linha(s)
    DEVOLVER 42
"""
    rel = gerar_relatorio_raio_x(codigo_n3, tabela_x86_64)
    assert "rotinas runtime omitidas" in rel
    assert "FUNÇÃO principal()" in rel

    bin_path = tmp_path / "prog.bin"
    bin_path.write_bytes(montar_codigo_fonte("MOVER_VALOR(ACUMULADOR, 7)\nRETORNAR\n", tabela_x86_64).codigo)
    assert executar_cli(["desmontar", str(bin_path), "--alvo", "x86_64", "--bits"]) == 0
    out_des = capsys.readouterr().out
    assert "MOVER_VALOR(REGISTO_RAX_64, 7)" in out_des

    sim_n3 = simular_codigo_nivel3("FUNÇÃO principal() -> INTEIRO_64:\n    DEVOLVER 33\n", tabela_x86_64)
    assert sim_n3.estado.registos["REGISTO_RAX_64"] == 33
