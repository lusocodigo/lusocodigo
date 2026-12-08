"""Testes do analisador léxico estrito e do montador LusoCódigo (.luso)."""

from __future__ import annotations

from pathlib import Path

import pytest

from nucleo.erros import ErroCodificacao, ErroLexico, ErroLusoCodigo, ErroSintatico
from nucleo.lexico import TipoToken, analisar_lexico
from nucleo.montador import montar_codigo_fonte, montar_ficheiro
from nucleo.tabela import TabelaArquitetura


def test_lexico_suporta_comentarios_e_literais_variados() -> None:
    fonte = (
        "; Comentário com ponto e vírgula\n"
        "// Comentário com barra dupla\n"
        "mover_valor acumulador, 0x2A\n"
        "somar acumulador, 0b0001_0010\n"
    )
    tokens = analisar_lexico(fonte)
    identificadores = [t.texto for t in tokens if t.tipo == TipoToken.IDENTIFICADOR]
    inteiros = [t.texto for t in tokens if t.tipo == TipoToken.INTEIRO]
    assert identificadores == ["mover_valor", "acumulador", "somar", "acumulador"]
    assert inteiros == ["0x2A", "0b0001_0010"]


def test_lexico_rejeita_caractere_invalido_com_linha_e_coluna() -> None:
    with pytest.raises(ErroLexico) as info:
        analisar_lexico("mover_valor acumulador, @42\n")
    assert info.value.linha == 1
    assert info.value.coluna == 25


@pytest.mark.parametrize(
    ("codigo_errado", "sugestao_esperada"),
    [
        ("nenhuma_operacao\n", "nenhuma_operação"),
        ("e_logico acumulador, 1\n", "e_lógico"),
        ("carregar_memoria acumulador, [contador]\n", "carregar_memória"),
        ("mover_registo acumulador, indice_origem\n", "índice_origem"),
    ],
)
def test_rigor_ortografico_estrito_rejeita_palavras_sem_acento(
    tabela_x86_64: TabelaArquitetura,
    codigo_errado: str,
    sugestao_esperada: str,
) -> None:
    with pytest.raises(ErroCodificacao) as info:
        montar_codigo_fonte(codigo_errado, tabela_x86_64)
    assert "rigor ortográfico" in str(info.value)
    assert sugestao_esperada in str(info.value)


def test_montador_ficheiro_exige_extensao_luso(
    tmp_path: Path,
    tabela_x86_64: TabelaArquitetura,
) -> None:
    ficheiro_invalido = tmp_path / "teste.asm"
    ficheiro_invalido.write_text("retornar\n", encoding="utf-8")
    with pytest.raises(ErroLusoCodigo, match=r"\.luso"):
        montar_ficheiro(ficheiro_invalido, tabela_x86_64)

    ficheiro_luso = tmp_path / "teste.luso"
    ficheiro_luso.write_text("mover_valor acumulador, 7\nretornar\n", encoding="utf-8")
    resultado = montar_ficheiro(ficheiro_luso, tabela_x86_64)
    assert resultado.codigo.hex().upper() == "48C7C007000000C3"


def test_montador_programa_completo_ciclo_bytes_exatos(
    tabela_x86_64: TabelaArquitetura,
) -> None:
    codigo = """
    ; Soma 1 + 2 + 3
    inicio:
        mover_valor acumulador, 0
        mover_valor contador, 3
    ciclo:
        somar acumulador, contador
        decrementar contador
        comparar contador, 0
        saltar_se_diferente ciclo
        retornar
    """
    res = montar_codigo_fonte(codigo, tabela_x86_64)
    assert res.simbolos == {"inicio": 0, "ciclo": 14}
    assert res.codigo.hex().upper() == (
        "48C7C000000000"  # mover_valor RAX, 0 (7 bytes)
        "48C7C103000000"  # mover_valor RCX, 3 (7 bytes)
        "4801C8"          # somar RAX, RCX (3 bytes)
        "48FFC9"          # decrementar RCX (3 bytes)
        "4883F900"        # comparar RCX, 0 (4 bytes)
        "0F85F0FFFFFF"    # saltar_se_diferente ciclo (-16 = 0xFFFFFFF0) (6 bytes)
        "C3"              # retornar (1 byte)
    )


def test_montador_erro_sintatico_memoria_malformada(
    tabela_x86_64: TabelaArquitetura,
) -> None:
    with pytest.raises(ErroSintatico):
        montar_codigo_fonte("carregar_memória acumulador, [contador + 8\n", tabela_x86_64)


def test_montador_suporta_parenteses_nivel1(tabela_x86_64: TabelaArquitetura) -> None:
    com_parenteses = """
    inicio:
        mover_valor(acumulador, 42)
        carregar_memória(contador, [ponteiro_base - 8])
        somar(acumulador, contador)
        retornar()
    """
    sem_parenteses = """
    inicio:
        mover_valor acumulador, 42
        carregar_memória contador, [ponteiro_base - 8]
        somar acumulador, contador
        retornar
    """
    res_com = montar_codigo_fonte(com_parenteses, tabela_x86_64)
    res_sem = montar_codigo_fonte(sem_parenteses, tabela_x86_64)
    assert res_com.codigo == res_sem.codigo

    with pytest.raises(ErroSintatico, match=r"\)"):
        montar_codigo_fonte("mover_valor(acumulador, 42\n", tabela_x86_64)
