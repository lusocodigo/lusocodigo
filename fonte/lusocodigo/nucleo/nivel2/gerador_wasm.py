"""Gerador de módulos binários WebAssembly (``wasm32``) para o Nível 2 (LusoCódigo).

Compila diretamente a árvore sintática abstrata verificada do Nível 2 (incluindo
programas do Nível 3 traduzidos para Nível 2) num módulo WebAssembly válido
(extensão ``.wasm``), utilizando exclusivamente a biblioteca padrão do Python.
"""

from __future__ import annotations

import struct
from typing import Iterable

from lusocodigo.nucleo.erros import ErroLusoCodigo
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
    Programa,
    ReferenciaVariavel,
)
from lusocodigo.nucleo.nivel2.verificador_n2 import verificar_tipos

# Tipos de valor WebAssembly.
_VAL_I32 = 0x7F
_VAL_I64 = 0x7E
_VAL_F64 = 0x7C
_BLOCO_VAZIO = 0x40

# Endereços fixos na memória linear (primeiros 64 KiB reservados para estado do ciclo).
_ENDERECO_ESTADO_CICLO = 4096
_TOPO_MEMORIA_INICIAL = 65536
_PAGINAS_INICIAIS = 256  # 16 MiB

# Funções importadas do ambiente JavaScript ("env").
_IMPORTACOES_ENV: tuple[tuple[str, tuple[int, ...], tuple[int, ...]], ...] = (
    ("__web_escrever", (_VAL_I64, _VAL_I64), ()),
    ("__web_janela_criar", (_VAL_I64, _VAL_I64, _VAL_I64, _VAL_I64, _VAL_I64), (_VAL_I64,)),
    ("__web_janela_ativa", (), (_VAL_I64,)),
    ("__web_janela_apresentar", (_VAL_I64, _VAL_I64, _VAL_I64), ()),
    ("__web_tecla_premida", (_VAL_I64,), (_VAL_I64,)),
    ("__web_definir_espera", (_VAL_I64,), ()),
    ("__web_som_tocar", (_VAL_I64, _VAL_I64), ()),
    ("__web_armazenamento_guardar", (_VAL_I64, _VAL_I64), ()),
    ("__web_armazenamento_ler", (_VAL_I64, _VAL_I64), (_VAL_I64,)),
)


def _leb128_u(valor: int) -> bytes:
    """Codifica um inteiro não negativo em LEB128 sem sinal."""
    out = bytearray()
    v = valor
    while True:
        byte = v & 0x7F
        v >>= 7
        if v != 0:
            byte |= 0x80
        out.append(byte)
        if v == 0:
            break
    return bytes(out)


def _leb128_s(valor: int) -> bytes:
    """Codifica um inteiro com sinal em LEB128 com sinal."""
    out = bytearray()
    v = valor
    while True:
        byte = v & 0x7F
        v >>= 7
        sinal_bit = (byte & 0x40) != 0
        if (v == 0 and not sinal_bit) or (v == -1 and sinal_bit):
            out.append(byte)
            break
        out.append(byte | 0x80)
    return bytes(out)


def _secao(id_secao: int, conteudo: bytes) -> bytes:
    """Empacota uma secção binária WebAssembly com o respetivo comprimento LEB128."""
    return bytes([id_secao]) + _leb128_u(len(conteudo)) + conteudo


def _texto_wasm(s: str) -> bytes:
    """Codifica uma cadeia UTF-8 com prefixo de comprimento LEB128."""
    b = s.encode("utf-8")
    return _leb128_u(len(b)) + b


def _tipo_wasm_para_n2(tipo_n2: str) -> int:
    """Converte um tipo de dados do Nível 2 no tipo de valor WebAssembly correspondente."""
    if tipo_n2 == "decimal":
        return _VAL_F64
    return _VAL_I64


def _assinatura_funcao(params: Iterable[int], retornos: Iterable[int]) -> bytes:
    """Codifica uma assinatura de função WebAssembly (0x60)."""
    p_list = list(params)
    r_list = list(retornos)
    return (
        b"\x60"
        + _leb128_u(len(p_list))
        + bytes(p_list)
        + _leb128_u(len(r_list))
        + bytes(r_list)
    )


def _expr_usa_janela_ativa(expr: Expressao) -> bool:
    """Indica se a expressão invoca ``__janela_ativa``."""
    if isinstance(expr, ChamadaFuncao):
        if expr.nome == "__janela_ativa":
            return True
        return any(_expr_usa_janela_ativa(a) for a in expr.argumentos)
    if isinstance(expr, ExpressaoUnaria):
        return _expr_usa_janela_ativa(expr.operando)
    if isinstance(expr, ExpressaoBinaria):
        return _expr_usa_janela_ativa(expr.esquerda) or _expr_usa_janela_ativa(expr.direita)
    return False


def _tem_ciclo_janela_principal(fn: DeclaracaoFuncao) -> int | None:
    """Deteta se ``principal`` contém um ciclo de topo ligado a ``__janela_ativa``."""
    vars_janela: set[str] = set()
    for idx, inst in enumerate(fn.corpo):
        if isinstance(inst, DeclaracaoVariavel) and _expr_usa_janela_ativa(inst.valor):
            vars_janela.add(inst.nome)
        elif isinstance(inst, Atribuicao) and _expr_usa_janela_ativa(inst.valor):
            vars_janela.add(inst.nome)
        elif isinstance(inst, InstrucaoEnquanto):
            if _expr_usa_janela_ativa(inst.condicao):
                return idx
            if isinstance(inst.condicao, ReferenciaVariavel) and inst.condicao.nome in vars_janela:
                return idx
    return None


class _GeradorFuncaoWasm:
    """Emissor de instruções WebAssembly para uma única função."""

    def __init__(
        self,
        fn: DeclaracaoFuncao,
        tipos: dict[int, str],
        indices_funcoes: dict[str, int],
        idx_alocar: int,
    ) -> None:
        self.fn = fn
        self.tipos = tipos
        self.indices_funcoes = indices_funcoes
        self.idx_alocar = idx_alocar

        self.locais_tipos: list[int] = [_tipo_wasm_para_n2(p.tipo) for p in fn.parametros]
        self.locais_mapa: dict[str, int] = {p.nome: i for i, p in enumerate(fn.parametros)}
        self.blocos: list[tuple[str, int | None]] = []  # ("block"|"loop"|"if"|"step_break", ...)
        self.codigo = bytearray()
        self._id_tmp = 0
        self.local_step_quebrou: int | None = None

        self._registar_locais_bloco(fn.corpo)

    def _alocar_local(self, nome: str, tipo_wasm: int) -> int:
        if nome in self.locais_mapa:
            return self.locais_mapa[nome]
        idx = len(self.locais_tipos)
        self.locais_tipos.append(tipo_wasm)
        self.locais_mapa[nome] = idx
        return idx

    def _novo_local_temp(self, tipo_wasm: int) -> int:
        self._id_tmp += 1
        return self._alocar_local(f"__wasm_tmp_{self._id_tmp}", tipo_wasm)

    def _registar_locais_bloco(self, insts: tuple[Instrucao, ...]) -> None:
        for inst in insts:
            if isinstance(inst, DeclaracaoVariavel):
                self._alocar_local(inst.nome, _tipo_wasm_para_n2(inst.tipo))
            elif isinstance(inst, InstrucaoSe):
                self._registar_locais_bloco(inst.bloco_entao)
                self._registar_locais_bloco(inst.bloco_senao)
            elif isinstance(inst, InstrucaoEnquanto):
                self._registar_locais_bloco(inst.corpo)
            elif isinstance(inst, InstrucaoParaCada):
                self._alocar_local(inst.nome_variavel, _tipo_wasm_para_n2(inst.tipo_variavel))
                self._registar_locais_bloco(inst.corpo)

    def _emitir_const_i64(self, v: int) -> None:
        self.codigo.append(0x42)  # i64.const
        self.codigo.extend(_leb128_s(v))

    def _emitir_const_f64(self, v: float) -> None:
        self.codigo.append(0x44)  # f64.const
        self.codigo.extend(struct.pack("<d", v))

    def _emitir_get_local(self, idx: int) -> None:
        self.codigo.append(0x20)
        self.codigo.extend(_leb128_u(idx))

    def _emitir_set_local(self, idx: int) -> None:
        self.codigo.append(0x21)
        self.codigo.extend(_leb128_u(idx))

    def _emitir_wrap_i32(self) -> None:
        self.codigo.append(0xA7)  # i32.wrap_i64

    def _emitir_extend_i64_u(self) -> None:
        self.codigo.append(0xAD)  # i64.extend_i32_u

    def _tipo_expr(self, expr: Expressao) -> str:
        return self.tipos.get(id(expr), "inteiro_64")

    def emitir_expressao(self, expr: Expressao) -> None:
        """Emite as instruções WebAssembly que deixam o resultado da expressão na pilha."""
        if isinstance(expr, LiteralInteiro):
            self._emitir_const_i64(expr.valor)
            return
        if isinstance(expr, LiteralCaractere):
            self._emitir_const_i64(expr.codigo)
            return
        if isinstance(expr, LiteralBooleano):
            self._emitir_const_i64(1 if expr.valor else 0)
            return
        if isinstance(expr, LiteralDecimal):
            self._emitir_const_f64(expr.valor)
            return
        if isinstance(expr, ReferenciaVariavel):
            self._emitir_get_local(self.locais_mapa[expr.nome])
            return

        if isinstance(expr, AlocarMemoria):
            self.emitir_expressao(expr.tamanho)
            self.codigo.append(0x10)  # call
            self.codigo.extend(_leb128_u(self.idx_alocar))
            return

        if isinstance(expr, AcessoIndice):
            self._emitir_get_local(self.locais_mapa[expr.alvo])
            self.emitir_expressao(expr.indice)
            self._emitir_const_i64(8)
            self.codigo.append(0x7E)  # i64.mul
            self.codigo.append(0x7C)  # i64.add
            self._emitir_wrap_i32()
            self.codigo.extend(b"\x29\x03\x00")  # i64.load align=3 offset=0
            return

        if isinstance(expr, ExpressaoUnaria):
            t = self._tipo_expr(expr.operando)
            if expr.operador == "-" and t == "decimal":
                self.emitir_expressao(expr.operando)
                self.codigo.append(0x9A)  # f64.neg
                return
            if expr.operador == "-":
                self._emitir_const_i64(0)
                self.emitir_expressao(expr.operando)
                self.codigo.append(0x7D)  # i64.sub
                return
            if expr.operador == "~":
                self.emitir_expressao(expr.operando)
                self._emitir_const_i64(-1)
                self.codigo.append(0x85)  # i64.xor
                return
            if expr.operador == "não":
                self.emitir_expressao(expr.operando)
                self.codigo.append(0x50)  # i64.eqz
                self._emitir_extend_i64_u()
                return
            raise ErroLusoCodigo(f"Operador unário não suportado em WebAssembly: '{expr.operador}'.")

        if isinstance(expr, ExpressaoBinaria):
            self._emitir_binaria(expr)
            return

        if isinstance(expr, ChamadaFuncao):
            if expr.nome == "para_decimal":
                self.emitir_expressao(expr.argumentos[0])
                self.codigo.append(0xB9)  # f64.convert_i64_s
                return
            if expr.nome == "para_inteiro":
                self.emitir_expressao(expr.argumentos[0])
                self.codigo.append(0xB0)  # i64.trunc_f64_s
                return
            for arg in expr.argumentos:
                self.emitir_expressao(arg)
            if expr.nome not in self.indices_funcoes:
                raise ErroLusoCodigo(f"Função '{expr.nome}' indisponível para WebAssembly.")
            self.codigo.append(0x10)
            self.codigo.extend(_leb128_u(self.indices_funcoes[expr.nome]))
            return

        raise ErroLusoCodigo(f"Expressão não suportada em WebAssembly: {type(expr).__name__}.")

    def _emitir_binaria(self, expr: ExpressaoBinaria) -> None:
        op = expr.operador
        if op == "e":
            self.emitir_expressao(expr.esquerda)
            self.codigo.append(0x50)  # i64.eqz
            self.codigo.extend(bytes([0x04, _VAL_I64]))  # if (result i64)
            self.blocos.append(("if", None))
            self._emitir_const_i64(0)
            self.codigo.append(0x05)  # else
            self.emitir_expressao(expr.direita)
            self._emitir_const_i64(0)
            self.codigo.append(0x52)  # i64.ne
            self._emitir_extend_i64_u()
            self.codigo.append(0x0B)  # end
            self.blocos.pop()
            return
        if op == "ou":
            self.emitir_expressao(expr.esquerda)
            self._emitir_const_i64(0)
            self.codigo.append(0x52)  # i64.ne
            self.codigo.extend(bytes([0x04, _VAL_I64]))  # if (result i64)
            self.blocos.append(("if", None))
            self._emitir_const_i64(1)
            self.codigo.append(0x05)  # else
            self.emitir_expressao(expr.direita)
            self._emitir_const_i64(0)
            self.codigo.append(0x52)  # i64.ne
            self._emitir_extend_i64_u()
            self.codigo.append(0x0B)  # end
            self.blocos.pop()
            return

        self.emitir_expressao(expr.esquerda)
        self.emitir_expressao(expr.direita)
        t_esq = self._tipo_expr(expr.esquerda)
        t_dir = self._tipo_expr(expr.direita)

        if t_esq == "decimal" or t_dir == "decimal":
            mapa_f64 = {
                "+": 0xA0,
                "-": 0xA1,
                "*": 0xA2,
                "/": 0xA3,
            }
            if op in mapa_f64:
                self.codigo.append(mapa_f64[op])
                return
            cmp_f64 = {
                "igual": 0x61,
                "diferente": 0x62,
                "menor_que": 0x63,
                "maior_que": 0x64,
                "menor_ou_igual": 0x65,
                "maior_ou_igual": 0x66,
            }
            if op in cmp_f64:
                self.codigo.append(cmp_f64[op])
                self._emitir_extend_i64_u()
                return
            raise ErroLusoCodigo(f"Operador decimal não suportado em WebAssembly: '{op}'.")

        mapa_i64 = {
            "+": 0x7C,
            "-": 0x7D,
            "*": 0x7E,
            "/": 0x7F,      # i64.div_s
            "resto": 0x81,  # i64.rem_s
            "e_bit": 0x83,
            "ou_bit": 0x84,
            "ou_exclusivo": 0x85,
            "deslocar_esquerda": 0x86,
            "deslocar_direita": 0x87,
        }
        if op in mapa_i64:
            self.codigo.append(mapa_i64[op])
            return

        cmp_i64 = {
            "igual": 0x51,
            "diferente": 0x52,
            "menor_que": 0x53,
            "maior_que": 0x55,
            "menor_ou_igual": 0x57,
            "maior_ou_igual": 0x59,
        }
        if op in cmp_i64:
            self.codigo.append(cmp_i64[op])
            self._emitir_extend_i64_u()
            return

        raise ErroLusoCodigo(f"Operador binário não suportado em WebAssembly: '{op}'.")

    def _profundidade_para(self, alvo_kind: str) -> int:
        for i in range(len(self.blocos) - 1, -1, -1):
            kind, idx_sair = self.blocos[i]
            if kind == "loop":
                if alvo_kind == "continuar":
                    return len(self.blocos) - 1 - i
                if idx_sair is not None:
                    return len(self.blocos) - 1 - idx_sair
            elif kind == "step_break":
                return len(self.blocos) - 1 - i
        raise ErroLusoCodigo("Instrução 'quebrar'/'continuar' fora de ciclo.")

    def emitir_bloco(self, insts: tuple[Instrucao, ...]) -> None:
        """Emite uma sequência de instruções WebAssembly."""
        for inst in insts:
            self.emitir_instrucao(inst)

    def emitir_instrucao(self, inst: Instrucao) -> None:
        """Emite as instruções WebAssembly correspondentes a uma instrução do Nível 2."""
        if isinstance(inst, DeclaracaoVariavel):
            self.emitir_expressao(inst.valor)
            self._emitir_set_local(self.locais_mapa[inst.nome])
            return

        if isinstance(inst, Atribuicao):
            self.emitir_expressao(inst.valor)
            self._emitir_set_local(self.locais_mapa[inst.nome])
            return

        if isinstance(inst, AtribuicaoIndice):
            self._emitir_get_local(self.locais_mapa[inst.alvo])
            self.emitir_expressao(inst.indice)
            self._emitir_const_i64(8)
            self.codigo.append(0x7E)
            self.codigo.append(0x7C)
            self._emitir_wrap_i32()
            self.emitir_expressao(inst.valor)
            self.codigo.extend(b"\x37\x03\x00")  # i64.store align=3 offset=0
            return

        if isinstance(inst, InstrucaoLibertarMemoria):
            self.emitir_expressao(inst.ponteiro)
            self.codigo.append(0x1A)  # drop
            return

        if isinstance(inst, InstrucaoExpressao):
            self.emitir_expressao(inst.expressao)
            if self._tipo_expr(inst.expressao) != "vazio":
                self.codigo.append(0x1A)  # drop
            return

        if isinstance(inst, InstrucaoSe):
            self.emitir_expressao(inst.condicao)
            self.codigo.append(0x52 if False else 0x50)  # i64.eqz? Queremos i32 != 0: i64.const 0; i64.ne
            self.codigo.pop()
            self._emitir_const_i64(0)
            self.codigo.append(0x52)  # i64.ne -> i32
            self.codigo.extend(bytes([0x04, _BLOCO_VAZIO]))  # if
            self.blocos.append(("if", None))
            self.emitir_bloco(inst.bloco_entao)
            if inst.bloco_senao:
                self.codigo.append(0x05)  # else
                self.emitir_bloco(inst.bloco_senao)
            self.codigo.append(0x0B)  # end
            self.blocos.pop()
            return

        if isinstance(inst, InstrucaoEnquanto):
            idx_sair = len(self.blocos)
            self.codigo.extend(bytes([0x02, _BLOCO_VAZIO]))  # block
            self.blocos.append(("block", None))
            self.codigo.extend(bytes([0x03, _BLOCO_VAZIO]))  # loop
            self.blocos.append(("loop", idx_sair))

            self.emitir_expressao(inst.condicao)
            self.codigo.append(0x50)  # i64.eqz
            self.codigo.append(0x0D)  # br_if sair
            self.codigo.extend(_leb128_u(1))

            self.emitir_bloco(inst.corpo)
            self.codigo.append(0x0C)  # br loop
            self.codigo.extend(_leb128_u(0))

            self.codigo.append(0x0B)  # end loop
            self.blocos.pop()
            self.codigo.append(0x0B)  # end block
            self.blocos.pop()
            return

        if isinstance(inst, InstrucaoParaCada):
            idx_var = self._alocar_local(inst.nome_variavel, _tipo_wasm_para_n2(inst.tipo_variavel))
            idx_fim = self._novo_local_temp(_VAL_I64)
            self.emitir_expressao(inst.inicio)
            self._emitir_set_local(idx_var)
            self.emitir_expressao(inst.fim)
            self._emitir_set_local(idx_fim)

            idx_sair = len(self.blocos)
            self.codigo.extend(bytes([0x02, _BLOCO_VAZIO]))  # block sair
            self.blocos.append(("block", None))
            self.codigo.extend(bytes([0x03, _BLOCO_VAZIO]))  # loop
            self.blocos.append(("loop", idx_sair))

            self._emitir_get_local(idx_var)
            self._emitir_get_local(idx_fim)
            self.codigo.append(0x55)  # i64.gt_s
            self.codigo.append(0x0D)  # br_if sair
            self.codigo.extend(_leb128_u(1))

            # Bloco interno para que 'continuar' incremente idx_var antes de repetir.
            self.codigo.extend(bytes([0x02, _BLOCO_VAZIO]))
            self.blocos.append(("step_break", None))
            self.emitir_bloco(inst.corpo)
            self.codigo.append(0x0B)
            self.blocos.pop()

            self._emitir_get_local(idx_var)
            self._emitir_const_i64(1)
            self.codigo.append(0x7C)
            self._emitir_set_local(idx_var)

            self.codigo.append(0x0C)  # br loop
            self.codigo.extend(_leb128_u(0))

            self.codigo.append(0x0B)
            self.blocos.pop()
            self.codigo.append(0x0B)
            self.blocos.pop()
            return

        if isinstance(inst, InstrucaoQuebrar):
            prof = self._profundidade_para("quebrar")
            if self.local_step_quebrou is not None:
                # Verifica se o alvo mais próximo é o bloco step_break
                for i in range(len(self.blocos) - 1, -1, -1):
                    kind, _ = self.blocos[i]
                    if kind == "loop":
                        break
                    if kind == "step_break":
                        self._emitir_const_i64(1)
                        self._emitir_set_local(self.local_step_quebrou)
                        break
            self.codigo.append(0x0C)
            self.codigo.extend(_leb128_u(prof))
            return

        if isinstance(inst, InstrucaoContinuar):
            prof = self._profundidade_para("continuar")
            self.codigo.append(0x0C)
            self.codigo.extend(_leb128_u(prof))
            return

        if isinstance(inst, InstrucaoDevolver):
            if inst.valor is not None:
                self.emitir_expressao(inst.valor)
            self.codigo.append(0x0F)  # return
            return

        if isinstance(inst, BlocoMaquina):
            raise ErroLusoCodigo(
                f"Bloco de montagem nativo '{self.fn.nome}' não pode ser compilado diretamente para WebAssembly."
            )

        raise ErroLusoCodigo(f"Instrução não suportada em WebAssembly: {type(inst).__name__}.")

    def finalizar_corpo(self) -> bytes:
        """Encoda declarações de variáveis locais seguidas do código e ``end``."""
        if self.fn.tipo_retorno != "vazio":
            if self.fn.tipo_retorno == "decimal":
                self._emitir_const_f64(0.0)
            else:
                self._emitir_const_i64(0)
        self.codigo.append(0x0B)  # end

        n_params = len(self.fn.parametros)
        extras = self.locais_tipos[n_params:]
        grupos: list[tuple[int, int]] = []
        for t in extras:
            if grupos and grupos[-1][1] == t:
                grupos[-1] = (grupos[-1][0] + 1, t)
            else:
                grupos.append((1, t))

        buf = bytearray(_leb128_u(len(grupos)))
        for qtd, t in grupos:
            buf.extend(_leb128_u(qtd))
            buf.append(t)
        buf.extend(self.codigo)
        return bytes(buf)


def _emitir_guardar_ou_carregar_estado(
    emissor: _GeradorFuncaoWasm,
    qtd_locais: int,
    carregar: bool,
) -> None:
    """Guarda ou carrega as variáveis locais de ``principal`` na memória linear fixa."""
    for idx_loc in range(qtd_locais):
        tipo_loc = emissor.locais_tipos[idx_loc]
        emissor._emitir_const_i64(_ENDERECO_ESTADO_CICLO + idx_loc * 8)
        emissor._emitir_wrap_i32()
        if carregar:
            if tipo_loc == _VAL_F64:
                emissor.codigo.extend(b"\x2B\x03\x00")  # f64.load
            else:
                emissor.codigo.extend(b"\x29\x03\x00")  # i64.load
            emissor._emitir_set_local(idx_loc)
        else:
            emissor._emitir_get_local(idx_loc)
            if tipo_loc == _VAL_F64:
                emissor.codigo.extend(b"\x39\x03\x00")  # f64.store
            else:
                emissor.codigo.extend(b"\x37\x03\x00")  # i64.store


def _corpo_intrinseco_wasm(nome: str) -> bytes | None:
    """Devolve o corpo WebAssembly direto para funções auxiliares de baixo nível."""
    if nome == "__ler_byte":
        # (buf: i64, idx: i64) -> i64: i64.load8_u(i32.wrap(buf + idx))
        return (
            b"\x00"  # 0 locais extras
            b"\x20\x00\x20\x01\x7C\xA7"  # local.get 0; local.get 1; i64.add; i32.wrap_i64
            b"\x31\x00\x00"              # i64.load8_u align=0 offset=0
            b"\x0B"
        )
    if nome == "__gravar_byte":
        # (buf: i64, idx: i64, val: i64) -> vazio: i64.store8(i32.wrap(buf + idx), val)
        return (
            b"\x00"
            b"\x20\x00\x20\x01\x7C\xA7"  # addr
            b"\x20\x02"                  # val
            b"\x3C\x00\x00"              # i64.store8 align=0 offset=0
            b"\x0B"
        )
    if nome == "__ler_ponteiro":
        # (obj: i64, idx: i64) -> i64
        return (
            b"\x00"
            b"\x20\x00\x20\x01\x42\x08\x7E\x7C\xA7"
            b"\x29\x03\x00"              # i64.load align=3 offset=0
            b"\x0B"
        )
    if nome == "__ler_decimal":
        # (obj: i64, idx: i64) -> f64
        return (
            b"\x00"
            b"\x20\x00\x20\x01\x42\x08\x7E\x7C\xA7"
            b"\x2B\x03\x00"              # f64.load align=3 offset=0
            b"\x0B"
        )
    return None


def _corpo_alocador_wasm() -> bytes:
    """Gera a função interna ``$__wasm_alocar(tam: i64) -> i64`` usando memória linear."""
    # Locais: 0=tam(i64), 1=ptr(i64), 2=novo_topo(i64), 3=cap_atual(i64), 4=paginas_extra(i64)
    c = bytearray()
    c.extend(b"\x01\x04\x7E")  # 4 locais i64
    # tam = (tam + 7) & -8; se tam < 8 -> 8
    c.extend(b"\x20\x00\x42\x07\x7C\x42\x78\x83\x21\x00")
    c.extend(b"\x20\x00\x42\x08\x53\x04\x40\x42\x08\x21\x00\x0B")
    # ptr = global.get 0; novo_topo = ptr + tam
    c.extend(b"\x23\x00\x21\x01")
    c.extend(b"\x20\x01\x20\x00\x7C\x21\x02")
    # cap_atual = i64.extend_i32_u(memory.size 0) * 65536
    c.extend(b"\x3F\x00\xAD\x42\x80\x80\x04\x7E\x21\x03")
    # se novo_topo > cap_atual: memory.grow(((novo_topo - cap_atual) + 65535) / 65536)
    c.extend(b"\x20\x02\x20\x03\x55\x04\x40")
    c.extend(b"\x20\x02\x20\x03\x7D\x42\xFF\xFF\x03\x7C\x42\x80\x80\x04\x7F\x21\x04")
    c.extend(b"\x20\x04\xA7\x40\x00\x1A\x0B")
    # global.set 0 = novo_topo; devolver ptr
    c.extend(b"\x20\x02\x24\x00\x20\x01\x0B")
    return bytes(c)


def compilar_programa_n2_para_wasm(programa: Programa) -> bytes:
    """Compila um ``Programa`` verificado num módulo binário WebAssembly (``.wasm``)."""
    tipos = verificar_tipos(programa, exigir_principal=True)

    # Mapeia índices de funções: [0..N_imp-1]=importações, N_imp=alocador, restantes=funções do programa.
    indices_funcoes: dict[str, int] = {}
    cursor_fn = 0
    for nome_imp, _, _ in _IMPORTACOES_ENV:
        indices_funcoes[nome_imp] = cursor_fn
        cursor_fn += 1

    idx_alocar = cursor_fn
    cursor_fn += 1

    fn_principal = next((f for f in programa.funcoes if f.nome == "principal"), None)
    idx_ciclo_janela = _tem_ciclo_janela_principal(fn_principal) if fn_principal is not None else None

    for fn in programa.funcoes:
        if fn.eh_externa:
            continue
        indices_funcoes[fn.nome] = cursor_fn
        cursor_fn += 1

    idx_passo: int | None = None
    if idx_ciclo_janela is not None:
        idx_passo = cursor_fn
        cursor_fn += 1

    # Constrói tabela de tipos únicos (signatures).
    assinaturas: list[bytes] = []
    mapa_sig: dict[bytes, int] = {}

    def registar_sig(params: Iterable[int], retornos: Iterable[int]) -> int:
        sig = _assinatura_funcao(params, retornos)
        if sig not in mapa_sig:
            mapa_sig[sig] = len(assinaturas)
            assinaturas.append(sig)
        return mapa_sig[sig]

    imp_sigs: list[int] = [registar_sig(p, r) for _, p, r in _IMPORTACOES_ENV]
    alocar_sig = registar_sig((_VAL_I64,), (_VAL_I64,))
    fn_sigs: list[int] = []
    corpos_wasm: list[bytes] = [_corpo_alocador_wasm()]

    for fn in programa.funcoes:
        if fn.eh_externa:
            continue
        p_types = [_tipo_wasm_para_n2(p.tipo) for p in fn.parametros]
        r_types = [] if fn.tipo_retorno == "vazio" else [_tipo_wasm_para_n2(fn.tipo_retorno)]
        fn_sigs.append(registar_sig(p_types, r_types))

        intrinseco = _corpo_intrinseco_wasm(fn.nome)
        if intrinseco is not None:
            corpos_wasm.append(intrinseco)
            continue

        if fn is fn_principal and idx_ciclo_janela is not None:
            # Divide 'principal' em 'iniciar() -> i64' e 'passo() -> i64'.
            prologo = fn.corpo[:idx_ciclo_janela]
            ciclo = fn.corpo[idx_ciclo_janela]
            assert isinstance(ciclo, InstrucaoEnquanto)
            epilogo = fn.corpo[idx_ciclo_janela + 1 :]

            em_ini = _GeradorFuncaoWasm(fn, tipos, indices_funcoes, idx_alocar)
            em_ini.emitir_bloco(prologo)
            _emitir_guardar_ou_carregar_estado(em_ini, len(em_ini.locais_tipos), carregar=False)
            em_ini._emitir_const_i64(1)
            em_ini.codigo.append(0x0F)
            corpos_wasm.append(em_ini.finalizar_corpo())

            # Gera função passo() -> i64
            fn_passo_sig = registar_sig((), (_VAL_I64,))
            fn_sigs.append(fn_passo_sig)

            em_pas = _GeradorFuncaoWasm(fn, tipos, indices_funcoes, idx_alocar)
            idx_quebrou = em_pas._novo_local_temp(_VAL_I64)
            em_pas.local_step_quebrou = idx_quebrou
            _emitir_guardar_ou_carregar_estado(em_pas, len(em_pas.locais_tipos), carregar=True)
            em_pas._emitir_const_i64(0)
            em_pas._emitir_set_local(idx_quebrou)
            em_pas.emitir_expressao(ciclo.condicao)
            em_pas._emitir_const_i64(0)
            em_pas.codigo.append(0x52)  # i64.ne
            em_pas.codigo.extend(bytes([0x04, _BLOCO_VAZIO]))  # if ativa
            em_pas.blocos.append(("if", None))

            em_pas.codigo.extend(bytes([0x02, _BLOCO_VAZIO]))  # block para quebrar/continuar
            em_pas.blocos.append(("step_break", None))
            em_pas.emitir_bloco(ciclo.corpo)
            em_pas.codigo.append(0x0B)  # end block
            em_pas.blocos.pop()
            em_pas.local_step_quebrou = None

            em_pas._emitir_get_local(idx_quebrou)
            em_pas._emitir_const_i64(0)
            em_pas.codigo.append(0x51)  # i64.eq -> não quebrou
            em_pas.codigo.extend(bytes([0x04, _BLOCO_VAZIO]))
            em_pas.blocos.append(("if", None))
            _emitir_guardar_ou_carregar_estado(em_pas, len(em_pas.locais_tipos), carregar=False)
            em_pas._emitir_const_i64(1)
            em_pas.codigo.append(0x0F)  # return 1 (continua)
            em_pas.codigo.append(0x0B)
            em_pas.blocos.pop()

            em_pas.codigo.append(0x0B)  # end if ativa
            em_pas.blocos.pop()
            em_pas.emitir_bloco(epilogo)
            corpos_wasm.append(em_pas.finalizar_corpo())
            continue

        emissor = _GeradorFuncaoWasm(fn, tipos, indices_funcoes, idx_alocar)
        emissor.emitir_bloco(fn.corpo)
        corpos_wasm.append(emissor.finalizar_corpo())

    # 1. Secção Type (1)
    sec_type_buf = bytearray(_leb128_u(len(assinaturas)))
    for s in assinaturas:
        sec_type_buf.extend(s)

    # 2. Secção Import (2)
    sec_imp_buf = bytearray(_leb128_u(len(_IMPORTACOES_ENV)))
    for (nome_imp, _, _), sig_idx in zip(_IMPORTACOES_ENV, imp_sigs):
        sec_imp_buf.extend(_texto_wasm("env"))
        sec_imp_buf.extend(_texto_wasm(nome_imp))
        sec_imp_buf.append(0x00)  # desc: func
        sec_imp_buf.extend(_leb128_u(sig_idx))

    # 3. Secção Function (3)
    todas_sigs_internas = [alocar_sig] + fn_sigs
    sec_func_buf = bytearray(_leb128_u(len(todas_sigs_internas)))
    for sig_idx in todas_sigs_internas:
        sec_func_buf.extend(_leb128_u(sig_idx))

    # 4. Secção Memory (5): 1 memória com 256 páginas iniciais.
    sec_mem_buf = b"\x01\x00" + _leb128_u(_PAGINAS_INICIAIS)

    # 5. Secção Global (6): global 0 mutável i64 ($topo_memoria = 65536).
    sec_glob_buf = b"\x01" + bytes([_VAL_I64, 0x01, 0x42]) + _leb128_s(_TOPO_MEMORIA_INICIAL) + b"\x0B"

    # 6. Secção Export (7)
    exportacoes: list[tuple[str, int, int]] = [("memoria", 0x02, 0)]
    if fn_principal is not None:
        idx_princ = indices_funcoes["principal"]
        if idx_passo is not None:
            exportacoes.append(("iniciar", 0x00, idx_princ))
            exportacoes.append(("passo", 0x00, idx_passo))
        else:
            exportacoes.append(("principal", 0x00, idx_princ))

    sec_exp_buf = bytearray(_leb128_u(len(exportacoes)))
    for nome_exp, tipo_exp, idx_exp in exportacoes:
        sec_exp_buf.extend(_texto_wasm(nome_exp))
        sec_exp_buf.append(tipo_exp)
        sec_exp_buf.extend(_leb128_u(idx_exp))

    # 7. Secção Code (10)
    sec_code_buf = bytearray(_leb128_u(len(corpos_wasm)))
    for corpo in corpos_wasm:
        sec_code_buf.extend(_leb128_u(len(corpo)))
        sec_code_buf.extend(corpo)

    return (
        b"\x00asm\x01\x00\x00\x00"
        + _secao(1, bytes(sec_type_buf))
        + _secao(2, bytes(sec_imp_buf))
        + _secao(3, bytes(sec_func_buf))
        + _secao(5, sec_mem_buf)
        + _secao(6, sec_glob_buf)
        + _secao(7, bytes(sec_exp_buf))
        + _secao(10, bytes(sec_code_buf))
    )
