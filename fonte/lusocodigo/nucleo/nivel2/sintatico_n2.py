"""Analisador sintático descendente recursivo para o Nível 2 (LusoCódigo Estruturado).

A análise sintática descendente recursiva associa cada regra da gramática a um
método dedicado: começa nos símbolos mais amplos (`analisar_programa` ->
`_analisar_funcao` -> `_analisar_bloco` -> `_analisar_instrucao`) e desce até
às expressões primárias, validando a estrutura dos blocos por indentação e
construindo a árvore sintática abstrata.
"""

from __future__ import annotations

from lusocodigo.nucleo.erros import ErroSintatico
from lusocodigo.nucleo.nivel2.arvore_n2 import (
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
from lusocodigo.nucleo.nivel2.lexico_n2 import TipoTokenN2, TokenN2, analisar_lexico_nivel2


class _AnalisadorSintaticoN2:
    """Motor descendente recursivo que consome unidades léxicas e constrói a árvore."""

    def __init__(self, tokens: list[TokenN2]) -> None:
        self.tokens = tokens
        self.pos = 0

    def _atual(self) -> TokenN2:
        """Devolve a unidade léxica na posição corrente sem avançar."""
        return self.tokens[self.pos]

    def _proximo(self, deslocamento: int = 1) -> TokenN2:
        """Espreita uma unidade léxica futura sem alterar o cursor."""
        idx = min(self.pos + deslocamento, len(self.tokens) - 1)
        return self.tokens[idx]

    def _avancar(self) -> TokenN2:
        """Devolve a unidade léxica corrente e avança o cursor uma posição."""
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def _consumir(self, tipo: TipoTokenN2, texto: str | None = None, msg: str | None = None) -> TokenN2:
        """Garante que o símbolo esperado está presente ou lança `ErroSintatico`."""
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
        if self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "externo":
            self._avancar()
            eh_externa = True
        tok_fn = self._consumir(TipoTokenN2.PALAVRA_CHAVE, "função", "Esperada declaração 'função'.")
        tok_nome = self._consumir(TipoTokenN2.IDENTIFICADOR, msg="Esperado nome da função.")

        parametros: list[Parametro] = []
        if self._atual().tipo == TipoTokenN2.ABRE_PARENTESE:
            self._avancar()
            if self._atual().tipo == TipoTokenN2.FECHA_PARENTESE:
                raise ErroSintatico(
                    "Declaração de função sem parâmetros não usa '()'; escreva 'função nome devolve tipo:'.",
                    linha=self._atual().linha,
                    coluna=self._atual().coluna,
                )
            while True:
                tipo_p = self._analisar_tipo()
                tok_p = self._consumir(TipoTokenN2.IDENTIFICADOR, msg="Esperado nome do parâmetro.")
                parametros.append(Parametro(nome=tok_p.texto, tipo=tipo_p, linha=tok_p.linha))
                if self._atual().tipo == TipoTokenN2.VIRGULA:
                    self._avancar()
                    continue
                break
            self._consumir(TipoTokenN2.FECHA_PARENTESE, msg="Esperado ')' após parâmetros.")

        tipo_retorno = "vazio"
        if self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "devolve":
            self._avancar()
            tipo_retorno = self._analisar_tipo()

        if eh_externa:
            if self._atual().tipo == TipoTokenN2.NOVA_LINHA:
                self._avancar()
            elif self._atual().tipo != TipoTokenN2.FIM_FICHEIRO:
                raise ErroSintatico(
                    "Declaração 'externo função' não pode ter corpo.",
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
        """Analisa um bloco delimitado por `INDENTAR` e `DESINDENTAR`."""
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
            if tok.texto in TIPOS_VALIDOS and tok.texto != "vazio":
                tipo = self._avancar().texto
                tok_nome = self._consumir(TipoTokenN2.IDENTIFICADOR, msg="Esperado nome da variável.")
                self._consumir(TipoTokenN2.OPERADOR, "=", "Esperado '=' na declaração de variável.")
                valor = self._analisar_expressao()
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
                return DeclaracaoVariavel(tipo=tipo, nome=tok_nome.texto, valor=valor, linha=tok.linha)

            if tok.texto == "se":
                return self._analisar_se()

            if tok.texto == "enquanto":
                self._avancar()
                condicao = self._analisar_expressao()
                self._consumir(TipoTokenN2.DOIS_PONTOS, msg="Esperado ':' após condição de 'enquanto'.")
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
                corpo = self._analisar_bloco()
                return InstrucaoEnquanto(condicao=condicao, corpo=corpo, linha=tok.linha)

            if tok.texto == "para_cada":
                self._avancar()
                tipo_var = self._analisar_tipo()
                tok_var = self._consumir(TipoTokenN2.IDENTIFICADOR, msg="Esperado nome da variável do ciclo.")
                self._consumir(TipoTokenN2.PALAVRA_CHAVE, "de", "Esperada palavra-chave 'de' em 'para_cada'.")
                inicio = self._analisar_expressao()
                self._consumir(TipoTokenN2.PALAVRA_CHAVE, "até", "Esperada palavra-chave 'até' no intervalo de 'para_cada'.")
                fim = self._analisar_expressao()
                self._consumir(TipoTokenN2.DOIS_PONTOS, msg="Esperado ':' após intervalo de 'para_cada'.")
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

            if tok.texto == "devolver":
                self._avancar()
                valor_ret: Expressao | None = None
                if self._atual().tipo != TipoTokenN2.NOVA_LINHA:
                    valor_ret = self._analisar_expressao()
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha após 'devolver'.")
                return InstrucaoDevolver(valor=valor_ret, linha=tok.linha)

            if tok.texto == "quebrar":
                self._avancar()
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha após 'quebrar'.")
                return InstrucaoQuebrar(linha=tok.linha)

            if tok.texto == "continuar":
                self._avancar()
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha após 'continuar'.")
                return InstrucaoContinuar(linha=tok.linha)

            if tok.texto == "libertar_memória":
                self._avancar()
                self._consumir(TipoTokenN2.ABRE_PARENTESE, msg="Esperado '(' após 'libertar_memória'.")
                ponteiro = self._analisar_expressao()
                self._consumir(TipoTokenN2.FECHA_PARENTESE, msg="Esperado ')' após ponteiro.")
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
                return InstrucaoLibertarMemoria(ponteiro=ponteiro, linha=tok.linha)

        if tok.tipo == TipoTokenN2.IDENTIFICADOR:
            if self._proximo().tipo == TipoTokenN2.OPERADOR and self._proximo().texto == "=":
                nome = self._avancar().texto
                self._avancar()
                valor = self._analisar_expressao()
                self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
                return Atribuicao(nome=nome, valor=valor, linha=tok.linha)

            if self._proximo().tipo == TipoTokenN2.ABRE_COLCHETE:
                # Atribuição indexada na forma `ponteiro[índice] = expressão`
                nome = self._avancar().texto
                self._avancar()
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
        tok = self._consumir(TipoTokenN2.PALAVRA_CHAVE, "se")
        condicao = self._analisar_expressao()
        self._consumir(TipoTokenN2.DOIS_PONTOS, msg="Esperado ':' após condição de 'se'.")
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
        """Encadeia ramos `se_não_se` em nós `InstrucaoSe` aninhados ou consome `se_não`."""
        self._saltar_novas_linhas()
        tok = self._atual()
        if tok.tipo == TipoTokenN2.PALAVRA_CHAVE and tok.texto == "se_não_se":
            self._avancar()
            condicao = self._analisar_expressao()
            self._consumir(TipoTokenN2.DOIS_PONTOS, msg="Esperado ':' após condição de 'se_não_se'.")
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
        if tok.tipo == TipoTokenN2.PALAVRA_CHAVE and tok.texto == "se_não":
            self._avancar()
            self._consumir(TipoTokenN2.DOIS_PONTOS, msg="Esperado ':' após 'se_não'.")
            self._consumir(TipoTokenN2.NOVA_LINHA, msg="Esperada quebra de linha.")
            return self._analisar_bloco()
        return ()

    # Cadeia de precedência de expressões: dos operadores de menor prioridade ('ou')
    # até aos operadores de maior prioridade e literais primários.
    def _analisar_expressao(self) -> Expressao:
        return self._analisar_ou()

    def _analisar_ou(self) -> Expressao:
        expr = self._analisar_e()
        while self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "ou":
            op = self._avancar()
            direita = self._analisar_e()
            expr = ExpressaoBinaria("ou", expr, direita, op.linha)
        return expr

    def _analisar_e(self) -> Expressao:
        expr = self._analisar_nao()
        while self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "e":
            op = self._avancar()
            direita = self._analisar_nao()
            expr = ExpressaoBinaria("e", expr, direita, op.linha)
        return expr

    def _analisar_nao(self) -> Expressao:
        if self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "não":
            op = self._avancar()
            operando = self._analisar_nao()
            return ExpressaoUnaria("não", operando, op.linha)
        return self._analisar_comparacao()

    def _analisar_comparacao(self) -> Expressao:
        expr = self._analisar_ou_bits()
        while (
            self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE
            and self._atual().texto in {"igual", "diferente", "menor_que", "menor_ou_igual", "maior_que", "maior_ou_igual"}
        ):
            op = self._avancar()
            direita = self._analisar_ou_bits()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_ou_bits(self) -> Expressao:
        expr = self._analisar_xor_bits()
        while self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "ou_bit":
            op = self._avancar()
            direita = self._analisar_xor_bits()
            expr = ExpressaoBinaria("ou_bit", expr, direita, op.linha)
        return expr

    def _analisar_xor_bits(self) -> Expressao:
        expr = self._analisar_e_bits()
        while self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "ou_exclusivo_bit":
            op = self._avancar()
            direita = self._analisar_e_bits()
            expr = ExpressaoBinaria("ou_exclusivo_bit", expr, direita, op.linha)
        return expr

    def _analisar_e_bits(self) -> Expressao:
        expr = self._analisar_deslocamento()
        while self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "e_bit":
            op = self._avancar()
            direita = self._analisar_deslocamento()
            expr = ExpressaoBinaria("e_bit", expr, direita, op.linha)
        return expr

    def _analisar_deslocamento(self) -> Expressao:
        expr = self._analisar_soma()
        while (
            self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE
            and self._atual().texto in {"deslocar_esquerda", "deslocar_direita"}
        ):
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
        while (
            (self._atual().tipo == TipoTokenN2.OPERADOR and self._atual().texto in {"*", "/"})
            or (self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "resto")
        ):
            op = self._avancar()
            direita = self._analisar_unario()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_unario(self) -> Expressao:
        if (
            (self._atual().tipo == TipoTokenN2.OPERADOR and self._atual().texto == "-")
            or (self._atual().tipo == TipoTokenN2.PALAVRA_CHAVE and self._atual().texto == "inverter_bits")
        ):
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

        if tok.tipo == TipoTokenN2.PALAVRA_CHAVE and tok.texto in {"verdadeiro", "falso"}:
            self._avancar()
            return LiteralBooleano(tok.texto == "verdadeiro", tok.linha)

        if tok.tipo == TipoTokenN2.PALAVRA_CHAVE and tok.texto == "alocar_memória":
            self._avancar()
            self._consumir(TipoTokenN2.ABRE_PARENTESE, msg="Esperado '(' após 'alocar_memória'.")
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
    """Analisa código-fonte do Nível 2 e devolve a árvore sintática abstrata validada."""
    tokens = analisar_lexico_nivel2(codigo_fonte)
    return _AnalisadorSintaticoN2(tokens).analisar_programa()
