"""Simulador / micro-emulador passo-a-passo para programas Nível 1 e Nível 2."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from nucleo.erros import ErroCodificacao, ErroLusoCodigo
from nucleo.modelo_ir import (
    DefinicaoEtiqueta,
    DiretivaDados,
    DiretivaOrigem,
    InstrucaoMontagem,
    ItemPrograma,
    Operando,
    OperandoEtiqueta,
    OperandoImediato,
    OperandoMemoriaBaseDeslocamento,
    OperandoMemoriaDireta,
    OperandoMemoriaIndexada,
    OperandoMemoriaIndireta,
    OperandoRegisto,
)
from nucleo.modulos import resolver_importacoes
from nucleo.montador import analisar_montagem
from nucleo.motor_binario import MotorBinario
from nucleo.nivel2.gerador_n2 import _GeradorNivel2
from nucleo.nivel2.sintatico_n2 import analisar_nivel2
from nucleo.nivel2.verificador_n2 import verificar_tipos
from nucleo.nivel3.tradutor_n3 import traduzir_nivel3_para_nivel2
from nucleo.tabela import TabelaArquitetura


@dataclass
class EstadoMaquina:
    """Estado arquitetural da CPU simulada."""

    pc: int = 0
    registos: dict[str, int] = field(default_factory=dict)
    bandeiras: dict[str, bool] = field(
        default_factory=lambda: {"Z": False, "N": False, "C": False, "V": False, "P": False, "I": False}
    )
    memoria: bytearray = field(default_factory=lambda: bytearray(65536))
    portas_es: dict[int, int] = field(default_factory=dict)
    pilha_chamadas: list[int] = field(default_factory=list)
    parado: bool = False


@dataclass(frozen=True)
class PassoSimulacao:
    """Registo de execução de um único passo na simulação."""

    passo: int
    pc_antes: int
    mnemonica: str
    linha: int
    pc_depois: int


@dataclass
class ResultadoSimulacao:
    """Resultado completo de uma execução simulada."""

    estado: EstadoMaquina
    passos_executados: int
    parou_normalmente: bool
    trace: list[PassoSimulacao] = field(default_factory=list)


class SimuladorNivel1:
    """Micro-emulador passo-a-passo de IR Nível 1 multi-arquitetura."""

    def __init__(self, tabela: TabelaArquitetura, tamanho_memoria: int = 262144) -> None:
        self.tabela = tabela
        self.tamanho_memoria = tamanho_memoria
        self._id_arq = tabela.metadados.identificador
        self._largura_padrao = tabela.metadados.largura_palavra_bits
        self._mascara_padrao = (1 << self._largura_padrao) - 1
        self._endian = "little" if tabela.ordem_bytes.dados == "little_endian" else "big"
        self._carry_invertido = self._id_arq in {"mos6502", "arm64"}
        if self._id_arq == "arm64":
            self._passo_pilha = 16
        elif self._id_arq in {"x86_64", "riscv64"}:
            self._passo_pilha = 8
        else:
            self._passo_pilha = max(max(1, self._largura_padrao // 8), tabela.metadados.alinhamento_pilha_bytes)

    def _largura_reg(self, nome: str) -> int:
        return self.tabela.resolver_registo(nome).largura_bits

    def _mascara_reg(self, nome: str) -> int:
        return (1 << self._largura_reg(nome)) - 1

    def _ler_reg(self, estado: EstadoMaquina, nome: str) -> int:
        esp = self.tabela.obter_nome_registo_especifico(nome)
        if esp == "REGISTO_X0_64" and self.tabela.metadados.identificador == "riscv64":
            return 0
        return estado.registos.get(esp, 0) & self._mascara_reg(nome)

    def _ler_reg_sinalizado(self, estado: EstadoMaquina, nome: str) -> int:
        larg = self._largura_reg(nome)
        val = self._ler_reg(estado, nome)
        sinal = 1 << (larg - 1)
        return val - (1 << larg) if (val & sinal) else val

    def _escrever_reg(self, estado: EstadoMaquina, nome: str, valor: int) -> None:
        esp = self.tabela.obter_nome_registo_especifico(nome)
        if esp == "REGISTO_X0_64" and self._id_arq == "riscv64":
            return
        val_mask = valor & self._mascara_reg(nome)
        estado.registos[esp] = val_mask
        if self._id_arq == "z80":
            pares = {
                "REGISTO_BC_16": ("REGISTO_B_8", "REGISTO_C_8"),
                "REGISTO_DE_16": ("REGISTO_D_8", "REGISTO_E_8"),
                "REGISTO_HL_16": ("REGISTO_H_8", "REGISTO_L_8"),
            }
            if esp in pares:
                hi, lo = pares[esp]
                estado.registos[hi] = (val_mask >> 8) & 0xFF
                estado.registos[lo] = val_mask & 0xFF
            else:
                for par, (hi, lo) in pares.items():
                    if esp in {hi, lo}:
                        v_hi = estado.registos.get(hi, 0) & 0xFF
                        v_lo = estado.registos.get(lo, 0) & 0xFF
                        estado.registos[par] = (v_hi << 8) | v_lo
                        break

    def _atualizar_zn(self, estado: EstadoMaquina, valor: int, largura_bits: int) -> None:
        mascara = (1 << largura_bits) - 1
        v = valor & mascara
        estado.bandeiras["Z"] = (v == 0)
        estado.bandeiras["N"] = bool(v & (1 << (largura_bits - 1)))
        estado.bandeiras["P"] = ((v & 0xFF).bit_count() % 2 == 0)

    def _ler_mem(self, estado: EstadoMaquina, endereco: int, nbytes: int, sinalizado: bool = False) -> int:
        addr = endereco % len(estado.memoria)
        fatia = bytes(estado.memoria[(addr + i) % len(estado.memoria)] for i in range(nbytes))
        return int.from_bytes(fatia, "little" if self._endian == "little" else "big", signed=sinalizado)

    def _escrever_mem(self, estado: EstadoMaquina, endereco: int, valor: int, nbytes: int) -> None:
        mask = (1 << (nbytes * 8)) - 1
        dados = (valor & mask).to_bytes(nbytes, "little" if self._endian == "little" else "big", signed=False)
        for i, b in enumerate(dados):
            estado.memoria[(endereco + i) % len(estado.memoria)] = b

    def _resolver_endereco_operando(self, estado: EstadoMaquina, op: Operando) -> int:
        if isinstance(op, OperandoMemoriaIndireta):
            return self._ler_reg(estado, op.registo_base)
        if isinstance(op, OperandoMemoriaBaseDeslocamento):
            return self._ler_reg(estado, op.registo_base) + op.deslocamento
        if isinstance(op, OperandoMemoriaIndexada):
            return (
                self._ler_reg(estado, op.registo_base)
                + self._ler_reg(estado, op.registo_indice) * op.escala
                + op.deslocamento
            )
        if isinstance(op, OperandoMemoriaDireta):
            return op.endereco
        raise ErroLusoCodigo(f"Operando não é de memória: {op}")

    def _executar_syscall_linux_abi(
        self,
        estado: EstadoMaquina,
        heap_cursor: int,
        reg_num: str,
        reg_ret: str,
        reg_mmap_len: str,
        reg_write_len: str,
    ) -> int:
        """Executa chamadas de sistema Linux genéricas (ARM64 / RISC-V 64)."""
        sys_num = self._ler_reg(estado, reg_num)
        if sys_num == 222:
            tam_req = max(16, (self._ler_reg(estado, reg_mmap_len) + 15) & ~15)
            limite_heap = max(0x10000, len(estado.memoria) - 65536)
            if heap_cursor + tam_req <= limite_heap:
                ptr = heap_cursor
                heap_cursor += tam_req
                self._escrever_reg(estado, reg_ret, ptr)
            else:
                self._escrever_reg(estado, reg_ret, (1 << 64) - 1)
        elif sys_num == 64:
            self._escrever_reg(estado, reg_ret, self._ler_reg(estado, reg_write_len))
        elif sys_num in {63, 215}:
            self._escrever_reg(estado, reg_ret, 0)
        elif sys_num in {93, 94}:
            estado.parado = True
        else:
            estado.parado = True
        return heap_cursor

    def _ler_valor_operando(self, estado: EstadoMaquina, op: Operando) -> int:
        if isinstance(op, OperandoRegisto):
            return self._ler_reg(estado, op.nome)
        if isinstance(op, OperandoImediato):
            return op.valor
        addr = self._resolver_endereco_operando(estado, op)
        return self._ler_mem(estado, addr, max(1, self._largura_padrao // 8))

    def executar(
        self,
        itens: Sequence[ItemPrograma],
        passos_max: int = 10000,
        registos_iniciais: dict[str, int] | None = None,
        memoria_inicial: dict[int, int] | None = None,
        registar_trace: bool = True,
        etiqueta_inicial: str | None = None,
    ) -> ResultadoSimulacao:
        """Executa uma lista de itens IR passo-a-passo."""
        # Valida previamente com MotorBinario para garantir programa bem-formado
        MotorBinario(self.tabela).codificar_programa(itens)

        estado = EstadoMaquina(memoria=bytearray(self.tamanho_memoria))
        if self.tabela.registos_universais.get("PONTEIRO_PILHA"):
            sp_init = 0xFF if self._largura_padrao == 8 and self.tabela.metadados.identificador == "mos6502" else (self.tamanho_memoria - 16)
            self._escrever_reg(estado, "PONTEIRO_PILHA", sp_init)
        if self.tabela.registos_universais.get("PONTEIRO_BASE"):
            self._escrever_reg(estado, "PONTEIRO_BASE", self.tamanho_memoria - 16)

        if registos_iniciais:
            for k, v in registos_iniciais.items():
                self._escrever_reg(estado, k, v)
        if memoria_inicial:
            for addr, byte_val in memoria_inicial.items():
                estado.memoria[addr % len(estado.memoria)] = byte_val & 0xFF

        instrucoes: list[InstrucaoMontagem] = []
        etiquetas: dict[str, int] = {}
        cursor_dados = 0
        for item in itens:
            if isinstance(item, DefinicaoEtiqueta):
                etiquetas[item.nome] = len(instrucoes)
            elif isinstance(item, DiretivaOrigem):
                cursor_dados = item.endereco
            elif isinstance(item, DiretivaDados):
                for b in item.dados:
                    estado.memoria[cursor_dados % len(estado.memoria)] = b
                    cursor_dados += 1
            elif isinstance(item, InstrucaoMontagem):
                instrucoes.append(item)

        if etiqueta_inicial is not None:
            if etiqueta_inicial not in etiquetas:
                raise ErroLusoCodigo(f"Etiqueta inicial '{etiqueta_inicial}' não encontrada.")
            estado.pc = etiquetas[etiqueta_inicial]

        trace: list[PassoSimulacao] = []
        passos = 0
        bytes_palavra = max(1, self._largura_padrao // 8)
        heap_cursor = 0x10000

        while 0 <= estado.pc < len(instrucoes) and not estado.parado and passos < passos_max:
            inst = instrucoes[estado.pc]
            pc_antes = estado.pc
            proximo_pc = pc_antes + 1
            mnem = inst.mnemonica
            ops = inst.operandos

            if mnem == "MOVER_VALOR":
                self._escrever_reg(estado, ops[0].nome, ops[1].valor)  # type: ignore[union-attr]
                if self.tabela.obter_instrucao(mnem).altera_estado:
                    self._atualizar_zn(estado, self._ler_reg(estado, ops[0].nome), self._largura_reg(ops[0].nome))  # type: ignore[union-attr]

            elif mnem == "CARREGAR_SUPERIOR":
                val = (ops[1].valor & 0xFFFFF) << 12  # type: ignore[union-attr]
                if val & 0x80000000:
                    val -= 0x100000000
                self._escrever_reg(estado, ops[0].nome, val)  # type: ignore[union-attr]

            elif mnem == "CARREGAR_PC_SUPERIOR":
                imm = ops[1].valor & 0xFFFFF  # type: ignore[union-attr]
                if imm & 0x80000:
                    imm -= 0x100000
                self._escrever_reg(estado, ops[0].nome, (pc_antes * 4) + (imm << 12))  # type: ignore[union-attr]

            elif mnem == "COPIAR_BLOCO":
                bc = self._ler_reg(estado, "REGISTO_BC_16")
                hl = self._ler_reg(estado, "REGISTO_HL_16")
                de = self._ler_reg(estado, "REGISTO_DE_16")
                for idx_c in range(bc):
                    b_val = self._ler_mem(estado, (hl + idx_c) & 0xFFFF, 1)
                    self._escrever_mem(estado, (de + idx_c) & 0xFFFF, b_val, 1)
                self._escrever_reg(estado, "REGISTO_BC_16", 0)
                self._escrever_reg(estado, "REGISTO_HL_16", (hl + bc) & 0xFFFF)
                self._escrever_reg(estado, "REGISTO_DE_16", (de + bc) & 0xFFFF)

            elif mnem == "MOVER_REGISTO":
                val = self._ler_reg(estado, ops[1].nome)  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, val)  # type: ignore[union-attr]

            elif mnem in {"BITS_PARA_DECIMAL", "DECIMAL_PARA_BITS"}:
                val = self._ler_reg(estado, ops[1].nome) & 0xFFFFFFFFFFFFFFFF  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, val)  # type: ignore[union-attr]

            elif mnem == "CARREGAR_MEMÓRIA":
                addr = self._resolver_endereco_operando(estado, ops[1])
                larg_bits = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                val = self._ler_mem(estado, addr, max(1, larg_bits // 8))
                self._escrever_reg(estado, ops[0].nome, val)  # type: ignore[union-attr]
                if self.tabela.obter_instrucao(mnem).altera_estado:
                    self._atualizar_zn(estado, val, larg_bits)

            elif mnem == "CARREGAR_BYTE_SEM_SINAL":
                addr = self._resolver_endereco_operando(estado, ops[1])
                self._escrever_reg(estado, ops[0].nome, self._ler_mem(estado, addr, 1))  # type: ignore[union-attr]

            elif mnem == "GUARDAR_MEMÓRIA":
                addr = self._resolver_endereco_operando(estado, ops[0])
                larg_bits = self._largura_reg(ops[1].nome)  # type: ignore[union-attr]
                val = self._ler_reg(estado, ops[1].nome)  # type: ignore[union-attr]
                self._escrever_mem(estado, addr, val, max(1, larg_bits // 8))

            elif mnem == "GUARDAR_BYTE":
                addr = self._resolver_endereco_operando(estado, ops[0])
                val = self._ler_reg(estado, ops[1].nome) & 0xFF  # type: ignore[union-attr]
                self._escrever_mem(estado, addr, val, 1)

            elif mnem in {"SOMAR", "SOMAR_COM_TRANSPORTE"}:
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                a = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                b = self._ler_valor_operando(estado, ops[1])
                usa_carry = mnem == "SOMAR_COM_TRANSPORTE" or self._id_arq == "mos6502"
                c_in = 1 if (usa_carry and estado.bandeiras["C"]) else 0
                res = a + b + c_in
                mask = (1 << larg) - 1
                estado.bandeiras["C"] = res > mask
                sa = a - (1 << larg) if (a & (1 << (larg - 1))) else a
                sb = b - (1 << larg) if (b & (1 << (larg - 1))) else b
                sr = (res & mask) - (1 << larg) if ((res & mask) & (1 << (larg - 1))) else (res & mask)
                estado.bandeiras["V"] = (sa >= 0 and sb >= 0 and sr < 0) or (sa < 0 and sb < 0 and sr >= 0)
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem in {"SUBTRAIR", "SUBTRAIR_COM_TRANSPORTE"}:
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                a = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                b = self._ler_valor_operando(estado, ops[1])
                if mnem == "SUBTRAIR_COM_TRANSPORTE" or self._id_arq == "mos6502":
                    borrow = (0 if estado.bandeiras["C"] else 1) if self._carry_invertido else (1 if estado.bandeiras["C"] else 0)
                else:
                    borrow = 0
                res = a - b - borrow
                mask = (1 << larg) - 1
                estado.bandeiras["C"] = (res >= 0) if self._carry_invertido else (res < 0)
                sa = a - (1 << larg) if (a & (1 << (larg - 1))) else a
                sb = b - (1 << larg) if (b & (1 << (larg - 1))) else b
                sr = (res & mask) - (1 << larg) if ((res & mask) & (1 << (larg - 1))) else (res & mask)
                estado.bandeiras["V"] = (sa >= 0 and sb < 0 and sr < 0) or (sa < 0 and sb >= 0 and sr >= 0)
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem == "COMPARAR":
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                a = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                b = self._ler_valor_operando(estado, ops[1]) & ((1 << larg) - 1)
                res = a - b
                mask = (1 << larg) - 1
                estado.bandeiras["C"] = (a >= b) if self._carry_invertido else (a < b)
                sa = a - (1 << larg) if (a & (1 << (larg - 1))) else a
                sb = b - (1 << larg) if (b & (1 << (larg - 1))) else b
                sr = (res & mask) - (1 << larg) if ((res & mask) & (1 << (larg - 1))) else (res & mask)
                estado.bandeiras["V"] = (sa >= 0 and sb < 0 and sr < 0) or (sa < 0 and sb >= 0 and sr >= 0)
                self._atualizar_zn(estado, res, larg)

            elif mnem == "DEFINIR_SE_MENOR":
                a_s = self._ler_reg_sinalizado(estado, ops[0].nome)  # type: ignore[union-attr]
                b_s = self._ler_reg_sinalizado(estado, ops[1].nome)  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, 1 if a_s < b_s else 0)  # type: ignore[union-attr]

            elif mnem == "INCREMENTAR":
                if isinstance(ops[0], OperandoRegisto):
                    larg = self._largura_reg(ops[0].nome)
                    res = self._ler_reg(estado, ops[0].nome) + 1
                    self._escrever_reg(estado, ops[0].nome, res)
                    self._atualizar_zn(estado, res, larg)
                else:
                    addr = self._resolver_endereco_operando(estado, ops[0])
                    res = self._ler_mem(estado, addr, 1) + 1
                    self._escrever_mem(estado, addr, res, 1)
                    self._atualizar_zn(estado, res, 8)

            elif mnem == "DECREMENTAR":
                if isinstance(ops[0], OperandoRegisto):
                    larg = self._largura_reg(ops[0].nome)
                    res = self._ler_reg(estado, ops[0].nome) - 1
                    self._escrever_reg(estado, ops[0].nome, res)
                    self._atualizar_zn(estado, res, larg)
                else:
                    addr = self._resolver_endereco_operando(estado, ops[0])
                    res = self._ler_mem(estado, addr, 1) - 1
                    self._escrever_mem(estado, addr, res, 1)
                    self._atualizar_zn(estado, res, 8)

            elif mnem == "MULTIPLICAR":
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                res = self._ler_reg_sinalizado(estado, ops[0].nome) * (  # type: ignore[union-attr]
                    self._ler_reg_sinalizado(estado, ops[1].nome) if isinstance(ops[1], OperandoRegisto) else ops[1].valor  # type: ignore[union-attr]
                )
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem in {"DIVIDIR", "RESTO_DIVISÃO"}:
                a = self._ler_reg_sinalizado(estado, ops[0].nome)  # type: ignore[union-attr]
                b = self._ler_reg_sinalizado(estado, ops[1].nome)  # type: ignore[union-attr]
                if b == 0:
                    raise ErroLusoCodigo("Divisão por zero na simulação.")
                q = (abs(a) // abs(b)) * (-1 if (a < 0) ^ (b < 0) else 1)
                res = q if mnem == "DIVIDIR" else (a - q * b)
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]

            elif mnem == "NEGAR":
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                res = -self._ler_reg_sinalizado(estado, ops[0].nome)  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem == "INVERTER_BITS":
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                res = ~self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem in {"E_LÓGICO", "OU_LÓGICO", "OU_EXCLUSIVO"}:
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                a = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                b = self._ler_valor_operando(estado, ops[1])
                res = (a & b) if mnem == "E_LÓGICO" else ((a | b) if mnem == "OU_LÓGICO" else (a ^ b))
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem in {"DESLOCAR_ESQUERDA", "DESLOCAR_DIREITA_LÓGICO", "DESLOCAR_DIREITA_ARITMÉTICO"}:
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                cnt = self._ler_valor_operando(estado, ops[1]) if len(ops) > 1 else 1
                if mnem == "DESLOCAR_ESQUERDA":
                    res = self._ler_reg(estado, ops[0].nome) << cnt  # type: ignore[union-attr]
                elif mnem == "DESLOCAR_DIREITA_LÓGICO":
                    res = self._ler_reg(estado, ops[0].nome) >> cnt  # type: ignore[union-attr]
                else:
                    res = self._ler_reg_sinalizado(estado, ops[0].nome) >> cnt  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem == "EMPILHAR":
                sp = self._ler_reg(estado, "PONTEIRO_PILHA") - self._passo_pilha
                self._escrever_reg(estado, "PONTEIRO_PILHA", sp)
                val = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                self._escrever_mem(estado, sp, val, max(1, self._largura_reg(ops[0].nome) // 8))  # type: ignore[union-attr]

            elif mnem == "DESEMPILHAR":
                sp = self._ler_reg(estado, "PONTEIRO_PILHA")
                val = self._ler_mem(estado, sp, max(1, self._largura_reg(ops[0].nome) // 8))  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, val)  # type: ignore[union-attr]
                self._escrever_reg(estado, "PONTEIRO_PILHA", sp + self._passo_pilha)

            elif mnem == "LER_PORTA_ES":
                porta = ops[1].valor  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, estado.portas_es.get(porta, 0) & 0xFF)  # type: ignore[union-attr]

            elif mnem == "ESCREVER_PORTA_ES":
                porta = ops[0].valor  # type: ignore[union-attr]
                estado.portas_es[porta] = self._ler_reg(estado, ops[1].nome) & 0xFF  # type: ignore[union-attr]

            elif mnem == "ATIVAR_BIT_PORTA":
                porta, bit = ops[0].valor, ops[1].valor  # type: ignore[union-attr]
                estado.portas_es[porta] = estado.portas_es.get(porta, 0) | (1 << bit)

            elif mnem == "LIMPAR_BIT_PORTA":
                porta, bit = ops[0].valor, ops[1].valor  # type: ignore[union-attr]
                estado.portas_es[porta] = estado.portas_es.get(porta, 0) & ~(1 << bit)

            elif mnem == "SALTAR_SE_BIT_PORTA_ATIVO":
                porta, bit = ops[0].valor, ops[1].valor  # type: ignore[union-attr]
                if (estado.portas_es.get(porta, 0) >> bit) & 1:
                    proximo_pc = pc_antes + 2

            elif mnem == "SALTAR_SE_BIT_PORTA_INATIVO":
                porta, bit = ops[0].valor, ops[1].valor  # type: ignore[union-attr]
                if not ((estado.portas_es.get(porta, 0) >> bit) & 1):
                    proximo_pc = pc_antes + 2

            elif mnem == "LIMPAR_TRANSPORTE":
                estado.bandeiras["C"] = False
            elif mnem == "ATIVAR_TRANSPORTE":
                estado.bandeiras["C"] = True
            elif mnem == "ATIVAR_INTERRUPÇÕES":
                estado.bandeiras["I"] = True
            elif mnem == "DESATIVAR_INTERRUPÇÕES":
                estado.bandeiras["I"] = False

            elif mnem in {"SALTAR", "SALTAR_RELATIVO", "SALTAR_LONGO"}:
                proximo_pc = etiquetas[ops[0].nome]  # type: ignore[union-attr]

            elif mnem in {"CHAMAR_ROTINA", "CHAMAR_LONGO"}:
                estado.pilha_chamadas.append(pc_antes + 1)
                if self._id_arq == "x86_64":
                    sp = self._ler_reg(estado, "PONTEIRO_PILHA") - self._passo_pilha
                    self._escrever_reg(estado, "PONTEIRO_PILHA", sp)
                    self._escrever_mem(estado, sp, pc_antes + 1, 8)
                proximo_pc = etiquetas[ops[0].nome]  # type: ignore[union-attr]

            elif mnem == "CHAMAR_ENDEREÇO":
                alvo_pc = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                estado.pilha_chamadas.append(pc_antes + 1)
                if self._id_arq == "x86_64":
                    sp = self._ler_reg(estado, "PONTEIRO_PILHA") - self._passo_pilha
                    self._escrever_reg(estado, "PONTEIRO_PILHA", sp)
                    self._escrever_mem(estado, sp, pc_antes + 1, 8)
                elif self._id_arq == "riscv64":
                    self._escrever_reg(estado, "REGISTO_X1_64", pc_antes + 1)
                proximo_pc = alvo_pc

            elif mnem == "DECREMENTAR_E_SALTAR":
                b_val = (self._ler_reg(estado, "REGISTO_B_8") - 1) & 0xFF
                self._escrever_reg(estado, "REGISTO_B_8", b_val)
                if b_val != 0:
                    proximo_pc = etiquetas[ops[0].nome]  # type: ignore[union-attr]

            elif mnem in {"RETORNAR", "RETORNAR_INTERRUPÇÃO"}:
                if not estado.pilha_chamadas:
                    estado.parado = True
                else:
                    if self._id_arq == "x86_64":
                        sp = self._ler_reg(estado, "PONTEIRO_PILHA")
                        self._escrever_reg(estado, "PONTEIRO_PILHA", sp + self._passo_pilha)
                    proximo_pc = estado.pilha_chamadas.pop()

            elif mnem in {"PARAR_PROCESSADOR", "DORMIR_PROCESSADOR", "INTERRUPÇÃO_SOFTWARE"}:
                estado.parado = True

            elif mnem == "CHAMADA_SISTEMA":
                if self._id_arq == "x86_64":
                    sys_num = self._ler_reg(estado, "REGISTO_RAX_64")
                    if sys_num == 9:
                        tam_req = max(16, (self._ler_reg(estado, "REGISTO_RSI_64") + 15) & ~15)
                        limite_heap = max(0x10000, len(estado.memoria) - 65536)
                        if heap_cursor + tam_req <= limite_heap:
                            ptr = heap_cursor
                            heap_cursor += tam_req
                            self._escrever_reg(estado, "REGISTO_RAX_64", ptr)
                        else:
                            self._escrever_reg(estado, "REGISTO_RAX_64", (1 << 64) - 1)
                    elif sys_num == 1:
                        self._escrever_reg(estado, "REGISTO_RAX_64", self._ler_reg(estado, "REGISTO_RDX_64"))
                    elif sys_num == 0:
                        self._escrever_reg(estado, "REGISTO_RAX_64", 0)
                    elif sys_num == 11:
                        self._escrever_reg(estado, "REGISTO_RAX_64", 0)
                    elif sys_num in {60, 231}:
                        self._escrever_reg(estado, "REGISTO_RAX_64", self._ler_reg(estado, "REGISTO_RDI_64"))
                        estado.parado = True
                    else:
                        estado.parado = True
                elif self._id_arq == "arm64":
                    heap_cursor = self._executar_syscall_linux_abi(
                        estado,
                        heap_cursor,
                        "REGISTO_X8_64",
                        "REGISTO_X0_64",
                        "REGISTO_X1_64",
                        "REGISTO_X2_64",
                    )
                elif self._id_arq == "riscv64":
                    heap_cursor = self._executar_syscall_linux_abi(
                        estado,
                        heap_cursor,
                        "REGISTO_X17_64",
                        "REGISTO_X10_64",
                        "REGISTO_X11_64",
                        "REGISTO_X12_64",
                    )
                else:
                    estado.parado = True

            elif mnem in {
                "SALTAR_SE_IGUAL", "SALTAR_SE_DIFERENTE",
                "SALTAR_SE_MENOR", "SALTAR_SE_MENOR_OU_IGUAL",
                "SALTAR_SE_MAIOR", "SALTAR_SE_MAIOR_OU_IGUAL",
                "SALTAR_SE_ABAIXO", "SALTAR_SE_ABAIXO_OU_IGUAL",
                "SALTAR_SE_ACIMA", "SALTAR_SE_ACIMA_OU_IGUAL",
                "SALTAR_SE_TRANSPORTE", "SALTAR_SE_SEM_TRANSPORTE",
                "SALTAR_SE_PARIDADE", "SALTAR_SE_SEM_PARIDADE",
            }:
                if len(ops) == 3:
                    # RISC-V: BEQ/BNE/BLT/BGE/BLTU/BGEU rs1, rs2, etq
                    a_s = self._ler_reg_sinalizado(estado, ops[0].nome)  # type: ignore[union-attr]
                    b_s = self._ler_reg_sinalizado(estado, ops[1].nome)  # type: ignore[union-attr]
                    a_u = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                    b_u = self._ler_reg(estado, ops[1].nome)  # type: ignore[union-attr]
                    cond = (
                        (mnem == "SALTAR_SE_IGUAL" and a_s == b_s)
                        or (mnem == "SALTAR_SE_DIFERENTE" and a_s != b_s)
                        or (mnem == "SALTAR_SE_MENOR" and a_s < b_s)
                        or (mnem == "SALTAR_SE_MAIOR_OU_IGUAL" and a_s >= b_s)
                        or (mnem == "SALTAR_SE_ABAIXO" and a_u < b_u)
                        or (mnem == "SALTAR_SE_ACIMA_OU_IGUAL" and a_u >= b_u)
                    )
                    alvo_etq = ops[2].nome  # type: ignore[union-attr]
                else:
                    z = estado.bandeiras["Z"]
                    n = estado.bandeiras["N"]
                    v = estado.bandeiras["V"]
                    c = estado.bandeiras["C"]
                    p = estado.bandeiras["P"]
                    c_borrow = (not c) if self._carry_invertido else c
                    cond = (
                        (mnem == "SALTAR_SE_IGUAL" and z)
                        or (mnem == "SALTAR_SE_DIFERENTE" and not z)
                        or (mnem == "SALTAR_SE_MENOR" and (n != v))
                        or (mnem == "SALTAR_SE_MENOR_OU_IGUAL" and (z or (n != v)))
                        or (mnem == "SALTAR_SE_MAIOR" and (not z and (n == v)))
                        or (mnem == "SALTAR_SE_MAIOR_OU_IGUAL" and (n == v))
                        or (mnem == "SALTAR_SE_ABAIXO" and c_borrow)
                        or (mnem == "SALTAR_SE_ABAIXO_OU_IGUAL" and (c_borrow or z))
                        or (mnem == "SALTAR_SE_ACIMA" and (not c_borrow and not z))
                        or (mnem == "SALTAR_SE_ACIMA_OU_IGUAL" and not c_borrow)
                        or (mnem == "SALTAR_SE_TRANSPORTE" and c)
                        or (mnem == "SALTAR_SE_SEM_TRANSPORTE" and not c)
                        or (mnem == "SALTAR_SE_PARIDADE" and p)
                        or (mnem == "SALTAR_SE_SEM_PARIDADE" and not p)
                    )
                    alvo_etq = ops[0].nome  # type: ignore[union-attr]
                if cond:
                    proximo_pc = etiquetas[alvo_etq]

            elif mnem == "NENHUMA_OPERAÇÃO":
                pass

            else:
                raise ErroCodificacao(
                    f"Instrução '{mnem}' não suportada pelo simulador nesta versão.",
                    linha=inst.linha,
                )

            estado.pc = proximo_pc
            passos += 1
            if registar_trace:
                trace.append(
                    PassoSimulacao(
                        passo=passos,
                        pc_antes=pc_antes,
                        mnemonica=mnem,
                        linha=inst.linha,
                        pc_depois=proximo_pc,
                    )
                )

        return ResultadoSimulacao(
            estado=estado,
            passos_executados=passos,
            parou_normalmente=estado.parado or estado.pc >= len(instrucoes),
            trace=trace,
        )


def simular_codigo_nivel1(
    codigo_fonte: str,
    tabela: TabelaArquitetura,
    passos_max: int = 10000,
    registos_iniciais: dict[str, int] | None = None,
    memoria_inicial: dict[int, int] | None = None,
) -> ResultadoSimulacao:
    """Analisa e simula um programa Nível 1 na arquitetura indicada."""
    itens = analisar_montagem(codigo_fonte, tabela)
    return SimuladorNivel1(tabela).executar(
        itens,
        passos_max=passos_max,
        registos_iniciais=registos_iniciais,
        memoria_inicial=memoria_inicial,
    )


def simular_codigo_nivel2(
    codigo_fonte: str,
    tabela: TabelaArquitetura,
    passos_max: int = 100000,
    diretorio_base: Path | None = None,
    tamanho_memoria: int = 2097152,
    alvo_so: str | None = None,
) -> ResultadoSimulacao:
    """Compila um programa Nível 2 para IR e simula-o passo-a-passo."""
    codigo_res = resolver_importacoes(codigo_fonte, diretorio_base=diretorio_base)
    programa = analisar_nivel2(codigo_res)
    tipos = verificar_tipos(programa)
    if alvo_so is not None:
        so_efetivo = alvo_so
    elif tabela.metadados.identificador == "arm64":
        so_efetivo = "linux_arm64"
    elif tabela.metadados.identificador == "riscv64":
        so_efetivo = "linux_riscv64"
    else:
        from nucleo.nivel2.gerador_n2 import _programa_usa_alocacao
        so_efetivo = "linux_x86_64" if _programa_usa_alocacao(programa) else "windows_pe"
    itens = _GeradorNivel2(tabela, tipos, alvo_so=so_efetivo).gerar(programa)
    return SimuladorNivel1(tabela, tamanho_memoria=tamanho_memoria).executar(
        itens, passos_max=passos_max
    )


def simular_codigo_nivel3(
    codigo_fonte: str,
    tabela: TabelaArquitetura,
    passos_max: int = 200000,
    diretorio_base: Path | None = None,
    alvo_so: str | None = None,
    tamanho_memoria: int = 2097152,
) -> ResultadoSimulacao:
    """Traduz um programa Nível 3 para Nível 2/IR e simula-o passo-a-passo."""
    if alvo_so is not None:
        so_efetivo = alvo_so
    elif tabela.metadados.identificador == "arm64":
        so_efetivo = "linux_arm64"
    elif tabela.metadados.identificador == "riscv64":
        so_efetivo = "linux_riscv64"
    else:
        so_efetivo = "linux_x86_64"
    codigo_n2 = traduzir_nivel3_para_nivel2(
        codigo_fonte,
        alvo_so=so_efetivo,
        diretorio_base=diretorio_base,
    )
    return simular_codigo_nivel2(
        codigo_n2,
        tabela,
        passos_max=passos_max,
        tamanho_memoria=tamanho_memoria,
        alvo_so=so_efetivo,
    )
