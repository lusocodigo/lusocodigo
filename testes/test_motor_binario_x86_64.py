"""Testes TDD byte-a-byte para o motor binário Nível 0 (x86-64 e RISC/MCU sintético)."""

from __future__ import annotations

import pytest

from nucleo.erros import ErroCodificacao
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
from nucleo.tabela import TabelaArquitetura, carregar_tabela_dados


@pytest.mark.binario
@pytest.mark.parametrize(
    ("mnemonica", "operandos", "hex_esperado"),
    [
        # MOVER_VALOR
        ("MOVER_VALOR", (OperandoRegisto("ACUMULADOR"), OperandoImediato(42)), "48C7C02A000000"),
        ("MOVER_VALOR", (OperandoRegisto("REGISTO_R10_64"), OperandoImediato(-1)), "49C7C2FFFFFFFF"),
        (
            "MOVER_VALOR",
            (OperandoRegisto("ACUMULADOR"), OperandoImediato(0x1122334455667788)),
            "48B88877665544332211",
        ),
        (
            "MOVER_VALOR",
            (OperandoRegisto("REGISTO_R12_64"), OperandoImediato(-3000000000)),
            "49BC00A22F4DFFFFFFFF",
        ),
        # MOVER_REGISTO
        ("MOVER_REGISTO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "4889C8"),
        ("MOVER_REGISTO", (OperandoRegisto("REGISTO_R8_64"), OperandoRegisto("REGISTO_R15_64")), "4D89F8"),
        # EMPILHAR / DESEMPILHAR (com e sem REX)
        ("EMPILHAR", (OperandoRegisto("PONTEIRO_BASE"),), "55"),
        ("EMPILHAR", (OperandoRegisto("REGISTO_R12_64"),), "4154"),
        ("DESEMPILHAR", (OperandoRegisto("PONTEIRO_BASE"),), "5D"),
        ("DESEMPILHAR", (OperandoRegisto("REGISTO_R15_64"),), "415F"),
        # CARREGAR_MEMÓRIA (todas as 7 variantes)
        ("CARREGAR_MEMÓRIA", (OperandoRegisto("ACUMULADOR"), OperandoMemoriaIndireta("CONTADOR")), "488B01"),
        ("CARREGAR_MEMÓRIA", (OperandoRegisto("ACUMULADOR"), OperandoMemoriaIndireta("PONTEIRO_PILHA")), "488B0424"),
        ("CARREGAR_MEMÓRIA", (OperandoRegisto("ACUMULADOR"), OperandoMemoriaIndireta("PONTEIRO_BASE")), "488B4500"),
        (
            "CARREGAR_MEMÓRIA",
            (OperandoRegisto("REGISTO_R9_64"), OperandoMemoriaBaseDeslocamento("PONTEIRO_BASE", -8)),
            "4C8B4DF8",
        ),
        (
            "CARREGAR_MEMÓRIA",
            (OperandoRegisto("ACUMULADOR"), OperandoMemoriaBaseDeslocamento("PONTEIRO_PILHA", 16)),
            "488B442410",
        ),
        (
            "CARREGAR_MEMÓRIA",
            (OperandoRegisto("ACUMULADOR"), OperandoMemoriaBaseDeslocamento("CONTADOR", 0x1234)),
            "488B8134120000",
        ),
        (
            "CARREGAR_MEMÓRIA",
            (OperandoRegisto("REGISTO_R8_64"), OperandoMemoriaBaseDeslocamento("REGISTO_R12_64", 0x200)),
            "4D8B842400020000",
        ),
        # GUARDAR_MEMÓRIA (todas as 7 variantes)
        ("GUARDAR_MEMÓRIA", (OperandoMemoriaIndireta("CONTADOR"), OperandoRegisto("ACUMULADOR")), "488901"),
        ("GUARDAR_MEMÓRIA", (OperandoMemoriaIndireta("PONTEIRO_PILHA"), OperandoRegisto("ACUMULADOR")), "48890424"),
        ("GUARDAR_MEMÓRIA", (OperandoMemoriaIndireta("PONTEIRO_BASE"), OperandoRegisto("ACUMULADOR")), "48894500"),
        (
            "GUARDAR_MEMÓRIA",
            (OperandoMemoriaBaseDeslocamento("PONTEIRO_BASE", -8), OperandoRegisto("REGISTO_R9_64")),
            "4C894DF8",
        ),
        (
            "GUARDAR_MEMÓRIA",
            (OperandoMemoriaBaseDeslocamento("PONTEIRO_PILHA", 16), OperandoRegisto("ACUMULADOR")),
            "4889442410",
        ),
        (
            "GUARDAR_MEMÓRIA",
            (OperandoMemoriaBaseDeslocamento("CONTADOR", 0x1234), OperandoRegisto("ACUMULADOR")),
            "48898134120000",
        ),
        (
            "GUARDAR_MEMÓRIA",
            (OperandoMemoriaBaseDeslocamento("REGISTO_R12_64", 0x200), OperandoRegisto("REGISTO_R8_64")),
            "4D89842400020000",
        ),
        # Aritmética e Lógica
        ("SOMAR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "4801C8"),
        ("SOMAR", (OperandoRegisto("ACUMULADOR"), OperandoImediato(10)), "4883C00A"),
        ("SOMAR", (OperandoRegisto("ACUMULADOR"), OperandoImediato(1000)), "4881C0E8030000"),
        ("SUBTRAIR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "4829C8"),
        ("SUBTRAIR", (OperandoRegisto("ACUMULADOR"), OperandoImediato(5)), "4883E805"),
        ("SUBTRAIR", (OperandoRegisto("ACUMULADOR"), OperandoImediato(1000)), "4881E8E8030000"),
        ("INCREMENTAR", (OperandoRegisto("CONTADOR"),), "48FFC1"),
        ("DECREMENTAR", (OperandoRegisto("REGISTO_R8_64"),), "49FFC8"),
        ("E_LÓGICO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "4821C8"),
        ("E_LÓGICO", (OperandoRegisto("ACUMULADOR"), OperandoImediato(0x0F)), "4883E00F"),
        ("E_LÓGICO", (OperandoRegisto("ACUMULADOR"), OperandoImediato(0x1234)), "4881E034120000"),
        ("OU_LÓGICO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "4809C8"),
        ("OU_LÓGICO", (OperandoRegisto("ACUMULADOR"), OperandoImediato(0x0F)), "4883C80F"),
        ("OU_LÓGICO", (OperandoRegisto("ACUMULADOR"), OperandoImediato(0x1234)), "4881C834120000"),
        ("OU_EXCLUSIVO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("ACUMULADOR")), "4831C0"),
        ("OU_EXCLUSIVO", (OperandoRegisto("ACUMULADOR"), OperandoImediato(0x0F)), "4883F00F"),
        ("OU_EXCLUSIVO", (OperandoRegisto("ACUMULADOR"), OperandoImediato(0x1234)), "4881F034120000"),
        ("COMPARAR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "4839C8"),
        ("COMPARAR", (OperandoRegisto("CONTADOR"), OperandoImediato(10)), "4883F90A"),
        ("COMPARAR", (OperandoRegisto("CONTADOR"), OperandoImediato(1000)), "4881F9E8030000"),
        # Controlo e Sistema sem etiqueta
        ("RETORNAR", (), "C3"),
        ("NENHUMA_OPERAÇÃO", (), "90"),
        ("INTERROMPER", (), "CC"),
        ("INTERROMPER", (OperandoImediato(0x80),), "CD80"),
        ("CHAMADA_SISTEMA", (), "0F05"),
        # Novas instruções Nível 2
        ("MULTIPLICAR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "480FAFC1"),
        ("MULTIPLICAR", (OperandoRegisto("REGISTO_R8_64"), OperandoRegisto("REGISTO_R9_64")), "4D0FAFC1"),
        ("DIVIDIR", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "489948F7F9"),
        ("RESTO_DIVISÃO", (OperandoRegisto("ACUMULADOR"), OperandoRegisto("CONTADOR")), "489948F7F94889D0"),
        ("NEGAR", (OperandoRegisto("ACUMULADOR"),), "48F7D8"),
        ("NEGAR", (OperandoRegisto("REGISTO_R10_64"),), "49F7DA"),
        ("CHAMAR_ENDEREÇO", (OperandoRegisto("ACUMULADOR"),), "FFD0"),
        ("CHAMAR_ENDEREÇO", (OperandoRegisto("REGISTO_R8_64"),), "41FFD0"),
        ("GUARDAR_BYTE", (OperandoMemoriaIndireta("CONTADOR"), OperandoRegisto("ACUMULADOR")), "408801"),
    ],
)
def test_codificacao_exata_instrucoes_x86_64(
    tabela_x86_64: TabelaArquitetura,
    mnemonica: str,
    operandos: tuple[object, ...],
    hex_esperado: str,
) -> None:
    motor = MotorBinario(tabela_x86_64)
    gerado = motor.codificar_instrucao(
        InstrucaoMontagem(mnemonica=mnemonica, operandos=operandos)  # type: ignore[arg-type]
    )
    assert gerado.hex().upper() == hex_esperado


@pytest.mark.binario
def test_saltos_e_chamada_relativos_pc_x86_64(tabela_x86_64: TabelaArquitetura) -> None:
    motor = MotorBinario(tabela_x86_64)
    programa = [
        DefinicaoEtiqueta("inicio"),
        InstrucaoMontagem("SALTAR_SE_IGUAL", (OperandoEtiqueta("fim"),)),         # 6 bytes (0..6) -> +11 (0x0B)
        InstrucaoMontagem("SALTAR_SE_DIFERENTE", (OperandoEtiqueta("inicio"),)), # 6 bytes (6..12) -> -12 (0xFFFFFFF4)
        InstrucaoMontagem("CHAMAR_ROTINA", (OperandoEtiqueta("fim"),)),           # 5 bytes (12..17) -> 0
        DefinicaoEtiqueta("fim"),
        InstrucaoMontagem("SALTAR", (OperandoEtiqueta("inicio"),)),              # 5 bytes (17..22) -> -22 (0xFFFFFFEA)
    ]
    res = motor.codificar_programa(programa)
    assert res.codigo.hex().upper() == (
        "0F840B000000"
        "0F85F4FFFFFF"
        "E800000000"
        "E9EAFFFFFF"
    )


@pytest.mark.binario
def test_saltos_relacionais_x86_64(tabela_x86_64: TabelaArquitetura) -> None:
    motor = MotorBinario(tabela_x86_64)
    programa = [
        DefinicaoEtiqueta("alvo"),
        InstrucaoMontagem("SALTAR_SE_MENOR", (OperandoEtiqueta("alvo"),)),          # -6 -> 0F8CFAFFFFFF
        InstrucaoMontagem("SALTAR_SE_MENOR_OU_IGUAL", (OperandoEtiqueta("alvo"),)), # -12 -> 0F8EF4FFFFFF
        InstrucaoMontagem("SALTAR_SE_MAIOR", (OperandoEtiqueta("alvo"),)),          # -18 -> 0F8FEEFFFFFF
        InstrucaoMontagem("SALTAR_SE_MAIOR_OU_IGUAL", (OperandoEtiqueta("alvo"),)), # -24 -> 0F8DE8FFFFFF
    ]
    res = motor.codificar_programa(programa)
    assert res.codigo.hex().upper() == (
        "0F8CFAFFFFFF"
        "0F8EF4FFFFFF"
        "0F8FEEFFFFFF"
        "0F8DE8FFFFFF"
    )


@pytest.mark.binario
def test_motor_multi_arquitetura_palavra_bits_avr_e_arm64() -> None:
    """Prova que o mesmo motor Nível 0 codifica palavras fixas de 16 bits (AVR) e 32 bits (ARM64)."""
    tabela_sintetica = carregar_tabela_dados(
        {
            "versao_esquema": "1.0.0",
            "metadados": {
                "identificador": "risc_sintetico",
                "nome_completo": "Arquitetura RISC/MCU Sintética",
                "familia": "outra",
                "largura_palavra_bits": 32,
                "largura_endereco_bits": 32,
                "largura_instrucao_modo": "fixa",
                "largura_instrucao_minima_bytes": 2,
                "largura_instrucao_maxima_bytes": 4,
                "alinhamento_instrucao_bytes": 2,
                "alinhamento_pilha_bytes": 4,
                "unidade_enderecamento_codigo": "palavra_16",
            },
            "ordem_bytes": {"dados": "little_endian", "instrucoes": "little_endian"},
            "registos": {
                "universais": {
                    "ACUMULADOR": "REGISTO_R16",
                    "BASE": "REGISTO_R16",
                    "CONTADOR": "REGISTO_R16",
                    "DADOS": "REGISTO_R16",
                    "PONTEIRO_PILHA": "REGISTO_R16",
                    "PONTEIRO_BASE": "REGISTO_R16",
                },
                "especificos": {
                    "REGISTO_R16": {"codigo_hardware": 16, "largura_bits": 8, "classe": "geral"},
                    "REGISTO_R20": {"codigo_hardware": 20, "largura_bits": 8, "classe": "geral"},
                },
            },
            "instrucoes": {
                # Estilo AVR LDI Rd, K -> 1110 KKKK dddd KKKK (Rd = R16..R31)
                "CARREGAR_IMEDIATO_16": {
                    "categoria": "movimentacao",
                    "descricao": "LDI estilo AVR de 16 bits.",
                    "variantes": [
                        {
                            "identificador": "avr_ldi",
                            "operandos": [
                                {"nome": "destino", "tipo": "registo", "largura_bits": 8},
                                {"nome": "valor", "tipo": "imediato", "largura_bits": 8},
                            ],
                            "segmentos": [
                                {
                                    "tipo": "palavra_bits",
                                    "largura_bits": 16,
                                    "campos_bits": [
                                        {"origem": "constante", "bit_destino": 12, "largura_bits": 4, "bits": "1110"},
                                        {"origem": "operando", "operando": "valor", "bit_origem": 4, "bit_destino": 8, "largura_bits": 4},
                                        {
                                            "origem": "operando",
                                            "operando": "destino",
                                            "propriedade_operando": "codigo_hardware",
                                            "transformacao": {"subtrair": 16},
                                            "bit_origem": 0,
                                            "bit_destino": 4,
                                            "largura_bits": 4,
                                        },
                                        {"origem": "operando", "operando": "valor", "bit_origem": 0, "bit_destino": 0, "largura_bits": 4},
                                    ],
                                }
                            ],
                        }
                    ],
                },
                # Estilo ARM64 B label -> 000101 imm26 (palavra 32 bits little endian)
                "SALTAR_32": {
                    "categoria": "controlo_fluxo",
                    "descricao": "Salto estilo ARM64 de 32 bits.",
                    "variantes": [
                        {
                            "identificador": "arm64_b",
                            "operandos": [{"nome": "alvo", "tipo": "etiqueta"}],
                            "segmentos": [
                                {
                                    "tipo": "palavra_bits",
                                    "largura_bits": 32,
                                    "campos_bits": [
                                        {"origem": "constante", "bit_destino": 26, "largura_bits": 6, "bits": "000101"},
                                        {
                                            "origem": "relativo_pc",
                                            "operando": "alvo",
                                            "base_pc_relativo": "inicio_instrucao",
                                            "transformacao": {"deslocar_direita": 1},
                                            "bit_origem": 0,
                                            "bit_destino": 0,
                                            "largura_bits": 26,
                                        },
                                    ],
                                }
                            ],
                        }
                    ],
                },
            },
        }
    )

    motor = MotorBinario(tabela_sintetica)
    # LDI R20, 0xAB -> 1110 1010 0100 1011 = 0xEA4B -> little-endian: 4B EA
    # SALTAR_32 inicio -> inicio em 0, instrução em 2 (unidade palavra_16 => diff = -2 bytes = -1 palavra_16;
    # deslocar_direita 1 => -1 >> 1 = -1 -> 26 bits 0x3FFFFFF | (5 << 26) = 0x17FFFFFF -> FF FF FF 17
    res = motor.codificar_programa(
        [
            DefinicaoEtiqueta("inicio"),
            InstrucaoMontagem("CARREGAR_IMEDIATO_16", (OperandoRegisto("REGISTO_R20"), OperandoImediato(0xAB))),
            InstrucaoMontagem("SALTAR_32", (OperandoEtiqueta("inicio"),)),
        ]
    )
    assert res.codigo.hex().upper() == "4BEAFFFFFF17"


@pytest.mark.binario
def test_erros_codificacao_motor(tabela_x86_64: TabelaArquitetura) -> None:
    motor = MotorBinario(tabela_x86_64)
    with pytest.raises(ErroCodificacao, match="duplicada"):
        motor.codificar_programa([DefinicaoEtiqueta("a"), DefinicaoEtiqueta("a")])
    with pytest.raises(ErroCodificacao, match="não definida"):
        motor.codificar_programa([InstrucaoMontagem("SALTAR", (OperandoEtiqueta("inexistente"),))])
    with pytest.raises(ErroCodificacao):
        motor.codificar_instrucao(
            InstrucaoMontagem("INTERROMPER", (OperandoImediato(300),))
        )
