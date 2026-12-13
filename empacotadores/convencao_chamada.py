"""Re-exportação de compatibilidade para as convenções binárias de chamada movidas para `nucleo.convencao_chamada`."""

from __future__ import annotations

from nucleo.convencao_chamada import (
    CONVENCOES_ABI as CONVENCOES_ABI,
    ConvencaoChamadaABI as ConvencaoChamadaABI,
    calcular_reserva_pilha as calcular_reserva_pilha,
    inferir_abi_para_formato as inferir_abi_para_formato,
    obter_convencao_abi as obter_convencao_abi,
    validar_abi_resultado as validar_abi_resultado,
    validar_alinhamento_pilha as validar_alinhamento_pilha,
    validar_quadro_chamada as validar_quadro_chamada,
)

__all__ = [
    "CONVENCOES_ABI",
    "ConvencaoChamadaABI",
    "calcular_reserva_pilha",
    "inferir_abi_para_formato",
    "obter_convencao_abi",
    "validar_abi_resultado",
    "validar_alinhamento_pilha",
    "validar_quadro_chamada",
]
