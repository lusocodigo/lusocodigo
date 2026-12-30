"""Rotinas de arranque e gestão de arena de memória dinâmica em blocos do Nível 2.

Gera diretamente na representação intermédia do Nível 1 o ponto de entrada
do programa (`__inicio_lusocodigo`) e o alocador de memória dinâmica
baseado em grandes blocos pedidos ao sistema operativo, com:
- descritor de 32 octetos apontado por `base`:
  `[base + 0]`  ponteiro atual de alocação sequencial;
  `[base + 8]`  limite superior do bloco grande atual;
  `[base + 16]` cabeça da lista ligada de blocos livres;
  `[base + 24]` cabeça da lista ligada de grandes blocos do sistema operativo;
- reaproveitamento de blocos libertados com divisão e fusão
  adjacente;
- libertação automática de todos os grandes blocos ao terminar o programa.
"""

from __future__ import annotations

from typing import Protocol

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
from lusocodigo.nucleo.tabela import TabelaArquitetura

_VA_IAT_EXIT_PROCESS = 0x140001038
_VA_IAT_VIRTUAL_ALLOC = 0x140001048
_VA_IAT_VIRTUAL_FREE = 0x140001050


class _SuporteRuntimeN2(Protocol):
    alvo_so: str
    tabela: TabelaArquitetura
    _tem_ligacao_retorno: bool
    _eh_riscv: bool

    def _emitir(self, item: ItemPrograma) -> None: ...
    def _ajustar_pilha(self, delta: int) -> None: ...
    def _empilhar(self, reg: str) -> None: ...
    def _desempilhar(self, reg: str) -> None: ...
    def _regs_argumento(self) -> tuple[str, ...]: ...


def _inst(mnemonica: str, *operandos: object, linha: int = 0) -> InstrucaoMontagem:
    return InstrucaoMontagem(mnemonica=mnemonica, operandos=operandos, linha=linha)  # type: ignore[arg-type]


def _reg(nome: str) -> OperandoRegisto:
    return OperandoRegisto(nome)


def _imm(valor: int) -> OperandoImediato:
    return OperandoImediato(valor)


def _etq(nome: str) -> OperandoEtiqueta:
    return OperandoEtiqueta(nome)


def _mem(base: str, deslocamento: int = 0) -> OperandoMemoriaIndireta | OperandoMemoriaBaseDeslocamento:
    if deslocamento == 0:
        return OperandoMemoriaIndireta(base)
    return OperandoMemoriaBaseDeslocamento(base, deslocamento)


def gerar_arranque_n2(self: _SuporteRuntimeN2, usa_arena: bool, tem_fecho_som_windows: bool = False) -> None:
    """Emite a rotina `__inicio_lusocodigo` que inicializa a arena, chama `principal` e termina o processo."""
    self._emitir(DefinicaoEtiqueta("__inicio_lusocodigo"))
    eh_posix = self.alvo_so in {"linux_x86_64", "linux_arm64", "linux_riscv64", "macho"}
    eh_win64 = self.alvo_so == "windows_pe" and not self._tem_ligacao_retorno
    if not eh_posix:
        self._emitir(_inst("empilhar", _reg("ponteiro_base")))
        self._emitir(_inst("empilhar", _reg("base")))
        if self._tem_ligacao_retorno:
            self._emitir(_inst("empilhar", _reg("ligação_retorno")))
        else:
            self._emitir(_inst("empilhar", _reg("índice_origem")))
            self._emitir(_inst("empilhar", _reg("índice_destino")))
            self._emitir(_inst("subtrair", _reg("ponteiro_pilha"), _imm(8)))

    if usa_arena:
        self._ajustar_pilha(-32)
        self._emitir(_inst("mover_registo", _reg("base"), _reg("ponteiro_pilha")))
        self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0)))
        self._emitir(_inst("guardar_memória", _mem("base", 0), _reg("acumulador")))
        self._emitir(_inst("guardar_memória", _mem("base", 8), _reg("acumulador")))
        self._emitir(_inst("guardar_memória", _mem("base", 16), _reg("acumulador")))
        self._emitir(_inst("guardar_memória", _mem("base", 24), _reg("acumulador")))

    if eh_win64:
        self._emitir(_inst("subtrair", _reg("ponteiro_pilha"), _imm(32)))
    self._emitir(_inst("chamar_rotina", _etq("principal")))
    if eh_win64:
        self._emitir(_inst("somar", _reg("ponteiro_pilha"), _imm(32)))
        if tem_fecho_som_windows:
            self._emitir(_inst("empilhar", _reg("acumulador")))
            self._emitir(_inst("subtrair", _reg("ponteiro_pilha"), _imm(40)))
            self._emitir(_inst("chamar_rotina", _etq("__windows_fechar_todos_sons")))
            self._emitir(_inst("somar", _reg("ponteiro_pilha"), _imm(40)))
            self._emitir(_inst("desempilhar", _reg("acumulador")))

    if self.alvo_so == "linux_x86_64":
        if usa_arena:
            self._emitir(_inst("empilhar", _reg("acumulador")))
            self._emitir(_inst("chamar_rotina", _etq("__libertar_todos_slabs")))
            self._emitir(_inst("desempilhar", _reg("acumulador")))
        self._emitir(_inst("mover_registo", _reg("índice_destino"), _reg("acumulador")))
        self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(231)))
        self._emitir(_inst("chamada_sistema"))
        return

    if self.alvo_so == "linux_arm64":
        if usa_arena:
            self._emitir(_inst("empilhar", _reg("acumulador")))
            self._emitir(_inst("chamar_rotina", _etq("__libertar_todos_slabs")))
            self._emitir(_inst("desempilhar", _reg("acumulador")))
        self._emitir(_inst("mover_valor", _reg("registo_geral_8_64"), _imm(94)))
        self._emitir(_inst("chamada_sistema"))
        return

    if self.alvo_so == "linux_riscv64":
        if usa_arena:
            self._empilhar("acumulador")
            self._emitir(_inst("chamar_rotina", _etq("__libertar_todos_slabs")))
            self._desempilhar("acumulador")
        self._emitir(_inst("mover_valor", _reg("registo_geral_17_64"), _imm(94)))
        self._emitir(_inst("chamada_sistema"))
        return

    if self.alvo_so == "macho":
        if usa_arena:
            self._emitir(_inst("empilhar", _reg("acumulador")))
            self._emitir(_inst("chamar_rotina", _etq("__libertar_todos_slabs")))
            self._emitir(_inst("desempilhar", _reg("acumulador")))
        if self.tabela.metadados.identificador == "arm64":
            self._emitir(_inst("mover_valor", _reg("registo_geral_16_64"), _imm(1)))
        else:
            self._emitir(_inst("mover_registo", _reg("índice_destino"), _reg("acumulador")))
            self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0x2000001)))
        self._emitir(_inst("chamada_sistema"))
        return

    if usa_arena:
        self._emitir(_inst("empilhar", _reg("acumulador")))
        if eh_win64:
            self._emitir(_inst("subtrair", _reg("ponteiro_pilha"), _imm(8)))
        self._emitir(_inst("chamar_rotina", _etq("__libertar_todos_slabs")))
        if eh_win64:
            self._emitir(_inst("somar", _reg("ponteiro_pilha"), _imm(8)))
        self._emitir(_inst("desempilhar", _reg("acumulador")))
        self._emitir(_inst("somar", _reg("ponteiro_pilha"), _imm(32)))

    if eh_win64 and tem_fecho_som_windows:
        self._emitir(_inst("subtrair", _reg("ponteiro_pilha"), _imm(48)))
        self._emitir(_inst("e_lógico", _reg("ponteiro_pilha"), _imm(-16)))
        self._emitir(_inst("mover_registo", _reg("registo_contador_64"), _reg("acumulador")))
        self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(_VA_IAT_EXIT_PROCESS)))
        self._emitir(_inst("carregar_memória", _reg("acumulador"), _mem("acumulador", 0)))
        self._emitir(_inst("chamar_endereço", _reg("acumulador")))
        return

    if self._tem_ligacao_retorno:
        self._emitir(_inst("desempilhar", _reg("ligação_retorno")))
    else:
        self._emitir(_inst("somar", _reg("ponteiro_pilha"), _imm(8)))
        self._emitir(_inst("desempilhar", _reg("índice_destino")))
        self._emitir(_inst("desempilhar", _reg("índice_origem")))
    self._emitir(_inst("desempilhar", _reg("base")))
    self._emitir(_inst("desempilhar", _reg("ponteiro_base")))
    self._emitir(_inst("retornar"))

def gerar_rotinas_arena_n2(self: _SuporteRuntimeN2) -> None:
    """Emite as sub-rotinas `__alocar_memoria`, `__libertar_memoria` e `__libertar_todos_slabs`."""
    reg_arg1_abi = self._regs_argumento()[0]
    reg_acc = self.tabela.obter_nome_registo_especifico("acumulador")

    self._emitir(DefinicaoEtiqueta("__alocar_memoria"))
    if self.tabela.obter_nome_registo_especifico(reg_arg1_abi) != reg_acc:
        self._emitir(_inst("mover_registo", _reg("acumulador"), _reg(reg_arg1_abi)))

    if self._eh_riscv:
        self._emitir(_inst("saltar_se_maior_ou_igual", _reg("registo_geral_0_64"), _reg("acumulador"), _etq("__alocar_esgotado")))
    else:
        self._emitir(_inst("comparar", _reg("acumulador"), _imm(0)))
        self._emitir(_inst("saltar_se_menor_ou_igual", _etq("__alocar_esgotado")))
    # Guarda de transbordamento (overflow) superior antes de alinhar com +7 (rejeita > 2^60)
    self._emitir(_inst("mover_valor", _reg("contador"), _imm(1)))
    self._emitir(_inst("deslocar_esquerda", _reg("contador"), _imm(60)))
    if self._eh_riscv:
        self._emitir(_inst("saltar_se_menor", _reg("contador"), _reg("acumulador"), _etq("__alocar_esgotado")))
    else:
        self._emitir(_inst("comparar", _reg("acumulador"), _reg("contador")))
        self._emitir(_inst("saltar_se_acima", _etq("__alocar_esgotado")))

    # Alinha o tamanho pedido a múltiplos de 8 octetos, com mínimo de 16 octetos (área útil)
    self._emitir(_inst("somar", _reg("acumulador"), _imm(7)))
    self._emitir(_inst("deslocar_direita_aritmético", _reg("acumulador"), _imm(3)))
    self._emitir(_inst("deslocar_esquerda", _reg("acumulador"), _imm(3)))
    if self._eh_riscv:
        self._emitir(_inst("mover_valor", _reg("contador"), _imm(16)))
        self._emitir(_inst("saltar_se_maior_ou_igual", _reg("acumulador"), _reg("contador"), _etq("__alocar_tam_ok")))
    else:
        self._emitir(_inst("comparar", _reg("acumulador"), _imm(16)))
        self._emitir(_inst("saltar_se_maior_ou_igual", _etq("__alocar_tam_ok")))
    self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(16)))

    self._emitir(DefinicaoEtiqueta("__alocar_tam_ok"))
    self._emitir(_inst("mover_valor", _reg("índice_origem"), _imm(0)))
    self._emitir(_inst("carregar_memória", _reg("contador"), _mem("base", 16)))

    self._emitir(DefinicaoEtiqueta("__alocar_fl_ciclo"))
    if self._eh_riscv:
        self._emitir(_inst("saltar_se_igual", _reg("contador"), _reg("registo_geral_0_64"), _etq("__alocar_bump")))
    else:
        self._emitir(_inst("comparar", _reg("contador"), _imm(0)))
        self._emitir(_inst("saltar_se_igual", _etq("__alocar_bump")))
    self._emitir(_inst("carregar_memória", _reg("dados"), _mem("contador", 0)))
    if self._eh_riscv:
        self._emitir(_inst("saltar_se_maior_ou_igual", _reg("dados"), _reg("acumulador"), _etq("__alocar_fl_achou")))
    else:
        self._emitir(_inst("comparar", _reg("dados"), _reg("acumulador")))
        self._emitir(_inst("saltar_se_acima_ou_igual", _etq("__alocar_fl_achou")))
    self._emitir(_inst("mover_registo", _reg("índice_origem"), _reg("contador")))
    self._emitir(_inst("carregar_memória", _reg("contador"), _mem("contador", 8)))
    self._emitir(_inst("saltar", _etq("__alocar_fl_ciclo")))

    self._emitir(DefinicaoEtiqueta("__alocar_fl_achou"))
    # Divisão de bloco: se sobrarem >= 24 octetos (8 de cabeçalho + 16 úteis), divide o bloco
    self._emitir(_inst("subtrair", _reg("dados"), _reg("acumulador")))
    if self._eh_riscv:
        self._emitir(_inst("mover_valor", _reg("índice_destino"), _imm(24)))
        self._emitir(_inst("saltar_se_menor", _reg("dados"), _reg("índice_destino"), _etq("__alocar_fl_sem_split")))
    else:
        self._emitir(_inst("comparar", _reg("dados"), _imm(24)))
        self._emitir(_inst("saltar_se_abaixo", _etq("__alocar_fl_sem_split")))
    self._emitir(_inst("mover_registo", _reg("índice_destino"), _reg("contador")))
    self._emitir(_inst("somar", _reg("índice_destino"), _imm(8)))
    self._emitir(_inst("somar", _reg("índice_destino"), _reg("acumulador")))
    if self._eh_riscv:
        self._emitir(_inst("somar", _reg("dados"), _imm(-8)))
    else:
        self._emitir(_inst("subtrair", _reg("dados"), _imm(8)))
    self._emitir(_inst("guardar_memória", _mem("índice_destino", 0), _reg("dados")))
    self._emitir(_inst("carregar_memória", _reg("dados"), _mem("contador", 8)))
    self._emitir(_inst("guardar_memória", _mem("índice_destino", 8), _reg("dados")))
    self._emitir(_inst("guardar_memória", _mem("contador", 0), _reg("acumulador")))
    if self._eh_riscv:
        self._emitir(_inst("saltar_se_igual", _reg("índice_origem"), _reg("registo_geral_0_64"), _etq("__alocar_fl_split_cabeca")))
    else:
        self._emitir(_inst("comparar", _reg("índice_origem"), _imm(0)))
        self._emitir(_inst("saltar_se_igual", _etq("__alocar_fl_split_cabeca")))
    self._emitir(_inst("guardar_memória", _mem("índice_origem", 8), _reg("índice_destino")))
    self._emitir(_inst("saltar", _etq("__alocar_fl_retorno")))
    self._emitir(DefinicaoEtiqueta("__alocar_fl_split_cabeca"))
    self._emitir(_inst("guardar_memória", _mem("base", 16), _reg("índice_destino")))
    self._emitir(_inst("saltar", _etq("__alocar_fl_retorno")))

    self._emitir(DefinicaoEtiqueta("__alocar_fl_sem_split"))
    self._emitir(_inst("carregar_memória", _reg("dados"), _mem("contador", 8)))
    if self._eh_riscv:
        self._emitir(_inst("saltar_se_igual", _reg("índice_origem"), _reg("registo_geral_0_64"), _etq("__alocar_fl_cabeca")))
    else:
        self._emitir(_inst("comparar", _reg("índice_origem"), _imm(0)))
        self._emitir(_inst("saltar_se_igual", _etq("__alocar_fl_cabeca")))
    self._emitir(_inst("guardar_memória", _mem("índice_origem", 8), _reg("dados")))
    self._emitir(_inst("saltar", _etq("__alocar_fl_retorno")))

    self._emitir(DefinicaoEtiqueta("__alocar_fl_cabeca"))
    self._emitir(_inst("guardar_memória", _mem("base", 16), _reg("dados")))

    self._emitir(DefinicaoEtiqueta("__alocar_fl_retorno"))
    self._emitir(_inst("mover_registo", _reg("acumulador"), _reg("contador")))
    self._emitir(_inst("somar", _reg("acumulador"), _imm(8)))
    self._emitir(_inst("retornar"))

    self._emitir(DefinicaoEtiqueta("__alocar_bump"))
    self._emitir(_inst("mover_registo", _reg("índice_destino"), _reg("acumulador")))
    self._emitir(_inst("somar", _reg("índice_destino"), _imm(8)))
    self._emitir(_inst("carregar_memória", _reg("contador"), _mem("base", 0)))
    self._emitir(_inst("carregar_memória", _reg("dados"), _mem("base", 8)))
    self._emitir(_inst("subtrair", _reg("dados"), _reg("contador")))
    if self._eh_riscv:
        self._emitir(_inst("saltar_se_maior_ou_igual", _reg("dados"), _reg("índice_destino"), _etq("__alocar_bump_ok")))
    else:
        self._emitir(_inst("comparar", _reg("índice_destino"), _reg("dados")))
        self._emitir(_inst("saltar_se_abaixo_ou_igual", _etq("__alocar_bump_ok")))

    # Pede um novo bloco grande (bloco de memória) ao sistema operativo (mínimo 64 KiB ou pedido + 64, alinhado a 4 KiB)
    self._emitir(_inst("mover_valor", _reg("contador"), _imm(1)))
    self._emitir(_inst("deslocar_esquerda", _reg("contador"), _imm(16)))
    self._emitir(_inst("mover_registo", _reg("dados"), _reg("índice_destino")))
    self._emitir(_inst("somar", _reg("dados"), _imm(64)))
    if self._eh_riscv:
        self._emitir(_inst("saltar_se_maior_ou_igual", _reg("contador"), _reg("dados"), _etq("__alocar_slab_tam_ok")))
        self._emitir(_inst("mover_valor", _reg("contador"), _imm(1)))
        self._emitir(_inst("deslocar_esquerda", _reg("contador"), _imm(12)))
        self._emitir(_inst("somar", _reg("contador"), _imm(-1)))
        self._emitir(_inst("somar", _reg("dados"), _reg("contador")))
    else:
        self._emitir(_inst("comparar", _reg("dados"), _reg("contador")))
        self._emitir(_inst("saltar_se_abaixo_ou_igual", _etq("__alocar_slab_tam_ok")))
        self._emitir(_inst("somar", _reg("dados"), _imm(4095)))
    self._emitir(_inst("deslocar_direita_lógico", _reg("dados"), _imm(12)))
    self._emitir(_inst("deslocar_esquerda", _reg("dados"), _imm(12)))
    self._emitir(_inst("mover_registo", _reg("contador"), _reg("dados")))
    self._emitir(DefinicaoEtiqueta("__alocar_slab_tam_ok"))

    self._empilhar("acumulador")
    self._empilhar("contador")
    if self.alvo_so == "windows_pe":
        self._emitir(_inst("mover_registo", _reg("índice_origem"), _reg("ponteiro_pilha")))
        self._emitir(_inst("subtrair", _reg("ponteiro_pilha"), _imm(48)))
        self._emitir(_inst("e_lógico", _reg("ponteiro_pilha"), _imm(-16)))
        self._emitir(_inst("mover_registo", _reg("registo_dados_64"), _reg("contador")))
        self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(_VA_IAT_VIRTUAL_ALLOC)))
        self._emitir(_inst("carregar_memória", _reg("acumulador"), _mem("acumulador", 0)))
        self._emitir(_inst("mover_valor", _reg("registo_contador_64"), _imm(0)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_8_64"), _imm(0x3000)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_9_64"), _imm(0x04)))
        self._emitir(_inst("chamar_endereço", _reg("acumulador")))
        self._emitir(_inst("mover_registo", _reg("ponteiro_pilha"), _reg("índice_origem")))
        self._emitir(_inst("comparar", _reg("acumulador"), _imm(0)))
        self._emitir(_inst("saltar_se_igual", _etq("__alocar_slab_falhou")))
    elif self.alvo_so == "linux_arm64":
        self._emitir(_inst("mover_valor", _reg("registo_geral_0_64"), _imm(0)))
        self._emitir(_inst("mover_registo", _reg("registo_geral_1_64"), _reg("contador")))
        self._emitir(_inst("mover_valor", _reg("registo_geral_2_64"), _imm(3)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_3_64"), _imm(0x22)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_4_64"), _imm(1)))
        self._emitir(_inst("negar", _reg("registo_geral_4_64")))
        self._emitir(_inst("mover_valor", _reg("registo_geral_5_64"), _imm(0)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_8_64"), _imm(222)))
        self._emitir(_inst("chamada_sistema"))
        self._emitir(_inst("comparar", _reg("acumulador"), _imm(0)))
        self._emitir(_inst("saltar_se_menor", _etq("__alocar_slab_falhou")))
    elif self.alvo_so == "linux_riscv64":
        self._emitir(_inst("mover_valor", _reg("registo_geral_10_64"), _imm(0)))
        self._emitir(_inst("mover_registo", _reg("registo_geral_11_64"), _reg("contador")))
        self._emitir(_inst("mover_valor", _reg("registo_geral_12_64"), _imm(3)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_13_64"), _imm(0x22)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_14_64"), _imm(-1)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_15_64"), _imm(0)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_17_64"), _imm(222)))
        self._emitir(_inst("chamada_sistema"))
        self._emitir(_inst("saltar_se_menor", _reg("acumulador"), _reg("registo_geral_0_64"), _etq("__alocar_slab_falhou")))
    elif self.alvo_so == "macho":
        if self.tabela.metadados.identificador == "arm64":
            self._emitir(_inst("mover_valor", _reg("registo_geral_0_64"), _imm(0)))
            self._emitir(_inst("mover_registo", _reg("registo_geral_1_64"), _reg("contador")))
            self._emitir(_inst("mover_valor", _reg("registo_geral_2_64"), _imm(3)))
            self._emitir(_inst("mover_valor", _reg("registo_geral_3_64"), _imm(0x1002)))
            self._emitir(_inst("mover_valor", _reg("registo_geral_4_64"), _imm(1)))
            self._emitir(_inst("negar", _reg("registo_geral_4_64")))
            self._emitir(_inst("mover_valor", _reg("registo_geral_5_64"), _imm(0)))
            self._emitir(_inst("mover_valor", _reg("registo_geral_16_64"), _imm(197)))
        else:
            self._emitir(_inst("mover_valor", _reg("registo_índice_destino_64"), _imm(0)))
            self._emitir(_inst("mover_registo", _reg("registo_índice_origem_64"), _reg("contador")))
            self._emitir(_inst("mover_valor", _reg("registo_dados_64"), _imm(3)))
            self._emitir(_inst("mover_valor", _reg("registo_geral_10_64"), _imm(0x1002)))
            self._emitir(_inst("mover_valor", _reg("registo_geral_8_64"), _imm(-1)))
            self._emitir(_inst("mover_valor", _reg("registo_geral_9_64"), _imm(0)))
            self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0x20000C5)))
        self._emitir(_inst("chamada_sistema"))
        self._emitir(_inst("comparar", _reg("acumulador"), _imm(0)))
        self._emitir(_inst("saltar_se_menor", _etq("__alocar_slab_falhou")))
    else:
        self._emitir(_inst("mover_valor", _reg("registo_índice_destino_64"), _imm(0)))
        self._emitir(_inst("mover_registo", _reg("registo_índice_origem_64"), _reg("contador")))
        self._emitir(_inst("mover_valor", _reg("registo_dados_64"), _imm(3)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_10_64"), _imm(0x22)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_8_64"), _imm(-1)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_9_64"), _imm(0)))
        self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(9)))
        self._emitir(_inst("chamada_sistema"))
        self._emitir(_inst("comparar", _reg("acumulador"), _imm(0)))
        self._emitir(_inst("saltar_se_menor", _etq("__alocar_slab_falhou")))

    # Aproveita eventual sobra >= 24 octetos do bloco grande anterior na lista de blocos livres
    self._emitir(_inst("carregar_memória", _reg("índice_origem"), _mem("base", 0)))
    self._emitir(_inst("carregar_memória", _reg("dados"), _mem("base", 8)))
    self._emitir(_inst("subtrair", _reg("dados"), _reg("índice_origem")))
    if self._eh_riscv:
        self._emitir(_inst("mover_valor", _reg("índice_destino"), _imm(24)))
        self._emitir(_inst("saltar_se_menor", _reg("dados"), _reg("índice_destino"), _etq("__alocar_sem_sobra_slab")))
        self._emitir(_inst("somar", _reg("dados"), _imm(-8)))
    else:
        self._emitir(_inst("comparar", _reg("dados"), _imm(24)))
        self._emitir(_inst("saltar_se_abaixo", _etq("__alocar_sem_sobra_slab")))
        self._emitir(_inst("subtrair", _reg("dados"), _imm(8)))
    self._emitir(_inst("guardar_memória", _mem("índice_origem", 0), _reg("dados")))
    self._emitir(_inst("carregar_memória", _reg("dados"), _mem("base", 16)))
    self._emitir(_inst("guardar_memória", _mem("índice_origem", 8), _reg("dados")))
    self._emitir(_inst("guardar_memória", _mem("base", 16), _reg("índice_origem")))
    self._emitir(DefinicaoEtiqueta("__alocar_sem_sobra_slab"))

    self._emitir(_inst("mover_registo", _reg("dados"), _reg("acumulador")))
    self._desempilhar("contador")
    self._desempilhar("acumulador")
    # Cabeçalho de 16 octetos do novo bloco grande (bloco de memória): [bloco_anterior, tamanho_do_bloco]
    self._emitir(_inst("carregar_memória", _reg("índice_origem"), _mem("base", 24)))
    self._emitir(_inst("guardar_memória", _mem("dados", 0), _reg("índice_origem")))
    self._emitir(_inst("guardar_memória", _mem("dados", 8), _reg("contador")))
    self._emitir(_inst("guardar_memória", _mem("base", 24), _reg("dados")))
    self._emitir(_inst("mover_registo", _reg("índice_origem"), _reg("dados")))
    self._emitir(_inst("somar", _reg("índice_origem"), _imm(16)))
    self._emitir(_inst("guardar_memória", _mem("base", 0), _reg("índice_origem")))
    self._emitir(_inst("somar", _reg("dados"), _reg("contador")))
    self._emitir(_inst("guardar_memória", _mem("base", 8), _reg("dados")))
    self._emitir(_inst("mover_registo", _reg("índice_destino"), _reg("acumulador")))
    self._emitir(_inst("somar", _reg("índice_destino"), _imm(8)))
    self._emitir(_inst("carregar_memória", _reg("contador"), _mem("base", 0)))

    self._emitir(DefinicaoEtiqueta("__alocar_bump_ok"))
    self._emitir(_inst("guardar_memória", _mem("contador", 0), _reg("acumulador")))
    self._emitir(_inst("mover_registo", _reg("dados"), _reg("contador")))
    self._emitir(_inst("somar", _reg("dados"), _reg("índice_destino")))
    self._emitir(_inst("guardar_memória", _mem("base", 0), _reg("dados")))
    self._emitir(_inst("mover_registo", _reg("acumulador"), _reg("contador")))
    self._emitir(_inst("somar", _reg("acumulador"), _imm(8)))
    self._emitir(_inst("retornar"))

    self._emitir(DefinicaoEtiqueta("__alocar_slab_falhou"))
    self._desempilhar("contador")
    self._desempilhar("acumulador")
    self._emitir(DefinicaoEtiqueta("__alocar_esgotado"))
    self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0)))
    self._emitir(_inst("retornar"))

    self._emitir(DefinicaoEtiqueta("__libertar_memoria"))
    if self.tabela.obter_nome_registo_especifico(reg_arg1_abi) != reg_acc:
        self._emitir(_inst("mover_registo", _reg("acumulador"), _reg(reg_arg1_abi)))
    if self._eh_riscv:
        self._emitir(_inst("saltar_se_igual", _reg("acumulador"), _reg("registo_geral_0_64"), _etq("__libertar_fim")))
        self._emitir(_inst("somar", _reg("acumulador"), _imm(-8)))
    else:
        self._emitir(_inst("comparar", _reg("acumulador"), _imm(0)))
        self._emitir(_inst("saltar_se_igual", _etq("__libertar_fim")))
        self._emitir(_inst("subtrair", _reg("acumulador"), _imm(8)))
    # Evita ciclos na lista de blocos livres em caso de dupla libertação
    self._emitir(_inst("carregar_memória", _reg("contador"), _mem("base", 16)))
    self._emitir(DefinicaoEtiqueta("__libertar_check_ciclo"))
    if self._eh_riscv:
        self._emitir(_inst("saltar_se_igual", _reg("contador"), _reg("registo_geral_0_64"), _etq("__libertar_inserir")))
        self._emitir(_inst("saltar_se_igual", _reg("contador"), _reg("acumulador"), _etq("__libertar_fim")))
    else:
        self._emitir(_inst("comparar", _reg("contador"), _imm(0)))
        self._emitir(_inst("saltar_se_igual", _etq("__libertar_inserir")))
        self._emitir(_inst("comparar", _reg("contador"), _reg("acumulador")))
        self._emitir(_inst("saltar_se_igual", _etq("__libertar_fim")))
    self._emitir(_inst("carregar_memória", _reg("contador"), _mem("contador", 8)))
    self._emitir(_inst("saltar", _etq("__libertar_check_ciclo")))
    self._emitir(DefinicaoEtiqueta("__libertar_inserir"))
    self._emitir(_inst("carregar_memória", _reg("contador"), _mem("base", 16)))
    if self._eh_riscv:
        self._emitir(_inst("saltar_se_igual", _reg("contador"), _reg("registo_geral_0_64"), _etq("__libertar_sem_coalesce")))
    else:
        self._emitir(_inst("comparar", _reg("contador"), _imm(0)))
        self._emitir(_inst("saltar_se_igual", _etq("__libertar_sem_coalesce")))
    # Fusão adjacente com o bloco que se encontra na cabeça da lista de blocos livres
    self._emitir(_inst("carregar_memória", _reg("dados"), _mem("acumulador", 0)))
    self._emitir(_inst("mover_registo", _reg("índice_origem"), _reg("acumulador")))
    self._emitir(_inst("somar", _reg("índice_origem"), _imm(8)))
    self._emitir(_inst("somar", _reg("índice_origem"), _reg("dados")))
    if self._eh_riscv:
        self._emitir(_inst("saltar_se_diferente", _reg("índice_origem"), _reg("contador"), _etq("__libertar_sem_coalesce")))
    else:
        self._emitir(_inst("comparar", _reg("índice_origem"), _reg("contador")))
        self._emitir(_inst("saltar_se_diferente", _etq("__libertar_sem_coalesce")))
    self._emitir(_inst("carregar_memória", _reg("índice_destino"), _mem("contador", 0)))
    self._emitir(_inst("somar", _reg("dados"), _imm(8)))
    self._emitir(_inst("somar", _reg("dados"), _reg("índice_destino")))
    self._emitir(_inst("guardar_memória", _mem("acumulador", 0), _reg("dados")))
    self._emitir(_inst("carregar_memória", _reg("dados"), _mem("contador", 8)))
    self._emitir(_inst("guardar_memória", _mem("acumulador", 8), _reg("dados")))
    self._emitir(_inst("guardar_memória", _mem("base", 16), _reg("acumulador")))
    self._emitir(_inst("saltar", _etq("__libertar_fim")))
    self._emitir(DefinicaoEtiqueta("__libertar_sem_coalesce"))
    self._emitir(_inst("guardar_memória", _mem("acumulador", 8), _reg("contador")))
    self._emitir(_inst("guardar_memória", _mem("base", 16), _reg("acumulador")))
    self._emitir(DefinicaoEtiqueta("__libertar_fim"))
    self._emitir(_inst("retornar"))

    self._emitir(DefinicaoEtiqueta("__libertar_todos_slabs"))
    self._emitir(_inst("carregar_memória", _reg("índice_origem"), _mem("base", 24)))
    self._emitir(DefinicaoEtiqueta("__libertar_slabs_ciclo"))
    if self._eh_riscv:
        self._emitir(_inst("saltar_se_igual", _reg("índice_origem"), _reg("registo_geral_0_64"), _etq("__libertar_slabs_fim")))
    else:
        self._emitir(_inst("comparar", _reg("índice_origem"), _imm(0)))
        self._emitir(_inst("saltar_se_igual", _etq("__libertar_slabs_fim")))
    self._emitir(_inst("carregar_memória", _reg("dados"), _mem("índice_origem", 0)))
    self._emitir(_inst("carregar_memória", _reg("contador"), _mem("índice_origem", 8)))
    self._empilhar("dados")
    if self.alvo_so == "windows_pe":
        self._emitir(_inst("empilhar", _reg("índice_origem")))
        self._emitir(_inst("subtrair", _reg("ponteiro_pilha"), _imm(40)))
        self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(_VA_IAT_VIRTUAL_FREE)))
        self._emitir(_inst("carregar_memória", _reg("acumulador"), _mem("acumulador", 0)))
        self._emitir(_inst("mover_registo", _reg("registo_contador_64"), _reg("índice_origem")))
        self._emitir(_inst("mover_valor", _reg("registo_dados_64"), _imm(0)))
        self._emitir(_inst("mover_valor", _reg("registo_geral_8_64"), _imm(0x8000)))
        self._emitir(_inst("chamar_endereço", _reg("acumulador")))
        self._emitir(_inst("somar", _reg("ponteiro_pilha"), _imm(40)))
        self._emitir(_inst("desempilhar", _reg("índice_origem")))
    elif self.alvo_so == "linux_arm64":
        self._emitir(_inst("mover_registo", _reg("registo_geral_0_64"), _reg("índice_origem")))
        self._emitir(_inst("mover_registo", _reg("registo_geral_1_64"), _reg("contador")))
        self._emitir(_inst("mover_valor", _reg("registo_geral_8_64"), _imm(215)))
        self._emitir(_inst("chamada_sistema"))
    elif self.alvo_so == "linux_riscv64":
        self._emitir(_inst("mover_registo", _reg("registo_geral_10_64"), _reg("índice_origem")))
        self._emitir(_inst("mover_registo", _reg("registo_geral_11_64"), _reg("contador")))
        self._emitir(_inst("mover_valor", _reg("registo_geral_17_64"), _imm(215)))
        self._emitir(_inst("chamada_sistema"))
    elif self.alvo_so == "macho":
        if self.tabela.metadados.identificador == "arm64":
            self._emitir(_inst("mover_registo", _reg("registo_geral_0_64"), _reg("índice_origem")))
            self._emitir(_inst("mover_registo", _reg("registo_geral_1_64"), _reg("contador")))
            self._emitir(_inst("mover_valor", _reg("registo_geral_16_64"), _imm(73)))
        else:
            self._emitir(_inst("mover_registo", _reg("registo_índice_destino_64"), _reg("índice_origem")))
            self._emitir(_inst("mover_registo", _reg("registo_índice_origem_64"), _reg("contador")))
            self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0x2000049)))
        self._emitir(_inst("chamada_sistema"))
    else:
        self._emitir(_inst("mover_registo", _reg("registo_índice_destino_64"), _reg("índice_origem")))
        self._emitir(_inst("mover_registo", _reg("registo_índice_origem_64"), _reg("contador")))
        self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(11)))
        self._emitir(_inst("chamada_sistema"))
    self._desempilhar("índice_origem")
    self._emitir(_inst("saltar", _etq("__libertar_slabs_ciclo")))
    self._emitir(DefinicaoEtiqueta("__libertar_slabs_fim"))
    self._emitir(_inst("retornar"))
