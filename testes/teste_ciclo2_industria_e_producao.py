"""Testes de validação do Ciclo 2: correções de auditoria, heap OS, FFI/relocações, larguras, FRACO ARC e empacotadores de produção."""

from __future__ import annotations

import hashlib
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from lusocodigo.empacotadores.executavel_linux import empacotar_elf64_executavel
from lusocodigo.empacotadores.executavel_macos import empacotar_macho64_executavel
from lusocodigo.empacotadores.executavel_windows import gravar_pe_executavel
from lusocodigo.ferramentas.linha_comandos import executar_cli
from lusocodigo.ferramentas.dicionario_ortografico import detetar_nivel_codigo
from lusocodigo.nucleo.desmontador import DesmontadorBinario
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.nivel2 import compilar_nivel2
from lusocodigo.nucleo.nivel3 import compilar_nivel3
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario
from lusocodigo.nucleo.simulador import simular_codigo_nivel1, simular_codigo_nivel3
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
            timeout=8,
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


def test_avr_salto_longo_palavra16_sem_sp_e_roundtrip() -> None:
    tabela_avr = carregar_tabela_arquivo(_DIR_TABELAS / "avr.json")
    assert tabela_avr.registos_universais.get("ponteiro_pilha") is None

    codigo = """
    saltar_longo destino
    origem 0x20000
destino:
    chamar_longo destino
    dormir_processador
"""
    res = montar_codigo_fonte(codigo, tabela_avr)
    assert res.simbolos["destino"] == 0x20000
    # 0x20000 bytes = 0x10000 palavras de 16 bits -> bit 16 = 1, low16 = 0
    palavra_hi = int.from_bytes(res.codigo[0:2], "little")
    palavra_lo = int.from_bytes(res.codigo[2:4], "little")
    assert (palavra_hi & 0x0001) == 1
    assert palavra_lo == 0

    desm = DesmontadorBinario(tabela_avr).desmontar(res.codigo[:4])
    assert len(desm) == 1
    assert desm[0].mnemonica == "saltar_longo"
    assert desm[0].operandos_texto == "etq_0x20000"


def test_desmontador_roundtrip_6502_abs_xy_e_arm64_ubfm() -> None:
    tabela_6502 = carregar_tabela_arquivo(_DIR_TABELAS / "mos6502.json")
    prog_6502 = """
    carregar_memória [registo_índice_x_8 + 0x1234], acumulador
    carregar_memória [registo_índice_y_8 + 0x2000], acumulador
"""
    res_6502 = montar_codigo_fonte(prog_6502, tabela_6502)
    desm_6502 = DesmontadorBinario(tabela_6502).desmontar(res_6502.codigo)
    assert len(desm_6502) == 2
    assert desm_6502[0].mnemonica == "carregar_memória"
    assert desm_6502[1].mnemonica == "carregar_memória"

    tabela_arm64 = carregar_tabela_arquivo(_DIR_TABELAS / "arm64.json")
    prog_arm64 = "deslocar_esquerda 5, acumulador\nretornar\n"
    res_arm64 = montar_codigo_fonte(prog_arm64, tabela_arm64)
    desm_arm64 = DesmontadorBinario(tabela_arm64).desmontar(res_arm64.codigo)
    assert len(desm_arm64) == 2
    assert desm_arm64[0].mnemonica == "deslocar_esquerda"
    assert "5" in desm_arm64[0].operandos_texto


def test_simulador_n3_completo_e_instrucoes_riscv_z80_6502() -> None:
    tabela_x64 = carregar_tabela_arquivo(_DIR_TABELAS / "x86_64.json")
    codigo_n3 = """
função principal devolve inteiro_64:
    texto s = "Luso" + "Código"
    lista lst = [10, 20, 30]
    adicionar(lst, 40)
    dicionário d = {"chave": 5}
    devolver comprimento(s) + somar_lista(lst) + d["chave"]
"""
    sim_n3 = simular_codigo_nivel3(codigo_n3, tabela_x64)
    assert sim_n3.parou_normalmente is True
    # 10 + (10+20+30+40) + 5 = 115
    assert sim_n3.estado.registos["registo_acumulador_64"] == 115

    # RISC-V LUI com bit 31 = 1 (extensão de sinal 32->64) + AUIPC
    tabela_rv = carregar_tabela_arquivo(_DIR_TABELAS / "riscv64.json")
    sim_rv = simular_codigo_nivel1(
        """
    carregar_superior 0x80000, registo_geral_10_64
    carregar_contador_programa_superior 1, registo_geral_11_64
    chamada_sistema
""",
        tabela_rv,
    )
    assert sim_rv.estado.registos["registo_geral_10_64"] == (0xFFFFFFFF80000000)
    assert sim_rv.estado.registos["registo_geral_11_64"] == 4 + 4096

    # Z80 copiar_bloco (LDIR)
    tabela_z80 = carregar_tabela_arquivo(_DIR_TABELAS / "z80.json")
    sim_z80 = simular_codigo_nivel1(
        """
    mover_valor 0x1000, registo_par_hl_16
    mover_valor 0x2000, registo_par_de_16
    mover_valor 3, registo_par_bc_16
    copiar_bloco
    parar_processador
""",
        tabela_z80,
        memoria_inicial={0x1000: 11, 0x1001: 22, 0x1002: 33},
    )
    assert sim_z80.estado.memoria[0x2000] == 11
    assert sim_z80.estado.memoria[0x2001] == 22
    assert sim_z80.estado.memoria[0x2002] == 33
    assert sim_z80.estado.registos["registo_par_bc_16"] == 0

    # MOS 6502 ADC / SBC com Carry
    tabela_6502 = carregar_tabela_arquivo(_DIR_TABELAS / "mos6502.json")
    sim_6502 = simular_codigo_nivel1(
        """
    mover_valor 10, acumulador
    ativar_transporte
    somar 5, acumulador
    interrupção_programa
""",
        tabela_6502,
    )
    assert sim_6502.estado.registos["registo_acumulador_8"] == 16


def test_decimal_notacao_cientifica_inf_e_detecao_bytes(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    assert detetar_nivel_codigo('octetos "Olá"\nmover_valor(acumulador, 1)\n') == 1

    codigo = """
função principal devolve inteiro_64:
    decimal grande = 10000000000000000.0
    decimal zero = 0.0
    decimal inf = 1.0 / zero
    escrever_linha(decimal_para_texto(grande))
    escrever_linha(decimal_para_texto(inf))
    devolver 0
"""
    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "dec_fmt.exe", res)
    if proc is not None:
        assert proc.returncode == 0
        linhas = proc.stdout.strip().splitlines()
        assert len(linhas) == 2
        assert "e+16" in linhas[0]
        assert linhas[1] == "+Inf"


def test_heap_os_dinamico_maior_que_256kib_e_splitting_pe(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo_n2 = """
função principal devolve inteiro_64:
    ponteiro big1 = alocar_memória(300000)
    se big1 igual 0:
        devolver 1
    big1[0] = 77
    big1[37000] = 99
    ponteiro big2 = alocar_memória(300000)
    se big2 igual 0:
        devolver 2
    big2[0] = 11
    libertar_memória(big1)
    ponteiro sub1 = alocar_memória(64)
    ponteiro sub2 = alocar_memória(64)
    se sub1 igual 0 ou sub2 igual 0:
        devolver 3
    sub1[0] = 10
    sub2[0] = 20
    devolver big2[0] + sub1[0] + sub2[0]
"""
    res = compilar_nivel2(codigo_n2, tabela_x86_64)
    proc = _executar_pe(tmp_path, "heap_grande.exe", res)
    if proc is not None:
        assert proc.returncode == 41


def test_largura_reais_inteiros_e_booleano_e_fraco_arc(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo_n2 = """
função principal devolve inteiro_64:
    inteiro_8 x = 127
    x = x + 1
    booleano b = verdadeiro
    inteiro_64 soma = x + 128 + b
    devolver soma
"""
    res_n2 = compilar_nivel2(codigo_n2, tabela_x86_64)
    proc_n2 = _executar_pe(tmp_path, "int8_wrap.exe", res_n2)
    # x = -128 -> -128 + 128 + 1 = 1
    if proc_n2 is not None:
        assert proc_n2.returncode == 1

    codigo_n3 = """
estrutura No:
    inteiro_64 valor
    fraco No irmao

função principal devolve inteiro_64:
    No a = No(10, 0)
    No b = No(20, a)
    a.irmao = b
    devolver contagem_referências(a) * 10 + contagem_referências(b)
"""
    res_n3 = compilar_nivel3(codigo_n3, tabela_x86_64)
    proc_n3 = _executar_pe(tmp_path, "fraco_arc.exe", res_n3)
    # Ambos têm rc=1 porque os campos fraco não retêm -> 1*10 + 1 = 11
    if proc_n3 is not None:
        assert proc_n3.returncode == 11


@pytest.mark.skipif(not _wsl_disponivel(), reason="WSL Ubuntu com ld/readelf não disponível")
def test_wsl_ld_ligacao_dois_objetos_e_pt_gnu_stack_e_heap_mmap(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    # 1. Compilar biblioteca.o e app.o e ligar com GNU ld no WSL Ubuntu
    bib_luso = tmp_path / "bib.luso"
    bib_luso.write_text(
        """
função somar_dobro(inteiro_64 a, inteiro_64 b) devolve inteiro_64:
    devolver (a + b) * 2
""",
        encoding="utf-8",
    )
    app_luso = tmp_path / "app.luso"
    app_luso.write_text(
        """
externo função somar_dobro(inteiro_64 a, inteiro_64 b) devolve inteiro_64

função principal devolve inteiro_64:
    devolver somar_dobro(10, 11)
""",
        encoding="utf-8",
    )
    bib_o = tmp_path / "bib.o"
    app_o = tmp_path / "app.o"
    app_elf = tmp_path / "app.elf"

    assert executar_cli(["compilar", str(bib_luso), "arquitetura", "x86_64", "formato", "objeto_linux", "com", "biblioteca", "saida", str(bib_o)]) == 0
    assert executar_cli(["compilar", str(app_luso), "arquitetura", "x86_64", "formato", "objeto_linux", "saida", str(app_o)]) == 0

    r_link = subprocess.run(
        [
            "wsl",
            "-d",
            "Ubuntu",
            "--",
            "sh",
            "-c",
            f"ld -e __inicio_lusocodigo '{_caminho_wsl(app_o)}' '{_caminho_wsl(bib_o)}' -o '{_caminho_wsl(app_elf)}' && '{_caminho_wsl(app_elf)}'",
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert r_link.returncode == 42

    # 2. Verificar PT_GNU_STACK e heap mmap > 256 KiB em ELF64 nativo no WSL
    heap_luso = tmp_path / "heap_linux.luso"
    heap_luso.write_text(
        """
função principal devolve inteiro_64:
    ponteiro p = alocar_memória(300000)
    se p igual 0:
        devolver 1
    p[0] = 55
    libertar_memória(p)
    devolver 55
""",
        encoding="utf-8",
    )
    heap_elf = tmp_path / "heap_linux.elf"
    assert executar_cli(["compilar", str(heap_luso), "arquitetura", "x86_64", "formato", "executavel_linux", "saida", str(heap_elf)]) == 0
    r_elf = subprocess.run(
        [
            "wsl",
            "-d",
            "Ubuntu",
            "--",
            "sh",
            "-c",
            f"readelf -l '{_caminho_wsl(heap_elf)}' && '{_caminho_wsl(heap_elf)}'",
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert "GNU_STACK" in r_elf.stdout
    assert r_elf.returncode == 55


def test_elf_pt_gnu_stack_e_macho_assinatura_sha256(
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    res_x64 = montar_codigo_fonte("mover_valor 7, acumulador\nretornar\n", tabela_x86_64)
    elf = empacotar_elf64_executavel(res_x64)
    e_phnum = struct.unpack_from("<H", elf, 56)[0]
    assert e_phnum == 2
    p_type_2, p_flags_2 = struct.unpack_from("<II", elf, 64 + 56)
    assert p_type_2 == 0x6474E551  # PT_GNU_STACK
    assert p_flags_2 == 6           # PF_R | PF_W

    res_arm = montar_codigo_fonte("mover_valor 7, acumulador\nretornar\n", tabela_arm64)
    macho = empacotar_macho64_executavel(res_arm)
    ncmds = struct.unpack_from("<I", macho, 16)[0]
    assert ncmds == 12

    # Localizar LC_CODE_SIGNATURE (0x1D) e validar SHA-256 real do CodeDirectory
    pos = 32
    dataoff = datasize = 0
    cmds_vistos: list[int] = []
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", macho, pos)
        cmds_vistos.append(cmd)
        if cmd == 0x1D:
            dataoff, datasize = struct.unpack_from("<II", macho, pos + 8)
        pos += cmdsize
    assert {0x19, 0x0E, 0x0C, 0x32, 0x80000028, 0x1D, 0x02, 0x0B}.issubset(set(cmds_vistos))
    assert dataoff > 0 and datasize > 0 and dataoff % 16 == 0

    super_magic, _super_len, _cnt = struct.unpack_from(">III", macho, dataoff)
    assert super_magic == 0xFADE0CC0
    cd_off = dataoff + 20
    cd_magic, _cd_len, _ver, _flags, hash_off, ident_off, _nspec, n_slots, code_limit = struct.unpack_from(
        ">IIIIIIIII", macho, cd_off
    )
    assert cd_magic == 0xFADE0C02
    assert _ver == 0x00020400
    assert ident_off == 88
    (exec_seg_flags,) = struct.unpack_from(">Q", macho, cd_off + 80)
    assert exec_seg_flags == 0x1
    assert code_limit == dataoff
    esperado_hash0 = hashlib.sha256(macho[: min(4096, code_limit)]).digest()
    hash0_no_bin = macho[cd_off + hash_off : cd_off + hash_off + 32]
    assert hash0_no_bin == esperado_hash0
    assert n_slots >= 1
