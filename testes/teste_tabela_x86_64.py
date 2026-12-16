"""Testes de integridade da tabela externa x86_64.json e do carregador."""

from __future__ import annotations

import pytest

from lusocodigo.nucleo.erros import ErroCodificacao, ErroTabelaArquitetura
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_dados


@pytest.mark.esquema
def test_tabela_x86_64_carrega_com_extensoes_modulares(
    tabela_x86_64: TabelaArquitetura,
) -> None:
    assert tabela_x86_64.metadados.identificador == "x86_64"
    assert tabela_x86_64.metadados.largura_palavra_bits == 64
    assert tabela_x86_64.ordem_bytes.dados == "little_endian"
    assert len(tabela_x86_64.registos_especificos) == 80
    assert len(tabela_x86_64.instrucoes) == 61
    assert tabela_x86_64.extensoes_carregadas == (
        "x86_64_enderecamento_indexado",
        "x86_64_sub_larguras",
        "x86_64_decimal_64",
        "x86_64_bits",
        "x86_64_sem_sinal",
    )


@pytest.mark.esquema
def test_mapeamento_registos_universais_x86_64(
    tabela_x86_64: TabelaArquitetura,
) -> None:
    assert tabela_x86_64.obter_nome_registo_especifico("acumulador") == "registo_acumulador_64"
    assert tabela_x86_64.obter_nome_registo_especifico("ponteiro_pilha") == "registo_ponteiro_pilha_64"
    assert tabela_x86_64.obter_nome_registo_especifico("ponteiro_base") == "registo_ponteiro_base_64"
    assert tabela_x86_64.resolver_registo("argumento_3").codigo_hardware == 8
    with pytest.raises(ErroCodificacao):
        tabela_x86_64.obter_nome_registo_especifico("ligação_retorno")


@pytest.mark.esquema
def test_tabela_malformada_rejeitada() -> None:
    with pytest.raises(ErroTabelaArquitetura):
        carregar_tabela_dados({"versao_esquema": "1.0.0"})
