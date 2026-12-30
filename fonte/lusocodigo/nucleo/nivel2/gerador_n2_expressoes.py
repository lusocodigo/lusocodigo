"""Geração de expressões, chamadas de função e endereçamento indexado no Nível 2."""

from __future__ import annotations

import struct

from lusocodigo.nucleo.nivel2.arvore_n2 import (
    AcessoIndice,
    AlocarMemoria,
    ChamadaFuncao,
    Expressao,
    ExpressaoBinaria,
    ExpressaoUnaria,
    LiteralBooleano,
    LiteralCaractere,
    LiteralDecimal,
    LiteralInteiro,
    ReferenciaVariavel,
)
from lusocodigo.nucleo.nivel2.gerador_n2_emissao import (
    _BaseEmissorNivel2,
    _etq,
    _imm,
    _inst,
    _mem,
    _reg,
)
from lusocodigo.nucleo.representacao_intermedia import DefinicaoEtiqueta


class _GeradorExpressoesNivel2(_BaseEmissorNivel2):
    """Traduz expressões Nível 2 para instruções da representação intermédia."""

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
            self._gerar_expr_unaria(expr, escopos)
            return

        if isinstance(expr, ChamadaFuncao):
            self._gerar_expr_chamada(expr, escopos)
            return

        if isinstance(expr, ExpressaoBinaria):
            self._gerar_expr_binaria(expr, escopos)
            return

    def _gerar_expr_unaria(self, expr: ExpressaoUnaria, escopos: list[dict[str, int]]) -> None:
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

    def _gerar_expr_chamada(self, expr: ChamadaFuncao, escopos: list[dict[str, int]]) -> None:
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

    def _gerar_expr_binaria(self, expr: ExpressaoBinaria, escopos: list[dict[str, int]]) -> None:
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
            if self._gerar_expr_binaria_decimal(expr):
                return

        self._gerar_expr_binaria_inteira(expr)

    def _gerar_expr_binaria_decimal(self, expr: ExpressaoBinaria) -> bool:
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
            return True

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
                return True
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
                return True
        return False

    def _gerar_expr_binaria_inteira(self, expr: ExpressaoBinaria) -> None:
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
