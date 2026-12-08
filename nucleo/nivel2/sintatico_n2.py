"""Analisador sintático descendente recursivo para o Nível 2 (LusoCódigo Estruturado)."""

from __future__ import annotations

from nucleo.erros import ErroSintatico
from nucleo.nivel2.ast_n2 import (
    TIPOS_VALIDOS,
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
from nucleo.nivel2.lexico_n2 import TipoTokenN2, TokenN2, analisar_lexico_nivel2


class _AnalisadorSintaticoN2:
    def __init__(self, tokens: list[TokenN2]) -> None:
        self.tokens = tokens
        self.pos = 0

    def _atual(self) -> TokenN2:
        return self.tokens[self.pos]

    def _proximo(self, deslocamento: int = 1) -> TokenN2:
        idx = min(self.pos + deslocamento, len(self.tokens) - 1)
        return self.tokens[idx]

    def _avancar(self) -> TokenN2:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def _consumir(self, tipo: TipoTokenN2, texto: str | None = None, msg: str | None = None) -> TokenN2:
        tok = self._atual()
        if tok.tipo != tipo or (texto is not None and tok.texto != texto):
            detalhe = msg or f"Esperado {texto or tipo.value}, encontrado '{tok.texto}'."
            raise ErroSintatico(detalhe, linha=tok.linha, coluna=tok.coluna)
        self.pos += 1
        return tok

    def _saltar_novas_linhas(self) -> None:
        while self._atual().tipo == TipoTokenN2.NOVA_LINHA:
            self._avancar()

    def analisar_programa(self) -> Programa:
        funcoes: list[DeclaracaoFuncao] = []
        self._saltar_novas_linhas()
        while self._atual().tipo != TipoTokenN2.FIM_FICHEIRO:
            funcoes.append(self._analisar_funcao())
            self._saltar_novas_linhas()
        return Programa(funcoes=tuple(funcoes))

    def _analisar_tipo(self) -> str:
        tok = self._atual()
        if tok.tipo == TipoTokenN2.PALAVRA_CHAVE and tok.texto in TIPOS_VALIDOS:
            self._avancar()
            return tok.texto
        raise ErroSintatico(
            f"Esperado tipo válido, encontrado '{tok.texto}'.",
            linha=tok.linha,
            coluna=tok.coluna,
        )

    def _analisar_funcao(self) -> DeclaracaoFuncao:
        eh_externa = False
        if self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "EXTERNO":
            self._avancar()
            eh_externa = True
        tok_fn = self._consumir(TipoTokenN2.PALAVRA_CHAVE, "FUNÇÃO", "Esperada declaração 'FUNÇÃO'.")
        tok_nome = self._consumir(TipoTokenN2.IDENTIFICADOR, msg="Esperado nome da função.")
        self._consumir(TipoTokenN2.ABRE_PARENTESE, msg="Esperado '(' após nome da função.")

        parametros: list[Parametro] = []
        if self._atual().tipo != TipoTokenN2.FECHA_PARENTESE:
            while True:
                tipo_p = self._analisar_tipo()
                tok_p = self._consumir(TipoTokenN2.IDENTIFICADOR, msg="Esperado nome do parâmetro.")
                parametros.append(Parametro(nome=tok_p.texto, tipo=tipo_p, linha=tok_p.linha))
                if self._atual().tipo == TipoTokenN2.VIRGULA:
                    self._avancar()
                    continue
                break
        self._consumir(TipoTokenN2.FECHA_PARENTESE, msg="Esperado ')' após parâmetros.")

        tipo_retorno = "VAZIO"
        if self._atual().tipo == TipoTokenN2.SETA:
            self._avancar()
            tipo_retorno = self._analisar_tipo()

        if eh_externa:
            if self._atual().tipo == TipoTokenN2.NOVA_LINHA:
                self._avancar()
            elif self._atual().tipo != TipoTokenN2.FIM_FICHEIRO:
                raise ErroSintatico(
                    "Declaração 'EXTERNO FUNÇÃO' não pode ter corpo.",
                    linha=self._atual().linha,
                    coluna=self._atual().coluna,
                )
            return DeclaracaoFuncao(
                nome=tok_nome.texto,
                parametros=tuple(parametros),
                tipo_retorno=tipo_retorno,
                corpo=(),
                linha=tok_fn.linha,
                eh_externa=True,
            )

        self._consumir(TipoTokenN2.DOIS_PONTOS, msg="Esperado ':' antes do corpo da função.")
        self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha após ':'.")
        corpo = self._analisar_bloco()
        return DeclaracaoFuncao(
            nome=tok_nome.texto,
            parametros=tuple(parametros),
            tipo_retorno=tipo_retorno,
            corpo=corpo,
            linha=tok_fn.linha,
        )

    def _analisar_bloco(self) -> tuple[Instrucao, ...]:
        self._saltar_novas_linhas()
        self._consumir(TipoTokenN2.INDENTAR, msg="Esperado bloco indentado.")
        instrucoes: list[Instrucao] = []
        while self._atual().tipo not in {TipoTokenN2.DESINDENTAR, TipoTokenN2.FIM_FICHEIRO}:
            self._saltar_novas_linhas()
            if self._atual().tipo in {TipoTokenN2.DESINDENTAR, TipoTokenN2.FIM_FICHEIRO}:
                break
            instrucoes.append(self._analisar_instrucao())
            self._saltar_novas_linhas()
        self._consumir(TipoTokenN2.DESINDENTAR, msg="Esperado fim do bloco indentado.")
        return tuple(instrucoes)

    def _analisar_instrucao(self) -> Instrucao:
        tok = self._atual()

        if tok.tipo == TipoTokenN2.BLOCO_MAQUINA:
            self._avancar()
            self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha após bloco de máquina.")
            return BlocoMaquina(
                codigo_montagem=tok.texto,
                linha=tok.linha,
                arquitetura_alvo=tok.extra,
            )

        if tok.tipo == TipoTokenN2.PALAVRA_CHAVE:
            if tok.texto in TIPOS_VALIDOS and tok.texto != "VAZIO":
                tipo = self._avancar().texto
                tok_nome = self._consumir(TipoTokenN2.IDENTIFICADOR, msg="Esperado nome da variável.")
                self._consumir(TipoTokenN2.OPERADOR, "=", "Esperado '=' na declaração de variável.")
                valor = self._analisar_expressao()
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
                return DeclaracaoVariavel(tipo=tipo, nome=tok_nome.texto, valor=valor, linha=tok.linha)

            if tok.texto == "SE":
                return self._analisar_se()

            if tok.texto == "ENQUANTO":
                self._avancar()
                condicao = self._analisar_expressao()
                self._consumir(TipoTokenN2.DOIS_PONTOS, msg="Esperado ':' após condição de ENQUANTO.")
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
                corpo = self._analisar_bloco()
                return InstrucaoEnquanto(condicao=condicao, corpo=corpo, linha=tok.linha)

            if tok.texto == "PARA_CADA":
                self._avancar()
                tipo_var = self._analisar_tipo()
                tok_var = self._consumir(TipoTokenN2.IDENTIFICADOR, msg="Esperado nome da variável do ciclo.")
                self._consumir(TipoTokenN2.PALAVRA_CHAVE, "EM", "Esperada palavra-chave 'EM' em PARA_CADA.")
                inicio = self._analisar_expressao()
                self._consumir(TipoTokenN2.INTERVALO, msg="Esperado '..' no intervalo de PARA_CADA.")
                fim = self._analisar_expressao()
                self._consumir(TipoTokenN2.DOIS_PONTOS, msg="Esperado ':' após intervalo de PARA_CADA.")
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
                corpo = self._analisar_bloco()
                return InstrucaoParaCada(
                    tipo_variavel=tipo_var,
                    nome_variavel=tok_var.texto,
                    inicio=inicio,
                    fim=fim,
                    corpo=corpo,
                    linha=tok.linha,
                )

            if tok.texto == "DEVOLVER":
                self._avancar()
                valor_ret: Expressao | None = None
                if self._atual().tipo != TipoTokenN2.NOVA_LINHA:
                    valor_ret = self._analisar_expressao()
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha após DEVOLVER.")
                return InstrucaoDevolver(valor=valor_ret, linha=tok.linha)

            if tok.texto == "QUEBRAR":
                self._avancar()
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha após QUEBRAR.")
                return InstrucaoQuebrar(linha=tok.linha)

            if tok.texto == "CONTINUAR":
                self._avancar()
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha após CONTINUAR.")
                return InstrucaoContinuar(linha=tok.linha)

            if tok.texto == "LIBERTAR_MEMÓRIA":
                self._avancar()
                self._consumir(TipoTokenN2.ABRE_PARENTESE, msg="Esperado '(' após LIBERTAR_MEMÓRIA.")
                ponteiro = self._analisar_expressao()
                self._consumir(TipoTokenN2.FECHA_PARENTESE, msg="Esperado ')' após ponteiro.")
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
                return InstrucaoLibertarMemoria(ponteiro=ponteiro, linha=tok.linha)

        if tok.tipo == TipoTokenN2.IDENTIFICADOR:
            if self._proximo().tipo == TipoTokenN2.OPERADOR and self._proximo().texto == "=":
                nome = self._avancar().texto
                self._avancar()  # '='
                valor = self._analisar_expressao()
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
                return Atribuicao(nome=nome, valor=valor, linha=tok.linha)

            if self._proximo().tipo == TipoTokenN2.ABRE_COLCHETE:
                # Pode ser atribuição indexada (p[i] = v) ou expressão
                nome = self._avancar().texto
                self._avancar()  # '['
                indice = self._analisar_expressao()
                self._consumir(TipoTokenN2.FECHA_COLCHETE, msg="Esperado ']'.")
                if self._atual().tipo == TipoTokenN2.OPERADOR and self._atual().texto == "=":
                    self._avancar()
                    valor = self._analisar_expressao()
                    self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
                    return AtribuicaoIndice(alvo=nome, indice=indice, valor=valor, linha=tok.linha)
                raise ErroSintatico(
                    "Esperado '=' após acesso indexado como instrução.",
                    linha=self._atual().linha,
                    coluna=self._atual().coluna,
                )

        expr = self._analisar_expressao()
        self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
        return InstrucaoExpressao(expressao=expr, linha=tok.linha)

    def _analisar_se(self) -> InstrucaoSe:
        tok = self._consumir(TipoTokenN2.PALAVRA_CHAVE, "SE")
        condicao = self._analisar_expressao()
        self._consumir(TipoTokenN2.DOIS_PONTOS, msg="Esperado ':' após condição de SE.")
        self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
        bloco_entao = self._analisar_bloco()
        bloco_senao = self._analisar_cauda_se()
        return InstrucaoSe(
            condicao=condicao,
            bloco_entao=bloco_entao,
            bloco_senao=bloco_senao,
            linha=tok.linha,
        )

    def _analisar_cauda_se(self) -> tuple[Instrucao, ...]:
        self._saltar_novas_linhas()
        tok = self._atual()
        if tok.tipo == TipoTokenN2.PALAVRA_CHAVE and tok.texto == "SE_NÃO_SE":
            self._avancar()
            condicao = self._analisar_expressao()
            self._consumir(TipoTokenN2.DOIS_PONTOS, msg="Esperado ':' após condição de SE_NÃO_SE.")
            self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
            bloco_entao = self._analisar_bloco()
            bloco_senao = self._analisar_cauda_se()
            return (
                InstrucaoSe(
                    condicao=condicao,
                    bloco_entao=bloco_entao,
                    bloco_senao=bloco_senao,
                    linha=tok.linha,
                ),
            )
        if tok.tipo == TipoTokenN2.PALAVRA_CHAVE and tok.texto == "SE_NÃO":
            self._avancar()
            self._consumir(TipoTokenN2.DOIS_PONTOS, msg="Esperado ':' após SE_NÃO.")
            self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
            return self._analisar_bloco()
        return ()

    def _analisar_expressao(self) -> Expressao:
        return self._analisar_ou()

    def _analisar_ou(self) -> Expressao:
        expr = self._analisar_e()
        while self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "OU":
            op = self._avancar()
            direita = self._analisar_e()
            expr = ExpressaoBinaria("OU", expr, direita, op.linha)
        return expr

    def _analisar_e(self) -> Expressao:
        expr = self._analisar_nao()
        while self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "E":
            op = self._avancar()
            direita = self._analisar_nao()
            expr = ExpressaoBinaria("E", expr, direita, op.linha)
        return expr

    def _analisar_nao(self) -> Expressao:
        if self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "NÃO":
            op = self._avancar()
            operando = self._analisar_nao()
            return ExpressaoUnaria("NÃO", operando, op.linha)
        return self._analisar_comparacao()

    def _analisar_comparacao(self) -> Expressao:
        expr = self._analisar_ou_bits()
        while (
            self._atual().tipo == TipoTokenN2.OPERADOR
            and self._atual().texto in {"==", "!=", "<", "<=", ">", ">="}
        ):
            op = self._avancar()
            direita = self._analisar_ou_bits()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_ou_bits(self) -> Expressao:
        expr = self._analisar_xor_bits()
        while self._atual().tipo == TipoTokenN2.OPERADOR and self._atual().texto == "|":
            op = self._avancar()
            direita = self._analisar_xor_bits()
            expr = ExpressaoBinaria("|", expr, direita, op.linha)
        return expr

    def _analisar_xor_bits(self) -> Expressao:
        expr = self._analisar_e_bits()
        while self._atual().tipo == TipoTokenN2.OPERADOR and self._atual().texto == "^":
            op = self._avancar()
            direita = self._analisar_e_bits()
            expr = ExpressaoBinaria("^", expr, direita, op.linha)
        return expr

    def _analisar_e_bits(self) -> Expressao:
        expr = self._analisar_deslocamento()
        while self._atual().tipo == TipoTokenN2.OPERADOR and self._atual().texto == "&":
            op = self._avancar()
            direita = self._analisar_deslocamento()
            expr = ExpressaoBinaria("&", expr, direita, op.linha)
        return expr

    def _analisar_deslocamento(self) -> Expressao:
        expr = self._analisar_soma()
        while self._atual().tipo == TipoTokenN2.OPERADOR and self._atual().texto in {"<<", ">>"}:
            op = self._avancar()
            direita = self._analisar_soma()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_soma(self) -> Expressao:
        expr = self._analisar_termo()
        while self._atual().tipo == TipoTokenN2.OPERADOR and self._atual().texto in {"+", "-"}:
            op = self._avancar()
            direita = self._analisar_termo()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_termo(self) -> Expressao:
        expr = self._analisar_unario()
        while self._atual().tipo == TipoTokenN2.OPERADOR and self._atual().texto in {"*", "/", "%"}:
            op = self._avancar()
            direita = self._analisar_unario()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_unario(self) -> Expressao:
        if self._atual().tipo == TipoTokenN2.OPERADOR and self._atual().texto in {"-", "~"}:
            op = self._avancar()
            operando = self._analisar_unario()
            if op.texto == "-" and isinstance(operando, LiteralInteiro) and operando.valor >= 0:
                return LiteralInteiro(-operando.valor, op.linha)
            if op.texto == "-" and isinstance(operando, LiteralDecimal):
                return LiteralDecimal(-operando.valor, op.linha)
            return ExpressaoUnaria(op.texto, operando, op.linha)
        return self._analisar_primario()

    def _analisar_primario(self) -> Expressao:
        tok = self._atual()

        if tok.tipo == TipoTokenN2.INTEIRO:
            self._avancar()
            limpo = tok.texto.replace("_", "")
            base = 16 if limpo.lower().startswith("0x") else (2 if limpo.lower().startswith("0b") else 10)
            return LiteralInteiro(int(limpo, base), tok.linha)

        if tok.tipo == TipoTokenN2.DECIMAL:
            self._avancar()
            return LiteralDecimal(float(tok.texto.replace("_", "")), tok.linha)

        if tok.tipo == TipoTokenN2.CARACTERE:
            self._avancar()
            return LiteralCaractere(ord(tok.texto), tok.linha)

        if tok.tipo == TipoTokenN2.PALAVRA_CHAVE and tok.texto in {"VERDADEIRO", "FALSO"}:
            self._avancar()
            return LiteralBooleano(tok.texto == "VERDADEIRO", tok.linha)

        if tok.tipo == TipoTokenN2.PALAVRA_CHAVE and tok.texto == "ALOCAR_MEMÓRIA":
            self._avancar()
            self._consumir(TipoTokenN2.ABRE_PARENTESE, msg="Esperado '(' após ALOCAR_MEMÓRIA.")
            tamanho = self._analisar_expressao()
            self._consumir(TipoTokenN2.FECHA_PARENTESE, msg="Esperado ')' após tamanho.")
            return AlocarMemoria(tamanho=tamanho, linha=tok.linha)

        if tok.tipo == TipoTokenN2.ABRE_PARENTESE:
            self._avancar()
            expr = self._analisar_expressao()
            self._consumir(TipoTokenN2.FECHA_PARENTESE, msg="Esperado ')' a fechar expressão.")
            return expr

        if tok.tipo == TipoTokenN2.IDENTIFICADOR:
            self._avancar()
            if self._atual().tipo == TipoTokenN2.ABRE_PARENTESE:
                self._avancar()
                args: list[Expressao] = []
                if self._atual().tipo != TipoTokenN2.FECHA_PARENTESE:
                    while True:
                        args.append(self._analisar_expressao())
                        if self._atual().tipo == TipoTokenN2.VIRGULA:
                            self._avancar()
                            continue
                        break
                self._consumir(TipoTokenN2.FECHA_PARENTESE, msg="Esperado ')' após argumentos.")
                return ChamadaFuncao(nome=tok.texto, argumentos=tuple(args), linha=tok.linha)

            if self._atual().tipo == TipoTokenN2.ABRE_COLCHETE:
                self._avancar()
                indice = self._analisar_expressao()
                self._consumir(TipoTokenN2.FECHA_COLCHETE, msg="Esperado ']'.")
                return AcessoIndice(alvo=tok.texto, indice=indice, linha=tok.linha)

            return ReferenciaVariavel(nome=tok.texto, linha=tok.linha)

        raise ErroSintatico(
            f"Expressão inesperada '{tok.texto}'.",
            linha=tok.linha,
            coluna=tok.coluna,
        )


def analisar_nivel2(codigo_fonte: str) -> Programa:
    """Analisa código-fonte Nível 2 e devolve a AST validada sintaticamente."""
    tokens = analisar_lexico_nivel2(codigo_fonte)
    return _AnalisadorSintaticoN2(tokens).analisar_programa()
