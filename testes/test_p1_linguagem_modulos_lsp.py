"""Testes P1 (Onda A): novos construtos N2/N3, >4 parâmetros, >32 locais, módulos, stdlib e LSP."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from empacotadores.pe import gravar_pe_executavel
from ferramentas.lsp_servidor import ServidorLSP
from nucleo.erros import ErroLusoCodigo, ErroTipo
from nucleo.modulos import resolver_importacoes
from nucleo.nivel2 import compilar_ficheiro_nivel2, compilar_nivel2
from nucleo.nivel3 import compilar_ficheiro_nivel3, compilar_nivel3
from nucleo.tabela import TabelaArquitetura


def _executar_pe(tmp_path: Path, nome: str, resultado, entrada: str | None = None) -> subprocess.CompletedProcess[str]:
    caminho = tmp_path / nome
    gravar_pe_executavel(resultado, caminho, ponto_entrada_simbolo="__inicio_lusocodigo")
    return subprocess.run(
        [str(caminho)],
        input=entrada,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
    )


def test_p1_senao_se_quebrar_continuar_booleano_e_bits_n2_execucao_pe(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
FUNÇÃO classificar(INTEIRO_64 n) -> INTEIRO_64:
    SE n < 0:
        DEVOLVER 10
    SE_NÃO_SE n == 0:
        DEVOLVER 20
    SE_NÃO_SE n < 5:
        DEVOLVER 30
    SE_NÃO:
        DEVOLVER 40

FUNÇÃO principal() -> INTEIRO_64:
    BOOLEANO ativo = VERDADEIRO
    BOOLEANO desligado = FALSO
    INTEIRO_64 soma = 0
    PARA_CADA INTEIRO_64 i EM 1..10:
        SE i == 3:
            CONTINUAR
        SE i == 6:
            QUEBRAR
        soma = soma + i
    // soma = 1 + 2 + 4 + 5 = 12
    INTEIRO_64 bits = ((5 & 3) | (8 ^ 1)) << 1
    // (1 | 9) << 1 = 9 << 1 = 18
    INTEIRO_64 inv = (~0) & 3
    // inv = 3
    INTEIRO_64 desl_dir = 32 >> 2
    // desl_dir = 8
    SE ativo E NÃO desligado:
        DEVOLVER soma + bits + inv + desl_dir + classificar(2)
    DEVOLVER 0
"""
    # 12 + 18 + 3 + 8 + 30 = 71
    res_arm = compilar_nivel2(codigo, tabela_arm64)
    assert len(res_arm.codigo) > 0

    res_x64 = compilar_nivel2(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "p1_construtos.exe", res_x64)
    assert proc.returncode == 71


def test_p1_mais_de_4_parametros_e_mais_de_32_locais_pe_e_arm64(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    linhas_vars = "\n".join(f"    INTEIRO_64 v{i} = {i}" for i in range(1, 39))
    soma_vars = " + ".join(f"v{i}" for i in range(1, 39))
    codigo = f"""
FUNÇÃO somar_seis(INTEIRO_64 a, INTEIRO_64 b, INTEIRO_64 c, INTEIRO_64 d, INTEIRO_64 e, INTEIRO_64 f) -> INTEIRO_64:
    DEVOLVER a + b + c + d + e + f

FUNÇÃO muitas_locais() -> INTEIRO_64:
{linhas_vars}
    DEVOLVER {soma_vars}

FUNÇÃO principal() -> INTEIRO_64:
    INTEIRO_64 s6 = somar_seis(1, 2, 3, 4, 5, 6)
    // s6 = 21
    INTEIRO_64 ml = muitas_locais()
    // 1..38 -> 38*39/2 = 741
    DEVOLVER (ml - 700) + s6
"""
    # (741 - 700) + 21 = 62
    res_arm = compilar_nivel2(codigo, tabela_arm64)
    assert len(res_arm.codigo) > 0

    res_x64 = compilar_nivel2(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "p1_params_locais.exe", res_x64)
    assert proc.returncode == 62


def test_p1_analise_retorno_definitivo_rejeita_funcao_sem_devolver(
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
FUNÇÃO incompleta(INTEIRO_64 x) -> INTEIRO_64:
    SE x > 0:
        DEVOLVER 1

FUNÇÃO principal() -> INTEIRO_64:
    DEVOLVER incompleta(5)
"""
    with pytest.raises(ErroTipo, match="DEVOLVER"):
        compilar_nivel2(codigo, tabela_x86_64)

    with pytest.raises(ErroTipo, match="DEVOLVER"):
        compilar_nivel3(codigo, tabela_x86_64)


def test_p1_quebrar_fora_de_ciclo_rejeitado(tabela_x86_64: TabelaArquitetura) -> None:
    codigo = """
FUNÇÃO principal() -> INTEIRO_64:
    QUEBRAR
    DEVOLVER 0
"""
    with pytest.raises(ErroTipo, match="QUEBRAR"):
        compilar_nivel2(codigo, tabela_x86_64)


def test_p1_modulos_importar_e_ciclo(tmp_path: Path, tabela_x86_64: TabelaArquitetura) -> None:
    mod_math = tmp_path / "matematica.luso"
    mod_math.write_text(
        """
FUNÇÃO triplicar(INTEIRO_64 x) -> INTEIRO_64:
    DEVOLVER x * 3
""",
        encoding="utf-8",
    )
    principal = tmp_path / "principal.luso"
    principal.write_text(
        """
IMPORTAR "matematica.luso"

FUNÇÃO principal() -> INTEIRO_64:
    escrever_linha("Módulo OK")
    DEVOLVER triplicar(14)
""",
        encoding="utf-8",
    )
    res = compilar_ficheiro_nivel3(principal, tabela_x86_64)
    proc = _executar_pe(tmp_path, "p1_modulos.exe", res)
    assert proc.returncode == 42
    assert "Módulo OK" in proc.stdout

    # Teste de ciclo
    a = tmp_path / "a.luso"
    b = tmp_path / "b.luso"
    a.write_text('IMPORTAR "b.luso"\nFUNÇÃO fa() -> INTEIRO_64:\n    DEVOLVER 1\n', encoding="utf-8")
    b.write_text('IMPORTAR "a.luso"\nFUNÇÃO fb() -> INTEIRO_64:\n    DEVOLVER 2\n', encoding="utf-8")
    with pytest.raises(ErroLusoCodigo, match="Ciclo"):
        resolver_importacoes(a.read_text(encoding="utf-8"), diretorio_base=tmp_path)


def test_p1_n3_conversoes_texto_ler_linha_quebrar_continuar_pe(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
FUNÇÃO principal() -> INTEIRO_64:
    TEXTO nome = ler_linha()
    TEXTO t_int = inteiro_para_texto(-42)
    TEXTO t_dec = decimal_para_texto(3.14)
    escrever_linha(nome + ":" + t_int + ":" + t_dec)
    LISTA nums = [10, 20, 30, 40]
    INTEIRO_64 total = 0
    PARA_CADA INTEIRO_64 v EM nums:
        SE v == 20:
            CONTINUAR
        SE v == 40:
            QUEBRAR
        total = total + v
    // total = 10 + 30 = 40
    DEVOLVER total
"""
    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "p1_n3_io.exe", res, entrada="Lusitania\n")
    assert proc.returncode == 40
    assert proc.stdout.strip() == "Lusitania:-42:3.14"


def test_p1_lsp_evoluido_simbolos_definicao_e_diagnostico_motor() -> None:
    servidor = ServidorLSP(arquitetura_alvo="arm64")
    resp_init = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"initializationOptions": {"arquitetura_alvo": "x86_64"}},
        }
    )
    caps = resp_init[0]["result"]["capabilities"]
    assert caps["documentSymbolProvider"] is True
    assert caps["definitionProvider"] is True
    assert servidor.arquitetura_alvo == "x86_64"

    uri = "file:///c:/tmp/teste_lsp.luso"
    codigo_n1_erro = """
inicio:
    SALTAR etiqueta_inexistente
"""
    pub = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {"textDocument": {"uri": uri, "text": codigo_n1_erro}},
        }
    )
    diags = pub[0]["params"]["diagnostics"]
    assert any("etiqueta_inexistente" in d["message"] for d in diags)

    codigo_n3 = """
ESTRUTURA Ponto:
    INTEIRO_64 x
    INTEIRO_64 y

FUNÇÃO somar_pontos(Ponto p) -> INTEIRO_64:
    DEVOLVER p.x + p.y

FUNÇÃO principal() -> INTEIRO_64:
    Ponto q = Ponto(3, 4)
    DEVOLVER somar_pontos(q)
"""
    servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "method": "textDocument/didChange",
            "params": {
                "textDocument": {"uri": uri},
                "contentChanges": [{"text": codigo_n3}],
            },
        }
    )

    syms = servidor.processar_mensagem(
        {"jsonrpc": "2.0", "id": 2, "method": "textDocument/documentSymbol", "params": {"textDocument": {"uri": uri}}}
    )[0]["result"]
    nomes = [s["name"] for s in syms]
    assert nomes == ["Ponto", "somar_pontos", "principal"]

    defn = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "textDocument/definition",
            "params": {"textDocument": {"uri": uri}, "position": {"line": 10, "character": 16}},
        }
    )[0]["result"]
    assert defn is not None
    assert defn["range"]["start"]["line"] == 5

    comp = servidor.processar_mensagem(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "textDocument/completion",
            "params": {"textDocument": {"uri": uri}, "position": {"line": 10, "character": 18}},
        }
    )[0]["result"]
    assert any(item["label"] == "somar_pontos" for item in comp)
