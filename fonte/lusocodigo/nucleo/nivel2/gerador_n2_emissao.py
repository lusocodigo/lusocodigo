"""Primitivas de emissão e gestão de pilha/registos do gerador Nível 2."""

from __future__ import annotations

from lusocodigo.nucleo.convencao_chamada import obter_convencao_abi
from lusocodigo.nucleo.erros import ErroCodificacao
from lusocodigo.nucleo.nivel2.arvore_n2 import (
    AcessoIndice,
    AlocarMemoria,
    Atribuicao,
    AtribuicaoIndice,
    ChamadaFuncao,
    DeclaracaoFuncao,
    DeclaracaoVariavel,
    Expressao,
    ExpressaoBinaria,
    ExpressaoUnaria,
    Instrucao,
    InstrucaoDevolver,
    InstrucaoEnquanto,
    InstrucaoExpressao,
    InstrucaoLibertarMemoria,
    InstrucaoParaCada,
    InstrucaoSe,
    Programa,
)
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

_TAMANHO_ARENA_BLOCO = 4080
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


class _BaseEmissorNivel2:
    """Camada base com estado de geração, convenções de chamada e primitivas de emissão."""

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
