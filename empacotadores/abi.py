"""Definição e validação de convenções de chamada (ABI) na fronteira Luso <-> C."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from nucleo.erros import ErroEmpacotamento
from nucleo.modelo_ir import ResultadoBinario


@dataclass(frozen=True, slots=True)
class ConvencaoChamadaABI:
    """Especificação de uma convenção de chamada binária (ABI)."""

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


CONVENCOES_ABI: dict[str, ConvencaoChamadaABI] = {
    "system_v_amd64": ConvencaoChamadaABI(
        identificador="system_v_amd64",
        arquitetura="x86_64",
        registos_argumentos_inteiros=("rdi", "rsi", "rdx", "rcx", "r8", "r9"),
        registos_argumentos_flutuantes=(
            "xmm0", "xmm1", "xmm2", "xmm3", "xmm4", "xmm5", "xmm6", "xmm7"
        ),
        registo_retorno_inteiro="rax",
        registo_retorno_flutuante="xmm0",
        registos_preservados_chamado=("rbx", "rbp", "rsp", "r12", "r13", "r14", "r15"),
        registos_volateis=("rax", "rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11"),
        alinhamento_pilha=16,
        espaco_sombra=0,
        zona_vermelha=128,
        registo_retorno_secundario="rdx",
    ),
    "win64": ConvencaoChamadaABI(
        identificador="win64",
        arquitetura="x86_64",
        registos_argumentos_inteiros=("rcx", "rdx", "r8", "r9"),
        registos_argumentos_flutuantes=("xmm0", "xmm1", "xmm2", "xmm3"),
        registo_retorno_inteiro="rax",
        registo_retorno_flutuante="xmm0",
        registos_preservados_chamado=(
            "rbx", "rbp", "rdi", "rsi", "rsp", "r12", "r13", "r14", "r15",
            "xmm6", "xmm7", "xmm8", "xmm9", "xmm10", "xmm11", "xmm12", "xmm13", "xmm14", "xmm15",
        ),
        registos_volateis=(
            "rax", "rcx", "rdx", "r8", "r9", "r10", "r11",
            "xmm0", "xmm1", "xmm2", "xmm3", "xmm4", "xmm5",
        ),
        alinhamento_pilha=16,
        espaco_sombra=32,
        zona_vermelha=0,
        registo_retorno_secundario=None,
    ),
    "aapcs64": ConvencaoChamadaABI(
        identificador="aapcs64",
        arquitetura="aarch64",
        registos_argumentos_inteiros=("x0", "x1", "x2", "x3", "x4", "x5", "x6", "x7"),
        registos_argumentos_flutuantes=("v0", "v1", "v2", "v3", "v4", "v5", "v6", "v7"),
        registo_retorno_inteiro="x0",
        registo_retorno_flutuante="v0",
        registos_preservados_chamado=(
            "x19", "x20", "x21", "x22", "x23", "x24", "x25", "x26", "x27", "x28",
            "x29", "x30", "sp",
            "d8", "d9", "d10", "d11", "d12", "d13", "d14", "d15",
        ),
        registos_volateis=(
            "x0", "x1", "x2", "x3", "x4", "x5", "x6", "x7", "x8",
            "x9", "x10", "x11", "x12", "x13", "x14", "x15", "x16", "x17",
        ),
        alinhamento_pilha=16,
        espaco_sombra=0,
        zona_vermelha=0,
        registo_retorno_secundario="x1",
    ),
    "lp64d": ConvencaoChamadaABI(
        identificador="lp64d",
        arquitetura="riscv64",
        registos_argumentos_inteiros=("a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7"),
        registos_argumentos_flutuantes=("fa0", "fa1", "fa2", "fa3", "fa4", "fa5", "fa6", "fa7"),
        registo_retorno_inteiro="a0",
        registo_retorno_flutuante="fa0",
        registos_preservados_chamado=(
            "sp", "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9", "s10", "s11",
            "fs0", "fs1", "fs2", "fs3", "fs4", "fs5", "fs6", "fs7", "fs8", "fs9", "fs10", "fs11",
        ),
        registos_volateis=(
            "ra", "t0", "t1", "t2", "t3", "t4", "t5", "t6",
            "a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7",
            "ft0", "ft1", "ft2", "ft3", "ft4", "ft5", "ft6", "ft7", "ft8", "ft9", "ft10", "ft11",
            "fa0", "fa1", "fa2", "fa3", "fa4", "fa5", "fa6", "fa7",
        ),
        alinhamento_pilha=16,
        espaco_sombra=0,
        zona_vermelha=0,
        registo_retorno_secundario="a1",
    ),
}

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
    """Obtém a especificação ABI pelo identificador ou devolve a própria instância."""
    if isinstance(abi, ConvencaoChamadaABI):
        return abi
    chave = abi.strip().lower()
    if chave not in CONVENCOES_ABI:
        suportadas = ", ".join(sorted(CONVENCOES_ABI))
        raise ErroEmpacotamento(
            f"Convenção ABI '{abi}' desconhecida. Convenções suportadas: {suportadas}."
        )
    return CONVENCOES_ABI[chave]


def inferir_abi_para_formato(formato: str, arquitetura: str) -> ConvencaoChamadaABI:
    """Infere a convenção ABI padrão para um par (formato binário, arquitetura)."""
    chave = (formato.strip().lower(), arquitetura.strip().lower())
    nome_abi = _MAPA_FORMATO_ARQ_ABI.get(chave)
    if nome_abi is None:
        raise ErroEmpacotamento(
            f"Não existe convenção ABI definida para o formato '{formato}' "
            f"na arquitetura '{arquitetura}'."
        )
    return CONVENCOES_ABI[nome_abi]


def validar_alinhamento_pilha(
    deslocamento_pilha: int,
    abi: str | ConvencaoChamadaABI,
) -> bool:
    """Verifica se o deslocamento de pilha respeita o alinhamento exigido pela ABI."""
    spec = obter_convencao_abi(abi)
    return deslocamento_pilha >= 0 and (deslocamento_pilha % spec.alinhamento_pilha) == 0


def calcular_reserva_pilha(
    tamanho_locais: int,
    abi: str | ConvencaoChamadaABI,
    num_argumentos: int = 0,
) -> int:
    """Calcula a reserva total da pilha (locais, argumentos extra e espaço sombra) alinhada."""
    if tamanho_locais < 0 or num_argumentos < 0:
        raise ErroEmpacotamento("Os tamanhos de pilha e contagens de argumentos devem ser não negativos.")
    spec = obter_convencao_abi(abi)
    args_em_pilha = max(0, num_argumentos - len(spec.registos_argumentos_inteiros))
    bruto = tamanho_locais + spec.espaco_sombra + (args_em_pilha * 8)
    resto = bruto % spec.alinhamento_pilha
    return bruto if resto == 0 else bruto + (spec.alinhamento_pilha - resto)


def validar_abi_resultado(
    resultado: ResultadoBinario,
    abi: str | ConvencaoChamadaABI,
) -> ConvencaoChamadaABI:
    """Valida a compatibilidade entre a arquitetura do resultado binário e a ABI."""
    spec = obter_convencao_abi(abi)
    arq = resultado.tabela.metadados.identificador
    arq_normalizada = "aarch64" if arq == "arm64" else arq
    spec_normalizada = "aarch64" if spec.arquitetura == "arm64" else spec.arquitetura
    if arq_normalizada != spec_normalizada:
        raise ErroEmpacotamento(
            f"A convenção ABI '{spec.identificador}' requer arquitetura '{spec.arquitetura}' "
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
    if not validar_alinhamento_pilha(tamanho_quadro, spec):
        raise ErroEmpacotamento(
            f"Tamanho de quadro de pilha ({tamanho_quadro} bytes) desalinhado para ABI "
            f"'{spec.identificador}' (requer múltiplo de {spec.alinhamento_pilha} bytes)."
        )
    if espaco_sombra_alocado < spec.espaco_sombra:
        raise ErroEmpacotamento(
            f"Espaço sombra insuficiente ({espaco_sombra_alocado} bytes) para ABI "
            f"'{spec.identificador}' (mínimo {spec.espaco_sombra} bytes)."
        )
    preservados = set(spec.registos_preservados_chamado) - {"rsp", "sp"}
    alterados = {r.strip().lower() for r in registos_alterados}
    guardados = {r.strip().lower() for r in registos_preservados_guardados}
    nao_guardados = sorted((alterados & preservados) - guardados)
    if nao_guardados:
        raise ErroEmpacotamento(
            f"Registos preservados pelo chamado não salvaguardados na ABI "
            f"'{spec.identificador}': {', '.join(nao_guardados)}."
        )
