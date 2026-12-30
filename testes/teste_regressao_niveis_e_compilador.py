"""Testes de regressão dos Níveis 2 e 3, contagem de referências, WebAssembly e relocações."""

from __future__ import annotations

import re
import struct
from pathlib import Path

import pytest

from lusocodigo.empacotadores.executavel_linux import empacotar_elf64_executavel
from lusocodigo.ferramentas.raio_x import inspecionar_descendente
from lusocodigo.nucleo.erros import ErroLexico, ErroTipo
from lusocodigo.nucleo.montador import montar_codigo_fonte, resolver_perfil_cpu
from lusocodigo.nucleo.nivel2 import arvore_n2, compilar_nivel2
from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
from lusocodigo.nucleo.nivel3 import arvore_n3, compilar_nivel3, traduzir_nivel3_para_nivel2
from lusocodigo.nucleo.nivel3.sintatico_n3 import analisar_nivel3
from lusocodigo.nucleo.nivel3.tradutor_n3 import compilar_ficheiro_nivel3
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas
from lusocodigo.nucleo.representacao_intermedia import RelocacaoObjeto, ResultadoBinario
from lusocodigo.nucleo.simulador import simular_codigo_nivel2, simular_codigo_nivel3
from lusocodigo.nucleo.tabela import carregar_tabela_arquivo

_DIR_TABELAS = obter_diretorio_tabelas()


def test_nivel2_e_nivel3_correcoes_completas(
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    # se verdadeiro: com shadowing (N2 e N3)
    src_shadow_n2 = (
        "função principal devolve inteiro_64:\n"
        "    inteiro_64 x = 10\n"
        "    se verdadeiro:\n"
        "        inteiro_64 x = 20\n"
        "        devolver x\n"
        "    devolver x\n"
    )
    assert len(compilar_nivel2(src_shadow_n2, tabela_x86_64).codigo) > 0

    src_shadow_n3 = (
        "função principal devolve inteiro_64:\n"
        "    inteiro_64 x = 10\n"
        "    se verdadeiro:\n"
        "        inteiro_64 x = 20\n"
        "        devolver x\n"
        "    devolver x\n"
    )
    assert len(compilar_nivel3(src_shadow_n3, tabela_x86_64).codigo) > 0

    # para_cada booleano rejeitado (N2 e N3)
    src_para_bool_n2 = (
        "função principal devolve inteiro_64:\n"
        "    para_cada booleano b de 0 até 1:\n"
        "        devolver 1\n"
        "    devolver 0\n"
    )
    with pytest.raises(ErroTipo, match=r"booleano"):
        compilar_nivel2(src_para_bool_n2, tabela_x86_64)

    src_para_bool_n3 = (
        "função principal devolve inteiro_64:\n"
        "    para_cada booleano b de 0 até 1:\n"
        "        devolver 1\n"
        "    devolver 0\n"
    )
    with pytest.raises(ErroTipo, match=r"booleano"):
        compilar_nivel3(src_para_bool_n3, tabela_x86_64)

    # a.b.c + campo ponteiro em estrutura + fraco == 0 + notação científica 1e2 + alvo_so="macho" + decimal ABI C
    src_n3_completo = (
        "; Comentário com ponto e vírgula preservado;\n"
        "estrutura Folha:\n"
        "    inteiro_64 valor\n"
        "    ponteiro bruto\n\n"
        "estrutura Ramo:\n"
        "    Folha c\n"
        "    fraco Ramo pai\n\n"
        "estrutura Raiz:\n"
        "    Ramo b\n\n"
        "externo função calc_c(decimal x, decimal y) devolve decimal\n\n"
        "função dobrar_dec(decimal v) devolve decimal:\n"
        "    devolver v + v\n\n"
        "função principal devolve inteiro_64:\n"
        "    Folha f = Folha(42, 0)\n"
        "    Ramo r = Ramo(f, 0)\n"
        "    Raiz a = Raiz(r)\n"
        "    decimal d1 = 1e2\n"
        "    decimal d2 = dobrar_dec(d1)\n"
        '    escrever_linha("macho")\n'
        "    se r.pai igual 0 e d2 maior_que 100.0:\n"
        "        devolver a.b.c.valor\n"
        "    devolver 0\n"
    )
    n2_macho = traduzir_nivel3_para_nivel2(src_n3_completo, alvo_so="macho")
    assert "__escrever_stdout_macho" in n2_macho
    res_n3_macho = compilar_nivel3(src_n3_completo, tabela_x86_64, alvo_so="macho")
    assert len(res_n3_macho.codigo) > 0
    res_n3_arm = compilar_nivel3(src_n3_completo, tabela_arm64, alvo_so="linux_arm64")
    assert len(res_n3_arm.codigo) > 0

    # Delimitador ';' estilo C rejeitado sem quebrar '; comentário'
    src_semi_c = (
        "; Comentário inicial válido;\n"
        "função principal devolve inteiro_64:\n"
        "    devolver 0;\n"
    )
    with pytest.raises(ErroLexico, match=r"Delimitador ';'"):
        compilar_nivel3(src_semi_c, tabela_x86_64)

    # decimal ABI C em N2 (definição e chamada com argumento decimal em XMM0 / D0)
    src_dec_abi_n2 = (
        "externo função ext_dec(decimal a, decimal b) devolve decimal\n"
        "função minha_dec(decimal x, decimal y) devolve decimal:\n"
        "    devolver ext_dec(x, y)\n"
        "função principal devolve inteiro_64:\n"
        "    decimal r = minha_dec(1.5, 2.5)\n"
        "    devolver para_inteiro(r)\n"
    )
    rel_dec_x64 = inspecionar_descendente(src_dec_abi_n2, tabela_x86_64, nivel="2", alvo_so="linux_x86_64")
    assert "bits_para_decimal registo_vetor_0_128, registo_acumulador_64" in rel_dec_x64
    assert "decimal_para_bits registo_acumulador_64, registo_vetor_0_128" in rel_dec_x64
    assert len(compilar_nivel2(src_dec_abi_n2, tabela_x86_64, alvo_so="linux_x86_64").codigo) > 0
    assert len(compilar_nivel2(src_dec_abi_n2, tabela_arm64, alvo_so="linux_arm64").codigo) > 0


def test_regressao_onda_a_negacao_min_int64_ast_n2_e_n3() -> None:
    src = (
        "função principal devolve inteiro_64:\n"
        "    devolver -(-9223372036854775808)\n"
    )

    prog_n2 = analisar_nivel2(src)
    inst_n2 = prog_n2.funcoes[0].corpo[0]
    assert isinstance(inst_n2, arvore_n2.InstrucaoDevolver)
    assert isinstance(inst_n2.valor, arvore_n2.ExpressaoUnaria)
    assert inst_n2.valor.operador == "-"
    assert isinstance(inst_n2.valor.operando, arvore_n2.LiteralInteiro)
    assert inst_n2.valor.operando.valor == -9223372036854775808

    prog_n3 = analisar_nivel3(src)
    inst_n3 = prog_n3.funcoes[0].corpo[0]
    assert isinstance(inst_n3, arvore_n3.InstrucaoDevolver)
    assert isinstance(inst_n3.valor, arvore_n3.ExpressaoUnaria)
    assert inst_n3.valor.operador == "-"
    assert isinstance(inst_n3.valor.operando, arvore_n3.LiteralInteiro)
    assert inst_n3.valor.operando.valor == -9223372036854775808


def test_regressao_onda_a_atribuicao_encadeada_n3_simulada(
    tabela_x86_64: TabelaArquitetura,
) -> None:
    src_n3 = (
        "estrutura Folha:\n"
        "    inteiro_64 c\n\n"
        "estrutura Raiz:\n"
        "    Folha b\n"
        "    lista itens\n\n"
        "função principal devolve inteiro_64:\n"
        "    Folha f = Folha(1)\n"
        "    Raiz a = Raiz(f, [10, 20])\n"
        "    a.b.c = 99\n"
        "    a.itens[0] = 42\n"
        "    devolver a.b.c + a.itens[0]\n"
    )
    res_bin = compilar_nivel3(src_n3, tabela_x86_64)
    assert len(res_bin.codigo) > 0

    sim = simular_codigo_nivel3(src_n3, tabela_x86_64)
    assert sim.parou_normalmente is True
    assert sim.estado.registos["registo_acumulador_64"] == 141


def test_regressao_onda_a_riscv64_n2_n3_simulacao_e_elf64(
    diretorio_raiz: Path,
) -> None:
    tabela_rv = carregar_tabela_arquivo(obter_diretorio_tabelas() / "riscv64.json")

    src_n2 = (
        "função fatorial(inteiro_64 n) devolve inteiro_64:\n"
        "    se n menor_ou_igual 1:\n"
        "        devolver 1\n"
        "    devolver n * fatorial(n - 1)\n\n"
        "função principal devolve inteiro_64:\n"
        "    inteiro_64 fat = fatorial(5)\n"
        "    inteiro_64 soma = 0\n"
        "    para_cada inteiro_64 i de 1 até 5:\n"
        "        soma = soma + i\n"
        "    ponteiro buf = alocar_memória(16)\n"
        "    buf[0] = 7\n"
        "    buf[1] = 8\n"
        "    inteiro_64 mem_soma = buf[0] + buf[1]\n"
        "    libertar_memória(buf)\n"
        "    devolver fat + soma + mem_soma\n"
    )
    res_n2 = compilar_nivel2(src_n2, tabela_rv, alvo_so="linux_riscv64")
    assert len(res_n2.codigo) > 0
    elf_n2 = empacotar_elf64_executavel(res_n2)
    assert elf_n2[0:4] == b"\x7fELF"
    e_type_n2, e_machine_n2 = struct.unpack_from("<HH", elf_n2, 16)
    assert e_type_n2 == 2
    assert e_machine_n2 == 243

    sim_n2 = simular_codigo_nivel2(src_n2, tabela_rv, alvo_so="linux_riscv64")
    assert sim_n2.parou_normalmente is True
    assert sim_n2.estado.registos["registo_geral_10_64"] == 150

    src_n3 = (
        "estrutura Ponto:\n"
        "    inteiro_64 x\n"
        "    inteiro_64 y\n\n"
        "função principal devolve inteiro_64:\n"
        "    Ponto p = Ponto(12, 30)\n"
        "    lista valores = [1, 2, 3]\n"
        "    adicionar(valores, 4)\n"
        '    texto msg = "RV64-" + "OK"\n'
        "    escrever_linha(msg)\n"
        "    devolver p.x + p.y + somar_lista(valores) + comprimento(msg)\n"
    )
    res_n3 = compilar_nivel3(src_n3, tabela_rv, alvo_so="linux_riscv64")
    assert len(res_n3.codigo) > 0
    elf_n3 = empacotar_elf64_executavel(res_n3)
    assert elf_n3[0:4] == b"\x7fELF"
    e_type_n3, e_machine_n3 = struct.unpack_from("<HH", elf_n3, 16)
    assert e_type_n3 == 2
    assert e_machine_n3 == 243

    sim_n3 = simular_codigo_nivel3(src_n3, tabela_rv, alvo_so="linux_riscv64")
    assert sim_n3.parou_normalmente is True
    # 12 + 30 + (1+2+3+4) + 7 = 59
    assert sim_n3.estado.registos["registo_geral_10_64"] == 59


def test_posse_arc_indexacao_lista_e_fraco_lista_em_estrutura(tabela_x86_64: TabelaArquitetura) -> None:
    """Garante retenção ao copiar elemento de `lista[texto]` e aceitação de `fraco lista[Estrutura]`."""
    src = (
        "estrutura Item:\n"
        "    inteiro_64 valor\n"
        "estrutura Contentor:\n"
        "    fraco lista[Item] itens_fracos\n"
        "função principal devolve inteiro_64:\n"
        '    lista[texto] nomes = ["alfa", "beta"]\n'
        "    texto copia = nomes[0]\n"
        "    inteiro_64 rc_elemento = contagem_referências(nomes[0])\n"
        "    lista[Item] itens = [Item(42)]\n"
        "    Contentor c = Contentor(itens)\n"
        "    devolver rc_elemento + comprimento(copia) + c.itens_fracos[0].valor\n"
    )
    sim = simular_codigo_nivel3(src, tabela_x86_64)
    assert sim.parou_normalmente is True
    # rc_elemento (2: lista + copia) + len("alfa") (4) + 42 = 48
    assert sim.estado.registos["registo_acumulador_64"] == 48


def test_wasm_operadores_bit_a_bit_inverter_e_ou_exclusivo(tabela_x86_64: TabelaArquitetura) -> None:
    """Garante que `inverter_bits` e `ou_exclusivo_bit` compilam para WebAssembly sem erros."""
    from lusocodigo.nucleo.nivel2.gerador_wasm import compilar_programa_n2_para_wasm
    from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2

    src = (
        "função principal devolve inteiro_64:\n"
        "    inteiro_64 a = 0x0F ou_exclusivo_bit 0x03\n"
        "    inteiro_64 b = inverter_bits 0\n"
        "    devolver a + b\n"
    )
    wasm = compilar_programa_n2_para_wasm(analisar_nivel2(src))
    assert wasm[:4] == b"\x00asm"


def test_modulo_campo_estrutura_homonimo_de_funcao(tmp_path: Path, tabela_x86_64: TabelaArquitetura) -> None:
    """Garante que campos de `estrutura` não são renomeados quando têm o mesmo nome de função do módulo."""
    from lusocodigo.nucleo.nivel3.tradutor_n3 import compilar_ficheiro_nivel3

    mod = tmp_path / "m.luso"
    mod.write_text(
        "função valor devolve inteiro_64:\n"
        "    devolver 10\n"
        "estrutura Caixa:\n"
        "    inteiro_64 valor\n",
        encoding="utf-8",
    )
    principal = tmp_path / "p.luso"
    principal.write_text(
        'importar "m.luso" como mod\n'
        "função principal devolve inteiro_64:\n"
        "    mod.Caixa c = mod.Caixa(32)\n"
        "    devolver c.valor + mod.valor()\n",
        encoding="utf-8",
    )
    res = compilar_ficheiro_nivel3(principal, tabela_x86_64)
    assert "principal" in res.simbolos


def test_relocacao_externa_orientada_a_dados(tabela_x86_64: TabelaArquitetura, tabela_arm64: TabelaArquitetura) -> None:
    """Verifica que o motor binário lê os descritores de relocação externa da tabela da arquitetura."""
    from lusocodigo.nucleo.motor_binario import MotorBinario
    from lusocodigo.nucleo.representacao_intermedia import InstrucaoMontagem, OperandoEtiqueta

    for tab, tipo_esp, adendo_esp in [(tabela_x86_64, "pc_rel_32", -4), (tabela_arm64, "call_26", 0)]:
        motor = MotorBinario(tab)
        res = motor.codificar_programa(
            [InstrucaoMontagem("chamar_rotina", (OperandoEtiqueta("externo_fn"),)), InstrucaoMontagem("retornar", ())],
            simbolos_externos={"externo_fn"},
        )
        assert len(res.relocacoes) == 1
        assert res.relocacoes[0].simbolo == "externo_fn"
        assert res.relocacoes[0].tipo == tipo_esp
        assert res.relocacoes[0].addend == adendo_esp
