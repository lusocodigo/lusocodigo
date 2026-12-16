"""Testes TDD byte-a-byte para a arquitetura ARM64 (AArch64) sem alterações no motor."""

from __future__ import annotations

import pytest

from lusocodigo.nucleo.representacao_intermedia import (
    DefinicaoEtiqueta,
    InstrucaoMontagem,
    ItemPrograma,
    OperandoEtiqueta,
    OperandoImediato,
    OperandoMemoriaBaseDeslocamento,
    OperandoMemoriaIndireta,
    OperandoRegisto,
)
from lusocodigo.nucleo.motor_binario import MotorBinario
from lusocodigo.nucleo.tabela import TabelaArquitetura


@pytest.mark.esquema
def test_tabela_arm64_carrega_com_extensoes_modulares(
    tabela_arm64: TabelaArquitetura,
) -> None:
    assert tabela_arm64.metadados.identificador == "arm64"
    assert tabela_arm64.metadados.largura_instrucao_modo == "fixa"
    assert len(tabela_arm64.registos_especificos) == 65
    assert len(tabela_arm64.instrucoes) == 57
    assert tabela_arm64.obter_nome_registo_especifico("ligação_retorno") == "registo_geral_30_64"
    assert tabela_arm64.extensoes_carregadas == (
        "arm64_enderecamento_indexado",
        "arm64_decimal_64",
        "arm64_bits",
        "arm64_sem_sinal",
    )


@pytest.mark.binario
@pytest.mark.parametrize(
    ("mnemonica", "operandos", "hex_esperado"),
    [
        ("mover_valor", (OperandoRegisto("acumulador"), OperandoImediato(42)), "400580D2"),
        ("mover_valor", (OperandoRegisto("contador"), OperandoImediato(10)), "410180D2"),
        ("mover_registo", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "E00301AA"),
        ("mover_registo", (OperandoRegisto("ponteiro_base"), OperandoRegisto("ponteiro_pilha")), "FD030091"),
        ("mover_registo", (OperandoRegisto("ponteiro_pilha"), OperandoRegisto("ponteiro_base")), "BF030091"),
        ("carregar_memória", (OperandoRegisto("acumulador"), OperandoMemoriaIndireta("contador")), "200040F9"),
        (
            "carregar_memória",
            (OperandoRegisto("acumulador"), OperandoMemoriaBaseDeslocamento("ponteiro_pilha", 16)),
            "E00B40F9",
        ),
        (
            "carregar_memória",
            (OperandoRegisto("contador"), OperandoMemoriaBaseDeslocamento("ponteiro_base", -8)),
            "A1835FF8",
        ),
        ("guardar_memória", (OperandoMemoriaIndireta("contador"), OperandoRegisto("acumulador")), "200000F9"),
        (
            "guardar_memória",
            (OperandoMemoriaBaseDeslocamento("ponteiro_pilha", 16), OperandoRegisto("acumulador")),
            "E00B00F9",
        ),
        (
            "guardar_memória",
            (OperandoMemoriaBaseDeslocamento("ponteiro_base", -8), OperandoRegisto("acumulador")),
            "A0831FF8",
        ),
        ("empilhar", (OperandoRegisto("ponteiro_base"),), "FD0F1FF8"),
        ("desempilhar", (OperandoRegisto("ponteiro_base"),), "FD0741F8"),
        ("somar", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "0000018B"),
        ("somar", (OperandoRegisto("ponteiro_pilha"), OperandoImediato(16)), "FF430091"),
        (
            "somar",
            (OperandoRegisto("acumulador"), OperandoRegisto("contador"), OperandoRegisto("dados")),
            "2000028B",
        ),
        ("subtrair", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "000001CB"),
        ("subtrair", (OperandoRegisto("ponteiro_pilha"), OperandoImediato(16)), "FF4300D1"),
        (
            "subtrair",
            (OperandoRegisto("acumulador"), OperandoRegisto("contador"), OperandoRegisto("dados")),
            "200002CB",
        ),
        ("incrementar", (OperandoRegisto("contador"),), "210400B1"),
        ("decrementar", (OperandoRegisto("contador"),), "210400F1"),
        ("e_lógico", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "0000018A"),
        ("ou_lógico", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "000001AA"),
        ("ou_exclusivo", (OperandoRegisto("acumulador"), OperandoRegisto("acumulador")), "000000CA"),
        ("comparar", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "1F0001EB"),
        ("comparar", (OperandoRegisto("contador"), OperandoImediato(0)), "3F0000F1"),
        ("retornar", (), "C0035FD6"),
        ("nenhuma_operação", (), "1F2003D5"),
        ("interromper", (), "000020D4"),
        ("interromper", (OperandoImediato(1),), "200020D4"),
        ("chamada_sistema", (), "010000D4"),
        ("chamada_sistema", (OperandoImediato(0x80),), "011000D4"),
        # Novas instruções Nível 2
        ("multiplicar", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "007C019B"),
        ("dividir", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "000CC19A"),
        ("resto_divisão", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "100CC19A0082019B"),
        ("negar", (OperandoRegisto("acumulador"),), "E00300CB"),
        ("chamar_endereço", (OperandoRegisto("acumulador"),), "00003FD6"),
        ("guardar_octeto", (OperandoMemoriaIndireta("contador"), OperandoRegisto("acumulador")), "20000039"),
    ],
)
def test_codificacao_exata_instrucoes_arm64(
    tabela_arm64: TabelaArquitetura,
    mnemonica: str,
    operandos: tuple[object, ...],
    hex_esperado: str,
) -> None:
    motor = MotorBinario(tabela_arm64)
    gerado = motor.codificar_instrucao(
        InstrucaoMontagem(mnemonica=mnemonica, operandos=operandos)  # type: ignore[arg-type]
    )
    assert gerado.hex().upper() == hex_esperado


@pytest.mark.binario
def test_saltos_e_chamada_relativos_pc_arm64(tabela_arm64: TabelaArquitetura) -> None:
    motor = MotorBinario(tabela_arm64)
    programa: list[ItemPrograma] = [
        DefinicaoEtiqueta("inicio"),
        InstrucaoMontagem("saltar_se_igual", (OperandoEtiqueta("fim"),)),         # +3 inst -> 0x54000060 -> 60000054
        InstrucaoMontagem("saltar_se_diferente", (OperandoEtiqueta("inicio"),)), # -1 inst -> 0x54FFFFE1 -> E1FFFF54
        InstrucaoMontagem("chamar_rotina", (OperandoEtiqueta("fim"),)),           # +1 inst -> 0x94000001 -> 01000094
        DefinicaoEtiqueta("fim"),
        InstrucaoMontagem("saltar", (OperandoEtiqueta("inicio"),)),              # -3 inst -> 0x17FFFFFD -> FDFFFF17
    ]
    res = motor.codificar_programa(programa)
    assert res.codigo.hex().upper() == (
        "60000054"
        "E1FFFF54"
        "01000094"
        "FDFFFF17"
    )


@pytest.mark.binario
def test_saltos_relacionais_arm64(tabela_arm64: TabelaArquitetura) -> None:
    motor = MotorBinario(tabela_arm64)
    programa: list[ItemPrograma] = [
        DefinicaoEtiqueta("alvo"),
        InstrucaoMontagem("saltar_se_menor", (OperandoEtiqueta("alvo"),)),          # 0 -> 0x5400000B -> 0B000054
        InstrucaoMontagem("saltar_se_menor_ou_igual", (OperandoEtiqueta("alvo"),)), # -1 -> 0x54FFFFED -> EDFFFF54
        InstrucaoMontagem("saltar_se_maior", (OperandoEtiqueta("alvo"),)),          # -2 -> 0x54FFFFCC -> CCFFFF54
        InstrucaoMontagem("saltar_se_maior_ou_igual", (OperandoEtiqueta("alvo"),)), # -3 -> 0x54FFFFAA -> AAFFFF54
    ]
    res = motor.codificar_programa(programa)
    assert res.codigo.hex().upper() == (
        "0B000054"
        "EDFFFF54"
        "CCFFFF54"
        "AAFFFF54"
    )
