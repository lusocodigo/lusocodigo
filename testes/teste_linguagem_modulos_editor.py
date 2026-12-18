"""Testes P1 (Onda A): novos construtos N2/N3, >4 parâmetros, >32 locais, módulos, stdlib e LSP."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from lusocodigo.empacotadores.executavel_windows import gravar_pe_executavel
from lusocodigo.ferramentas.dicionario_ortografico import VocabularioLusoCodigo
from lusocodigo.ferramentas.servidor_editor import ServidorLSP
from lusocodigo.nucleo.erros import ErroLusoCodigo, ErroTipo
from lusocodigo.nucleo.modulos import resolver_importacoes
from lusocodigo.nucleo.montador import montar_codigo_fonte
from lusocodigo.nucleo.nivel2 import compilar_ficheiro_nivel2, compilar_nivel2
from lusocodigo.nucleo.nivel3 import compilar_ficheiro_nivel3, compilar_nivel3
from lusocodigo.nucleo.perfis import extrair_diretivas_cabecalho
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario
from lusocodigo.nucleo.tabela import TabelaArquitetura


def _executar_pe(
    tmp_path: Path,
    nome: str,
    resultado: ResultadoBinario,
    entrada: str | None = None,
) -> subprocess.CompletedProcess[str] | None:
    caminho = tmp_path / nome
    gravar_pe_executavel(resultado, caminho, ponto_entrada_simbolo="__inicio_lusocodigo")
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


def test_p1_senao_se_quebrar_continuar_booleano_e_bits_n2_execucao_pe(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    codigo = """
função classificar(inteiro_64 n) devolve inteiro_64:
    se n menor_que 0:
        devolver 10
    se_não_se n igual 0:
        devolver 20
    se_não_se n menor_que 5:
        devolver 30
    se_não:
        devolver 40

função principal devolve inteiro_64:
    booleano ativo = verdadeiro
    booleano desligado = falso
    inteiro_64 soma = 0
    para_cada inteiro_64 i de 1 até 10:
        se i igual 3:
            continuar
        se i igual 6:
            quebrar
        soma = soma + i
    ; soma = 1 + 2 + 4 + 5 = 12
    inteiro_64 bits = ((5 e_bit 3) ou_bit (8 ou_exclusivo_bit 1)) deslocar_esquerda 1
    ; (1 ou_bit 9) deslocar_esquerda 1 = 9 deslocar_esquerda 1 = 18
    inteiro_64 inv = (inverter_bits 0) e_bit 3
    ; inv = 3
    inteiro_64 desl_dir = 32 deslocar_direita 2
    ; desl_dir = 8
    se ativo e não desligado:
        devolver soma + bits + inv + desl_dir + classificar(2)
    devolver 0
"""
    # 12 + 18 + 3 + 8 + 30 = 71
    res_arm = compilar_nivel2(codigo, tabela_arm64)
    assert len(res_arm.codigo) > 0

    res_x64 = compilar_nivel2(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "p1_construtos.exe", res_x64)
    if proc is not None:
        assert proc.returncode == 71


def test_p1_mais_de_4_parametros_e_mais_de_32_locais_pe_e_arm64(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
    tabela_arm64: TabelaArquitetura,
) -> None:
    linhas_vars = "\n".join(f"    inteiro_64 v{i} = {i}" for i in range(1, 39))
    soma_vars = " + ".join(f"v{i}" for i in range(1, 39))
    codigo = f"""
função somar_seis(inteiro_64 a, inteiro_64 b, inteiro_64 c, inteiro_64 d, inteiro_64 p5, inteiro_64 f) devolve inteiro_64:
    devolver a + b + c + d + p5 + f

função muitas_locais devolve inteiro_64:
{linhas_vars}
    devolver {soma_vars}

função principal devolve inteiro_64:
    inteiro_64 s6 = somar_seis(1, 2, 3, 4, 5, 6)
    ; s6 = 21
    inteiro_64 ml = muitas_locais()
    ; 1..38 -> 38*39/2 = 741
    devolver (ml - 700) + s6
"""
    # (741 - 700) + 21 = 62
    res_arm = compilar_nivel2(codigo, tabela_arm64)
    assert len(res_arm.codigo) > 0

    res_x64 = compilar_nivel2(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "p1_params_locais.exe", res_x64)
    if proc is not None:
        assert proc.returncode == 62


def test_p1_analise_retorno_definitivo_rejeita_funcao_sem_devolver(
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
função incompleta(inteiro_64 x) devolve inteiro_64:
    se x maior_que 0:
        devolver 1

função principal devolve inteiro_64:
    devolver incompleta(5)
"""
    with pytest.raises(ErroTipo, match="devolver"):
        compilar_nivel2(codigo, tabela_x86_64)

    with pytest.raises(ErroTipo, match="devolver"):
        compilar_nivel3(codigo, tabela_x86_64)


def test_p1_quebrar_fora_de_ciclo_rejeitado(tabela_x86_64: TabelaArquitetura) -> None:
    codigo = """
função principal devolve inteiro_64:
    quebrar
    devolver 0
"""
    with pytest.raises(ErroTipo, match="quebrar"):
        compilar_nivel2(codigo, tabela_x86_64)


def test_p1_modulos_importar_e_ciclo(tmp_path: Path, tabela_x86_64: TabelaArquitetura) -> None:
    mod_math = tmp_path / "matematica.luso"
    mod_math.write_text(
        """
função triplicar(inteiro_64 x) devolve inteiro_64:
    devolver x * 3
""",
        encoding="utf-8",
    )
    principal = tmp_path / "principal.luso"
    principal.write_text(
        """
importar "matematica.luso"

função principal devolve inteiro_64:
    escrever_linha("Módulo OK")
    devolver triplicar(14)
""",
        encoding="utf-8",
    )
    res = compilar_ficheiro_nivel3(principal, tabela_x86_64)
    proc = _executar_pe(tmp_path, "p1_modulos.exe", res)
    if proc is not None:
        assert proc.returncode == 42
        assert "Módulo OK" in proc.stdout

    # Teste de ciclo
    a = tmp_path / "a.luso"
    b = tmp_path / "b.luso"
    a.write_text('importar "b.luso"\nfunção fa devolve inteiro_64:\n    devolver 1\n', encoding="utf-8")
    b.write_text('importar "a.luso"\nfunção fb devolve inteiro_64:\n    devolver 2\n', encoding="utf-8")
    with pytest.raises(ErroLusoCodigo, match="Ciclo"):
        resolver_importacoes(a.read_text(encoding="utf-8"), diretorio_base=tmp_path)


def test_p1_n3_conversoes_texto_ler_linha_quebrar_continuar_pe(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
função principal devolve inteiro_64:
    texto nome = ler_linha()
    texto t_int = inteiro_para_texto(-42)
    texto t_dec = decimal_para_texto(3.14)
    escrever_linha(nome + ":" + t_int + ":" + t_dec)
    lista nums = [10, 20, 30, 40]
    inteiro_64 total = 0
    para_cada inteiro_64 v em nums:
        se v igual 20:
            continuar
        se v igual 40:
            quebrar
        total = total + v
    ; total = 10 + 30 = 40
    devolver total
"""
    res = compilar_nivel3(codigo, tabela_x86_64)
    proc = _executar_pe(tmp_path, "p1_n3_io.exe", res, entrada="Lusitania\n")
    if proc is not None:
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
    saltar etiqueta_inexistente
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
estrutura Ponto:
    inteiro_64 x
    inteiro_64 y

função somar_pontos(Ponto p) devolve inteiro_64:
    devolver p.x + p.y

função principal devolve inteiro_64:
    Ponto q = Ponto(3, 4)
    devolver somar_pontos(q)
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


@pytest.mark.parametrize(
    ("trecho", "sugestao_esperada"),
    [
        ("FUNÇÃO principal() -> inteiro_64:\n    devolver 0\n", "função"),
        ("MOVER_VALOR acumulador, 1\n", "mover_valor"),
        ("ORIGEM 0x100\n", "origem"),
        ("BYTES 0x41\n", "octetos"),
        ('importar "std/texto"\n', "padrão/"),
        (".globl inicio\ninicio:\n    retornar\n", ".global"),
        ("CIFRAR_AES_128 registo_vetor_0_128, registo_vetor_1_128\n", "cifrar_bloco_128"),
    ],
)
def test_rejeicao_e_sugestao_maiusculas_e_ingles_dicionario_e_compilador(
    trecho: str,
    sugestao_esperada: str,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    vocab = VocabularioLusoCodigo()
    diags = vocab.encontrar_erros_acentuacao(trecho)
    assert any(d.sugestao == sugestao_esperada for d in diags)

    if trecho.startswith("FUNÇÃO"):
        with pytest.raises(ErroLusoCodigo):
            compilar_nivel2(trecho, tabela_x86_64)
    elif trecho.startswith("importar"):
        with pytest.raises(ErroLusoCodigo):
            resolver_importacoes(trecho)
    elif trecho.startswith(".globl"):
        with pytest.raises(ErroLusoCodigo):
            extrair_diretivas_cabecalho(trecho)
    else:
        with pytest.raises(ErroLusoCodigo) as info_comp:
            montar_codigo_fonte(trecho, tabela_x86_64)
        if trecho.startswith("MOVER_VALOR"):
            assert "mover_valor" in str(info_comp.value)


def test_importar_bloqueia_caminhos_absolutos_e_travessia_diretorios(tmp_path: Path) -> None:
    pasta_fora = tmp_path / "fora"
    pasta_fora.mkdir()
    alvo_fora = pasta_fora / "segredo.luso"
    alvo_fora.write_text("função segredo devolve inteiro_64:\n    devolver 99\n", encoding="utf-8")

    pasta_proj = tmp_path / "projeto"
    pasta_proj.mkdir()

    with pytest.raises(ErroLusoCodigo, match="Caminho absoluto não permitido"):
        resolver_importacoes(f'importar "{alvo_fora.as_posix()}"\n', diretorio_base=pasta_proj)

    with pytest.raises(ErroLusoCodigo, match="fora do diretório do projeto"):
        resolver_importacoes('importar "../fora/segredo.luso"\n', diretorio_base=pasta_proj)

    with pytest.raises(ErroLusoCodigo, match="fora do diretório do projeto"):
        resolver_importacoes('importar "padrão/../../fora/segredo.luso"\n', diretorio_base=pasta_proj)
