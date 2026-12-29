"""Simulador e micro-emulador passo-a-passo para programas de Nível 1, Nível 2 e Nível 3.

Este módulo simula o ciclo buscar-descodificar-executar de um processador
diretamente sobre a representação intermédia, permitindo testar e depurar
programas sem depender do sistema operativo anfitrião. Modela:
- Um banco de registos que respeita larguras em dígitos binários e
  particularidades arquiteturais (como o registo zero fixo em RISC-V ou pares
  de registos de 16 dígitos binários sobrepostos a registos de 8 dígitos binários no Z80);
- Os sinalizadores de estado do processador: Zero (`Z`), Negativo (`N`),
  Transporte (`C`), Transbordo com sinal (`V`), Paridade (`P`) e Interrupções (`I`);
- Memória endereçável por octeto respeitando a ordem dos octetos
  configurada na tabela, portas de entrada/saída e pilha de chamadas;
- Chamadas ao sistema operativo simuladas para alocação dinâmica de memória, leitura/escrita e terminação limpa do programa.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from lusocodigo.nucleo.erros import ErroCodificacao, ErroLusoCodigo
from lusocodigo.nucleo.representacao_intermedia import (
    DefinicaoEtiqueta,
    DiretivaDados,
    DiretivaOrigem,
    InstrucaoMontagem,
    ItemPrograma,
    Operando,
    OperandoImediato,
    OperandoMemoriaBaseDeslocamento,
    OperandoMemoriaDireta,
    OperandoMemoriaIndexada,
    OperandoMemoriaIndireta,
    OperandoRegisto,
)
from lusocodigo.nucleo.modulos import resolver_importacoes
from lusocodigo.nucleo.montador import analisar_montagem
from lusocodigo.nucleo.motor_binario import MotorBinario
from lusocodigo.nucleo.nivel2.gerador_n2 import _GeradorNivel2
from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
from lusocodigo.nucleo.nivel2.verificador_n2 import verificar_tipos
from lusocodigo.nucleo.nivel3.tradutor_n3 import traduzir_nivel3_para_nivel2
from lusocodigo.nucleo.tabela import TabelaArquitetura


@dataclass
class EstadoMaquina:
    """Estado arquitetural da unidade central de processamento simulada."""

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
    """Resultado completo de uma execução simulada, incluindo o rasto de execução."""

    estado: EstadoMaquina
    passos_executados: int
    parou_normalmente: bool
    trace: list[PassoSimulacao] = field(default_factory=list)


class SimuladorNivel1:
    """Micro-emulador passo-a-passo sobre a representação intermédia do Nível 1 multi-arquitetura."""

    def __init__(self, tabela: TabelaArquitetura, tamanho_memoria: int = 262144) -> None:
        self.tabela = tabela
        self.tamanho_memoria = tamanho_memoria
        self._id_arq = tabela.metadados.identificador
        self._largura_padrao = tabela.metadados.largura_palavra_bits
        self._mascara_padrao = (1 << self._largura_padrao) - 1
        self._endian = "little" if tabela.ordem_bytes.dados == "little_endian" else "big"
        # No MOS 6502 e no ARM64, o sinalizador de transporte (carry) é invertido durante subtrações
        # e comparações (1 indica ausência de empréstimo aritmético, 0 indica empréstimo).
        self._carry_invertido = self._id_arq in {"mos6502", "arm64"}
        if self._id_arq == "arm64":
            self._passo_pilha = 16
        elif self._id_arq in {"x86_64", "riscv64"}:
            self._passo_pilha = 8
        else:
            self._passo_pilha = max(max(1, self._largura_padrao // 8), tabela.metadados.alinhamento_pilha_bytes)

    def _largura_reg(self, nome: str) -> int:
        """Obtém a largura física em dígitos binários de um registo."""
        return self.tabela.resolver_registo(nome).largura_bits

    def _mascara_reg(self, nome: str) -> int:
        """Calcula a máscara de truncagem binária correspondente à largura do registo."""
        return (1 << self._largura_reg(nome)) - 1

    def _ler_reg(self, estado: EstadoMaquina, nome: str) -> int:
        """Lê o valor sem sinal de um registo (devolve sempre 0 para `x0` em RISC-V 64)."""
        esp = self.tabela.obter_nome_registo_especifico(nome)
        if esp == "registo_geral_0_64" and self.tabela.metadados.identificador == "riscv64":
            return 0
        return estado.registos.get(esp, 0) & self._mascara_reg(nome)

    def _ler_reg_sinalizado(self, estado: EstadoMaquina, nome: str) -> int:
        """Lê o valor de um registo interpretado com sinal em complemento para dois."""
        larg = self._largura_reg(nome)
        val = self._ler_reg(estado, nome)
        sinal = 1 << (larg - 1)
        return val - (1 << larg) if (val & sinal) else val

    def _escrever_reg(self, estado: EstadoMaquina, nome: str, valor: int) -> None:
        """Escreve um valor mascarado num registo, mantendo a coerência de pares no Z80."""
        esp = self.tabela.obter_nome_registo_especifico(nome)
        # Em RISC-V 64, escritas no registo zero (`x0`) são ignoradas pelo equipamento físico.
        if esp == "registo_geral_0_64" and self._id_arq == "riscv64":
            return
        val_mask = valor & self._mascara_reg(nome)
        estado.registos[esp] = val_mask
        # No Z80, os pares de 16 dígitos binários (`BC`, `DE`, `HL`) partilham fisicamente
        # os mesmos dígitos binários que os respetivos registos de 8 dígitos alto e baixo; mantemos ambos sincronizados.
        if self._id_arq == "z80":
            pares = {
                "registo_par_bc_16": ("registo_auxiliar_b_8", "registo_auxiliar_c_8"),
                "registo_par_de_16": ("registo_auxiliar_d_8", "registo_auxiliar_e_8"),
                "registo_par_hl_16": ("registo_auxiliar_h_8", "registo_auxiliar_l_8"),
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
        """Atualiza os sinalizadores Zero (`Z`), Negativo (`N`) e Paridade (`P`) após uma operação."""
        mascara = (1 << largura_bits) - 1
        v = valor & mascara
        estado.bandeiras["Z"] = (v == 0)
        estado.bandeiras["N"] = bool(v & (1 << (largura_bits - 1)))
        estado.bandeiras["P"] = ((v & 0xFF).bit_count() % 2 == 0)

    def _ler_mem(self, estado: EstadoMaquina, endereco: int, nbytes: int, sinalizado: bool = False) -> int:
        """Lê `nbytes` octetos consecutivos da memória simulada na ordem de octetos da arquitetura."""
        addr = endereco % len(estado.memoria)
        fatia = bytes(estado.memoria[(addr + i) % len(estado.memoria)] for i in range(nbytes))
        return int.from_bytes(fatia, "little" if self._endian == "little" else "big", signed=sinalizado)

    def _escrever_mem(self, estado: EstadoMaquina, endereco: int, valor: int, nbytes: int) -> None:
        """Escreve `nbytes` octetos na memória simulada respeitando a ordem de octetos da arquitetura."""
        mask = (1 << (nbytes * 8)) - 1
        dados = (valor & mask).to_bytes(nbytes, "little" if self._endian == "little" else "big", signed=False)
        for i, b in enumerate(dados):
            estado.memoria[(endereco + i) % len(estado.memoria)] = b

    def _resolver_endereco_operando(self, estado: EstadoMaquina, op: Operando) -> int:
        """Calcula o endereço efetivo de memória de um operando indireto, com deslocamento, indexado ou direto."""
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
        """Executa chamadas ao sistema operativo Linux segundo a interface binária de aplicação em ARM64 ou RISC-V 64."""
        sys_num = self._ler_reg(estado, reg_num)
        # 222 = mmap (reserva blocos alinhados a 16 octetos na memória dinâmica simulada)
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
            # 64 = write (devolve o número de octetos escritos)
            self._escrever_reg(estado, reg_ret, self._ler_reg(estado, reg_write_len))
        elif sys_num in {63, 215}:
            # 63 = read, 215 = munmap
            self._escrever_reg(estado, reg_ret, 0)
        elif sys_num in {93, 94}:
            # 93 = exit, 94 = exit_group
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
        """Executa uma lista de itens da representação intermédia passo-a-passo."""
        # Valida previamente com o `MotorBinario` para garantir que o programa é codificável e bem-formado.
        MotorBinario(self.tabela).codificar_programa(itens)

        estado = EstadoMaquina(memoria=bytearray(self.tamanho_memoria))
        if self.tabela.registos_universais.get("ponteiro_pilha"):
            sp_init = 0xFF if self._largura_padrao == 8 and self.tabela.metadados.identificador == "mos6502" else (self.tamanho_memoria - 16)
            self._escrever_reg(estado, "ponteiro_pilha", sp_init)
        if self.tabela.registos_universais.get("ponteiro_base"):
            self._escrever_reg(estado, "ponteiro_base", self.tamanho_memoria - 16)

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

            if mnem == "mover_valor":
                self._escrever_reg(estado, ops[0].nome, ops[1].valor)  # type: ignore[union-attr]
                if self.tabela.obter_instrucao(mnem).altera_estado:
                    self._atualizar_zn(estado, self._ler_reg(estado, ops[0].nome), self._largura_reg(ops[0].nome))  # type: ignore[union-attr]

            elif mnem == "carregar_superior":
                val = (ops[1].valor & 0xFFFFF) << 12  # type: ignore[union-attr]
                if val & 0x80000000:
                    val -= 0x100000000
                self._escrever_reg(estado, ops[0].nome, val)  # type: ignore[union-attr]

            elif mnem == "carregar_contador_programa_superior":
                imm = ops[1].valor & 0xFFFFF  # type: ignore[union-attr]
                if imm & 0x80000:
                    imm -= 0x100000
                self._escrever_reg(estado, ops[0].nome, (pc_antes * 4) + (imm << 12))  # type: ignore[union-attr]

            elif mnem == "copiar_bloco":
                bc = self._ler_reg(estado, "registo_par_bc_16")
                hl = self._ler_reg(estado, "registo_par_hl_16")
                de = self._ler_reg(estado, "registo_par_de_16")
                for idx_c in range(bc):
                    b_val = self._ler_mem(estado, (hl + idx_c) & 0xFFFF, 1)
                    self._escrever_mem(estado, (de + idx_c) & 0xFFFF, b_val, 1)
                self._escrever_reg(estado, "registo_par_bc_16", 0)
                self._escrever_reg(estado, "registo_par_hl_16", (hl + bc) & 0xFFFF)
                self._escrever_reg(estado, "registo_par_de_16", (de + bc) & 0xFFFF)

            elif mnem == "mover_registo":
                val = self._ler_reg(estado, ops[1].nome)  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, val)  # type: ignore[union-attr]

            elif mnem in {"bits_para_decimal", "decimal_para_bits"}:
                val = self._ler_reg(estado, ops[1].nome) & 0xFFFFFFFFFFFFFFFF  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, val)  # type: ignore[union-attr]

            elif mnem == "carregar_memória":
                addr = self._resolver_endereco_operando(estado, ops[1])
                larg_bits = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                val = self._ler_mem(estado, addr, max(1, larg_bits // 8))
                self._escrever_reg(estado, ops[0].nome, val)  # type: ignore[union-attr]
                if self.tabela.obter_instrucao(mnem).altera_estado:
                    self._atualizar_zn(estado, val, larg_bits)

            elif mnem == "carregar_octeto_sem_sinal":
                addr = self._resolver_endereco_operando(estado, ops[1])
                self._escrever_reg(estado, ops[0].nome, self._ler_mem(estado, addr, 1))  # type: ignore[union-attr]

            elif mnem == "guardar_memória":
                addr = self._resolver_endereco_operando(estado, ops[0])
                larg_bits = self._largura_reg(ops[1].nome)  # type: ignore[union-attr]
                val = self._ler_reg(estado, ops[1].nome)  # type: ignore[union-attr]
                self._escrever_mem(estado, addr, val, max(1, larg_bits // 8))

            elif mnem == "guardar_octeto":
                addr = self._resolver_endereco_operando(estado, ops[0])
                val = self._ler_reg(estado, ops[1].nome) & 0xFF  # type: ignore[union-attr]
                self._escrever_mem(estado, addr, val, 1)

            elif mnem in {"somar", "somar_com_transporte"}:
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                a = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                b = self._ler_valor_operando(estado, ops[1])
                usa_carry = mnem == "somar_com_transporte" or self._id_arq == "mos6502"
                c_in = 1 if (usa_carry and estado.bandeiras["C"]) else 0
                res = a + b + c_in
                mask = (1 << larg) - 1
                # Calcula transporte sem sinal (`C`) e transbordo com sinal (`V`).
                estado.bandeiras["C"] = res > mask
                sa = a - (1 << larg) if (a & (1 << (larg - 1))) else a
                sb = b - (1 << larg) if (b & (1 << (larg - 1))) else b
                sr = (res & mask) - (1 << larg) if ((res & mask) & (1 << (larg - 1))) else (res & mask)
                estado.bandeiras["V"] = (sa >= 0 and sb >= 0 and sr < 0) or (sa < 0 and sb < 0 and sr >= 0)
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem in {"subtrair", "subtrair_com_transporte"}:
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                a = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                b = self._ler_valor_operando(estado, ops[1])
                if mnem == "subtrair_com_transporte" or self._id_arq == "mos6502":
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

            elif mnem == "comparar":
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

            elif mnem == "definir_se_menor":
                a_s = self._ler_reg_sinalizado(estado, ops[0].nome)  # type: ignore[union-attr]
                b_s = self._ler_reg_sinalizado(estado, ops[1].nome)  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, 1 if a_s < b_s else 0)  # type: ignore[union-attr]

            elif mnem == "incrementar":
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

            elif mnem == "decrementar":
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

            elif mnem == "multiplicar":
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                res = self._ler_reg_sinalizado(estado, ops[0].nome) * (  # type: ignore[union-attr]
                    self._ler_reg_sinalizado(estado, ops[1].nome) if isinstance(ops[1], OperandoRegisto) else ops[1].valor  # type: ignore[union-attr]
                )
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem in {"dividir", "resto_divisão"}:
                a = self._ler_reg_sinalizado(estado, ops[0].nome)  # type: ignore[union-attr]
                b = self._ler_reg_sinalizado(estado, ops[1].nome)  # type: ignore[union-attr]
                if b == 0:
                    raise ErroLusoCodigo("Divisão por zero na simulação.")
                q = (abs(a) // abs(b)) * (-1 if (a < 0) ^ (b < 0) else 1)
                res = q if mnem == "dividir" else (a - q * b)
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]

            elif mnem == "negar":
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                res = -self._ler_reg_sinalizado(estado, ops[0].nome)  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem == "inverter_bits":
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                res = ~self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem in {"e_lógico", "ou_lógico", "ou_exclusivo"}:
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                a = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                b = self._ler_valor_operando(estado, ops[1])
                res = (a & b) if mnem == "e_lógico" else ((a | b) if mnem == "ou_lógico" else (a ^ b))
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem in {"deslocar_esquerda", "deslocar_direita_lógico", "deslocar_direita_aritmético"}:
                larg = self._largura_reg(ops[0].nome)  # type: ignore[union-attr]
                cnt = self._ler_valor_operando(estado, ops[1]) if len(ops) > 1 else 1
                if mnem == "deslocar_esquerda":
                    res = self._ler_reg(estado, ops[0].nome) << cnt  # type: ignore[union-attr]
                elif mnem == "deslocar_direita_lógico":
                    res = self._ler_reg(estado, ops[0].nome) >> cnt  # type: ignore[union-attr]
                else:
                    res = self._ler_reg_sinalizado(estado, ops[0].nome) >> cnt  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, res)  # type: ignore[union-attr]
                self._atualizar_zn(estado, res, larg)

            elif mnem == "empilhar":
                sp = self._ler_reg(estado, "ponteiro_pilha") - self._passo_pilha
                self._escrever_reg(estado, "ponteiro_pilha", sp)
                val = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                self._escrever_mem(estado, sp, val, max(1, self._largura_reg(ops[0].nome) // 8))  # type: ignore[union-attr]

            elif mnem == "desempilhar":
                sp = self._ler_reg(estado, "ponteiro_pilha")
                val = self._ler_mem(estado, sp, max(1, self._largura_reg(ops[0].nome) // 8))  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, val)  # type: ignore[union-attr]
                self._escrever_reg(estado, "ponteiro_pilha", sp + self._passo_pilha)

            elif mnem == "ler_porta_entrada_saída":
                porta = ops[1].valor  # type: ignore[union-attr]
                self._escrever_reg(estado, ops[0].nome, estado.portas_es.get(porta, 0) & 0xFF)  # type: ignore[union-attr]

            elif mnem == "escrever_porta_entrada_saída":
                porta = ops[0].valor  # type: ignore[union-attr]
                estado.portas_es[porta] = self._ler_reg(estado, ops[1].nome) & 0xFF  # type: ignore[union-attr]

            elif mnem == "ativar_bit_porta":
                porta, bit = ops[0].valor, ops[1].valor  # type: ignore[union-attr]
                estado.portas_es[porta] = estado.portas_es.get(porta, 0) | (1 << bit)

            elif mnem == "limpar_bit_porta":
                porta, bit = ops[0].valor, ops[1].valor  # type: ignore[union-attr]
                estado.portas_es[porta] = estado.portas_es.get(porta, 0) & ~(1 << bit)

            elif mnem == "saltar_se_bit_porta_ativo":
                porta, bit = ops[0].valor, ops[1].valor  # type: ignore[union-attr]
                if (estado.portas_es.get(porta, 0) >> bit) & 1:
                    proximo_pc = pc_antes + 2

            elif mnem == "saltar_se_bit_porta_inativo":
                porta, bit = ops[0].valor, ops[1].valor  # type: ignore[union-attr]
                if not ((estado.portas_es.get(porta, 0) >> bit) & 1):
                    proximo_pc = pc_antes + 2

            elif mnem == "limpar_transporte":
                estado.bandeiras["C"] = False
            elif mnem == "ativar_transporte":
                estado.bandeiras["C"] = True
            elif mnem == "ativar_interrupções":
                estado.bandeiras["I"] = True
            elif mnem == "desativar_interrupções":
                estado.bandeiras["I"] = False

            elif mnem in {"saltar", "saltar_relativo", "saltar_longo"}:
                proximo_pc = etiquetas[ops[0].nome]  # type: ignore[union-attr]

            elif mnem in {"chamar_rotina", "chamar_longo"}:
                estado.pilha_chamadas.append(pc_antes + 1)
                if self._id_arq == "x86_64":
                    sp = self._ler_reg(estado, "ponteiro_pilha") - self._passo_pilha
                    self._escrever_reg(estado, "ponteiro_pilha", sp)
                    self._escrever_mem(estado, sp, pc_antes + 1, 8)
                proximo_pc = etiquetas[ops[0].nome]  # type: ignore[union-attr]

            elif mnem == "chamar_endereço":
                alvo_pc = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                estado.pilha_chamadas.append(pc_antes + 1)
                if self._id_arq == "x86_64":
                    sp = self._ler_reg(estado, "ponteiro_pilha") - self._passo_pilha
                    self._escrever_reg(estado, "ponteiro_pilha", sp)
                    self._escrever_mem(estado, sp, pc_antes + 1, 8)
                elif self._id_arq == "riscv64":
                    self._escrever_reg(estado, "registo_geral_1_64", pc_antes + 1)
                proximo_pc = alvo_pc

            elif mnem == "decrementar_e_saltar":
                b_val = (self._ler_reg(estado, "registo_auxiliar_b_8") - 1) & 0xFF
                self._escrever_reg(estado, "registo_auxiliar_b_8", b_val)
                if b_val != 0:
                    proximo_pc = etiquetas[ops[0].nome]  # type: ignore[union-attr]

            elif mnem in {"retornar", "retornar_interrupção"}:
                if not estado.pilha_chamadas:
                    estado.parado = True
                else:
                    if self._id_arq == "x86_64":
                        sp = self._ler_reg(estado, "ponteiro_pilha")
                        self._escrever_reg(estado, "ponteiro_pilha", sp + self._passo_pilha)
                    proximo_pc = estado.pilha_chamadas.pop()

            elif mnem in {"parar_processador", "dormir_processador", "interrupção_programa"}:
                estado.parado = True

            elif mnem == "chamada_sistema":
                if self._id_arq == "x86_64":
                    sys_num = self._ler_reg(estado, "registo_acumulador_64")
                    if sys_num == 9:
                        tam_req = max(16, (self._ler_reg(estado, "registo_índice_origem_64") + 15) & ~15)
                        limite_heap = max(0x10000, len(estado.memoria) - 65536)
                        if heap_cursor + tam_req <= limite_heap:
                            ptr = heap_cursor
                            heap_cursor += tam_req
                            self._escrever_reg(estado, "registo_acumulador_64", ptr)
                        else:
                            self._escrever_reg(estado, "registo_acumulador_64", (1 << 64) - 1)
                    elif sys_num == 1:
                        self._escrever_reg(estado, "registo_acumulador_64", self._ler_reg(estado, "registo_dados_64"))
                    elif sys_num == 0:
                        self._escrever_reg(estado, "registo_acumulador_64", 0)
                    elif sys_num == 11:
                        self._escrever_reg(estado, "registo_acumulador_64", 0)
                    elif sys_num in {60, 231}:
                        self._escrever_reg(estado, "registo_acumulador_64", self._ler_reg(estado, "registo_índice_destino_64"))
                        estado.parado = True
                    else:
                        estado.parado = True
                elif self._id_arq == "arm64":
                    heap_cursor = self._executar_syscall_linux_abi(
                        estado,
                        heap_cursor,
                        "registo_geral_8_64",
                        "registo_geral_0_64",
                        "registo_geral_1_64",
                        "registo_geral_2_64",
                    )
                elif self._id_arq == "riscv64":
                    heap_cursor = self._executar_syscall_linux_abi(
                        estado,
                        heap_cursor,
                        "registo_geral_17_64",
                        "registo_geral_10_64",
                        "registo_geral_11_64",
                        "registo_geral_12_64",
                    )
                else:
                    estado.parado = True

            elif mnem in {
                "saltar_se_igual", "saltar_se_diferente",
                "saltar_se_menor", "saltar_se_menor_ou_igual",
                "saltar_se_maior", "saltar_se_maior_ou_igual",
                "saltar_se_abaixo", "saltar_se_abaixo_ou_igual",
                "saltar_se_acima", "saltar_se_acima_ou_igual",
                "saltar_se_transporte", "saltar_se_sem_transporte",
                "saltar_se_paridade", "saltar_se_sem_paridade",
            }:
                # Ramos condicionais com três operandos (estilo RISC-V: compara dois registos e salta para a etiqueta).
                if len(ops) == 3:
                    a_s = self._ler_reg_sinalizado(estado, ops[0].nome)  # type: ignore[union-attr]
                    b_s = self._ler_reg_sinalizado(estado, ops[1].nome)  # type: ignore[union-attr]
                    a_u = self._ler_reg(estado, ops[0].nome)  # type: ignore[union-attr]
                    b_u = self._ler_reg(estado, ops[1].nome)  # type: ignore[union-attr]
                    cond = (
                        (mnem == "saltar_se_igual" and a_s == b_s)
                        or (mnem == "saltar_se_diferente" and a_s != b_s)
                        or (mnem == "saltar_se_menor" and a_s < b_s)
                        or (mnem == "saltar_se_maior_ou_igual" and a_s >= b_s)
                        or (mnem == "saltar_se_abaixo" and a_u < b_u)
                        or (mnem == "saltar_se_acima_ou_igual" and a_u >= b_u)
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
                        (mnem == "saltar_se_igual" and z)
                        or (mnem == "saltar_se_diferente" and not z)
                        or (mnem == "saltar_se_menor" and (n != v))
                        or (mnem == "saltar_se_menor_ou_igual" and (z or (n != v)))
                        or (mnem == "saltar_se_maior" and (not z and (n == v)))
                        or (mnem == "saltar_se_maior_ou_igual" and (n == v))
                        or (mnem == "saltar_se_abaixo" and c_borrow)
                        or (mnem == "saltar_se_abaixo_ou_igual" and (c_borrow or z))
                        or (mnem == "saltar_se_acima" and (not c_borrow and not z))
                        or (mnem == "saltar_se_acima_ou_igual" and not c_borrow)
                        or (mnem == "saltar_se_transporte" and c)
                        or (mnem == "saltar_se_sem_transporte" and not c)
                        or (mnem == "saltar_se_paridade" and p)
                        or (mnem == "saltar_se_sem_paridade" and not p)
                    )
                    alvo_etq = ops[0].nome  # type: ignore[union-attr]
                if cond:
                    proximo_pc = etiquetas[alvo_etq]

            elif mnem == "nenhuma_operação":
                pass

            else:
                raise ErroCodificacao(
                    f"Instrução '{mnem}' não é suportada pelo simulador.",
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
    """Compila um programa de Nível 2 para representação intermédia e simula-o passo-a-passo."""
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
        from lusocodigo.nucleo.nivel2.gerador_n2 import _programa_usa_alocacao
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
    """Traduz um programa de Nível 3 para Nível 2 / representação intermédia e simula-o passo-a-passo."""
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
