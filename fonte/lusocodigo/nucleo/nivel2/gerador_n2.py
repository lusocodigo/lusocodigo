"""Gerador de código portátil do Nível 2 para a representação intermédia do Nível 1.

Traduz a árvore sintática abstrata verificada e otimizada para instruções
universais de baixo nível (alvos x86-64, ARM64 e RISC-V 64), gerindo:
- alocação de registos preservados pela função chamada via
  varrimento linear para variáveis locais sem sobreposição;
- construção do quadro de pilha alinhado a 16 octetos no prólogo
  e restauração no epílogo;
- passagem de argumentos e valores de retorno segundo a convenção de chamada do sistema operativo e arquitetura alvo (Win64, System V AMD64,
  AAPCS64 e LP64D).
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

from lusocodigo.nucleo.convencao_chamada import obter_convencao_abi

from lusocodigo.nucleo.erros import ErroCodificacao, ErroLexico, ErroLusoCodigo, ErroSintatico, ErroTipo
from lusocodigo.nucleo.modulos import resolver_importacoes, resolver_importacoes_com_origem
from lusocodigo.nucleo.representacao_intermedia import (
    DefinicaoEtiqueta,
    InstrucaoMontagem,
    ItemPrograma,
    OperandoEtiqueta,
    OperandoImediato,
    OperandoMemoriaBaseDeslocamento,
    OperandoMemoriaIndireta,
    OperandoRegisto,
    ResultadoBinario,
)
from lusocodigo.nucleo.montador import analisar_montagem
from lusocodigo.nucleo.motor_binario import MotorBinario
from lusocodigo.nucleo.nivel2.arvore_n2 import (
    AcessoIndice,
    AlocarMemoria,
    Atribuicao,
    AtribuicaoIndice,
    BlocoMaquina,
    ChamadaFuncao,
    DeclaracaoFuncao,
    DeclaracaoVariavel,
    Expressao,
    ExpressaoBinaria,
    ExpressaoUnaria,
    Instrucao,
    InstrucaoContinuar,
    InstrucaoDevolver,
    InstrucaoEnquanto,
    InstrucaoExpressao,
    InstrucaoLibertarMemoria,
    InstrucaoParaCada,
    InstrucaoQuebrar,
    InstrucaoSe,
    LiteralBooleano,
    LiteralCaractere,
    LiteralDecimal,
    LiteralInteiro,
    Parametro,
    Programa,
    ReferenciaVariavel,
)
from lusocodigo.nucleo.nivel2.otimizador_n2 import (
    _ConstrutorIR,
    alocar_registos_linear_scan,
    otimizar_programa_n2,
)
from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
from lusocodigo.nucleo.nivel2.verificador_n2 import verificar_tipos
from lusocodigo.nucleo.tabela import TabelaArquitetura
from lusocodigo.nucleo.nivel2.execucao_n2 import gerar_arranque_n2, gerar_rotinas_arena_n2

_TAMANHO_ARENA_BLOCO = 4080
_VA_IAT_VIRTUAL_ALLOC = 0x140001048
_VA_IAT_VIRTUAL_FREE = 0x140001050
_ARQUITETURAS_MONTADOR_CONHECIDAS: frozenset[str] = frozenset(
    {"x86_64", "x86", "arm64", "arm", "avr", "riscv64", "riscv", "mos6502", "z80"}
)
_REGS_FP_X86_64: tuple[str, ...] = tuple(f"registo_vetor_{i}_128" for i in range(8))
_REGS_FP_ARM64: tuple[str, ...] = tuple(f"registo_decimal_{i}_64" for i in range(8))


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


def _bloco_usa_alocacao(insts: tuple[Instrucao, ...]) -> bool:
    def _expr_usa(e: Expressao) -> bool:
        if isinstance(e, AlocarMemoria):
            return True
        if isinstance(e, ExpressaoUnaria):
            return _expr_usa(e.operando)
        if isinstance(e, ExpressaoBinaria):
            return _expr_usa(e.esquerda) or _expr_usa(e.direita)
        if isinstance(e, ChamadaFuncao):
            return any(_expr_usa(a) for a in e.argumentos)
        if isinstance(e, AcessoIndice):
            return _expr_usa(e.indice)
        return False

    for i in insts:
        if isinstance(i, InstrucaoLibertarMemoria):
            return True
        if isinstance(i, DeclaracaoVariavel) and _expr_usa(i.valor):
            return True
        if isinstance(i, Atribuicao) and _expr_usa(i.valor):
            return True
        if isinstance(i, AtribuicaoIndice) and (_expr_usa(i.indice) or _expr_usa(i.valor)):
            return True
        if isinstance(i, InstrucaoDevolver) and i.valor is not None and _expr_usa(i.valor):
            return True
        if isinstance(i, InstrucaoExpressao) and _expr_usa(i.expressao):
            return True
        if isinstance(i, InstrucaoSe):
            if _expr_usa(i.condicao) or _bloco_usa_alocacao(i.bloco_entao) or _bloco_usa_alocacao(i.bloco_senao):
                return True
        if isinstance(i, InstrucaoEnquanto):
            if _expr_usa(i.condicao) or _bloco_usa_alocacao(i.corpo):
                return True
        if isinstance(i, InstrucaoParaCada):
            if _expr_usa(i.inicio) or _expr_usa(i.fim) or _bloco_usa_alocacao(i.corpo):
                return True
    return False


def _programa_usa_alocacao(programa: Programa) -> bool:
    return any(_bloco_usa_alocacao(fn.corpo) for fn in programa.funcoes)


class _GeradorNivel2:
    def __init__(
        self,
        tabela: TabelaArquitetura,
        tipos_expressoes: dict[int, str] | None = None,
        alvo_so: str | None = None,
    ) -> None:
        self.tabela = tabela
        self.tipos_expressoes = tipos_expressoes or {}
        if alvo_so is None:
            id_arq = tabela.metadados.identificador
            if id_arq == "arm64":
                self.alvo_so = "linux_arm64"
            elif id_arq == "riscv64":
                self.alvo_so = "linux_riscv64"
            else:
                self.alvo_so = "windows_pe"
        else:
            self.alvo_so = alvo_so
        self.itens: list[ItemPrograma] = []
        self._contador_etiquetas = 0
        self._pilha_ciclos: list[tuple[str, str]] = []
        self._tipos_variaveis: list[dict[str, str]] = []
        self._regs_variaveis: dict[str, str] = {}
        self._tipo_retorno_atual: str = "inteiro_64"
        self._funcoes_externas: set[str] = set()
        self._assinaturas_externas: dict[str, DeclaracaoFuncao] = {}
        self._assinaturas_funcoes: dict[str, DeclaracaoFuncao] = {}
        self._emitir_arranque = True
        self._usa_arena = False
        self._tem_ligacao_retorno = (
            tabela.registos_universais.get("ligação_retorno") is not None
        )
        self._tem_salto_paridade = "saltar_se_paridade" in tabela.instrucoes
        self._eh_riscv = tabela.metadados.identificador == "riscv64"

    def _nome_abi_atual(self) -> str | None:
        """Devolve o identificador da convenção de chamada para o alvo corrente."""
        id_arq = self.tabela.metadados.identificador
        if id_arq == "x86_64":
            return "system_v_amd64" if self.alvo_so in {"linux_x86_64", "macho"} else "win64"
        if id_arq == "arm64":
            return "aapcs64"
        if id_arq == "riscv64":
            return "lp64d"
        return None

    def _regs_argumento(self) -> tuple[str, ...]:
        """Obtém os registos destinados a argumentos inteiros segundo a convenção de chamada."""
        if self._eh_riscv:
            return (
                "registo_geral_10_64",
                "registo_geral_11_64",
                "registo_geral_12_64",
                "registo_geral_13_64",
                "registo_geral_14_64",
                "registo_geral_15_64",
                "registo_geral_16_64",
                "registo_geral_17_64",
            )
        nome_abi = self._nome_abi_atual()
        if nome_abi is None:
            return ("argumento_1", "argumento_2", "argumento_3", "argumento_4")
        spec = obter_convencao_abi(nome_abi)
        largura = self.tabela.metadados.largura_palavra_bits
        mapa_nativo = {
            reg_def.nome_nativo_referencia.lower(): reg_nome
            for reg_nome, reg_def in self.tabela.registos_especificos.items()
            if reg_def.nome_nativo_referencia and reg_def.largura_bits == largura
        }
        regs_lista: list[str] = []
        for n in spec.registos_argumentos_inteiros:
            if n in self.tabela.registos_especificos:
                regs_lista.append(n)
            elif n in mapa_nativo:
                regs_lista.append(mapa_nativo[n])
        if regs_lista:
            return tuple(regs_lista)
        return ("argumento_1", "argumento_2", "argumento_3", "argumento_4")

    def _regs_argumento_flutuante(self) -> tuple[str, ...]:
        """Obtém os registos de vírgula flutuante para argumentos decimais, quando suportados."""
        if (
            "bits_para_decimal" not in self.tabela.instrucoes
            or "decimal_para_bits" not in self.tabela.instrucoes
        ):
            return ()
        id_arq = self.tabela.metadados.identificador
        if id_arq == "x86_64":
            cands = _REGS_FP_X86_64[:4] if self.alvo_so == "windows_pe" else _REGS_FP_X86_64
        elif id_arq == "arm64":
            cands = _REGS_FP_ARM64
        else:
            return ()
        if all(r in self.tabela.registos_especificos for r in cands):
            return cands
        return ()

    def _procurar_tipo_variavel(self, nome: str) -> str | None:
        for esc in reversed(self._tipos_variaveis):
            if nome in esc:
                return esc[nome]
        return None

    def _escolher_reg_auxiliar(self, evitar: set[str]) -> str:
        evitar_esp = {self.tabela.obter_nome_registo_especifico(r) for r in evitar}
        cands: tuple[str, ...] = (
            (
                "índice_origem",
                "índice_destino",
                "contador",
                "dados",
                "registo_geral_5_64",
                "registo_geral_6_64",
                "registo_geral_7_64",
            )
            if self._eh_riscv
            else ("índice_origem", "índice_destino", "contador", "dados")
        )
        for cand in cands:
            if self.tabela.obter_nome_registo_especifico(cand) not in evitar_esp:
                return cand
        raise ErroCodificacao("Sem registo auxiliar disponível para acesso à pilha.")

    def _empilhar(self, reg: str, linha: int = 0) -> None:
        if self._eh_riscv:
            self._emitir(_inst("somar", _reg("ponteiro_pilha"), _imm(-16), linha=linha))
            self._emitir(_inst("guardar_memória", _mem("ponteiro_pilha", 0), _reg(reg), linha=linha))
            return
        self._emitir(_inst("empilhar", _reg(reg), linha=linha))

    def _desempilhar(self, reg: str, linha: int = 0) -> None:
        if self._eh_riscv:
            self._emitir(_inst("carregar_memória", _reg(reg), _mem("ponteiro_pilha", 0), linha=linha))
            self._emitir(_inst("somar", _reg("ponteiro_pilha"), _imm(16), linha=linha))
            return
        self._emitir(_inst("desempilhar", _reg(reg), linha=linha))

    def _negar(self, reg: str, linha: int = 0) -> None:
        if self._eh_riscv:
            aux = self._escolher_reg_auxiliar({reg})
            self._emitir(_inst("mover_registo", _reg(aux), _reg(reg), linha=linha))
            self._emitir(_inst("mover_valor", _reg(reg), _imm(0), linha=linha))
            self._emitir(_inst("subtrair", _reg(reg), _reg(aux), linha=linha))
            return
        self._emitir(_inst("negar", _reg(reg), linha=linha))

    def _inverter_bits(self, reg: str, linha: int = 0) -> None:
        if self._eh_riscv:
            aux = self._escolher_reg_auxiliar({reg})
            self._emitir(_inst("mover_valor", _reg(aux), _imm(-1), linha=linha))
            self._emitir(_inst("ou_exclusivo", _reg(reg), _reg(aux), linha=linha))
            return
        self._emitir(_inst("inverter_bits", _reg(reg), linha=linha))

    def _incrementar(self, reg: str, linha: int = 0) -> None:
        if self._eh_riscv:
            self._emitir(_inst("somar", _reg(reg), _imm(1), linha=linha))
            return
        self._emitir(_inst("incrementar", _reg(reg), linha=linha))

    def _ajustar_pilha(self, delta_bytes: int, linha: int = 0) -> None:
        """Ajusta o ponteiro da pilha em blocos até 4080 octetos.

        Respeita os limites de imediatos de 12 dígitos binários em ARM64 e RISC-V e toca as
        páginas sucessivas ao crescer para baixo para acionar as páginas de guarda
        (guard pages) em sistemas como Windows.
        """
        if delta_bytes == 0:
            return
        max_passo = 2032 if self._eh_riscv else _TAMANHO_ARENA_BLOCO
        restante = abs(delta_bytes)
        eh_sub = delta_bytes < 0
        tocar_paginas = eh_sub and restante > max_passo
        while restante > 0:
            passo = min(restante, max_passo)
            if self._eh_riscv:
                imm = -passo if eh_sub else passo
                self._emitir(_inst("somar", _reg("ponteiro_pilha"), _imm(imm), linha=linha))
            else:
                op = "subtrair" if eh_sub else "somar"
                self._emitir(_inst(op, _reg("ponteiro_pilha"), _imm(passo), linha=linha))
            if tocar_paginas:
                self._emitir(_inst("guardar_memória", _mem("ponteiro_pilha", 0), _reg("acumulador"), linha=linha))
            restante -= passo

    def _preparar_endereco_local(self, offset: int, evitar: set[str], linha: int) -> str:
        aux = self._escolher_reg_auxiliar(evitar)
        self._emitir(_inst("mover_registo", _reg(aux), _reg("ponteiro_base"), linha=linha))
        abs_off = abs(offset)
        if self._eh_riscv:
            if -2048 <= offset <= 2047 and abs_off <= 2032:
                self._emitir(_inst("somar", _reg(aux), _imm(offset), linha=linha))
            else:
                aux2 = self._escolher_reg_auxiliar(evitar | {aux})
                aux3 = self._escolher_reg_auxiliar(evitar | {aux, aux2})
                self._emitir_constante_64_em(aux2, abs_off, linha, reg_tmp=aux3)
                op = "subtrair" if offset < 0 else "somar"
                self._emitir(_inst(op, _reg(aux), _reg(aux2), linha=linha))
            return aux
        op = "subtrair" if offset < 0 else "somar"
        if abs_off <= 4095:
            self._emitir(_inst(op, _reg(aux), _imm(abs_off), linha=linha))
        else:
            aux2 = self._escolher_reg_auxiliar(evitar | {aux})
            self._emitir(_inst("mover_valor", _reg(aux2), _imm(abs_off), linha=linha))
            self._emitir(_inst(op, _reg(aux), _reg(aux2), linha=linha))
        return aux

    def _carregar_local(self, reg_dest: str, offset: int, linha: int) -> None:
        limite_ok = (-2048 <= offset <= 2047) if self._eh_riscv else (-256 <= offset <= 255)
        if limite_ok:
            self._emitir(_inst("carregar_memória", _reg(reg_dest), _mem("ponteiro_base", offset), linha=linha))
            return
        aux = self._preparar_endereco_local(offset, {reg_dest}, linha)
        self._emitir(_inst("carregar_memória", _reg(reg_dest), _mem(aux, 0), linha=linha))

    def _guardar_local(self, offset: int, reg_orig: str, linha: int) -> None:
        limite_ok = (-2048 <= offset <= 2047) if self._eh_riscv else (-256 <= offset <= 255)
        if limite_ok:
            self._emitir(_inst("guardar_memória", _mem("ponteiro_base", offset), _reg(reg_orig), linha=linha))
            return
        aux = self._preparar_endereco_local(offset, {reg_orig}, linha)
        self._emitir(_inst("guardar_memória", _mem(aux, 0), _reg(reg_orig), linha=linha))

    def _emitir_constante_64_em(
        self,
        reg_dest: str,
        valor_u64: int,
        linha: int,
        reg_tmp: str | None = None,
    ) -> None:
        valor_u64 &= 0xFFFFFFFFFFFFFFFF
        if self._eh_riscv:
            valor_s64 = valor_u64 - (1 << 64) if (valor_u64 & (1 << 63)) else valor_u64
            if -2048 <= valor_s64 <= 2047:
                self._emitir(_inst("mover_valor", _reg(reg_dest), _imm(valor_s64), linha=linha))
                return
            aux = reg_tmp or self._escolher_reg_auxiliar({reg_dest})
            iniciado = False
            for desloc in (55, 44, 33, 22, 11, 0):
                fatia = (valor_u64 >> desloc) & 0x7FF
                if not iniciado:
                    if fatia == 0 and desloc > 0:
                        continue
                    self._emitir(_inst("mover_valor", _reg(reg_dest), _imm(fatia), linha=linha))
                    iniciado = True
                else:
                    self._emitir(_inst("deslocar_esquerda", _reg(reg_dest), _imm(11), linha=linha))
                    if fatia != 0:
                        self._emitir(_inst("mover_valor", _reg(aux), _imm(fatia), linha=linha))
                        self._emitir(_inst("ou_lógico", _reg(reg_dest), _reg(aux), linha=linha))
            return
        aux = reg_tmp or "contador"
        if valor_u64 <= 0xFFFF:
            self._emitir(_inst("mover_valor", _reg(reg_dest), _imm(valor_u64), linha=linha))
            return
        fatia_alta = (valor_u64 >> 48) & 0xFFFF
        self._emitir(_inst("mover_valor", _reg(reg_dest), _imm(fatia_alta), linha=linha))
        for desloc in (32, 16, 0):
            self._emitir(_inst("deslocar_esquerda", _reg(reg_dest), _imm(16), linha=linha))
            fatia = (valor_u64 >> desloc) & 0xFFFF
            if fatia != 0:
                self._emitir(_inst("mover_valor", _reg(aux), _imm(fatia), linha=linha))
                self._emitir(_inst("ou_lógico", _reg(reg_dest), _reg(aux), linha=linha))

    def _emitir_constante_64(self, valor_u64: int, linha: int) -> None:
        self._emitir_constante_64_em("acumulador", valor_u64, linha, reg_tmp="contador")

    def _nova_etiqueta(self, prefixo: str) -> str:
        self._contador_etiquetas += 1
        return f"__{prefixo}_{self._contador_etiquetas}"

    def _emitir(self, item: ItemPrograma) -> None:
        self.itens.append(item)

    def gerar(self, programa: Programa, emitir_arranque: bool = True) -> list[ItemPrograma]:
        self._funcoes_externas = {fn.nome for fn in programa.funcoes if fn.eh_externa}
        self._assinaturas_externas = {fn.nome: fn for fn in programa.funcoes if fn.eh_externa}
        self._assinaturas_funcoes = {fn.nome: fn for fn in programa.funcoes}
        self._emitir_arranque = emitir_arranque
        usa_arena = _programa_usa_alocacao(programa) or (
            emitir_arranque and bool(self._funcoes_externas)
        )
        self._usa_arena = usa_arena
        if emitir_arranque:
            tem_fecho_som_windows = any(
                fn.nome == "__windows_fechar_todos_sons" for fn in programa.funcoes
            )
            self._gerar_arranque(usa_arena, tem_fecho_som_windows)
            if usa_arena:
                self._gerar_rotinas_arena()
        for fn in programa.funcoes:
            if not fn.eh_externa:
                self._gerar_funcao(fn)
        return self.itens

    def _gerar_arranque(self, usa_arena: bool, tem_fecho_som_windows: bool = False) -> None:
        gerar_arranque_n2(self, usa_arena, tem_fecho_som_windows)

    def _gerar_rotinas_arena(self) -> None:
        gerar_rotinas_arena_n2(self)

    def _contar_slots_bloco(self, insts: tuple[Instrucao, ...]) -> int:
        total = 0
        for inst in insts:
            if isinstance(inst, DeclaracaoVariavel):
                total += 1
            elif isinstance(inst, InstrucaoSe):
                total += self._contar_slots_bloco(inst.bloco_entao)
                total += self._contar_slots_bloco(inst.bloco_senao)
            elif isinstance(inst, InstrucaoEnquanto):
                total += self._contar_slots_bloco(inst.corpo)
            elif isinstance(inst, InstrucaoParaCada):
                total += 2 + self._contar_slots_bloco(inst.corpo)
        return total

    def _contar_declaracoes_fn(self, fn: DeclaracaoFuncao) -> tuple[dict[str, int], bool]:
        contagem: dict[str, int] = {}
        tem_asm = False
        for p in fn.parametros:
            contagem[p.nome] = contagem.get(p.nome, 0) + 1

        def _visitar(insts: tuple[Instrucao, ...]) -> None:
            nonlocal tem_asm
            for inst in insts:
                if isinstance(inst, DeclaracaoVariavel):
                    contagem[inst.nome] = contagem.get(inst.nome, 0) + 1
                elif isinstance(inst, InstrucaoSe):
                    _visitar(inst.bloco_entao)
                    _visitar(inst.bloco_senao)
                elif isinstance(inst, InstrucaoEnquanto):
                    _visitar(inst.corpo)
                elif isinstance(inst, InstrucaoParaCada):
                    contagem[inst.nome_variavel] = contagem.get(inst.nome_variavel, 0) + 1
                    _visitar(inst.corpo)
                elif isinstance(inst, BlocoMaquina):
                    tem_asm = True

        _visitar(fn.corpo)
        return contagem, tem_asm

    def _carregar_var(self, nome: str, reg_dest: str, escopos: list[dict[str, int]], linha: int) -> None:
        reg_fis = self._regs_variaveis.get(nome)
        if reg_fis is not None:
            if self.tabela.obter_nome_registo_especifico(reg_dest) != reg_fis:
                self._emitir(_inst("mover_registo", _reg(reg_dest), _reg(reg_fis), linha=linha))
            return
        offset = self._procurar_offset(nome, escopos)
        self._carregar_local(reg_dest, offset, linha)

    def _guardar_var(self, nome: str, reg_orig: str, escopos: list[dict[str, int]], linha: int) -> None:
        reg_fis = self._regs_variaveis.get(nome)
        if reg_fis is not None:
            if self.tabela.obter_nome_registo_especifico(reg_orig) != reg_fis:
                self._emitir(_inst("mover_registo", _reg(reg_fis), _reg(reg_orig), linha=linha))
            return
        offset = self._procurar_offset(nome, escopos)
        self._guardar_local(offset, reg_orig, linha)

    def _gerar_funcao(self, fn: DeclaracaoFuncao) -> None:
        """Emite prólogo, alocação de variáveis/parâmetros, corpo e epílogo de uma função."""
        self._regs_variaveis = {}
        if self.tabela.metadados.identificador == "x86_64":
            # Aloca registos preservados apenas quando não há variáveis
            # homónimas em blocos distintos nem blocos embutidos de montagem
            contagem, tem_asm = self._contar_declaracoes_fn(fn)
            if not tem_asm:
                fn_ir = _ConstrutorIR().construir(fn)
                mapa_regs, _ = alocar_registos_linear_scan(
                    fn_ir,
                    ("registo_geral_12_64", "registo_geral_13_64", "registo_geral_14_64", "registo_geral_15_64"),
                    ignorar_temporarios=True,
                )
                self._regs_variaveis = {
                    v: r for v, r in mapa_regs.items() if contagem.get(v) == 1
                }
        total_slots = len(fn.parametros) + self._contar_slots_bloco(fn.corpo)
        regs_salvos_set = set(self._regs_variaveis.values())
        if (
            self.alvo_so == "windows_pe"
            and not self._emitir_arranque
            and (total_slots > 32 or len(fn.parametros) > 25 or self._usa_arena)
        ):
            regs_salvos_set.update(
                {
                    self.tabela.obter_nome_registo_especifico("índice_origem"),
                    self.tabela.obter_nome_registo_especifico("índice_destino"),
                }
            )
        regs_salvos = sorted(regs_salvos_set)

        # Prólogo do quadro de pilha: guarda ponteiro_base (e ligação_retorno
        # em arquiteturas com registo de ligação) e reserva espaço alinhado a 16 octetos
        self._emitir(DefinicaoEtiqueta(fn.nome, linha=fn.linha))
        self._empilhar("ponteiro_base", linha=fn.linha)
        if self._tem_ligacao_retorno:
            self._empilhar("ligação_retorno", linha=fn.linha)
        self._emitir(_inst("mover_registo", _reg("ponteiro_base"), _reg("ponteiro_pilha"), linha=fn.linha))

        tamanho_quadro = ((total_slots * 8 + 15) // 16) * 16
        if (not self._tem_ligacao_retorno) and (len(regs_salvos) % 2 == 1):
            tamanho_quadro += 8
        self._ajustar_pilha(-tamanho_quadro, linha=fn.linha)
        for reg_s in regs_salvos:
            self._empilhar(reg_s, linha=fn.linha)

        escopos: list[dict[str, int]] = [{}]
        self._tipos_variaveis = [{}]
        self._tipo_retorno_atual = fn.tipo_retorno
        proximo_slot = 1
        regs_arg = self._regs_argumento()
        n_regs_arg = len(regs_arg)
        regs_fp = self._regs_argumento_flutuante()
        n_regs_fp = len(regs_fp)
        suporta_fp = bool(regs_fp)
        eh_win64 = self.alvo_so == "windows_pe" and not self._tem_ligacao_retorno
        passo_pilha = 16 if self._tem_ligacao_retorno else 8
        base_extras = 32 if self._tem_ligacao_retorno else (48 if eh_win64 else 16)

        params_int_reg: list[tuple[Parametro, str]] = []
        params_fp_reg: list[tuple[Parametro, str]] = []
        params_pilha: list[tuple[Parametro, int]] = []
        int_idx = 0
        fp_idx = 0
        stack_idx = 0
        for idx, param in enumerate(fn.parametros):
            offset = -(proximo_slot * 8)
            proximo_slot += 1
            escopos[0][param.nome] = offset
            self._tipos_variaveis[0][param.nome] = param.tipo
            eh_dec = suporta_fp and param.tipo == "decimal"
            if eh_win64:
                if idx < n_regs_arg:
                    if eh_dec:
                        params_fp_reg.append((param, regs_fp[idx]))
                    else:
                        params_int_reg.append((param, regs_arg[idx]))
                else:
                    params_pilha.append((param, base_extras + stack_idx * passo_pilha))
                    stack_idx += 1
            else:
                if eh_dec:
                    if fp_idx < n_regs_fp:
                        params_fp_reg.append((param, regs_fp[fp_idx]))
                        fp_idx += 1
                    else:
                        params_pilha.append((param, base_extras + stack_idx * passo_pilha))
                        stack_idx += 1
                else:
                    if int_idx < n_regs_arg:
                        params_int_reg.append((param, regs_arg[int_idx]))
                        int_idx += 1
                    else:
                        params_pilha.append((param, base_extras + stack_idx * passo_pilha))
                        stack_idx += 1

        # Guarda primeiro todos os parâmetros inteiros em registo antes de usar
        # `acumulador` (em ARM64, `acumulador` coincide com `x0` / `regs_arg[0]`)
        for param, reg_orig in params_int_reg:
            self._guardar_var(param.nome, reg_orig, escopos, param.linha)
        for param, reg_fp in params_fp_reg:
            self._emitir(_inst("decimal_para_bits", _reg("acumulador"), _reg(reg_fp), linha=param.linha))
            self._guardar_var(param.nome, "acumulador", escopos, param.linha)
        for param, offset_caller in params_pilha:
            self._carregar_local("acumulador", offset_caller, param.linha)
            self._guardar_var(param.nome, "acumulador", escopos, param.linha)
        for param in fn.parametros:
            if param.tipo in {"inteiro_8", "inteiro_16", "inteiro_32", "booleano"}:
                self._carregar_var(param.nome, "acumulador", escopos, param.linha)
                self._normalizar_tipo(param.tipo, param.linha)
                self._guardar_var(param.nome, "acumulador", escopos, param.linha)

        etiqueta_epilogo = f"__epilogo_{fn.nome}"
        proximo_slot_ref = [proximo_slot]
        self._gerar_bloco(fn.corpo, escopos, proximo_slot_ref, etiqueta_epilogo)

        # Epílogo: devolve decimal no registo flutuante da convenção de chamada,
        # restaura registos preservados na ordem inversa e liberta o quadro de pilha
        self._emitir(DefinicaoEtiqueta(etiqueta_epilogo, linha=fn.linha))
        if fn.tipo_retorno == "decimal" and suporta_fp:
            self._emitir(_inst("bits_para_decimal", _reg(regs_fp[0]), _reg("acumulador"), linha=fn.linha))
        for reg_s in reversed(regs_salvos):
            self._desempilhar(reg_s, linha=fn.linha)
        self._ajustar_pilha(tamanho_quadro, linha=fn.linha)
        if self._tem_ligacao_retorno:
            self._desempilhar("ligação_retorno", linha=fn.linha)
        self._desempilhar("ponteiro_base", linha=fn.linha)
        self._emitir(_inst("retornar", linha=fn.linha))
        self._regs_variaveis = {}

    def _normalizar_tipo(self, tipo: str | None, linha: int = 0) -> None:
        """Ajusta o valor em `acumulador` à largura exata com sinal ou ao intervalo booleano (0/1)."""
        if tipo == "inteiro_8":
            self._emitir(_inst("deslocar_esquerda", _reg("acumulador"), _imm(56), linha=linha))
            self._emitir(_inst("deslocar_direita_aritmético", _reg("acumulador"), _imm(56), linha=linha))
        elif tipo == "inteiro_16":
            self._emitir(_inst("deslocar_esquerda", _reg("acumulador"), _imm(48), linha=linha))
            self._emitir(_inst("deslocar_direita_aritmético", _reg("acumulador"), _imm(48), linha=linha))
        elif tipo == "inteiro_32":
            self._emitir(_inst("deslocar_esquerda", _reg("acumulador"), _imm(32), linha=linha))
            self._emitir(_inst("deslocar_direita_aritmético", _reg("acumulador"), _imm(32), linha=linha))
        elif tipo == "booleano":
            etq_f = self._nova_etiqueta("bool_f")
            etq_fim = self._nova_etiqueta("bool_fim")
            if self._eh_riscv:
                self._emitir(_inst("saltar_se_igual", _reg("acumulador"), _reg("registo_geral_0_64"), _etq(etq_f), linha=linha))
            else:
                self._emitir(_inst("comparar", _reg("acumulador"), _imm(0), linha=linha))
                self._emitir(_inst("saltar_se_igual", _etq(etq_f), linha=linha))
            self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(1), linha=linha))
            self._emitir(_inst("saltar", _etq(etq_fim), linha=linha))
            self._emitir(DefinicaoEtiqueta(etq_f, linha=linha))
            self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0), linha=linha))
            self._emitir(DefinicaoEtiqueta(etq_fim, linha=linha))

    def _alocar_slot(self, proximo_slot_ref: list[int]) -> int:
        offset = -(proximo_slot_ref[0] * 8)
        proximo_slot_ref[0] += 1
        return offset

    def _procurar_offset(self, nome: str, escopos: list[dict[str, int]]) -> int:
        for escopo in reversed(escopos):
            if nome in escopo:
                return escopo[nome]
        raise ErroCodificacao(f"Variável '{nome}' não encontrada na geração de código.")

    def _gerar_bloco(
        self,
        instrucoes: tuple[Instrucao, ...],
        escopos: list[dict[str, int]],
        proximo_slot_ref: list[int],
        etiqueta_epilogo: str,
    ) -> None:
        for inst in instrucoes:
            self._gerar_instrucao(inst, escopos, proximo_slot_ref, etiqueta_epilogo)

    def _gerar_instrucao(
        self,
        inst: Instrucao,
        escopos: list[dict[str, int]],
        proximo_slot_ref: list[int],
        etiqueta_epilogo: str,
    ) -> None:
        if isinstance(inst, DeclaracaoVariavel):
            self._gerar_expressao(inst.valor, escopos)
            self._normalizar_tipo(inst.tipo, inst.linha)
            offset = self._alocar_slot(proximo_slot_ref)
            escopos[-1][inst.nome] = offset
            self._tipos_variaveis[-1][inst.nome] = inst.tipo
            self._guardar_var(inst.nome, "acumulador", escopos, inst.linha)
            return

        if isinstance(inst, Atribuicao):
            self._gerar_expressao(inst.valor, escopos)
            self._normalizar_tipo(self._procurar_tipo_variavel(inst.nome), inst.linha)
            self._guardar_var(inst.nome, "acumulador", escopos, inst.linha)
            return

        if isinstance(inst, AtribuicaoIndice):
            self._gerar_endereco_indexado(inst.alvo, inst.indice, escopos, inst.linha)
            if not self._tem_ligacao_retorno:
                self._ajustar_pilha(-16, linha=inst.linha)
                self._emitir(_inst("guardar_memória", _mem("ponteiro_pilha", 0), _reg("acumulador"), linha=inst.linha))
                self._gerar_expressao(inst.valor, escopos)
                self._emitir(_inst("carregar_memória", _reg("contador"), _mem("ponteiro_pilha", 0), linha=inst.linha))
                self._ajustar_pilha(16, linha=inst.linha)
            else:
                self._empilhar("acumulador", linha=inst.linha)
                self._gerar_expressao(inst.valor, escopos)
                self._desempilhar("contador", linha=inst.linha)
            self._emitir(_inst("guardar_memória", _mem("contador", 0), _reg("acumulador"), linha=inst.linha))
            return

        if isinstance(inst, InstrucaoSe):
            etq_senao = self._nova_etiqueta("senao")
            etq_fim = self._nova_etiqueta("fim_se")
            self._gerar_expressao(inst.condicao, escopos)
            etq_falso_se = etq_senao if inst.bloco_senao else etq_fim
            if self._eh_riscv:
                self._emitir(_inst("saltar_se_igual", _reg("acumulador"), _reg("registo_geral_0_64"), _etq(etq_falso_se), linha=inst.linha))
            else:
                self._emitir(_inst("comparar", _reg("acumulador"), _imm(0), linha=inst.linha))
                self._emitir(_inst("saltar_se_igual", _etq(etq_falso_se), linha=inst.linha))
            escopos.append({})
            self._tipos_variaveis.append({})
            try:
                self._gerar_bloco(inst.bloco_entao, escopos, proximo_slot_ref, etiqueta_epilogo)
            finally:
                self._tipos_variaveis.pop()
                escopos.pop()
            if inst.bloco_senao:
                self._emitir(_inst("saltar", _etq(etq_fim), linha=inst.linha))
                self._emitir(DefinicaoEtiqueta(etq_senao, linha=inst.linha))
                escopos.append({})
                self._tipos_variaveis.append({})
                try:
                    self._gerar_bloco(inst.bloco_senao, escopos, proximo_slot_ref, etiqueta_epilogo)
                finally:
                    self._tipos_variaveis.pop()
                    escopos.pop()
            self._emitir(DefinicaoEtiqueta(etq_fim, linha=inst.linha))
            return

        if isinstance(inst, InstrucaoEnquanto):
            etq_inicio = self._nova_etiqueta("enquanto_inicio")
            etq_fim = self._nova_etiqueta("enquanto_fim")
            self._emitir(DefinicaoEtiqueta(etq_inicio, linha=inst.linha))
            self._gerar_expressao(inst.condicao, escopos)
            if self._eh_riscv:
                self._emitir(_inst("saltar_se_igual", _reg("acumulador"), _reg("registo_geral_0_64"), _etq(etq_fim), linha=inst.linha))
            else:
                self._emitir(_inst("comparar", _reg("acumulador"), _imm(0), linha=inst.linha))
                self._emitir(_inst("saltar_se_igual", _etq(etq_fim), linha=inst.linha))
            escopos.append({})
            self._tipos_variaveis.append({})
            self._pilha_ciclos.append((etq_inicio, etq_fim))
            try:
                self._gerar_bloco(inst.corpo, escopos, proximo_slot_ref, etiqueta_epilogo)
            finally:
                self._pilha_ciclos.pop()
                self._tipos_variaveis.pop()
                escopos.pop()
            self._emitir(_inst("saltar", _etq(etq_inicio), linha=inst.linha))
            self._emitir(DefinicaoEtiqueta(etq_fim, linha=inst.linha))
            return

        if isinstance(inst, InstrucaoParaCada):
            offset_var = self._alocar_slot(proximo_slot_ref)
            offset_fim = self._alocar_slot(proximo_slot_ref)
            escopos.append({inst.nome_variavel: offset_var})
            self._tipos_variaveis.append({inst.nome_variavel: inst.tipo_variavel})
            self._gerar_expressao(inst.inicio, escopos)
            self._normalizar_tipo(inst.tipo_variavel, inst.linha)
            self._guardar_var(inst.nome_variavel, "acumulador", escopos, inst.linha)
            self._gerar_expressao(inst.fim, escopos)
            self._guardar_local(offset_fim, "acumulador", inst.linha)

            etq_inicio = self._nova_etiqueta("para_inicio")
            etq_passo = self._nova_etiqueta("para_passo")
            etq_fim = self._nova_etiqueta("para_fim")
            self._emitir(DefinicaoEtiqueta(etq_inicio, linha=inst.linha))
            self._carregar_var(inst.nome_variavel, "acumulador", escopos, inst.linha)
            self._carregar_local("contador", offset_fim, inst.linha)
            if self._eh_riscv:
                self._emitir(_inst("saltar_se_menor", _reg("contador"), _reg("acumulador"), _etq(etq_fim), linha=inst.linha))
            else:
                self._emitir(_inst("comparar", _reg("acumulador"), _reg("contador"), linha=inst.linha))
                self._emitir(_inst("saltar_se_maior", _etq(etq_fim), linha=inst.linha))

            self._pilha_ciclos.append((etq_passo, etq_fim))
            try:
                self._gerar_bloco(inst.corpo, escopos, proximo_slot_ref, etiqueta_epilogo)
            finally:
                self._pilha_ciclos.pop()

            self._emitir(DefinicaoEtiqueta(etq_passo, linha=inst.linha))
            self._carregar_var(inst.nome_variavel, "acumulador", escopos, inst.linha)
            self._incrementar("acumulador", linha=inst.linha)
            self._normalizar_tipo(inst.tipo_variavel, inst.linha)
            self._guardar_var(inst.nome_variavel, "acumulador", escopos, inst.linha)
            self._emitir(_inst("saltar", _etq(etq_inicio), linha=inst.linha))
            self._emitir(DefinicaoEtiqueta(etq_fim, linha=inst.linha))
            self._tipos_variaveis.pop()
            escopos.pop()
            return

        if isinstance(inst, InstrucaoQuebrar):
            _, etq_quebrar = self._pilha_ciclos[-1]
            self._emitir(_inst("saltar", _etq(etq_quebrar), linha=inst.linha))
            return

        if isinstance(inst, InstrucaoContinuar):
            etq_continuar, _ = self._pilha_ciclos[-1]
            self._emitir(_inst("saltar", _etq(etq_continuar), linha=inst.linha))
            return

        if isinstance(inst, InstrucaoDevolver):
            if inst.valor is not None:
                self._gerar_expressao(inst.valor, escopos)
                self._normalizar_tipo(self._tipo_retorno_atual, inst.linha)
            self._emitir(_inst("saltar", _etq(etiqueta_epilogo), linha=inst.linha))
            return

        if isinstance(inst, InstrucaoLibertarMemoria):
            self._gerar_expressao(inst.ponteiro, escopos)
            reg_arg1_abi = self._regs_argumento()[0]
            reg_acc = self.tabela.obter_nome_registo_especifico("acumulador")
            if self.tabela.obter_nome_registo_especifico(reg_arg1_abi) != reg_acc:
                self._emitir(_inst("mover_registo", _reg(reg_arg1_abi), _reg("acumulador"), linha=inst.linha))
            self._emitir(_inst("chamar_rotina", _etq("__libertar_memoria"), linha=inst.linha))
            return

        if isinstance(inst, InstrucaoExpressao):
            self._gerar_expressao(inst.expressao, escopos)
            return

        if isinstance(inst, BlocoMaquina):
            if inst.arquitetura_alvo is not None:
                if inst.arquitetura_alvo not in _ARQUITETURAS_MONTADOR_CONHECIDAS:
                    raise ErroCodificacao(
                        f"Arquitetura '{inst.arquitetura_alvo}' desconhecida em bloco 'montador_início'.",
                        linha=inst.linha,
                    )
                alvos_atuais = {
                    self.tabela.metadados.identificador,
                    self.tabela.metadados.familia,
                }
                if inst.arquitetura_alvo not in alvos_atuais:
                    return
            try:
                itens_asm = analisar_montagem(inst.codigo_montagem, self.tabela)
            except (ErroLexico, ErroSintatico, ErroCodificacao) as erro:
                linha_asm = getattr(erro, "linha", None)
                nova_linha = inst.linha + linha_asm if isinstance(linha_asm, int) else inst.linha
                msg = re.sub(r"^\[Linha \d+(?:, Coluna \d+)?\]\s*", "", str(erro))
                if isinstance(erro, (ErroLexico, ErroSintatico)):
                    raise type(erro)(msg, linha=nova_linha, coluna=erro.coluna) from erro
                raise type(erro)(msg, linha=nova_linha) from erro
            self.itens.extend(itens_asm)
            return

    def _gerar_endereco_indexado(
        self,
        alvo: str,
        indice: Expressao,
        escopos: list[dict[str, int]],
        linha: int,
    ) -> None:
        self._gerar_expressao(indice, escopos)
        self._emitir(_inst("mover_valor", _reg("contador"), _imm(8), linha=linha))
        self._emitir(_inst("multiplicar", _reg("acumulador"), _reg("contador"), linha=linha))
        self._carregar_var(alvo, "contador", escopos, linha)
        self._emitir(_inst("somar", _reg("acumulador"), _reg("contador"), linha=linha))

    def _gerar_expressao(self, expr: Expressao, escopos: list[dict[str, int]]) -> None:
        if isinstance(expr, LiteralInteiro):
            if self._eh_riscv:
                if -2048 <= expr.valor <= 2047:
                    self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(expr.valor), linha=expr.linha))
                else:
                    self._emitir_constante_64(expr.valor & 0xFFFFFFFFFFFFFFFF, expr.linha)
                return
            if 0 <= expr.valor <= 65535:
                self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(expr.valor), linha=expr.linha))
            elif -65535 <= expr.valor < 0:
                self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(-expr.valor), linha=expr.linha))
                self._emitir(_inst("negar", _reg("acumulador"), linha=expr.linha))
            else:
                self._emitir_constante_64(expr.valor & 0xFFFFFFFFFFFFFFFF, expr.linha)
            return

        if isinstance(expr, LiteralCaractere):
            self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(expr.codigo), linha=expr.linha))
            return

        if isinstance(expr, LiteralBooleano):
            self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(1 if expr.valor else 0), linha=expr.linha))
            return

        if isinstance(expr, LiteralDecimal):
            bits = struct.unpack("<Q", struct.pack("<d", expr.valor))[0]
            self._emitir_constante_64(bits, expr.linha)
            return

        if isinstance(expr, ReferenciaVariavel):
            self._carregar_var(expr.nome, "acumulador", escopos, expr.linha)
            return

        if isinstance(expr, AlocarMemoria):
            self._gerar_expressao(expr.tamanho, escopos)
            reg_arg1_abi = self._regs_argumento()[0]
            reg_acc = self.tabela.obter_nome_registo_especifico("acumulador")
            if self.tabela.obter_nome_registo_especifico(reg_arg1_abi) != reg_acc:
                self._emitir(_inst("mover_registo", _reg(reg_arg1_abi), _reg("acumulador"), linha=expr.linha))
            self._emitir(_inst("chamar_rotina", _etq("__alocar_memoria"), linha=expr.linha))
            return

        if isinstance(expr, AcessoIndice):
            self._gerar_endereco_indexado(expr.alvo, expr.indice, escopos, expr.linha)
            self._emitir(_inst("mover_registo", _reg("contador"), _reg("acumulador"), linha=expr.linha))
            self._emitir(_inst("carregar_memória", _reg("acumulador"), _mem("contador", 0), linha=expr.linha))
            return

        if isinstance(expr, ExpressaoUnaria):
            self._gerar_expressao(expr.operando, escopos)
            if expr.operador == "-":
                if self.tipos_expressoes.get(id(expr)) == "decimal":
                    self._emitir(_inst("bits_para_decimal", _reg("decimal_1"), _reg("acumulador"), linha=expr.linha))
                    self._emitir(_inst("mover_valor", _reg("contador"), _imm(0), linha=expr.linha))
                    self._emitir(_inst("bits_para_decimal", _reg("decimal_0"), _reg("contador"), linha=expr.linha))
                    self._emitir(_inst("subtrair_decimal", _reg("decimal_0"), _reg("decimal_1"), linha=expr.linha))
                    self._emitir(_inst("decimal_para_bits", _reg("acumulador"), _reg("decimal_0"), linha=expr.linha))
                else:
                    self._negar("acumulador", linha=expr.linha)
            elif expr.operador == "inverter_bits":
                self._inverter_bits("acumulador", linha=expr.linha)
            elif expr.operador == "não":
                etq_verdadeiro = self._nova_etiqueta("nao_verd")
                etq_fim = self._nova_etiqueta("nao_fim")
                if self._eh_riscv:
                    self._emitir(_inst("saltar_se_igual", _reg("acumulador"), _reg("registo_geral_0_64"), _etq(etq_verdadeiro), linha=expr.linha))
                else:
                    self._emitir(_inst("comparar", _reg("acumulador"), _imm(0), linha=expr.linha))
                    self._emitir(_inst("saltar_se_igual", _etq(etq_verdadeiro), linha=expr.linha))
                self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0), linha=expr.linha))
                self._emitir(_inst("saltar", _etq(etq_fim), linha=expr.linha))
                self._emitir(DefinicaoEtiqueta(etq_verdadeiro, linha=expr.linha))
                self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(1), linha=expr.linha))
                self._emitir(DefinicaoEtiqueta(etq_fim, linha=expr.linha))
            return

        if isinstance(expr, ChamadaFuncao):
            if expr.nome == "para_decimal":
                self._gerar_expressao(expr.argumentos[0], escopos)
                self._emitir(_inst("converter_inteiro_para_decimal", _reg("decimal_0"), _reg("acumulador"), linha=expr.linha))
                self._emitir(_inst("decimal_para_bits", _reg("acumulador"), _reg("decimal_0"), linha=expr.linha))
                return
            if expr.nome == "para_inteiro":
                self._gerar_expressao(expr.argumentos[0], escopos)
                self._emitir(_inst("bits_para_decimal", _reg("decimal_0"), _reg("acumulador"), linha=expr.linha))
                self._emitir(_inst("converter_decimal_para_inteiro", _reg("acumulador"), _reg("decimal_0"), linha=expr.linha))
                return
            regs_arg = self._regs_argumento()
            n_regs_arg = len(regs_arg)
            regs_fp = self._regs_argumento_flutuante()
            eh_ext = expr.nome in self._funcoes_externas
            fn_alvo = self._assinaturas_funcoes.get(expr.nome)
            suporta_fp = fn_alvo is not None and bool(regs_fp)
            eh_ret_decimal = suporta_fp and fn_alvo is not None and fn_alvo.tipo_retorno == "decimal"
            eh_win64 = self.alvo_so == "windows_pe" and not self._tem_ligacao_retorno
            shadow = 32 if eh_win64 else 0
            n_args = len(expr.argumentos)

            reg_destinos: list[tuple[str, str, Expressao]] = []
            pilha_args: list[Expressao] = []
            int_idx = 0
            fp_idx = 0
            for idx, arg in enumerate(expr.argumentos):
                arg_eh_dec = (
                    suporta_fp
                    and fn_alvo is not None
                    and idx < len(fn_alvo.parametros)
                    and fn_alvo.parametros[idx].tipo == "decimal"
                )
                if eh_win64:
                    if idx < n_regs_arg:
                        if arg_eh_dec:
                            reg_destinos.append(("fp_reg", regs_fp[idx], arg))
                            fp_idx += 1
                        else:
                            reg_destinos.append(("int_reg", regs_arg[idx], arg))
                    else:
                        pilha_args.append(arg)
                else:
                    if arg_eh_dec:
                        if fp_idx < len(regs_fp):
                            reg_destinos.append(("fp_reg", regs_fp[fp_idx], arg))
                            fp_idx += 1
                        else:
                            pilha_args.append(arg)
                    else:
                        if int_idx < n_regs_arg:
                            reg_destinos.append(("int_reg", regs_arg[int_idx], arg))
                            int_idx += 1
                        else:
                            pilha_args.append(arg)

            if n_args == 0:
                if shadow:
                    self._ajustar_pilha(-shadow, linha=expr.linha)
                if self.alvo_so in {"linux_x86_64", "macho"} and eh_ext:
                    self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0), linha=expr.linha))
                self._emitir(_inst("chamar_rotina", _etq(expr.nome), linha=expr.linha))
                if shadow:
                    self._ajustar_pilha(shadow, linha=expr.linha)
                if eh_ret_decimal:
                    self._emitir(_inst("decimal_para_bits", _reg("acumulador"), _reg(regs_fp[0]), linha=expr.linha))
                return

            if not self._tem_ligacao_retorno:
                extras_frame = ((len(pilha_args) * 8 + 15) // 16) * 16 if pilha_args else 0
                args_reg_frame = ((len(reg_destinos) * 8 + 15) // 16) * 16 if reg_destinos else 0
                self._ajustar_pilha(-(shadow + extras_frame + args_reg_frame), linha=expr.linha)
                for j, arg in enumerate(pilha_args):
                    self._gerar_expressao(arg, escopos)
                    self._emitir(
                        _inst(
                            "guardar_memória",
                            _mem("ponteiro_pilha", args_reg_frame + shadow + j * 8),
                            _reg("acumulador"),
                            linha=expr.linha,
                        )
                    )
                for k, (_tipo_r, _reg_r, arg) in enumerate(reg_destinos):
                    self._gerar_expressao(arg, escopos)
                    self._emitir(_inst("guardar_memória", _mem("ponteiro_pilha", k * 8), _reg("acumulador"), linha=expr.linha))
                for k, (tipo_r, reg_r, _arg) in enumerate(reg_destinos):
                    if tipo_r == "fp_reg":
                        self._emitir(_inst("carregar_memória", _reg("acumulador"), _mem("ponteiro_pilha", k * 8), linha=expr.linha))
                        self._emitir(_inst("bits_para_decimal", _reg(reg_r), _reg("acumulador"), linha=expr.linha))
                    else:
                        self._emitir(_inst("carregar_memória", _reg(reg_r), _mem("ponteiro_pilha", k * 8), linha=expr.linha))
                if args_reg_frame:
                    self._ajustar_pilha(args_reg_frame, linha=expr.linha)
                if self.alvo_so in {"linux_x86_64", "macho"} and eh_ext:
                    self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(min(fp_idx, 8)), linha=expr.linha))
                self._emitir(_inst("chamar_rotina", _etq(expr.nome), linha=expr.linha))
                if shadow or extras_frame:
                    self._ajustar_pilha(shadow + extras_frame, linha=expr.linha)
                if eh_ret_decimal:
                    self._emitir(_inst("decimal_para_bits", _reg("acumulador"), _reg(regs_fp[0]), linha=expr.linha))
                return

            passo_pilha = 16
            for arg in reversed(pilha_args):
                self._gerar_expressao(arg, escopos)
                self._empilhar("acumulador", linha=expr.linha)
            for _tipo_r, _reg_r, arg in reg_destinos:
                self._gerar_expressao(arg, escopos)
                self._empilhar("acumulador", linha=expr.linha)
            for tipo_r, reg_r, _arg in reversed(reg_destinos):
                if tipo_r == "fp_reg":
                    reg_tmp = "registo_geral_9_64" if "registo_geral_9_64" in self.tabela.registos_especificos else "dados"
                    self._desempilhar(reg_tmp, linha=expr.linha)
                    self._emitir(_inst("bits_para_decimal", _reg(reg_r), _reg(reg_tmp), linha=expr.linha))
                else:
                    self._desempilhar(reg_r, linha=expr.linha)
            self._emitir(_inst("chamar_rotina", _etq(expr.nome), linha=expr.linha))
            if pilha_args:
                self._ajustar_pilha(len(pilha_args) * passo_pilha, linha=expr.linha)
            if eh_ret_decimal:
                self._emitir(_inst("decimal_para_bits", _reg("acumulador"), _reg(regs_fp[0]), linha=expr.linha))
            return

        if isinstance(expr, ExpressaoBinaria):
            # Avaliação por curto-circuito para 'e' e 'ou' lógicos (o segundo operando só é avaliado se necessário)
            if expr.operador == "e":
                etq_falso = self._nova_etiqueta("e_falso")
                etq_fim = self._nova_etiqueta("e_fim")
                self._gerar_expressao(expr.esquerda, escopos)
                if self._eh_riscv:
                    self._emitir(_inst("saltar_se_igual", _reg("acumulador"), _reg("registo_geral_0_64"), _etq(etq_falso), linha=expr.linha))
                else:
                    self._emitir(_inst("comparar", _reg("acumulador"), _imm(0), linha=expr.linha))
                    self._emitir(_inst("saltar_se_igual", _etq(etq_falso), linha=expr.linha))
                self._gerar_expressao(expr.direita, escopos)
                if self._eh_riscv:
                    self._emitir(_inst("saltar_se_igual", _reg("acumulador"), _reg("registo_geral_0_64"), _etq(etq_falso), linha=expr.linha))
                else:
                    self._emitir(_inst("comparar", _reg("acumulador"), _imm(0), linha=expr.linha))
                    self._emitir(_inst("saltar_se_igual", _etq(etq_falso), linha=expr.linha))
                self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(1), linha=expr.linha))
                self._emitir(_inst("saltar", _etq(etq_fim), linha=expr.linha))
                self._emitir(DefinicaoEtiqueta(etq_falso, linha=expr.linha))
                self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0), linha=expr.linha))
                self._emitir(DefinicaoEtiqueta(etq_fim, linha=expr.linha))
                return

            if expr.operador == "ou":
                etq_verd = self._nova_etiqueta("ou_verd")
                etq_fim = self._nova_etiqueta("ou_fim")
                self._gerar_expressao(expr.esquerda, escopos)
                if self._eh_riscv:
                    self._emitir(_inst("saltar_se_diferente", _reg("acumulador"), _reg("registo_geral_0_64"), _etq(etq_verd), linha=expr.linha))
                else:
                    self._emitir(_inst("comparar", _reg("acumulador"), _imm(0), linha=expr.linha))
                    self._emitir(_inst("saltar_se_diferente", _etq(etq_verd), linha=expr.linha))
                self._gerar_expressao(expr.direita, escopos)
                if self._eh_riscv:
                    self._emitir(_inst("saltar_se_diferente", _reg("acumulador"), _reg("registo_geral_0_64"), _etq(etq_verd), linha=expr.linha))
                else:
                    self._emitir(_inst("comparar", _reg("acumulador"), _imm(0), linha=expr.linha))
                    self._emitir(_inst("saltar_se_diferente", _etq(etq_verd), linha=expr.linha))
                self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0), linha=expr.linha))
                self._emitir(_inst("saltar", _etq(etq_fim), linha=expr.linha))
                self._emitir(DefinicaoEtiqueta(etq_verd, linha=expr.linha))
                self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(1), linha=expr.linha))
                self._emitir(DefinicaoEtiqueta(etq_fim, linha=expr.linha))
                return

            if expr.operador in {"deslocar_esquerda", "deslocar_direita"} and isinstance(expr.direita, LiteralInteiro) and 0 <= expr.direita.valor <= 63:
                mnem_desl = "deslocar_esquerda" if expr.operador == "deslocar_esquerda" else "deslocar_direita_aritmético"
                self._gerar_expressao(expr.esquerda, escopos)
                self._emitir(_inst(mnem_desl, _reg("acumulador"), _imm(expr.direita.valor), linha=expr.linha))
                return

            # Operadores binários estritos: empilha o operando esquerdo (mantendo alinhamento
            # a 16 octetos quando não há registo de ligação), avalia o direito e desempilha
            # esquerdo -> `acumulador`, direito -> `contador`
            self._gerar_expressao(expr.esquerda, escopos)
            self._empilhar("acumulador", linha=expr.linha)
            if not self._tem_ligacao_retorno:
                self._emitir(_inst("subtrair", _reg("ponteiro_pilha"), _imm(8), linha=expr.linha))
            self._gerar_expressao(expr.direita, escopos)
            self._emitir(_inst("mover_registo", _reg("contador"), _reg("acumulador"), linha=expr.linha))
            if not self._tem_ligacao_retorno:
                self._emitir(_inst("somar", _reg("ponteiro_pilha"), _imm(8), linha=expr.linha))
            self._desempilhar("acumulador", linha=expr.linha)

            if self.tipos_expressoes.get(id(expr.esquerda)) == "decimal":
                self._emitir(_inst("bits_para_decimal", _reg("decimal_0"), _reg("acumulador"), linha=expr.linha))
                self._emitir(_inst("bits_para_decimal", _reg("decimal_1"), _reg("contador"), linha=expr.linha))
                mapa_arit_dec = {
                    "+": "somar_decimal",
                    "-": "subtrair_decimal",
                    "*": "multiplicar_decimal",
                    "/": "dividir_decimal",
                }
                if expr.operador in mapa_arit_dec:
                    self._emitir(_inst(mapa_arit_dec[expr.operador], _reg("decimal_0"), _reg("decimal_1"), linha=expr.linha))
                    self._emitir(_inst("decimal_para_bits", _reg("acumulador"), _reg("decimal_0"), linha=expr.linha))
                    return
                # Em x86-64, comparações decimais ativam a bandeira de paridade para NaN (não é número)
                if self._tem_salto_paridade:
                    mapa_rel_dec = {
                        "igual": "saltar_se_igual",
                        "diferente": "saltar_se_diferente",
                        "menor_que": "saltar_se_abaixo",
                        "menor_ou_igual": "saltar_se_abaixo_ou_igual",
                        "maior_que": "saltar_se_acima",
                        "maior_ou_igual": "saltar_se_acima_ou_igual",
                    }
                    if expr.operador in mapa_rel_dec:
                        etq_verd = self._nova_etiqueta("cmpd_verd")
                        etq_falso = self._nova_etiqueta("cmpd_falso")
                        etq_fim = self._nova_etiqueta("cmpd_fim")
                        self._emitir(_inst("comparar_decimal", _reg("decimal_0"), _reg("decimal_1"), linha=expr.linha))
                        if expr.operador == "diferente":
                            self._emitir(_inst("saltar_se_paridade", _etq(etq_verd), linha=expr.linha))
                            self._emitir(_inst("saltar_se_diferente", _etq(etq_verd), linha=expr.linha))
                        else:
                            self._emitir(_inst("saltar_se_paridade", _etq(etq_falso), linha=expr.linha))
                            self._emitir(_inst(mapa_rel_dec[expr.operador], _etq(etq_verd), linha=expr.linha))
                        self._emitir(DefinicaoEtiqueta(etq_falso, linha=expr.linha))
                        self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0), linha=expr.linha))
                        self._emitir(_inst("saltar", _etq(etq_fim), linha=expr.linha))
                        self._emitir(DefinicaoEtiqueta(etq_verd, linha=expr.linha))
                        self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(1), linha=expr.linha))
                        self._emitir(DefinicaoEtiqueta(etq_fim, linha=expr.linha))
                        return
                else:
                    mapa_rel_dec_arm = {
                        "igual": "saltar_se_igual",
                        "diferente": "saltar_se_diferente",
                        "menor_que": "saltar_se_abaixo",
                        "menor_ou_igual": "saltar_se_abaixo_ou_igual",
                        "maior_que": "saltar_se_maior",
                        "maior_ou_igual": "saltar_se_maior_ou_igual",
                    }
                    if expr.operador in mapa_rel_dec_arm:
                        etq_verd = self._nova_etiqueta("cmpd_verd")
                        etq_fim = self._nova_etiqueta("cmpd_fim")
                        self._emitir(_inst("comparar_decimal", _reg("decimal_0"), _reg("decimal_1"), linha=expr.linha))
                        self._emitir(_inst(mapa_rel_dec_arm[expr.operador], _etq(etq_verd), linha=expr.linha))
                        self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0), linha=expr.linha))
                        self._emitir(_inst("saltar", _etq(etq_fim), linha=expr.linha))
                        self._emitir(DefinicaoEtiqueta(etq_verd, linha=expr.linha))
                        self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(1), linha=expr.linha))
                        self._emitir(DefinicaoEtiqueta(etq_fim, linha=expr.linha))
                        return

            mapa_aritmetica = {
                "+": "somar",
                "-": "subtrair",
                "*": "multiplicar",
                "/": "dividir",
                "resto": "resto_divisão",
                "e_bit": "e_lógico",
                "ou_bit": "ou_lógico",
                "ou_exclusivo_bit": "ou_exclusivo",
            }
            if expr.operador in mapa_aritmetica:
                self._emitir(_inst(mapa_aritmetica[expr.operador], _reg("acumulador"), _reg("contador"), linha=expr.linha))
                return

            if expr.operador in {"deslocar_esquerda", "deslocar_direita"}:
                mnem_desl = "deslocar_esquerda" if expr.operador == "deslocar_esquerda" else "deslocar_direita_aritmético"
                def_inst = self.tabela.obter_instrucao(mnem_desl)
                aceita_reg64 = any(
                    len(v.operandos) == 2
                    and v.operandos[1].tipo == "registo"
                    and v.operandos[1].largura_bits == 64
                    for v in def_inst.variantes
                )
                reg_contagem = "contador" if aceita_reg64 else "registo_contador_8"
                self._emitir(_inst(mnem_desl, _reg("acumulador"), _reg(reg_contagem), linha=expr.linha))
                return

            mapa_relacional = {
                "igual": "saltar_se_igual",
                "diferente": "saltar_se_diferente",
                "menor_que": "saltar_se_menor",
                "menor_ou_igual": "saltar_se_menor_ou_igual",
                "maior_que": "saltar_se_maior",
                "maior_ou_igual": "saltar_se_maior_ou_igual",
            }
            if expr.operador in mapa_relacional:
                etq_verd = self._nova_etiqueta("cmp_verd")
                etq_fim = self._nova_etiqueta("cmp_fim")
                if self._eh_riscv:
                    mapa_riscv = {
                        "igual": ("saltar_se_igual", "acumulador", "contador"),
                        "diferente": ("saltar_se_diferente", "acumulador", "contador"),
                        "menor_que": ("saltar_se_menor", "acumulador", "contador"),
                        "menor_ou_igual": ("saltar_se_maior_ou_igual", "contador", "acumulador"),
                        "maior_que": ("saltar_se_menor", "contador", "acumulador"),
                        "maior_ou_igual": ("saltar_se_maior_ou_igual", "acumulador", "contador"),
                    }
                    mnem_rv, reg_a, reg_b = mapa_riscv[expr.operador]
                    self._emitir(_inst(mnem_rv, _reg(reg_a), _reg(reg_b), _etq(etq_verd), linha=expr.linha))
                else:
                    self._emitir(_inst("comparar", _reg("acumulador"), _reg("contador"), linha=expr.linha))
                    self._emitir(_inst(mapa_relacional[expr.operador], _etq(etq_verd), linha=expr.linha))
                self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(0), linha=expr.linha))
                self._emitir(_inst("saltar", _etq(etq_fim), linha=expr.linha))
                self._emitir(DefinicaoEtiqueta(etq_verd, linha=expr.linha))
                self._emitir(_inst("mover_valor", _reg("acumulador"), _imm(1), linha=expr.linha))
                self._emitir(DefinicaoEtiqueta(etq_fim, linha=expr.linha))
                return


def compilar_nivel2(
    codigo_fonte: str,
    tabela: TabelaArquitetura,
    endereco_base: int = 0,
    alvo_so: str | None = None,
    diretorio_base: Path | None = None,
    emitir_arranque: bool = True,
    otimizar: bool = True,
) -> ResultadoBinario:
    """Compila código estruturado Nível 2 diretamente para binário multi-arquitetura."""
    codigo_resolvido = resolver_importacoes(codigo_fonte, diretorio_base=diretorio_base)
    programa = analisar_nivel2(codigo_resolvido)
    tipos = verificar_tipos(programa, exigir_principal=emitir_arranque)
    if otimizar:
        programa, _ = otimizar_programa_n2(programa)
        tipos = verificar_tipos(programa, exigir_principal=emitir_arranque)
    itens = _GeradorNivel2(tabela, tipos, alvo_so=alvo_so).gerar(
        programa, emitir_arranque=emitir_arranque
    )
    externos = {fn.nome for fn in programa.funcoes if fn.eh_externa}
    if not emitir_arranque and _programa_usa_alocacao(programa):
        externos.update({"__alocar_memoria", "__libertar_memoria"})
    return MotorBinario(tabela).codificar_programa(
        itens,
        endereco_base=endereco_base,
        simbolos_externos=externos,
    )


def compilar_ficheiro_nivel2(
    caminho: Path,
    tabela: TabelaArquitetura,
    endereco_base: int = 0,
    alvo_so: str | None = None,
    emitir_arranque: bool = True,
    otimizar: bool = True,
) -> ResultadoBinario:
    """Lê um ficheiro `.luso` em codificação universal de texto e compila-o a partir do Nível 2."""
    if caminho.suffix.lower() != ".luso":
        raise ErroLusoCodigo(
            f"Extensão de ficheiro inválida '{caminho.suffix}'. "
            "Os ficheiros LusoCódigo devem usar a extensão '.luso'."
        )
    if not caminho.is_file():
        raise ErroLusoCodigo(f"Ficheiro fonte não encontrado: {caminho}")
    caminho_res = caminho.resolve()
    codigo_orig = caminho.read_text(encoding="utf-8")
    codigo_resolvido, mapa_origem = resolver_importacoes_com_origem(
        codigo_orig,
        diretorio_base=caminho.parent,
        caminho_principal=caminho_res,
    )
    try:
        programa = analisar_nivel2(codigo_resolvido)
        tipos = verificar_tipos(programa, exigir_principal=emitir_arranque)
        if otimizar:
            programa, _ = otimizar_programa_n2(programa)
            tipos = verificar_tipos(programa, exigir_principal=emitir_arranque)
        itens = _GeradorNivel2(tabela, tipos, alvo_so=alvo_so).gerar(
            programa, emitir_arranque=emitir_arranque
        )
        externos = {fn.nome for fn in programa.funcoes if fn.eh_externa}
        if not emitir_arranque and _programa_usa_alocacao(programa):
            externos.update({"__alocar_memoria", "__libertar_memoria"})
        return MotorBinario(tabela).codificar_programa(
            itens,
            endereco_base=endereco_base,
            simbolos_externos=externos,
        )
    except (ErroLexico, ErroSintatico, ErroTipo) as erro:
        linha_err = getattr(erro, "linha", None)
        if isinstance(linha_err, int):
            orig_path, orig_linha = mapa_origem.mapear(linha_err)
            if orig_path is not None and orig_path != caminho_res:
                raise type(erro)(
                    f"[{orig_path.name}:{orig_linha}] {erro}",
                    linha=orig_linha,
                ) from erro
        raise
