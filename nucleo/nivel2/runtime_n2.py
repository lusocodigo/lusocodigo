"""Rotinas de arranque e gestão de arena de memória do runtime Nível 2."""

from __future__ import annotations

from typing import Protocol

from nucleo.modelo_ir import (
    DefinicaoEtiqueta,
    InstrucaoMontagem,
    ItemPrograma,
    OperandoEtiqueta,
    OperandoImediato,
    OperandoMemoriaBaseDeslocamento,
    OperandoMemoriaIndireta,
    OperandoRegisto,
)
from nucleo.tabela import TabelaArquitetura

_TAMANHO_ARENA_BLOCO = 4080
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


def gerar_arranque_n2(self: _SuporteRuntimeN2, usa_arena: bool) -> None:
    self._emitir(DefinicaoEtiqueta("__inicio_lusocodigo"))
    eh_posix = self.alvo_so in {"linux_x86_64", "linux_arm64", "linux_riscv64", "macho"}
    eh_win64 = self.alvo_so == "windows_pe" and not self._tem_ligacao_retorno
    if not eh_posix:
        self._emitir(_inst("EMPILHAR", _reg("PONTEIRO_BASE")))
        self._emitir(_inst("EMPILHAR", _reg("BASE")))
        if self._tem_ligacao_retorno:
            self._emitir(_inst("EMPILHAR", _reg("LIGAÇÃO_RETORNO")))
        else:
            self._emitir(_inst("EMPILHAR", _reg("ÍNDICE_ORIGEM")))
            self._emitir(_inst("EMPILHAR", _reg("ÍNDICE_DESTINO")))
            self._emitir(_inst("SUBTRAIR", _reg("PONTEIRO_PILHA"), _imm(8)))

    if usa_arena:
        self._ajustar_pilha(-32)
        self._emitir(_inst("MOVER_REGISTO", _reg("BASE"), _reg("PONTEIRO_PILHA")))
        self._emitir(_inst("MOVER_VALOR", _reg("ACUMULADOR"), _imm(0)))
        self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 0), _reg("ACUMULADOR")))
        self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 8), _reg("ACUMULADOR")))
        self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 16), _reg("ACUMULADOR")))
        self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 24), _reg("ACUMULADOR")))

    if eh_win64:
        self._emitir(_inst("SUBTRAIR", _reg("PONTEIRO_PILHA"), _imm(32)))
    self._emitir(_inst("CHAMAR_ROTINA", _etq("principal")))
    if eh_win64:
        self._emitir(_inst("SOMAR", _reg("PONTEIRO_PILHA"), _imm(32)))

    if self.alvo_so == "linux_x86_64":
        if usa_arena:
            self._emitir(_inst("EMPILHAR", _reg("ACUMULADOR")))
            self._emitir(_inst("CHAMAR_ROTINA", _etq("__libertar_todos_slabs")))
            self._emitir(_inst("DESEMPILHAR", _reg("ACUMULADOR")))
        self._emitir(_inst("MOVER_REGISTO", _reg("ÍNDICE_DESTINO"), _reg("ACUMULADOR")))
        self._emitir(_inst("MOVER_VALOR", _reg("ACUMULADOR"), _imm(231)))
        self._emitir(_inst("CHAMADA_SISTEMA"))
        return

    if self.alvo_so == "linux_arm64":
        if usa_arena:
            self._emitir(_inst("EMPILHAR", _reg("ACUMULADOR")))
            self._emitir(_inst("CHAMAR_ROTINA", _etq("__libertar_todos_slabs")))
            self._emitir(_inst("DESEMPILHAR", _reg("ACUMULADOR")))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X8_64"), _imm(94)))
        self._emitir(_inst("CHAMADA_SISTEMA"))
        return

    if self.alvo_so == "linux_riscv64":
        if usa_arena:
            self._empilhar("ACUMULADOR")
            self._emitir(_inst("CHAMAR_ROTINA", _etq("__libertar_todos_slabs")))
            self._desempilhar("ACUMULADOR")
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X17_64"), _imm(94)))
        self._emitir(_inst("CHAMADA_SISTEMA"))
        return

    if self.alvo_so == "macho":
        if usa_arena:
            self._emitir(_inst("EMPILHAR", _reg("ACUMULADOR")))
            self._emitir(_inst("CHAMAR_ROTINA", _etq("__libertar_todos_slabs")))
            self._emitir(_inst("DESEMPILHAR", _reg("ACUMULADOR")))
        if self.tabela.metadados.identificador == "arm64":
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X16_64"), _imm(1)))
        else:
            self._emitir(_inst("MOVER_REGISTO", _reg("ÍNDICE_DESTINO"), _reg("ACUMULADOR")))
            self._emitir(_inst("MOVER_VALOR", _reg("ACUMULADOR"), _imm(0x2000001)))
        self._emitir(_inst("CHAMADA_SISTEMA"))
        return

    if usa_arena:
        self._emitir(_inst("EMPILHAR", _reg("ACUMULADOR")))
        if eh_win64:
            self._emitir(_inst("SUBTRAIR", _reg("PONTEIRO_PILHA"), _imm(8)))
        self._emitir(_inst("CHAMAR_ROTINA", _etq("__libertar_todos_slabs")))
        if eh_win64:
            self._emitir(_inst("SOMAR", _reg("PONTEIRO_PILHA"), _imm(8)))
        self._emitir(_inst("DESEMPILHAR", _reg("ACUMULADOR")))
        self._emitir(_inst("SOMAR", _reg("PONTEIRO_PILHA"), _imm(32)))

    if self._tem_ligacao_retorno:
        self._emitir(_inst("DESEMPILHAR", _reg("LIGAÇÃO_RETORNO")))
    else:
        self._emitir(_inst("SOMAR", _reg("PONTEIRO_PILHA"), _imm(8)))
        self._emitir(_inst("DESEMPILHAR", _reg("ÍNDICE_DESTINO")))
        self._emitir(_inst("DESEMPILHAR", _reg("ÍNDICE_ORIGEM")))
    self._emitir(_inst("DESEMPILHAR", _reg("BASE")))
    self._emitir(_inst("DESEMPILHAR", _reg("PONTEIRO_BASE")))
    self._emitir(_inst("RETORNAR"))

def gerar_rotinas_arena_n2(self: _SuporteRuntimeN2) -> None:
    reg_arg1_abi = self._regs_argumento()[0]
    reg_acc = self.tabela.obter_nome_registo_especifico("ACUMULADOR")

    self._emitir(DefinicaoEtiqueta("__alocar_memoria"))
    if self.tabela.obter_nome_registo_especifico(reg_arg1_abi) != reg_acc:
        self._emitir(_inst("MOVER_REGISTO", _reg("ACUMULADOR"), _reg(reg_arg1_abi)))

    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_MAIOR_OU_IGUAL", _reg("REGISTO_X0_64"), _reg("ACUMULADOR"), _etq("__alocar_esgotado")))
    else:
        self._emitir(_inst("COMPARAR", _reg("ACUMULADOR"), _imm(0)))
        self._emitir(_inst("SALTAR_SE_MENOR_OU_IGUAL", _etq("__alocar_esgotado")))
    # Guarda de overflow superior antes de +7 (rejeita > 2^60)
    self._emitir(_inst("MOVER_VALOR", _reg("CONTADOR"), _imm(1)))
    self._emitir(_inst("DESLOCAR_ESQUERDA", _reg("CONTADOR"), _imm(60)))
    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_MENOR", _reg("CONTADOR"), _reg("ACUMULADOR"), _etq("__alocar_esgotado")))
    else:
        self._emitir(_inst("COMPARAR", _reg("ACUMULADOR"), _reg("CONTADOR")))
        self._emitir(_inst("SALTAR_SE_ACIMA", _etq("__alocar_esgotado")))

    # Alinhar a 8 bytes com mínimo de 16 bytes
    self._emitir(_inst("SOMAR", _reg("ACUMULADOR"), _imm(7)))
    self._emitir(_inst("DESLOCAR_DIREITA_ARITMÉTICO", _reg("ACUMULADOR"), _imm(3)))
    self._emitir(_inst("DESLOCAR_ESQUERDA", _reg("ACUMULADOR"), _imm(3)))
    if self._eh_riscv:
        self._emitir(_inst("MOVER_VALOR", _reg("CONTADOR"), _imm(16)))
        self._emitir(_inst("SALTAR_SE_MAIOR_OU_IGUAL", _reg("ACUMULADOR"), _reg("CONTADOR"), _etq("__alocar_tam_ok")))
    else:
        self._emitir(_inst("COMPARAR", _reg("ACUMULADOR"), _imm(16)))
        self._emitir(_inst("SALTAR_SE_MAIOR_OU_IGUAL", _etq("__alocar_tam_ok")))
    self._emitir(_inst("MOVER_VALOR", _reg("ACUMULADOR"), _imm(16)))

    self._emitir(DefinicaoEtiqueta("__alocar_tam_ok"))
    self._emitir(_inst("MOVER_VALOR", _reg("ÍNDICE_ORIGEM"), _imm(0)))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("CONTADOR"), _mem("BASE", 16)))

    self._emitir(DefinicaoEtiqueta("__alocar_fl_ciclo"))
    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_IGUAL", _reg("CONTADOR"), _reg("REGISTO_X0_64"), _etq("__alocar_bump")))
    else:
        self._emitir(_inst("COMPARAR", _reg("CONTADOR"), _imm(0)))
        self._emitir(_inst("SALTAR_SE_IGUAL", _etq("__alocar_bump")))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("DADOS"), _mem("CONTADOR", 0)))
    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_MAIOR_OU_IGUAL", _reg("DADOS"), _reg("ACUMULADOR"), _etq("__alocar_fl_achou")))
    else:
        self._emitir(_inst("COMPARAR", _reg("DADOS"), _reg("ACUMULADOR")))
        self._emitir(_inst("SALTAR_SE_ACIMA_OU_IGUAL", _etq("__alocar_fl_achou")))
    self._emitir(_inst("MOVER_REGISTO", _reg("ÍNDICE_ORIGEM"), _reg("CONTADOR")))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("CONTADOR"), _mem("CONTADOR", 8)))
    self._emitir(_inst("SALTAR", _etq("__alocar_fl_ciclo")))

    self._emitir(DefinicaoEtiqueta("__alocar_fl_achou"))
    # Splitting: se sobra >= 24 bytes (8B cabeçalho + 16B payload), divide o bloco
    self._emitir(_inst("SUBTRAIR", _reg("DADOS"), _reg("ACUMULADOR")))
    if self._eh_riscv:
        self._emitir(_inst("MOVER_VALOR", _reg("ÍNDICE_DESTINO"), _imm(24)))
        self._emitir(_inst("SALTAR_SE_MENOR", _reg("DADOS"), _reg("ÍNDICE_DESTINO"), _etq("__alocar_fl_sem_split")))
    else:
        self._emitir(_inst("COMPARAR", _reg("DADOS"), _imm(24)))
        self._emitir(_inst("SALTAR_SE_ABAIXO", _etq("__alocar_fl_sem_split")))
    self._emitir(_inst("MOVER_REGISTO", _reg("ÍNDICE_DESTINO"), _reg("CONTADOR")))
    self._emitir(_inst("SOMAR", _reg("ÍNDICE_DESTINO"), _imm(8)))
    self._emitir(_inst("SOMAR", _reg("ÍNDICE_DESTINO"), _reg("ACUMULADOR")))
    if self._eh_riscv:
        self._emitir(_inst("SOMAR", _reg("DADOS"), _imm(-8)))
    else:
        self._emitir(_inst("SUBTRAIR", _reg("DADOS"), _imm(8)))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("ÍNDICE_DESTINO", 0), _reg("DADOS")))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("DADOS"), _mem("CONTADOR", 8)))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("ÍNDICE_DESTINO", 8), _reg("DADOS")))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("CONTADOR", 0), _reg("ACUMULADOR")))
    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_IGUAL", _reg("ÍNDICE_ORIGEM"), _reg("REGISTO_X0_64"), _etq("__alocar_fl_split_cabeca")))
    else:
        self._emitir(_inst("COMPARAR", _reg("ÍNDICE_ORIGEM"), _imm(0)))
        self._emitir(_inst("SALTAR_SE_IGUAL", _etq("__alocar_fl_split_cabeca")))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("ÍNDICE_ORIGEM", 8), _reg("ÍNDICE_DESTINO")))
    self._emitir(_inst("SALTAR", _etq("__alocar_fl_retorno")))
    self._emitir(DefinicaoEtiqueta("__alocar_fl_split_cabeca"))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 16), _reg("ÍNDICE_DESTINO")))
    self._emitir(_inst("SALTAR", _etq("__alocar_fl_retorno")))

    self._emitir(DefinicaoEtiqueta("__alocar_fl_sem_split"))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("DADOS"), _mem("CONTADOR", 8)))
    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_IGUAL", _reg("ÍNDICE_ORIGEM"), _reg("REGISTO_X0_64"), _etq("__alocar_fl_cabeca")))
    else:
        self._emitir(_inst("COMPARAR", _reg("ÍNDICE_ORIGEM"), _imm(0)))
        self._emitir(_inst("SALTAR_SE_IGUAL", _etq("__alocar_fl_cabeca")))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("ÍNDICE_ORIGEM", 8), _reg("DADOS")))
    self._emitir(_inst("SALTAR", _etq("__alocar_fl_retorno")))

    self._emitir(DefinicaoEtiqueta("__alocar_fl_cabeca"))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 16), _reg("DADOS")))

    self._emitir(DefinicaoEtiqueta("__alocar_fl_retorno"))
    self._emitir(_inst("MOVER_REGISTO", _reg("ACUMULADOR"), _reg("CONTADOR")))
    self._emitir(_inst("SOMAR", _reg("ACUMULADOR"), _imm(8)))
    self._emitir(_inst("RETORNAR"))

    self._emitir(DefinicaoEtiqueta("__alocar_bump"))
    self._emitir(_inst("MOVER_REGISTO", _reg("ÍNDICE_DESTINO"), _reg("ACUMULADOR")))
    self._emitir(_inst("SOMAR", _reg("ÍNDICE_DESTINO"), _imm(8)))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("CONTADOR"), _mem("BASE", 0)))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("DADOS"), _mem("BASE", 8)))
    self._emitir(_inst("SUBTRAIR", _reg("DADOS"), _reg("CONTADOR")))
    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_MAIOR_OU_IGUAL", _reg("DADOS"), _reg("ÍNDICE_DESTINO"), _etq("__alocar_bump_ok")))
    else:
        self._emitir(_inst("COMPARAR", _reg("ÍNDICE_DESTINO"), _reg("DADOS")))
        self._emitir(_inst("SALTAR_SE_ABAIXO_OU_IGUAL", _etq("__alocar_bump_ok")))

    # Pedir novo slab ao SO (mínimo 64 KiB ou needed + 64 alinhado a 4 KiB)
    self._emitir(_inst("MOVER_VALOR", _reg("CONTADOR"), _imm(1)))
    self._emitir(_inst("DESLOCAR_ESQUERDA", _reg("CONTADOR"), _imm(16)))
    self._emitir(_inst("MOVER_REGISTO", _reg("DADOS"), _reg("ÍNDICE_DESTINO")))
    self._emitir(_inst("SOMAR", _reg("DADOS"), _imm(64)))
    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_MAIOR_OU_IGUAL", _reg("CONTADOR"), _reg("DADOS"), _etq("__alocar_slab_tam_ok")))
        self._emitir(_inst("MOVER_VALOR", _reg("CONTADOR"), _imm(1)))
        self._emitir(_inst("DESLOCAR_ESQUERDA", _reg("CONTADOR"), _imm(12)))
        self._emitir(_inst("SOMAR", _reg("CONTADOR"), _imm(-1)))
        self._emitir(_inst("SOMAR", _reg("DADOS"), _reg("CONTADOR")))
    else:
        self._emitir(_inst("COMPARAR", _reg("DADOS"), _reg("CONTADOR")))
        self._emitir(_inst("SALTAR_SE_ABAIXO_OU_IGUAL", _etq("__alocar_slab_tam_ok")))
        self._emitir(_inst("SOMAR", _reg("DADOS"), _imm(4095)))
    self._emitir(_inst("DESLOCAR_DIREITA_LÓGICO", _reg("DADOS"), _imm(12)))
    self._emitir(_inst("DESLOCAR_ESQUERDA", _reg("DADOS"), _imm(12)))
    self._emitir(_inst("MOVER_REGISTO", _reg("CONTADOR"), _reg("DADOS")))
    self._emitir(DefinicaoEtiqueta("__alocar_slab_tam_ok"))

    self._empilhar("ACUMULADOR")
    self._empilhar("CONTADOR")
    if self.alvo_so == "windows_pe":
        self._emitir(_inst("MOVER_REGISTO", _reg("ÍNDICE_ORIGEM"), _reg("PONTEIRO_PILHA")))
        self._emitir(_inst("SUBTRAIR", _reg("PONTEIRO_PILHA"), _imm(48)))
        self._emitir(_inst("E_LÓGICO", _reg("PONTEIRO_PILHA"), _imm(-16)))
        self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_RDX_64"), _reg("CONTADOR")))
        self._emitir(_inst("MOVER_VALOR", _reg("ACUMULADOR"), _imm(_VA_IAT_VIRTUAL_ALLOC)))
        self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("ACUMULADOR"), _mem("ACUMULADOR", 0)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_RCX_64"), _imm(0)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_R8_64"), _imm(0x3000)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_R9_64"), _imm(0x04)))
        self._emitir(_inst("CHAMAR_ENDEREÇO", _reg("ACUMULADOR")))
        self._emitir(_inst("MOVER_REGISTO", _reg("PONTEIRO_PILHA"), _reg("ÍNDICE_ORIGEM")))
        self._emitir(_inst("COMPARAR", _reg("ACUMULADOR"), _imm(0)))
        self._emitir(_inst("SALTAR_SE_IGUAL", _etq("__alocar_slab_falhou")))
    elif self.alvo_so == "linux_arm64":
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X0_64"), _imm(0)))
        self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_X1_64"), _reg("CONTADOR")))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X2_64"), _imm(3)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X3_64"), _imm(0x22)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X4_64"), _imm(1)))
        self._emitir(_inst("NEGAR", _reg("REGISTO_X4_64")))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X5_64"), _imm(0)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X8_64"), _imm(222)))
        self._emitir(_inst("CHAMADA_SISTEMA"))
        self._emitir(_inst("COMPARAR", _reg("ACUMULADOR"), _imm(0)))
        self._emitir(_inst("SALTAR_SE_MENOR", _etq("__alocar_slab_falhou")))
    elif self.alvo_so == "linux_riscv64":
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X10_64"), _imm(0)))
        self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_X11_64"), _reg("CONTADOR")))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X12_64"), _imm(3)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X13_64"), _imm(0x22)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X14_64"), _imm(-1)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X15_64"), _imm(0)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X17_64"), _imm(222)))
        self._emitir(_inst("CHAMADA_SISTEMA"))
        self._emitir(_inst("SALTAR_SE_MENOR", _reg("ACUMULADOR"), _reg("REGISTO_X0_64"), _etq("__alocar_slab_falhou")))
    elif self.alvo_so == "macho":
        if self.tabela.metadados.identificador == "arm64":
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X0_64"), _imm(0)))
            self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_X1_64"), _reg("CONTADOR")))
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X2_64"), _imm(3)))
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X3_64"), _imm(0x1002)))
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X4_64"), _imm(1)))
            self._emitir(_inst("NEGAR", _reg("REGISTO_X4_64")))
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X5_64"), _imm(0)))
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X16_64"), _imm(197)))
        else:
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_RDI_64"), _imm(0)))
            self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_RSI_64"), _reg("CONTADOR")))
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_RDX_64"), _imm(3)))
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_R10_64"), _imm(0x1002)))
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_R8_64"), _imm(-1)))
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_R9_64"), _imm(0)))
            self._emitir(_inst("MOVER_VALOR", _reg("ACUMULADOR"), _imm(0x20000C5)))
        self._emitir(_inst("CHAMADA_SISTEMA"))
        self._emitir(_inst("COMPARAR", _reg("ACUMULADOR"), _imm(0)))
        self._emitir(_inst("SALTAR_SE_MENOR", _etq("__alocar_slab_falhou")))
    else:
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_RDI_64"), _imm(0)))
        self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_RSI_64"), _reg("CONTADOR")))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_RDX_64"), _imm(3)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_R10_64"), _imm(0x22)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_R8_64"), _imm(-1)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_R9_64"), _imm(0)))
        self._emitir(_inst("MOVER_VALOR", _reg("ACUMULADOR"), _imm(9)))
        self._emitir(_inst("CHAMADA_SISTEMA"))
        self._emitir(_inst("COMPARAR", _reg("ACUMULADOR"), _imm(0)))
        self._emitir(_inst("SALTAR_SE_MENOR", _etq("__alocar_slab_falhou")))

    # Aproveitar eventual sobra >= 24 bytes do slab anterior na free-list
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("ÍNDICE_ORIGEM"), _mem("BASE", 0)))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("DADOS"), _mem("BASE", 8)))
    self._emitir(_inst("SUBTRAIR", _reg("DADOS"), _reg("ÍNDICE_ORIGEM")))
    if self._eh_riscv:
        self._emitir(_inst("MOVER_VALOR", _reg("ÍNDICE_DESTINO"), _imm(24)))
        self._emitir(_inst("SALTAR_SE_MENOR", _reg("DADOS"), _reg("ÍNDICE_DESTINO"), _etq("__alocar_sem_sobra_slab")))
        self._emitir(_inst("SOMAR", _reg("DADOS"), _imm(-8)))
    else:
        self._emitir(_inst("COMPARAR", _reg("DADOS"), _imm(24)))
        self._emitir(_inst("SALTAR_SE_ABAIXO", _etq("__alocar_sem_sobra_slab")))
        self._emitir(_inst("SUBTRAIR", _reg("DADOS"), _imm(8)))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("ÍNDICE_ORIGEM", 0), _reg("DADOS")))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("DADOS"), _mem("BASE", 16)))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("ÍNDICE_ORIGEM", 8), _reg("DADOS")))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 16), _reg("ÍNDICE_ORIGEM")))
    self._emitir(DefinicaoEtiqueta("__alocar_sem_sobra_slab"))

    self._emitir(_inst("MOVER_REGISTO", _reg("DADOS"), _reg("ACUMULADOR")))
    self._desempilhar("CONTADOR")
    self._desempilhar("ACUMULADOR")
    # Cabeçalho de 16 bytes do novo slab: [prev_slab, slab_size]
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("ÍNDICE_ORIGEM"), _mem("BASE", 24)))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("DADOS", 0), _reg("ÍNDICE_ORIGEM")))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("DADOS", 8), _reg("CONTADOR")))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 24), _reg("DADOS")))
    self._emitir(_inst("MOVER_REGISTO", _reg("ÍNDICE_ORIGEM"), _reg("DADOS")))
    self._emitir(_inst("SOMAR", _reg("ÍNDICE_ORIGEM"), _imm(16)))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 0), _reg("ÍNDICE_ORIGEM")))
    self._emitir(_inst("SOMAR", _reg("DADOS"), _reg("CONTADOR")))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 8), _reg("DADOS")))
    self._emitir(_inst("MOVER_REGISTO", _reg("ÍNDICE_DESTINO"), _reg("ACUMULADOR")))
    self._emitir(_inst("SOMAR", _reg("ÍNDICE_DESTINO"), _imm(8)))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("CONTADOR"), _mem("BASE", 0)))

    self._emitir(DefinicaoEtiqueta("__alocar_bump_ok"))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("CONTADOR", 0), _reg("ACUMULADOR")))
    self._emitir(_inst("MOVER_REGISTO", _reg("DADOS"), _reg("CONTADOR")))
    self._emitir(_inst("SOMAR", _reg("DADOS"), _reg("ÍNDICE_DESTINO")))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 0), _reg("DADOS")))
    self._emitir(_inst("MOVER_REGISTO", _reg("ACUMULADOR"), _reg("CONTADOR")))
    self._emitir(_inst("SOMAR", _reg("ACUMULADOR"), _imm(8)))
    self._emitir(_inst("RETORNAR"))

    self._emitir(DefinicaoEtiqueta("__alocar_slab_falhou"))
    self._desempilhar("CONTADOR")
    self._desempilhar("ACUMULADOR")
    self._emitir(DefinicaoEtiqueta("__alocar_esgotado"))
    self._emitir(_inst("MOVER_VALOR", _reg("ACUMULADOR"), _imm(0)))
    self._emitir(_inst("RETORNAR"))

    self._emitir(DefinicaoEtiqueta("__libertar_memoria"))
    if self.tabela.obter_nome_registo_especifico(reg_arg1_abi) != reg_acc:
        self._emitir(_inst("MOVER_REGISTO", _reg("ACUMULADOR"), _reg(reg_arg1_abi)))
    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_IGUAL", _reg("ACUMULADOR"), _reg("REGISTO_X0_64"), _etq("__libertar_fim")))
        self._emitir(_inst("SOMAR", _reg("ACUMULADOR"), _imm(-8)))
    else:
        self._emitir(_inst("COMPARAR", _reg("ACUMULADOR"), _imm(0)))
        self._emitir(_inst("SALTAR_SE_IGUAL", _etq("__libertar_fim")))
        self._emitir(_inst("SUBTRAIR", _reg("ACUMULADOR"), _imm(8)))
    # Evita ciclo na free-list em caso de double-free
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("CONTADOR"), _mem("BASE", 16)))
    self._emitir(DefinicaoEtiqueta("__libertar_check_ciclo"))
    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_IGUAL", _reg("CONTADOR"), _reg("REGISTO_X0_64"), _etq("__libertar_inserir")))
        self._emitir(_inst("SALTAR_SE_IGUAL", _reg("CONTADOR"), _reg("ACUMULADOR"), _etq("__libertar_fim")))
    else:
        self._emitir(_inst("COMPARAR", _reg("CONTADOR"), _imm(0)))
        self._emitir(_inst("SALTAR_SE_IGUAL", _etq("__libertar_inserir")))
        self._emitir(_inst("COMPARAR", _reg("CONTADOR"), _reg("ACUMULADOR")))
        self._emitir(_inst("SALTAR_SE_IGUAL", _etq("__libertar_fim")))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("CONTADOR"), _mem("CONTADOR", 8)))
    self._emitir(_inst("SALTAR", _etq("__libertar_check_ciclo")))
    self._emitir(DefinicaoEtiqueta("__libertar_inserir"))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("CONTADOR"), _mem("BASE", 16)))
    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_IGUAL", _reg("CONTADOR"), _reg("REGISTO_X0_64"), _etq("__libertar_sem_coalesce")))
    else:
        self._emitir(_inst("COMPARAR", _reg("CONTADOR"), _imm(0)))
        self._emitir(_inst("SALTAR_SE_IGUAL", _etq("__libertar_sem_coalesce")))
    # Coalescing adjacente com a cabeça da free-list
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("DADOS"), _mem("ACUMULADOR", 0)))
    self._emitir(_inst("MOVER_REGISTO", _reg("ÍNDICE_ORIGEM"), _reg("ACUMULADOR")))
    self._emitir(_inst("SOMAR", _reg("ÍNDICE_ORIGEM"), _imm(8)))
    self._emitir(_inst("SOMAR", _reg("ÍNDICE_ORIGEM"), _reg("DADOS")))
    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_DIFERENTE", _reg("ÍNDICE_ORIGEM"), _reg("CONTADOR"), _etq("__libertar_sem_coalesce")))
    else:
        self._emitir(_inst("COMPARAR", _reg("ÍNDICE_ORIGEM"), _reg("CONTADOR")))
        self._emitir(_inst("SALTAR_SE_DIFERENTE", _etq("__libertar_sem_coalesce")))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("ÍNDICE_DESTINO"), _mem("CONTADOR", 0)))
    self._emitir(_inst("SOMAR", _reg("DADOS"), _imm(8)))
    self._emitir(_inst("SOMAR", _reg("DADOS"), _reg("ÍNDICE_DESTINO")))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("ACUMULADOR", 0), _reg("DADOS")))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("DADOS"), _mem("CONTADOR", 8)))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("ACUMULADOR", 8), _reg("DADOS")))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 16), _reg("ACUMULADOR")))
    self._emitir(_inst("SALTAR", _etq("__libertar_fim")))
    self._emitir(DefinicaoEtiqueta("__libertar_sem_coalesce"))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("ACUMULADOR", 8), _reg("CONTADOR")))
    self._emitir(_inst("GUARDAR_MEMÓRIA", _mem("BASE", 16), _reg("ACUMULADOR")))
    self._emitir(DefinicaoEtiqueta("__libertar_fim"))
    self._emitir(_inst("RETORNAR"))

    self._emitir(DefinicaoEtiqueta("__libertar_todos_slabs"))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("ÍNDICE_ORIGEM"), _mem("BASE", 24)))
    self._emitir(DefinicaoEtiqueta("__libertar_slabs_ciclo"))
    if self._eh_riscv:
        self._emitir(_inst("SALTAR_SE_IGUAL", _reg("ÍNDICE_ORIGEM"), _reg("REGISTO_X0_64"), _etq("__libertar_slabs_fim")))
    else:
        self._emitir(_inst("COMPARAR", _reg("ÍNDICE_ORIGEM"), _imm(0)))
        self._emitir(_inst("SALTAR_SE_IGUAL", _etq("__libertar_slabs_fim")))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("DADOS"), _mem("ÍNDICE_ORIGEM", 0)))
    self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("CONTADOR"), _mem("ÍNDICE_ORIGEM", 8)))
    self._empilhar("DADOS")
    if self.alvo_so == "windows_pe":
        self._emitir(_inst("EMPILHAR", _reg("ÍNDICE_ORIGEM")))
        self._emitir(_inst("SUBTRAIR", _reg("PONTEIRO_PILHA"), _imm(40)))
        self._emitir(_inst("MOVER_VALOR", _reg("ACUMULADOR"), _imm(_VA_IAT_VIRTUAL_FREE)))
        self._emitir(_inst("CARREGAR_MEMÓRIA", _reg("ACUMULADOR"), _mem("ACUMULADOR", 0)))
        self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_RCX_64"), _reg("ÍNDICE_ORIGEM")))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_RDX_64"), _imm(0)))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_R8_64"), _imm(0x8000)))
        self._emitir(_inst("CHAMAR_ENDEREÇO", _reg("ACUMULADOR")))
        self._emitir(_inst("SOMAR", _reg("PONTEIRO_PILHA"), _imm(40)))
        self._emitir(_inst("DESEMPILHAR", _reg("ÍNDICE_ORIGEM")))
    elif self.alvo_so == "linux_arm64":
        self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_X0_64"), _reg("ÍNDICE_ORIGEM")))
        self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_X1_64"), _reg("CONTADOR")))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X8_64"), _imm(215)))
        self._emitir(_inst("CHAMADA_SISTEMA"))
    elif self.alvo_so == "linux_riscv64":
        self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_X10_64"), _reg("ÍNDICE_ORIGEM")))
        self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_X11_64"), _reg("CONTADOR")))
        self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X17_64"), _imm(215)))
        self._emitir(_inst("CHAMADA_SISTEMA"))
    elif self.alvo_so == "macho":
        if self.tabela.metadados.identificador == "arm64":
            self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_X0_64"), _reg("ÍNDICE_ORIGEM")))
            self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_X1_64"), _reg("CONTADOR")))
            self._emitir(_inst("MOVER_VALOR", _reg("REGISTO_X16_64"), _imm(73)))
        else:
            self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_RDI_64"), _reg("ÍNDICE_ORIGEM")))
            self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_RSI_64"), _reg("CONTADOR")))
            self._emitir(_inst("MOVER_VALOR", _reg("ACUMULADOR"), _imm(0x2000049)))
        self._emitir(_inst("CHAMADA_SISTEMA"))
    else:
        self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_RDI_64"), _reg("ÍNDICE_ORIGEM")))
        self._emitir(_inst("MOVER_REGISTO", _reg("REGISTO_RSI_64"), _reg("CONTADOR")))
        self._emitir(_inst("MOVER_VALOR", _reg("ACUMULADOR"), _imm(11)))
        self._emitir(_inst("CHAMADA_SISTEMA"))
    self._desempilhar("ÍNDICE_ORIGEM")
    self._emitir(_inst("SALTAR", _etq("__libertar_slabs_ciclo")))
    self._emitir(DefinicaoEtiqueta("__libertar_slabs_fim"))
    self._emitir(_inst("RETORNAR"))
