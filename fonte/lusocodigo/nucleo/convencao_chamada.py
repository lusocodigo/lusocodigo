"""Definição e validação de convenções binárias de chamada na fronteira entre Luso e a linguagem C."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from lusocodigo.nucleo.erros import ErroEmpacotamento
from lusocodigo.nucleo.representacao_intermedia import ResultadoBinario


@dataclass(frozen=True, slots=True)
class ConvencaoChamadaABI:
    """Especificação imutável de uma convenção binária de chamada.

    Reúne os registos usados para passagem de argumentos e retorno de valores,
    a distinção entre registos preservados pelo chamado e registos voláteis,
    o alinhamento obrigatório da pilha e eventuais zonas reservadas (espaço sombra
    e zona vermelha).
    """

    identificador: str
    arquitetura: str
    registos_argumentos_inteiros: tuple[str, ...]
    registos_argumentos_flutuantes: tuple[str, ...]
    registo_retorno_inteiro: str
    registo_retorno_flutuante: str
    registos_preservados_chamado: tuple[str, ...]
    registos_volateis: tuple[str, ...]
    alinhamento_pilha: int
    espaco_sombra: int
    zona_vermelha: int = 0
    registo_retorno_secundario: str | None = None


# Catálogo das convenções binárias de chamada suportadas pelas arquiteturas de 64 dígitos binários.
CONVENCOES_ABI: dict[str, ConvencaoChamadaABI] = {
    # Convenção padrão de sistemas tipo Unix (Linux, macOS e BSD) para arquitetura de 64 dígitos binários (x86-64 / System V AMD64).
    # Passa até 6 inteiros e 8 vetores em registos; exige pilha alinhada a 16 octetos e reserva 128 octetos de zona vermelha abaixo do ponteiro de pilha.
    "system_v_amd64": ConvencaoChamadaABI(
        identificador="system_v_amd64",
        arquitetura="x86_64",
        registos_argumentos_inteiros=(
            "registo_índice_destino_64",
            "registo_índice_origem_64",
            "registo_dados_64",
            "registo_contador_64",
            "registo_geral_8_64",
            "registo_geral_9_64",
        ),
        registos_argumentos_flutuantes=(
            "registo_vetor_0_128",
            "registo_vetor_1_128",
            "registo_vetor_2_128",
            "registo_vetor_3_128",
            "registo_vetor_4_128",
            "registo_vetor_5_128",
            "registo_vetor_6_128",
            "registo_vetor_7_128",
        ),
        registo_retorno_inteiro="registo_acumulador_64",
        registo_retorno_flutuante="registo_vetor_0_128",
        registos_preservados_chamado=(
            "registo_base_64",
            "registo_ponteiro_base_64",
            "registo_ponteiro_pilha_64",
            "registo_geral_12_64",
            "registo_geral_13_64",
            "registo_geral_14_64",
            "registo_geral_15_64",
        ),
        registos_volateis=(
            "registo_acumulador_64",
            "registo_contador_64",
            "registo_dados_64",
            "registo_índice_origem_64",
            "registo_índice_destino_64",
            "registo_geral_8_64",
            "registo_geral_9_64",
            "registo_geral_10_64",
            "registo_geral_11_64",
        ),
        alinhamento_pilha=16,
        espaco_sombra=0,
        zona_vermelha=128,
        registo_retorno_secundario="registo_dados_64",
    ),
    # Convenção nativa do Windows para arquitetura de 64 dígitos binários (x86-64 / Win64).
    # Passa até 4 argumentos em registos, exige alinhamento a 16 octetos e 32 octetos de espaço sombra alocados pelo chamador antes da instrução de chamada.
    "win64": ConvencaoChamadaABI(
        identificador="win64",
        arquitetura="x86_64",
        registos_argumentos_inteiros=(
            "registo_contador_64",
            "registo_dados_64",
            "registo_geral_8_64",
            "registo_geral_9_64",
        ),
        registos_argumentos_flutuantes=(
            "registo_vetor_0_128",
            "registo_vetor_1_128",
            "registo_vetor_2_128",
            "registo_vetor_3_128",
        ),
        registo_retorno_inteiro="registo_acumulador_64",
        registo_retorno_flutuante="registo_vetor_0_128",
        registos_preservados_chamado=(
            "registo_base_64",
            "registo_ponteiro_base_64",
            "registo_índice_destino_64",
            "registo_índice_origem_64",
            "registo_ponteiro_pilha_64",
            "registo_geral_12_64",
            "registo_geral_13_64",
            "registo_geral_14_64",
            "registo_geral_15_64",
            "registo_vetor_6_128",
            "registo_vetor_7_128",
            "registo_vetor_8_128",
            "registo_vetor_9_128",
            "registo_vetor_10_128",
            "registo_vetor_11_128",
            "registo_vetor_12_128",
            "registo_vetor_13_128",
            "registo_vetor_14_128",
            "registo_vetor_15_128",
        ),
        registos_volateis=(
            "registo_acumulador_64",
            "registo_contador_64",
            "registo_dados_64",
            "registo_geral_8_64",
            "registo_geral_9_64",
            "registo_geral_10_64",
            "registo_geral_11_64",
            "registo_vetor_0_128",
            "registo_vetor_1_128",
            "registo_vetor_2_128",
            "registo_vetor_3_128",
            "registo_vetor_4_128",
            "registo_vetor_5_128",
        ),
        alinhamento_pilha=16,
        espaco_sombra=32,
        zona_vermelha=0,
        registo_retorno_secundario=None,
    ),
    # Convenção padrão da arquitetura ARM de 64 dígitos binários (AAPCS64 / AArch64), usada no Linux e no macOS (Apple Silicon).
    # Passa até 8 argumentos inteiros e 8 decimais/vetoriais em registos, com pilha sempre alinhada a 16 octetos.
    "aapcs64": ConvencaoChamadaABI(
        identificador="aapcs64",
        arquitetura="aarch64",
        registos_argumentos_inteiros=(
            "registo_geral_0_64",
            "registo_geral_1_64",
            "registo_geral_2_64",
            "registo_geral_3_64",
            "registo_geral_4_64",
            "registo_geral_5_64",
            "registo_geral_6_64",
            "registo_geral_7_64",
        ),
        registos_argumentos_flutuantes=(
            "registo_vetor_0_128",
            "registo_vetor_1_128",
            "registo_vetor_2_128",
            "registo_vetor_3_128",
            "registo_vetor_4_128",
            "registo_vetor_5_128",
            "registo_vetor_6_128",
            "registo_vetor_7_128",
        ),
        registo_retorno_inteiro="registo_geral_0_64",
        registo_retorno_flutuante="registo_vetor_0_128",
        registos_preservados_chamado=(
            "registo_geral_19_64",
            "registo_geral_20_64",
            "registo_geral_21_64",
            "registo_geral_22_64",
            "registo_geral_23_64",
            "registo_geral_24_64",
            "registo_geral_25_64",
            "registo_geral_26_64",
            "registo_geral_27_64",
            "registo_geral_28_64",
            "registo_geral_29_64",
            "registo_geral_30_64",
            "registo_ponteiro_pilha_64",
            "registo_decimal_8_64",
            "registo_decimal_9_64",
            "registo_decimal_10_64",
            "registo_decimal_11_64",
            "registo_decimal_12_64",
            "registo_decimal_13_64",
            "registo_decimal_14_64",
            "registo_decimal_15_64",
        ),
        registos_volateis=(
            "registo_geral_0_64",
            "registo_geral_1_64",
            "registo_geral_2_64",
            "registo_geral_3_64",
            "registo_geral_4_64",
            "registo_geral_5_64",
            "registo_geral_6_64",
            "registo_geral_7_64",
            "registo_geral_8_64",
            "registo_geral_9_64",
            "registo_geral_10_64",
            "registo_geral_11_64",
            "registo_geral_12_64",
            "registo_geral_13_64",
            "registo_geral_14_64",
            "registo_geral_15_64",
            "registo_geral_16_64",
            "registo_geral_17_64",
        ),
        alinhamento_pilha=16,
        espaco_sombra=0,
        zona_vermelha=0,
        registo_retorno_secundario="registo_geral_1_64",
    ),
    # Convenção padrão da arquitetura RISC-V de 64 dígitos binários com vírgula flutuante em precisão dupla (LP64D).
    # Passa até 8 argumentos inteiros e 8 de vírgula flutuante em registos, mantendo alinhamento da pilha a 16 octetos.
    "lp64d": ConvencaoChamadaABI(
        identificador="lp64d",
        arquitetura="riscv64",
        registos_argumentos_inteiros=(
            "registo_geral_10_64",
            "registo_geral_11_64",
            "registo_geral_12_64",
            "registo_geral_13_64",
            "registo_geral_14_64",
            "registo_geral_15_64",
            "registo_geral_16_64",
            "registo_geral_17_64",
        ),
        registos_argumentos_flutuantes=(
            "registo_decimal_10_64",
            "registo_decimal_11_64",
            "registo_decimal_12_64",
            "registo_decimal_13_64",
            "registo_decimal_14_64",
            "registo_decimal_15_64",
            "registo_decimal_16_64",
            "registo_decimal_17_64",
        ),
        registo_retorno_inteiro="registo_geral_10_64",
        registo_retorno_flutuante="registo_decimal_10_64",
        registos_preservados_chamado=(
            "registo_geral_2_64",
            "registo_geral_8_64",
            "registo_geral_9_64",
            "registo_geral_18_64",
            "registo_geral_19_64",
            "registo_geral_20_64",
            "registo_geral_21_64",
            "registo_geral_22_64",
            "registo_geral_23_64",
            "registo_geral_24_64",
            "registo_geral_25_64",
            "registo_geral_26_64",
            "registo_geral_27_64",
            "registo_decimal_8_64",
            "registo_decimal_9_64",
            "registo_decimal_18_64",
            "registo_decimal_19_64",
            "registo_decimal_20_64",
            "registo_decimal_21_64",
            "registo_decimal_22_64",
            "registo_decimal_23_64",
            "registo_decimal_24_64",
            "registo_decimal_25_64",
            "registo_decimal_26_64",
            "registo_decimal_27_64",
        ),
        registos_volateis=(
            "registo_geral_1_64",
            "registo_geral_5_64",
            "registo_geral_6_64",
            "registo_geral_7_64",
            "registo_geral_28_64",
            "registo_geral_29_64",
            "registo_geral_30_64",
            "registo_geral_31_64",
            "registo_geral_10_64",
            "registo_geral_11_64",
            "registo_geral_12_64",
            "registo_geral_13_64",
            "registo_geral_14_64",
            "registo_geral_15_64",
            "registo_geral_16_64",
            "registo_geral_17_64",
            "registo_decimal_0_64",
            "registo_decimal_1_64",
            "registo_decimal_2_64",
            "registo_decimal_3_64",
            "registo_decimal_4_64",
            "registo_decimal_5_64",
            "registo_decimal_6_64",
            "registo_decimal_7_64",
            "registo_decimal_28_64",
            "registo_decimal_29_64",
            "registo_decimal_30_64",
            "registo_decimal_31_64",
            "registo_decimal_10_64",
            "registo_decimal_11_64",
            "registo_decimal_12_64",
            "registo_decimal_13_64",
            "registo_decimal_14_64",
            "registo_decimal_15_64",
            "registo_decimal_16_64",
            "registo_decimal_17_64",
        ),
        alinhamento_pilha=16,
        espaco_sombra=0,
        zona_vermelha=0,
        registo_retorno_secundario="registo_geral_11_64",
    ),
}

# Associação predefinida entre (formato binário, arquitetura) e a respetiva convenção de chamada.
_MAPA_FORMATO_ARQ_ABI: dict[tuple[str, str], str] = {
    ("elf", "x86_64"): "system_v_amd64",
    ("macho", "x86_64"): "system_v_amd64",
    ("pe", "x86_64"): "win64",
    ("coff", "x86_64"): "win64",
    ("elf", "aarch64"): "aapcs64",
    ("elf", "arm64"): "aapcs64",
    ("macho", "aarch64"): "aapcs64",
    ("macho", "arm64"): "aapcs64",
    ("elf", "riscv64"): "lp64d",
}


def obter_convencao_abi(abi: str | ConvencaoChamadaABI) -> ConvencaoChamadaABI:
    """Obtém a especificação da convenção binária de chamada pelo identificador ou devolve a própria instância."""
    if isinstance(abi, ConvencaoChamadaABI):
        return abi
    chave = abi.strip().lower()
    if chave not in CONVENCOES_ABI:
        suportadas = ", ".join(sorted(CONVENCOES_ABI))
        raise ErroEmpacotamento(
            f"Convenção de chamada '{abi}' desconhecida. Convenções suportadas: {suportadas}."
        )
    return CONVENCOES_ABI[chave]


def inferir_abi_para_formato(formato: str, arquitetura: str) -> ConvencaoChamadaABI:
    """Infere a convenção binária de chamada predefinida para um par (formato binário, arquitetura)."""
    chave = (formato.strip().lower(), arquitetura.strip().lower())
    nome_abi = _MAPA_FORMATO_ARQ_ABI.get(chave)
    if nome_abi is None:
        raise ErroEmpacotamento(
            f"Não existe convenção de chamada definida para o formato '{formato}' "
            f"na arquitetura '{arquitetura}'."
        )
    return CONVENCOES_ABI[nome_abi]


def validar_alinhamento_pilha(
    deslocamento_pilha: int,
    abi: str | ConvencaoChamadaABI,
) -> bool:
    """Verifica se o deslocamento de pilha respeita o alinhamento exigido pela convenção de chamada."""
    # As instruções vetoriais e as chamadas a bibliotecas externas exigem tipicamente múltiplos de 16 octetos.
    spec = obter_convencao_abi(abi)
    return deslocamento_pilha >= 0 and (deslocamento_pilha % spec.alinhamento_pilha) == 0


def calcular_reserva_pilha(
    tamanho_locais: int,
    abi: str | ConvencaoChamadaABI,
    num_argumentos: int = 0,
) -> int:
    """Calcula a reserva total da pilha (variáveis locais, argumentos extra e espaço sombra) alinhada à convenção de chamada."""
    if tamanho_locais < 0 or num_argumentos < 0:
        raise ErroEmpacotamento("Os tamanhos de pilha e contagens de argumentos devem ser não negativos.")
    spec = obter_convencao_abi(abi)
    # Argumentos além da capacidade dos registos são empilhados em ranhuras de 8 octetos (64 dígitos binários).
    args_em_pilha = max(0, num_argumentos - len(spec.registos_argumentos_inteiros))
    bruto = tamanho_locais + spec.espaco_sombra + (args_em_pilha * 8)
    # Arredonda por excesso até ao próximo múltiplo do alinhamento exigido pela pilha.
    resto = bruto % spec.alinhamento_pilha
    return bruto if resto == 0 else bruto + (spec.alinhamento_pilha - resto)


def validar_abi_resultado(
    resultado: ResultadoBinario,
    abi: str | ConvencaoChamadaABI,
) -> ConvencaoChamadaABI:
    """Valida a compatibilidade entre a arquitetura do resultado binário e a convenção binária de chamada."""
    spec = obter_convencao_abi(abi)
    arq = resultado.tabela.metadados.identificador
    # Normaliza os nomes equivalentes da arquitetura ARM de 64 dígitos binários antes de comparar.
    arq_normalizada = "aarch64" if arq == "arm64" else arq
    spec_normalizada = "aarch64" if spec.arquitetura == "arm64" else spec.arquitetura
    if arq_normalizada != spec_normalizada:
        raise ErroEmpacotamento(
            f"A convenção de chamada '{spec.identificador}' requer arquitetura '{spec.arquitetura}' "
            f"(obtido '{arq}')."
        )
    return spec


def validar_quadro_chamada(
    abi: str | ConvencaoChamadaABI,
    tamanho_quadro: int,
    espaco_sombra_alocado: int = 0,
    registos_alterados: Iterable[str] = (),
    registos_preservados_guardados: Iterable[str] = (),
) -> None:
    """Valida alinhamento da pilha, espaço sombra e preservação de registos do chamado."""
    spec = obter_convencao_abi(abi)
    # 1. Garante que o tamanho total do quadro de ativação respeita o alinhamento da pilha.
    if not validar_alinhamento_pilha(tamanho_quadro, spec):
        raise ErroEmpacotamento(
            f"Tamanho de quadro de pilha ({tamanho_quadro} octetos) desalinhado para convenção de chamada "
            f"'{spec.identificador}' (requer múltiplo de {spec.alinhamento_pilha} octetos)."
        )
    # 2. Garante a reserva mínima de espaço sombra exigida antes de invocar funções externas (por exemplo, 32 octetos na convenção Win64).
    if espaco_sombra_alocado < spec.espaco_sombra:
        raise ErroEmpacotamento(
            f"Espaço sombra insuficiente ({espaco_sombra_alocado} octetos) para convenção de chamada "
            f"'{spec.identificador}' (mínimo {spec.espaco_sombra} octetos)."
        )
    # 3. Verifica que todo o registo preservado modificado pela função foi salvaguardado no prólogo;
    # os registos dedicados ao ponteiro de pilha são geridos diretamente pelo prólogo/epílogo.
    regs_pilha = {"registo_ponteiro_pilha_64"}
    if spec.identificador == "lp64d":
        regs_pilha.add("registo_geral_2_64")
    preservados = set(spec.registos_preservados_chamado) - regs_pilha
    alterados = {r.strip().lower() for r in registos_alterados}
    guardados = {r.strip().lower() for r in registos_preservados_guardados}
    nao_guardados = sorted((alterados & preservados) - guardados)
    if nao_guardados:
        raise ErroEmpacotamento(
            f"Registos preservados pelo chamado não salvaguardados na convenção de chamada "
            f"'{spec.identificador}': {', '.join(nao_guardados)}."
        )
