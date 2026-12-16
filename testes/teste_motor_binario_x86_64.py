"""Testes TDD byte-a-byte para o motor binário Nível 0 (x86-64 e RISC/MCU sintético)."""

from __future__ import annotations

import pytest

from lusocodigo.nucleo.erros import ErroCodificacao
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
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_dados


@pytest.mark.binario
@pytest.mark.parametrize(
    ("mnemonica", "operandos", "hex_esperado"),
    [
        # mover_valor
        ("mover_valor", (OperandoRegisto("acumulador"), OperandoImediato(42)), "48C7C02A000000"),
        ("mover_valor", (OperandoRegisto("registo_geral_10_64"), OperandoImediato(-1)), "49C7C2FFFFFFFF"),
        (
            "mover_valor",
            (OperandoRegisto("acumulador"), OperandoImediato(0x1122334455667788)),
            "48B88877665544332211",
        ),
        (
            "mover_valor",
            (OperandoRegisto("registo_geral_12_64"), OperandoImediato(-3000000000)),
            "49BC00A22F4DFFFFFFFF",
        ),
        # mover_registo
        ("mover_registo", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "4889C8"),
        ("mover_registo", (OperandoRegisto("registo_geral_8_64"), OperandoRegisto("registo_geral_15_64")), "4D89F8"),
        # empilhar / desempilhar (com e sem REX)
        ("empilhar", (OperandoRegisto("ponteiro_base"),), "55"),
        ("empilhar", (OperandoRegisto("registo_geral_12_64"),), "4154"),
        ("desempilhar", (OperandoRegisto("ponteiro_base"),), "5D"),
        ("desempilhar", (OperandoRegisto("registo_geral_15_64"),), "415F"),
        # carregar_memória (todas as 7 variantes)
        ("carregar_memória", (OperandoRegisto("acumulador"), OperandoMemoriaIndireta("contador")), "488B01"),
        ("carregar_memória", (OperandoRegisto("acumulador"), OperandoMemoriaIndireta("ponteiro_pilha")), "488B0424"),
        ("carregar_memória", (OperandoRegisto("acumulador"), OperandoMemoriaIndireta("ponteiro_base")), "488B4500"),
        (
            "carregar_memória",
            (OperandoRegisto("registo_geral_9_64"), OperandoMemoriaBaseDeslocamento("ponteiro_base", -8)),
            "4C8B4DF8",
        ),
        (
            "carregar_memória",
            (OperandoRegisto("acumulador"), OperandoMemoriaBaseDeslocamento("ponteiro_pilha", 16)),
            "488B442410",
        ),
        (
            "carregar_memória",
            (OperandoRegisto("acumulador"), OperandoMemoriaBaseDeslocamento("contador", 0x1234)),
            "488B8134120000",
        ),
        (
            "carregar_memória",
            (OperandoRegisto("registo_geral_8_64"), OperandoMemoriaBaseDeslocamento("registo_geral_12_64", 0x200)),
            "4D8B842400020000",
        ),
        # guardar_memória (todas as 7 variantes)
        ("guardar_memória", (OperandoMemoriaIndireta("contador"), OperandoRegisto("acumulador")), "488901"),
        ("guardar_memória", (OperandoMemoriaIndireta("ponteiro_pilha"), OperandoRegisto("acumulador")), "48890424"),
        ("guardar_memória", (OperandoMemoriaIndireta("ponteiro_base"), OperandoRegisto("acumulador")), "48894500"),
        (
            "guardar_memória",
            (OperandoMemoriaBaseDeslocamento("ponteiro_base", -8), OperandoRegisto("registo_geral_9_64")),
            "4C894DF8",
        ),
        (
            "guardar_memória",
            (OperandoMemoriaBaseDeslocamento("ponteiro_pilha", 16), OperandoRegisto("acumulador")),
            "4889442410",
        ),
        (
            "guardar_memória",
            (OperandoMemoriaBaseDeslocamento("contador", 0x1234), OperandoRegisto("acumulador")),
            "48898134120000",
        ),
        (
            "guardar_memória",
            (OperandoMemoriaBaseDeslocamento("registo_geral_12_64", 0x200), OperandoRegisto("registo_geral_8_64")),
            "4D89842400020000",
        ),
        # Aritmética e Lógica
        ("somar", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "4801C8"),
        ("somar", (OperandoRegisto("acumulador"), OperandoImediato(10)), "4883C00A"),
        ("somar", (OperandoRegisto("acumulador"), OperandoImediato(1000)), "4881C0E8030000"),
        ("subtrair", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "4829C8"),
        ("subtrair", (OperandoRegisto("acumulador"), OperandoImediato(5)), "4883E805"),
        ("subtrair", (OperandoRegisto("acumulador"), OperandoImediato(1000)), "4881E8E8030000"),
        ("incrementar", (OperandoRegisto("contador"),), "48FFC1"),
        ("decrementar", (OperandoRegisto("registo_geral_8_64"),), "49FFC8"),
        ("e_lógico", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "4821C8"),
        ("e_lógico", (OperandoRegisto("acumulador"), OperandoImediato(0x0F)), "4883E00F"),
        ("e_lógico", (OperandoRegisto("acumulador"), OperandoImediato(0x1234)), "4881E034120000"),
        ("ou_lógico", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "4809C8"),
        ("ou_lógico", (OperandoRegisto("acumulador"), OperandoImediato(0x0F)), "4883C80F"),
        ("ou_lógico", (OperandoRegisto("acumulador"), OperandoImediato(0x1234)), "4881C834120000"),
        ("ou_exclusivo", (OperandoRegisto("acumulador"), OperandoRegisto("acumulador")), "4831C0"),
        ("ou_exclusivo", (OperandoRegisto("acumulador"), OperandoImediato(0x0F)), "4883F00F"),
        ("ou_exclusivo", (OperandoRegisto("acumulador"), OperandoImediato(0x1234)), "4881F034120000"),
        ("comparar", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "4839C8"),
        ("comparar", (OperandoRegisto("contador"), OperandoImediato(10)), "4883F90A"),
        ("comparar", (OperandoRegisto("contador"), OperandoImediato(1000)), "4881F9E8030000"),
        # Controlo e Sistema sem etiqueta
        ("retornar", (), "C3"),
        ("nenhuma_operação", (), "90"),
        ("interromper", (), "CC"),
        ("interromper", (OperandoImediato(0x80),), "CD80"),
        ("chamada_sistema", (), "0F05"),
        # Novas instruções Nível 2
        ("multiplicar", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "480FAFC1"),
        ("multiplicar", (OperandoRegisto("registo_geral_8_64"), OperandoRegisto("registo_geral_9_64")), "4D0FAFC1"),
        ("dividir", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "489948F7F9"),
        ("resto_divisão", (OperandoRegisto("acumulador"), OperandoRegisto("contador")), "489948F7F94889D0"),
        ("negar", (OperandoRegisto("acumulador"),), "48F7D8"),
        ("negar", (OperandoRegisto("registo_geral_10_64"),), "49F7DA"),
        ("chamar_endereço", (OperandoRegisto("acumulador"),), "FFD0"),
        ("chamar_endereço", (OperandoRegisto("registo_geral_8_64"),), "41FFD0"),
        ("guardar_octeto", (OperandoMemoriaIndireta("contador"), OperandoRegisto("acumulador")), "408801"),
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
    programa: list[ItemPrograma] = [
        DefinicaoEtiqueta("inicio"),
        InstrucaoMontagem("saltar_se_igual", (OperandoEtiqueta("fim"),)),         # 6 bytes (0..6) -> +11 (0x0B)
        InstrucaoMontagem("saltar_se_diferente", (OperandoEtiqueta("inicio"),)), # 6 bytes (6..12) -> -12 (0xFFFFFFF4)
        InstrucaoMontagem("chamar_rotina", (OperandoEtiqueta("fim"),)),           # 5 bytes (12..17) -> 0
        DefinicaoEtiqueta("fim"),
        InstrucaoMontagem("saltar", (OperandoEtiqueta("inicio"),)),              # 5 bytes (17..22) -> -22 (0xFFFFFFEA)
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
    programa: list[ItemPrograma] = [
        DefinicaoEtiqueta("alvo"),
        InstrucaoMontagem("saltar_se_menor", (OperandoEtiqueta("alvo"),)),          # -6 -> 0F8CFAFFFFFF
        InstrucaoMontagem("saltar_se_menor_ou_igual", (OperandoEtiqueta("alvo"),)), # -12 -> 0F8EF4FFFFFF
        InstrucaoMontagem("saltar_se_maior", (OperandoEtiqueta("alvo"),)),          # -18 -> 0F8FEEFFFFFF
        InstrucaoMontagem("saltar_se_maior_ou_igual", (OperandoEtiqueta("alvo"),)), # -24 -> 0F8DE8FFFFFF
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
                    "acumulador": "registo_r16",
                    "base": "registo_r16",
                    "contador": "registo_r16",
                    "dados": "registo_r16",
                    "ponteiro_pilha": "registo_r16",
                    "ponteiro_base": "registo_r16",
                },
                "especificos": {
                    "registo_r16": {"codigo_hardware": 16, "largura_bits": 8, "classe": "geral"},
                    "registo_r20": {"codigo_hardware": 20, "largura_bits": 8, "classe": "geral"},
                },
            },
            "instrucoes": {
                # Estilo AVR LDI Rd, K -> 1110 KKKK dddd KKKK (Rd = R16..R31)
                "carregar_imediato_16": {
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
                "saltar_32": {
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
    # saltar_32 inicio -> inicio em 0, instrução em 2 (unidade palavra_16 => diff = -2 bytes = -1 palavra_16;
    # deslocar_direita 1 => -1 >> 1 = -1 -> 26 bits 0x3FFFFFF | (5 << 26) = 0x17FFFFFF -> FF FF FF 17
    res = motor.codificar_programa(
        [
            DefinicaoEtiqueta("inicio"),
            InstrucaoMontagem("carregar_imediato_16", (OperandoRegisto("registo_r20"), OperandoImediato(0xAB))),
            InstrucaoMontagem("saltar_32", (OperandoEtiqueta("inicio"),)),
        ]
    )
    assert res.codigo.hex().upper() == "4BEAFFFFFF17"


@pytest.mark.binario
def test_erros_codificacao_motor(tabela_x86_64: TabelaArquitetura) -> None:
    motor = MotorBinario(tabela_x86_64)
    with pytest.raises(ErroCodificacao, match="duplicada"):
        motor.codificar_programa([DefinicaoEtiqueta("a"), DefinicaoEtiqueta("a")])
    with pytest.raises(ErroCodificacao, match="não definida"):
        motor.codificar_programa([InstrucaoMontagem("saltar", (OperandoEtiqueta("inexistente"),))])
    with pytest.raises(ErroCodificacao):
        motor.codificar_instrucao(
            InstrucaoMontagem("interromper", (OperandoImediato(300),))
        )
