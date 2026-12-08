"""Testes TDD byte-a-byte para a arquitetura ARM64 (AArch64) sem alterações no motor."""

from __future__ import annotations

import pytest

from nucleo.modelo_ir import (
    DefinicaoEtiqueta,
    InstrucaoMontagem,
    OperandoEtiqueta,
    OperandoImediato,
    OperandoMemoriaBaseDeslocamento,
    OperandoMemoriaIndireta,
    OperandoRegisto,
)
from nucleo.motor_binario import MotorBinario
from nucleo.tabela import TabelaArquitetura


@pytest.mark.esquema
def test_tabela_arm64_carrega_com_extensoes_modulares(
    tabela_arm64: TabelaArquitetura,
) -> None:
    assert tabela_arm64.metadados.identificador == "arm64"
    assert tabela_arm64.metadados.largura_instrucao_modo == "fixa"
    assert len(tabela_arm64.registos_especificos) == 65
    assert len(tabela_arm64.instrucoes) == 57
    assert tabela_arm64.obter_nome_registo_especifico("LIGAÇÃO_RETORNO") == "REGISTO_X30_64"
    assert tabela_arm64.extensoes_carregadas == (
        "arm64_enderecamento_indexado",
        "arm64_decimal_fp64",
        "arm64_bits",
        "arm64_sem_sinal",
    )


@pytest.mark.binario
@pytest.mark.parametrize(
    ("mnemonica", "operandos", "hex_esperado"),
    [
        ("MOVER_VALOR", (OperandoRegisto("ACUMULADOR"), OperandoImediato(42)), "400580D2"),
        ("MOVER_VALOR", (OperandoRegisto("CONTADOR"), OperandoImediato(10)), "410180D2"),
        ("MOVER_REGISTO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "E00301AA"),
        ("MOVER_REGISTO", (OperandoRegisto("PONTEIRO_BASE"), OperandoRegisto("PONTEIRO_PILHA")), "FD030091"),
        ("MOVER_REGISTO", (OperandoRegisto("PONTEIRO_PILHA"), OperandoRegisto("PONTEIRO_BASE")), "BF030091"),
        ("CARREGAR_MEMÓRIA", (OperandoRegisto("ACUMULADOR"), OperandoMemoriaIndireta("CONTADOR")), "200040F9"),
        (
            "CARREGAR_MEMÓRIA",
            (OperandoRegisto("ACUMULADOR"), OperandoMemoriaBaseDeslocamento("PONTEIRO_PILHA", 16)),
            "E00B40F9",
        ),
        (
            "CARREGAR_MEMÓRIA",
            (OperandoRegisto("CONTADOR"), OperandoMemoriaBaseDeslocamento("PONTEIRO_BASE", -8)),
            "A1835FF8",
        ),
        ("GUARDAR_MEMÓRIA", (OperandoMemoriaIndireta("CONTADOR"), OperandoRegisto("ACUMULADOR")), "200000F9"),
        (
            "GUARDAR_MEMÓRIA",
            (OperandoMemoriaBaseDeslocamento("PONTEIRO_PILHA", 16), OperandoRegisto("ACUMULADOR")),
            "E00B00F9",
        ),
        (
            "GUARDAR_MEMÓRIA",
            (OperandoMemoriaBaseDeslocamento("PONTEIRO_BASE", -8), OperandoRegisto("ACUMULADOR")),
            "A0831FF8",
        ),
        ("EMPILHAR", (OperandoRegisto("PONTEIRO_BASE"),), "FD0F1FF8"),
        ("DESEMPILHAR", (OperandoRegisto("PONTEIRO_BASE"),), "FD0741F8"),
        ("SOMAR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "0000018B"),
        ("SOMAR", (OperandoRegisto("PONTEIRO_PILHA"), OperandoImediato(16)), "FF430091"),
        (
            "SOMAR",
            (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR"), OperandoRegisto("DADOS")),
            "2000028B",
        ),
        ("SUBTRAIR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "000001CB"),
        ("SUBTRAIR", (OperandoRegisto("PONTEIRO_PILHA"), OperandoImediato(16)), "FF4300D1"),
        (
            "SUBTRAIR",
            (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR"), OperandoRegisto("DADOS")),
            "200002CB",
        ),
        ("INCREMENTAR", (OperandoRegisto("CONTADOR"),), "210400B1"),
        ("DECREMENTAR", (OperandoRegisto("CONTADOR"),), "210400F1"),
        ("E_LÓGICO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "0000018A"),
        ("OU_LÓGICO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "000001AA"),
        ("OU_EXCLUSIVO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("ACUMULADOR")), "000000CA"),
        ("COMPARAR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "1F0001EB"),
        ("COMPARAR", (OperandoRegisto("CONTADOR"), OperandoImediato(0)), "3F0000F1"),
        ("RETORNAR", (), "C0035FD6"),
        ("NENHUMA_OPERAÇÃO", (), "1F2003D5"),
        ("INTERROMPER", (), "000020D4"),
        ("INTERROMPER", (OperandoImediato(1),), "200020D4"),
        ("CHAMADA_SISTEMA", (), "010000D4"),
        ("CHAMADA_SISTEMA", (OperandoImediato(0x80),), "011000D4"),
        # Novas instruções Nível 2
        ("MULTIPLICAR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "007C019B"),
        ("DIVIDIR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "000CC19A"),
        ("RESTO_DIVISÃO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "100CC19A0082019B"),
        ("NEGAR", (OperandoRegisto("ACUMULADOR"),), "E00300CB"),
        ("CHAMAR_ENDEREÇO", (OperandoRegisto("ACUMULADOR"),), "00003FD6"),
        ("GUARDAR_BYTE", (OperandoMemoriaIndireta("CONTADOR"), OperandoRegisto("ACUMULADOR")), "20000039"),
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
    programa = [
        DefinicaoEtiqueta("inicio"),
        InstrucaoMontagem("SALTAR_SE_IGUAL", (OperandoEtiqueta("fim"),)),         # +3 inst -> 0x54000060 -> 60000054
        InstrucaoMontagem("SALTAR_SE_DIFERENTE", (OperandoEtiqueta("inicio"),)), # -1 inst -> 0x54FFFFE1 -> E1FFFF54
        InstrucaoMontagem("CHAMAR_ROTINA", (OperandoEtiqueta("fim"),)),           # +1 inst -> 0x94000001 -> 01000094
        DefinicaoEtiqueta("fim"),
        InstrucaoMontagem("SALTAR", (OperandoEtiqueta("inicio"),)),              # -3 inst -> 0x17FFFFFD -> FDFFFF17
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
    programa = [
        DefinicaoEtiqueta("alvo"),
        InstrucaoMontagem("SALTAR_SE_MENOR", (OperandoEtiqueta("alvo"),)),          # 0 -> 0x5400000B -> 0B000054
        InstrucaoMontagem("SALTAR_SE_MENOR_OU_IGUAL", (OperandoEtiqueta("alvo"),)), # -1 -> 0x54FFFFED -> EDFFFF54
        InstrucaoMontagem("SALTAR_SE_MAIOR", (OperandoEtiqueta("alvo"),)),          # -2 -> 0x54FFFFCC -> CCFFFF54
        InstrucaoMontagem("SALTAR_SE_MAIOR_OU_IGUAL", (OperandoEtiqueta("alvo"),)), # -3 -> 0x54FFFFAA -> AAFFFF54
    ]
    res = motor.codificar_programa(programa)
    assert res.codigo.hex().upper() == (
        "0B000054"
        "EDFFFF54"
        "CCFFFF54"
        "AAFFFF54"
    )
