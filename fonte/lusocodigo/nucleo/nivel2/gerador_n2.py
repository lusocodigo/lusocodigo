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
from pathlib import Path

from lusocodigo.nucleo.erros import ErroCodificacao, ErroLexico, ErroLusoCodigo, ErroSintatico, ErroTipo
from lusocodigo.nucleo.modulos import resolver_importacoes, resolver_importacoes_com_origem
from lusocodigo.nucleo.montador import analisar_montagem
from lusocodigo.nucleo.motor_binario import MotorBinario
from lusocodigo.nucleo.nivel2.arvore_n2 import (
    Atribuicao,
    AtribuicaoIndice,
    BlocoMaquina,
    DeclaracaoFuncao,
    DeclaracaoVariavel,
    Instrucao,
    InstrucaoContinuar,
    InstrucaoDevolver,
    InstrucaoEnquanto,
    InstrucaoExpressao,
    InstrucaoLibertarMemoria,
    InstrucaoParaCada,
    InstrucaoQuebrar,
    InstrucaoSe,
    Parametro,
    Programa,
)
from lusocodigo.nucleo.nivel2.execucao_n2 import gerar_arranque_n2, gerar_rotinas_arena_n2
from lusocodigo.nucleo.nivel2.gerador_n2_emissao import (
    _etq,
    _imm,
    _inst,
    _mem,
    _programa_usa_alocacao as _programa_usa_alocacao,
    _reg,
)
from lusocodigo.nucleo.nivel2.gerador_n2_expressoes import _GeradorExpressoesNivel2
from lusocodigo.nucleo.nivel2.otimizador_n2 import (
    _ConstrutorIR,
    alocar_registos_linear_scan,
    otimizar_programa_n2,
)
from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
from lusocodigo.nucleo.nivel2.verificador_n2 import verificar_tipos
from lusocodigo.nucleo.representacao_intermedia import DefinicaoEtiqueta, ItemPrograma, ResultadoBinario
from lusocodigo.nucleo.tabela import TabelaArquitetura

_ARQUITETURAS_MONTADOR_CONHECIDAS: frozenset[str] = frozenset(
    {"x86_64", "x86", "arm64", "arm", "avr", "riscv64", "riscv", "mos6502", "z80"}
)


class _GeradorNivel2(_GeradorExpressoesNivel2):
    """Orquestrador da geração de código Nível 2 por função e instrução."""

    def gerar(self, programa: Programa, emitir_arranque: bool = True) -> list[ItemPrograma]:
        self._funcoes_externas = {fn.nome for fn in programa.funcoes if fn.eh_externa}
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

    def _gerar_funcao(self, fn: DeclaracaoFuncao) -> None:
        """Emite prólogo, alocação de variáveis/parâmetros, corpo e epílogo de uma função."""
        self._regs_variaveis = {}
        if self.tabela.metadados.identificador == "x86_64":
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
            self._gerar_instrucao_se(inst, escopos, proximo_slot_ref, etiqueta_epilogo)
            return

        if isinstance(inst, InstrucaoEnquanto):
            self._gerar_instrucao_enquanto(inst, escopos, proximo_slot_ref, etiqueta_epilogo)
            return

        if isinstance(inst, InstrucaoParaCada):
            self._gerar_instrucao_para_cada(inst, escopos, proximo_slot_ref, etiqueta_epilogo)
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
            self._gerar_bloco_maquina(inst)

    def _gerar_instrucao_se(
        self,
        inst: InstrucaoSe,
        escopos: list[dict[str, int]],
        proximo_slot_ref: list[int],
        etiqueta_epilogo: str,
    ) -> None:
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

    def _gerar_instrucao_enquanto(
        self,
        inst: InstrucaoEnquanto,
        escopos: list[dict[str, int]],
        proximo_slot_ref: list[int],
        etiqueta_epilogo: str,
    ) -> None:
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

    def _gerar_instrucao_para_cada(
        self,
        inst: InstrucaoParaCada,
        escopos: list[dict[str, int]],
        proximo_slot_ref: list[int],
        etiqueta_epilogo: str,
    ) -> None:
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

    def _gerar_bloco_maquina(self, inst: BlocoMaquina) -> None:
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
