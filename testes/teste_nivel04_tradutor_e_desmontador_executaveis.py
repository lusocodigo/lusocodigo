"""Testes abrangentes para Níveis 0.3/0.4, preposições, tradutor clássico e leitor de executáveis."""

from __future__ import annotations

from pathlib import Path

import pytest

from lusocodigo.empacotadores.executavel_linux import empacotar_elf64_executavel
from lusocodigo.empacotadores.executavel_macos import empacotar_macho64_executavel
from lusocodigo.empacotadores.executavel_windows import empacotar_pe_executavel
from lusocodigo.empacotadores.leitor_binarios import ler_imagem_binaria
from lusocodigo.ferramentas.linha_comandos import executar_cli
from lusocodigo.nucleo.erros import ErroCodificacao, ErroSintatico
from lusocodigo.nucleo.montador import montar_codigo_fonte, montar_ficheiro
from lusocodigo.nucleo.perfis import carregar_tabela_para_perfil, resolver_perfil_cpu
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas
from lusocodigo.nucleo.tabela import carregar_tabela_arquivo
from lusocodigo.nucleo.tradutor_classico import (
    exportar_assembly_classico,
    formatar_imagem_desmontada,
    importar_assembly_classico,
)

_RAIZ = Path(__file__).resolve().parent.parent
_DIR_TABELAS = obter_diretorio_tabelas()


def test_nivel_03_apenas_virgulas_e_ordem_nativa_arm64_riscv() -> None:
    # 1. Nível 0.3 rejeita preposições
    with pytest.raises(ErroSintatico, match=r"Preposição 'para' não é permitida no Nível 0\.3"):
        montar_codigo_fonte(
            '.nível "0.3"\n.arquitetura "x86_64"\n.modelo "x86_64_generico"\n'
            "mover_valor registo_acumulador_64 para 42\n"
        )

    # 2. ARM64 Nível 0.3: guardar_memória segue ordem nativa (origem, destino) -> STR x0, [x1]
    res_arm_03 = montar_codigo_fonte(
        ".nível 0.3\n.arquitetura arm64\n.modelo arm64_generico\n"
        "guardar_memória registo_geral_0_64, [registo_geral_1_64]\n"
        "retornar\n"
    )
    # Equivalente em Nível 1 (ordem uniforme origem -> destino)
    res_arm_n1 = montar_codigo_fonte(
        ".nível 1\n.arquitetura arm64\n"
        "guardar_memória registo_geral_0_64 em [registo_geral_1_64]\n"
        "retornar\n"
    )
    assert res_arm_03.codigo == res_arm_n1.codigo

    # 3. RISC-V Nível 0.3: guardar_memória segue ordem nativa (origem, destino) -> sd t0, 0(t1)
    res_rv_03 = montar_codigo_fonte(
        ".nível 0.3\n.arquitetura riscv64\n.modelo riscv64_generico\n"
        "guardar_memória registo_geral_5_64, [registo_geral_6_64]\n"
        "retornar\n"
    )
    res_rv_n1 = montar_codigo_fonte(
        ".nível 1\n.arquitetura riscv64\n"
        "guardar_memória registo_geral_5_64 em [registo_geral_6_64]\n"
        "retornar\n"
    )
    assert res_rv_03.codigo == res_rv_n1.codigo


def test_nivel_04_ordem_fixa_preposicoes_e_rigor_1_para_1() -> None:
    # 1. Exemplo 0.4 produz exatamente os mesmos octetos que 0.3 e 1
    bin_03 = montar_ficheiro(_RAIZ / "exemplos" / "nivel03_soma_nativa_x86_64.luso").codigo
    bin_04 = montar_ficheiro(_RAIZ / "exemplos" / "nivel04_soma_luso_x86_64.luso").codigo
    assert bin_04 == bin_03

    # 2. Nível 0.4 aceita vírgulas E preposições indistintamente
    bin_04_virg = montar_codigo_fonte(
        ".nível 0.4\n.arquitetura x86_64\n.modelo x86_64_generico\n"
        "mover_valor 42, registo_acumulador_64\n"
        "somar registo_contador_64, registo_acumulador_64\n"
        "retornar\n"
    ).codigo
    bin_04_prep = montar_codigo_fonte(
        '.nível "0.4"\n.arquitetura "x86_64"\n.modelo "x86_64_generico"\n'
        "mover_valor 42 para registo_acumulador_64\n"
        "somar registo_contador_64 em registo_acumulador_64\n"
        "retornar\n"
    ).codigo
    assert bin_04_virg == bin_04_prep

    # 3. Nível 0.4 com 3 operandos em ARM64: (esquerda, direita -> destino)
    bin_arm_03 = montar_codigo_fonte(
        ".nível 0.3\n.arquitetura arm64\n.modelo arm64_generico\n"
        "somar registo_geral_0_64, registo_geral_1_64, registo_geral_2_64\n"
        "guardar_memória registo_geral_0_64, [registo_geral_3_64]\n"
        "retornar\n"
    ).codigo
    bin_arm_04 = montar_codigo_fonte(
        '.nível "0.4"\n.arquitetura "arm64"\n.modelo "arm64_generico"\n'
        "somar registo_geral_1_64 com registo_geral_2_64 para registo_geral_0_64\n"
        "guardar_memória registo_geral_0_64 em [registo_geral_3_64]\n"
        "retornar\n"
    ).codigo
    assert bin_arm_04 == bin_arm_03

    # 4. Rigor 1:1 no Nível 0.4: exige .modelo e proíbe registos universais abstratos
    with pytest.raises(ErroCodificacao, match=r"exige a diretiva '\.modelo'"):
        montar_codigo_fonte('.nível "0.4"\n.arquitetura "x86_64"\nretornar\n')

    with pytest.raises(ErroCodificacao, match=r"Registo universal abstrato 'acumulador'"):
        montar_codigo_fonte(
            '.nível "0.4"\n.arquitetura "x86_64"\n.modelo "x86_64_generico"\n'
            "mover_valor 10 para acumulador\n"
        )

    # 5. Etiqueta chamada `para:` não colide com preposição separadora
    bin_etq = montar_codigo_fonte(
        '.nível "0.4"\n.arquitetura "x86_64"\n.modelo "x86_64_generico"\n'
        "saltar para\n"
        "para:\n"
        "retornar\n"
    ).codigo
    assert len(bin_etq) == 6  # jmp rel32 (5) + ret (1)


def test_tradutor_bidirecional_ingles_luso_multiplas_arquiteturas(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # 1. x86_64 round-trip: Inglês -> 0.3 / 0.4 -> Binário -> Inglês
    tab_x64 = carregar_tabela_arquivo(_DIR_TABELAS / "x86_64.json")
    asm_x64 = (
        "inicio:\n"
        "    mov rax, 0\n"
        "    mov rcx, 10\n"
        "ciclo:\n"
        "    add rax, rcx\n"
        "    dec rcx\n"
        "    cmp rcx, 0\n"
        "    jne ciclo\n"
        "    ret\n"
    )
    luso_03 = importar_assembly_classico(asm_x64, tab_x64, modelo="x86_64_generico", nivel_destino="0.3")
    luso_04 = importar_assembly_classico(
        asm_x64, tab_x64, modelo="x86_64_generico", nivel_destino="0.4", usar_preposicoes=True
    )
    bin_esperado = montar_ficheiro(_RAIZ / "exemplos" / "nivel03_soma_nativa_x86_64.luso").codigo
    assert montar_codigo_fonte(luso_03).codigo == bin_esperado
    assert montar_codigo_fonte(luso_04).codigo == bin_esperado
    assert "mover_valor 10 para registo_contador_64" in luso_04

    asm_exportado = exportar_assembly_classico(luso_04, tab_x64, modelo="x86_64_generico")
    assert "mov rax, 0" in asm_exportado
    assert "add rax, rcx" in asm_exportado
    assert "jne ciclo" in asm_exportado

    # 2. ARM64 round-trip com memória `[x1, #8]` e `str x0, [x1]`
    tab_arm = carregar_tabela_arquivo(_DIR_TABELAS / "arm64.json")
    asm_arm = (
        "movz x0, #42\n"
        "add x0, x1, x2\n"
        "str x0, [x3]\n"
        "ldr x4, [x3, #8]\n"
        "ret\n"
    )
    arm_03 = importar_assembly_classico(asm_arm, tab_arm, modelo="arm64_generico", nivel_destino="0.3")
    arm_04 = importar_assembly_classico(
        asm_arm, tab_arm, modelo="arm64_generico", nivel_destino="0.4", usar_preposicoes=True
    )
    assert montar_codigo_fonte(arm_03).codigo == montar_codigo_fonte(arm_04).codigo
    assert "str x0, [x3]" in exportar_assembly_classico(arm_03, tab_arm, modelo="arm64_generico")

    # 3. RISC-V round-trip com sinónimos `x5`/`x6` e `0(sp)`
    tab_rv = carregar_tabela_arquivo(_DIR_TABELAS / "riscv64.json")
    asm_rv = "li x5, 7\nsd x5, 0(sp)\nld x6, 0(sp)\nret\n"
    rv_03 = importar_assembly_classico(asm_rv, tab_rv, modelo="riscv64_generico", nivel_destino="0.3")
    rv_04 = importar_assembly_classico(asm_rv, tab_rv, modelo="riscv64_generico", nivel_destino="0.4")
    assert montar_codigo_fonte(rv_03).codigo == montar_codigo_fonte(rv_04).codigo

    # 4. MOS 6502 com operandos implícitos (`lda #$2A`, `tax`, `sta $0200`, `rts`)
    tab_6502 = carregar_tabela_arquivo(_DIR_TABELAS / "mos6502.json")
    asm_6502 = "lda #$2A\ntax\nsta $0200\nrts\n"
    luso_6502 = importar_assembly_classico(asm_6502, tab_6502, modelo="mos6502_generico", nivel_destino="0.3")
    exp_6502 = exportar_assembly_classico(luso_6502, tab_6502, modelo="mos6502_generico")
    assert "lda #$2A" in exp_6502
    assert "tax" in exp_6502
    assert "sta $0200" in exp_6502
    assert "rts" in exp_6502

    # 5. CLI: `de ingles para nivel 0.4 com preposicoes` e `para ingles`
    arq_asm = tmp_path / "soma.s"
    arq_asm.write_text(asm_x64, encoding="utf-8")
    arq_luso = tmp_path / "soma_04.luso"
    assert (
        executar_cli(
            [
                "traduzir",
                str(arq_asm),
                "de",
                "ingles",
                "para",
                "nivel",
                "0.4",
                "com",
                "preposicoes",
                "arquitetura",
                "x86_64",
                "modelo",
                "x86_64_generico",
                "saida",
                str(arq_luso),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert montar_ficheiro(arq_luso).codigo == bin_esperado

    assert executar_cli(["traduzir", str(arq_luso), "para", "ingles"]) == 0
    saida_en = capsys.readouterr().out
    assert "mov rax, 0" in saida_en
    assert "ret" in saida_en


def test_leitor_executaveis_elf_pe_macho_e_desmontagem_multi_nivel(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    perfil_x64 = resolver_perfil_cpu("x86_64_generico")
    tab_x64 = carregar_tabela_para_perfil(perfil_x64)
    res_x64 = montar_ficheiro(_RAIZ / "exemplos" / "nivel03_soma_nativa_x86_64.luso")

    # 1. ELF64 x86_64 -> leitura e desmontagem para 0.2, 0.3, 0.4 e inglês
    bytes_elf = empacotar_elf64_executavel(res_x64)
    img_elf = ler_imagem_binaria(bytes_elf)
    assert img_elf.formato == "elf"
    assert img_elf.arquitetura_inferida == "x86_64"
    assert len(img_elf.regioes_executaveis) == 1
    assert img_elf.regioes_executaveis[0].dados == res_x64.codigo

    out_02 = formatar_imagem_desmontada(img_elf, tab_x64, "0.2", modelo="x86_64_generico")
    out_03 = formatar_imagem_desmontada(img_elf, tab_x64, "0.3", modelo="x86_64_generico")
    out_04 = formatar_imagem_desmontada(img_elf, tab_x64, "0.4", modelo="x86_64_generico", usar_preposicoes=True)
    out_en = formatar_imagem_desmontada(img_elf, tab_x64, "ingles", modelo="x86_64_generico")
    assert "48 C7 C0 00 00 00 00" in out_02
    assert montar_codigo_fonte(out_03).codigo == res_x64.codigo
    assert montar_codigo_fonte(out_04).codigo == res_x64.codigo
    assert "mover_valor 10 para registo_contador_64" in out_04
    assert "mov rcx, 10" in out_en

    # 2. PE32+ x86_64 -> leitura separa .text (executável) de .idata (dados)
    bytes_pe = empacotar_pe_executavel(res_x64)
    img_pe = ler_imagem_binaria(bytes_pe)
    assert img_pe.formato == "pe"
    assert img_pe.arquitetura_inferida == "x86_64"
    assert any(r.nome == ".text" and r.executavel for r in img_pe.regioes)
    assert img_pe.regioes_executaveis[0].dados == res_x64.codigo

    # 3. Mach-O 64 ARM64 -> inferência automática de arm64 e extração de __text
    res_arm = montar_codigo_fonte(
        ".nível 0.3\n.arquitetura arm64\n.modelo arm64_generico\n"
        "mover_valor registo_geral_0_64, 42\n"
        "retornar\n"
    )
    bytes_macho = empacotar_macho64_executavel(res_arm)
    img_macho = ler_imagem_binaria(bytes_macho)
    assert img_macho.formato == "macho"
    assert img_macho.arquitetura_inferida == "arm64"
    assert img_macho.regioes_executaveis[0].dados == res_arm.codigo

    # 4. CLI `desmontar` sobre executável ELF sem precisar de indicar `arquitetura`
    arq_elf = tmp_path / "prog.elf"
    arq_elf.write_bytes(bytes_elf)
    assert executar_cli(["desmontar", str(arq_elf), "para", "nivel", "0.4", "com", "preposicoes"]) == 0
    saida_cli_04 = capsys.readouterr().out
    assert ".nível 0.4" in saida_cli_04
    assert "mover_valor 0 para registo_acumulador_64" in saida_cli_04

    assert executar_cli(["desmontar", str(arq_elf), "para", "ingles"]) == 0
    saida_cli_en = capsys.readouterr().out
    assert "mov rax, 0" in saida_cli_en
    assert "ret" in saida_cli_en


def test_blindagem_rigor_e_consistencia_niveis_01_a_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from lusocodigo.ferramentas.servidor_editor import ServidorLSP
    from lusocodigo.nucleo.simulador import simular_codigo_nivel1

    tab_x64 = carregar_tabela_arquivo(_DIR_TABELAS / "x86_64.json")

    # 1. Bloco `montagem ... fim montagem` dentro de Nível 0.4 preserva regras do 0.4
    b_nativo_04 = montar_codigo_fonte(
        ".nível 0.4\n.arquitetura x86_64\n.modelo x86_64_generico\n"
        "montagem\n    mover_valor 42 para registo_acumulador_64\nfim montagem\nretornar\n"
    ).codigo
    assert b_nativo_04 == bytes.fromhex("48 C7 C0 2A 00 00 00 C3")

    # 2. Nível 1 aceita vírgulas ou preposições em minúsculas (mantendo a ordem do Nível 1)
    b_n1_virg = montar_codigo_fonte(
        ".nível 1\n.arquitetura x86_64\nmover_valor 42, acumulador\nsomar contador, acumulador\nretornar\n"
    ).codigo
    b_n1_prep = montar_codigo_fonte(
        ".nível 1\n.arquitetura x86_64\nmover_valor 42 para acumulador\nsomar contador em acumulador\nretornar\n"
    ).codigo
    assert b_n1_prep == b_n1_virg

    with pytest.raises(ErroSintatico, match=r"sem parênteses"):
        montar_codigo_fonte(".nível 1\n.arquitetura x86_64\nmover_valor(42, acumulador)\n")

    # Preposições em maiúsculas proibidas no Nível 0.4 e no Nível 1
    with pytest.raises(ErroSintatico, match=r"Preposição 'COM' deve ser escrita em minúsculas"):
        montar_codigo_fonte(".nível 1\n.arquitetura x86_64\nmover_valor 42 COM acumulador\n")

    with pytest.raises(ErroSintatico, match=r"Preposição 'PARA' deve ser escrita em minúsculas"):
        montar_codigo_fonte(
            '.nível "0.4"\n.arquitetura "x86_64"\n.modelo "x86_64_generico"\n'
            "mover_valor 42 PARA registo_acumulador_64\n"
        )

    # 3. Simulador executa diretamente Nível 0.4 (1 + 2 + ... + 10 = 55)
    src_04 = (_RAIZ / "exemplos" / "nivel04_soma_luso_x86_64.luso").read_text(encoding="utf-8")
    res_sim = simular_codigo_nivel1(src_04, tab_x64)
    assert res_sim.estado.registos["registo_acumulador_64"] == 55

    # 4. CLI: traduzir 0.3 para nivel 2 dá erro pedagógico claro (não erro sintático de Nível 3)
    f_03 = _RAIZ / "exemplos" / "nivel03_soma_nativa_x86_64.luso"
    assert executar_cli(["traduzir", str(f_03), "para", "nivel", "2"]) == 1
    assert "Conversão direta de Nível 0.3 para Nível 2 não é aplicável" in capsys.readouterr().err

    # 5. CLI: verificar 0.4 sem .modelo no ficheiro aceita `modelo` na linha de comandos
    f_04_sem_mod = tmp_path / "n04_cli_modelo.luso"
    f_04_sem_mod.write_text(
        '.nível "0.4"\n.arquitetura "x86_64"\nmover_valor 42 para registo_acumulador_64\nretornar\n',
        encoding="utf-8",
    )
    assert executar_cli(["verificar", str(f_04_sem_mod), "arquitetura", "x86_64", "modelo", "x86_64_generico"]) == 0
    capsys.readouterr()

    # 6. CLI: verificar 0.1 contra 0.4
    f_01 = _RAIZ / "exemplos" / "nivel01_soma_binario.luso"
    f_04 = _RAIZ / "exemplos" / "nivel04_soma_luso_x86_64.luso"
    assert executar_cli(["verificar", str(f_01), "contra", str(f_04), "arquitetura", "x86_64", "modelo", "x86_64_generico"]) == 0
    assert "Verificação 1-para-1 concluída" in capsys.readouterr().out

    # 7. Servidor de editor valida Nível 0.4 sem falsos positivos e deteta circuitos desativados
    srv = ServidorLSP()
    srv.processar_mensagem({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    res_ok = srv.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {"uri": "file:///teste/n04_ok.luso", "languageId": "lusocodigo", "version": 1, "text": src_04}
            },
        }
    )
    assert res_ok[0]["params"]["diagnostics"] == []

    res_desat = srv.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": "file:///teste/n04_desat.luso",
                    "languageId": "lusocodigo",
                    "version": 1,
                    "text": (
                        '.nível "0.4"\n.arquitetura "x86_64"\n.modelo "x86_64_classico"\n'
                        "mover_vetor_256 registo_vetor_largo_1_256 para registo_vetor_largo_0_256\n"
                    ),
                }
            },
        }
    )
    assert any("desativada" in d["message"] for d in res_desat[0]["params"]["diagnostics"])

    # 8. AVR e Z80 round-trip completo Inglês <-> 0.3 <-> 0.4
    for mod, asm in (
        ("avr_generico", "ldi r16, 42\nmov r17, r16\nadd r16, r17\nret\n"),
        ("z80_generico", "ld A, 42\nld B, A\nld (HL), A\nret\n"),
    ):
        perf = resolver_perfil_cpu(mod)
        tab = carregar_tabela_para_perfil(perf)
        c03 = importar_assembly_classico(asm, tab, modelo=mod, nivel_destino="0.3")
        c04 = importar_assembly_classico(asm, tab, modelo=mod, nivel_destino="0.4", usar_preposicoes=True)
        b03 = montar_codigo_fonte(c03, tab, perfil=perf).codigo
        b04 = montar_codigo_fonte(c04, tab, perfil=perf).codigo
        assert b03 == b04
        exp = exportar_assembly_classico(c04, tab, modelo=mod)
        assert montar_codigo_fonte(importar_assembly_classico(exp, tab, modelo=mod, nivel_destino="0.3"), tab, perfil=perf).codigo == b03
