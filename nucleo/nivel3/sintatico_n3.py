"""Analisador sintático descendente recursivo para o Nível 3 (LusoCódigo)."""

from __future__ import annotations

from nucleo.erros import ErroSintatico
from nucleo.nivel3.ast_n3 import (
    TIPOS_BASE_N3,
    AcessoCampo,
    AcessoIndice,
    AlocarMemoria,
    Atribuicao,
    AtribuicaoCampo,
    AtribuicaoIndice,
    BlocoMaquina,
    CampoEstrutura,
    ChamadaFuncao,
    DeclaracaoEstrutura,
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
    InstrucaoParaCadaColecao,
    InstrucaoParaCadaIntervalo,
    InstrucaoQuebrar,
    InstrucaoSe,
    LiteralBooleano,
    LiteralCaractere,
    LiteralDecimal,
    LiteralDicionario,
    LiteralInteiro,
    LiteralLista,
    LiteralTexto,
    Parametro,
    ProgramaN3,
    ReferenciaVariavel,
)
from nucleo.nivel3.lexico_n3 import TipoTokenN3, TokenN3, analisar_lexico_nivel3


class _AnalisadorSintaticoN3:
    def __init__(self, tokens: list[TokenN3]) -> None:
        self.tokens = tokens
        self.pos = 0

    def _atual(self) -> TokenN3:
        return self.tokens[self.pos]

    def _proximo(self, deslocamento: int = 1) -> TokenN3:
        idx = min(self.pos + deslocamento, len(self.tokens) - 1)
        return self.tokens[idx]

    def _avancar(self) -> TokenN3:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def _consumir(self, tipo: TipoTokenN3, texto: str | None = None, msg: str | None = None) -> TokenN3:
        tok = self._atual()
        if tok.tipo != tipo or (texto is not None and tok.texto != texto):
            detalhe = msg or f"Esperado {texto or tipo.value}, encontrado '{tok.texto}'."
            raise ErroSintatico(detalhe, linha=tok.linha, coluna=tok.coluna)
        self.pos += 1
        return tok

    def _saltar_novas_linhas(self) -> None:
        while self._atual().tipo == TipoTokenN3.NOVA_LINHA:
            self._avancar()

    def analisar_programa(self) -> ProgramaN3:
        estruturas: list[DeclaracaoEstrutura] = []
        funcoes: list[DeclaracaoFuncao] = []
        self._saltar_novas_linhas()
        while self._atual().tipo != TipoTokenN3.FIM_FICHEIRO:
            tok = self._atual()
            if tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto == "ESTRUTURA":
                estruturas.append(self._analisar_estrutura())
            elif tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto in {"FUNÇÃO", "EXTERNO"}:
                funcoes.append(self._analisar_funcao())
            else:
                raise ErroSintatico(
                    f"Esperada declaração 'ESTRUTURA' ou 'FUNÇÃO', encontrado '{tok.texto}'.",
                    linha=tok.linha,
                    coluna=tok.coluna,
                )
            self._saltar_novas_linhas()
        return ProgramaN3(estruturas=tuple(estruturas), funcoes=tuple(funcoes))

    def _analisar_tipo(self) -> str:
        tok = self._atual()
        if (tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto in TIPOS_BASE_N3) or (
            tok.tipo == TipoTokenN3.IDENTIFICADOR
        ):
            self._avancar()
            return tok.texto
        raise ErroSintatico(
            f"Esperado tipo válido, encontrado '{tok.texto}'.",
            linha=tok.linha,
            coluna=tok.coluna,
        )

    def _analisar_estrutura(self) -> DeclaracaoEstrutura:
        tok_est = self._consumir(TipoTokenN3.PALAVRA_CHAVE, "ESTRUTURA")
        tok_nome = self._consumir(TipoTokenN3.IDENTIFICADOR, msg="Esperado nome da estrutura.")
        self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após nome da estrutura.")
        self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
        self._saltar_novas_linhas()
        self._consumir(TipoTokenN3.INDENTAR, msg="Esperado bloco indentado de campos da estrutura.")

        campos: list[CampoEstrutura] = []
        while self._atual().tipo not in {TipoTokenN3.DESINDENTAR, TipoTokenN3.FIM_FICHEIRO}:
            self._saltar_novas_linhas()
            if self._atual().tipo in {TipoTokenN3.DESINDENTAR, TipoTokenN3.FIM_FICHEIRO}:
                break
            fraco = False
            if self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "FRACO":
                self._avancar()
                fraco = True
            tipo_campo = self._analisar_tipo()
            tok_campo = self._consumir(TipoTokenN3.IDENTIFICADOR, msg="Esperado nome do campo.")
            self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha após campo.")
            campos.append(
                CampoEstrutura(tipo=tipo_campo, nome=tok_campo.texto, linha=tok_campo.linha, fraco=fraco)
            )
            self._saltar_novas_linhas()

        self._consumir(TipoTokenN3.DESINDENTAR, msg="Esperado fim do bloco da estrutura.")
        return DeclaracaoEstrutura(nome=tok_nome.texto, campos=tuple(campos), linha=tok_est.linha)

    def _analisar_funcao(self) -> DeclaracaoFuncao:
        eh_externa = False
        if self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "EXTERNO":
            self._avancar()
            eh_externa = True
        tok_fn = self._consumir(TipoTokenN3.PALAVRA_CHAVE, "FUNÇÃO")
        tok_nome = self._consumir(TipoTokenN3.IDENTIFICADOR, msg="Esperado nome da função.")
        self._consumir(TipoTokenN3.ABRE_PARENTESE, msg="Esperado '(' após nome da função.")

        parametros: list[Parametro] = []
        if self._atual().tipo != TipoTokenN3.FECHA_PARENTESE:
            while True:
                tipo_p = self._analisar_tipo()
                tok_p = self._consumir(TipoTokenN3.IDENTIFICADOR, msg="Esperado nome do parâmetro.")
                parametros.append(Parametro(nome=tok_p.texto, tipo=tipo_p, linha=tok_p.linha))
                if self._atual().tipo == TipoTokenN3.VIRGULA:
                    self._avancar()
                    continue
                break
        self._consumir(TipoTokenN3.FECHA_PARENTESE, msg="Esperado ')' após parâmetros.")

        tipo_retorno = "VAZIO"
        if self._atual().tipo == TipoTokenN3.SETA:
            self._avancar()
            tipo_retorno = self._analisar_tipo()

        if eh_externa:
            if self._atual().tipo == TipoTokenN3.NOVA_LINHA:
                self._avancar()
            elif self._atual().tipo != TipoTokenN3.FIM_FICHEIRO:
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

        self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' antes do corpo da função.")
        self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha após ':'.")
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
        self._consumir(TipoTokenN3.INDENTAR, msg="Esperado bloco indentado.")
        instrucoes: list[Instrucao] = []
        while self._atual().tipo not in {TipoTokenN3.DESINDENTAR, TipoTokenN3.FIM_FICHEIRO}:
            self._saltar_novas_linhas()
            if self._atual().tipo in {TipoTokenN3.DESINDENTAR, TipoTokenN3.FIM_FICHEIRO}:
                break
            instrucoes.append(self._analisar_instrucao())
            self._saltar_novas_linhas()
        self._consumir(TipoTokenN3.DESINDENTAR, msg="Esperado fim do bloco indentado.")
        return tuple(instrucoes)

    def _analisar_instrucao(self) -> Instrucao:
        tok = self._atual()

        if tok.tipo == TipoTokenN3.BLOCO_MAQUINA:
            self._avancar()
            self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha após bloco de máquina.")
            return BlocoMaquina(
                codigo_montagem=tok.texto,
                linha=tok.linha,
                arquitetura_alvo=tok.extra,
            )

        if tok.tipo == TipoTokenN3.PALAVRA_CHAVE:
            if tok.texto in TIPOS_BASE_N3 and tok.texto != "VAZIO":
                tipo = self._avancar().texto
                tok_nome = self._consumir(TipoTokenN3.IDENTIFICADOR, msg="Esperado nome da variável.")
                self._consumir(TipoTokenN3.OPERADOR, "=", "Esperado '=' na declaração de variável.")
                valor = self._analisar_expressao()
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
                return DeclaracaoVariavel(tipo=tipo, nome=tok_nome.texto, valor=valor, linha=tok.linha)

            if tok.texto == "SE":
                return self._analisar_se()

            if tok.texto == "ENQUANTO":
                self._avancar()
                condicao = self._analisar_expressao()
                self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após condição de ENQUANTO.")
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
                corpo = self._analisar_bloco()
                return InstrucaoEnquanto(condicao=condicao, corpo=corpo, linha=tok.linha)

            if tok.texto == "PARA_CADA":
                self._avancar()
                tipo_var = self._analisar_tipo()
                tok_var = self._consumir(TipoTokenN3.IDENTIFICADOR, msg="Esperado nome da variável do ciclo.")
                self._consumir(TipoTokenN3.PALAVRA_CHAVE, "EM", "Esperada palavra-chave 'EM' em PARA_CADA.")
                inicio_ou_colecao = self._analisar_expressao()
                if self._atual().tipo == TipoTokenN3.INTERVALO:
                    self._avancar()
                    fim = self._analisar_expressao()
                    self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após intervalo.")
                    self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
                    corpo = self._analisar_bloco()
                    return InstrucaoParaCadaIntervalo(
                        tipo_variavel=tipo_var,
                        nome_variavel=tok_var.texto,
                        inicio=inicio_ou_colecao,
                        fim=fim,
                        corpo=corpo,
                        linha=tok.linha,
                    )
                self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após coleção em PARA_CADA.")
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
                corpo = self._analisar_bloco()
                return InstrucaoParaCadaColecao(
                    tipo_variavel=tipo_var,
                    nome_variavel=tok_var.texto,
                    colecao=inicio_ou_colecao,
                    corpo=corpo,
                    linha=tok.linha,
                )

            if tok.texto == "DEVOLVER":
                self._avancar()
                valor_ret: Expressao | None = None
                if self._atual().tipo != TipoTokenN3.NOVA_LINHA:
                    valor_ret = self._analisar_expressao()
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha após DEVOLVER.")
                return InstrucaoDevolver(valor=valor_ret, linha=tok.linha)

            if tok.texto == "QUEBRAR":
                self._avancar()
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha após QUEBRAR.")
                return InstrucaoQuebrar(linha=tok.linha)

            if tok.texto == "CONTINUAR":
                self._avancar()
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha após CONTINUAR.")
                return InstrucaoContinuar(linha=tok.linha)

            if tok.texto == "LIBERTAR_MEMÓRIA":
                self._avancar()
                self._consumir(TipoTokenN3.ABRE_PARENTESE, msg="Esperado '(' após LIBERTAR_MEMÓRIA.")
                ponteiro = self._analisar_expressao()
                self._consumir(TipoTokenN3.FECHA_PARENTESE, msg="Esperado ')' após ponteiro.")
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
                return InstrucaoLibertarMemoria(ponteiro=ponteiro, linha=tok.linha)

        if tok.tipo == TipoTokenN3.IDENTIFICADOR:
            # Declaração tipada com nome de ESTRUTURA: NomeEstrutura var = expr
            if self._proximo(1).tipo == TipoTokenN3.IDENTIFICADOR and self._proximo(2).tipo == TipoTokenN3.OPERADOR and self._proximo(2).texto == "=":
                tipo_est = self._avancar().texto
                tok_nome = self._avancar()
                self._avancar()  # '='
                valor = self._analisar_expressao()
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
                return DeclaracaoVariavel(tipo=tipo_est, nome=tok_nome.texto, valor=valor, linha=tok.linha)

        expr = self._analisar_expressao()
        if self._atual().tipo == TipoTokenN3.OPERADOR and self._atual().texto == "=":
            self._avancar()
            valor = self._analisar_expressao()
            self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
            if isinstance(expr, ReferenciaVariavel):
                return Atribuicao(nome=expr.nome, valor=valor, linha=tok.linha)
            if isinstance(expr, AcessoCampo):
                alvo_c: str | Expressao = (
                    expr.alvo.nome if isinstance(expr.alvo, ReferenciaVariavel) else expr.alvo
                )
                return AtribuicaoCampo(alvo=alvo_c, campo=expr.campo, valor=valor, linha=tok.linha)
            if isinstance(expr, AcessoIndice):
                alvo_i: str | Expressao = (
                    expr.alvo.nome if isinstance(expr.alvo, ReferenciaVariavel) else expr.alvo
                )
                return AtribuicaoIndice(alvo=alvo_i, indice=expr.indice, valor=valor, linha=tok.linha)
            raise ErroSintatico("Alvo inválido para atribuição.", linha=tok.linha, coluna=tok.coluna)
        self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
        return InstrucaoExpressao(expressao=expr, linha=tok.linha)

    def _analisar_se(self) -> InstrucaoSe:
        tok = self._consumir(TipoTokenN3.PALAVRA_CHAVE, "SE")
        condicao = self._analisar_expressao()
        self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após condição de SE.")
        self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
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
        if tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto == "SE_NÃO_SE":
            self._avancar()
            condicao = self._analisar_expressao()
            self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após condição de SE_NÃO_SE.")
            self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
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
        if tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto == "SE_NÃO":
            self._avancar()
            self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após SE_NÃO.")
            self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
            return self._analisar_bloco()
        return ()

    def _analisar_expressao(self) -> Expressao:
        return self._analisar_ou()

    def _analisar_ou(self) -> Expressao:
        expr = self._analisar_e()
        while self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "OU":
            op = self._avancar()
            direita = self._analisar_e()
            expr = ExpressaoBinaria("OU", expr, direita, op.linha)
        return expr

    def _analisar_e(self) -> Expressao:
        expr = self._analisar_nao()
        while self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "E":
            op = self._avancar()
            direita = self._analisar_nao()
            expr = ExpressaoBinaria("E", expr, direita, op.linha)
        return expr

    def _analisar_nao(self) -> Expressao:
        if self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "NÃO":
            op = self._avancar()
            operando = self._analisar_nao()
            return ExpressaoUnaria("NÃO", operando, op.linha)
        return self._analisar_comparacao()

    def _analisar_comparacao(self) -> Expressao:
        expr = self._analisar_ou_bits()
        while (
            self._atual().tipo == TipoTokenN3.OPERADOR
            and self._atual().texto in {"==", "!=", "<", "<=", ">", ">="}
        ):
            op = self._avancar()
            direita = self._analisar_ou_bits()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_ou_bits(self) -> Expressao:
        expr = self._analisar_xor_bits()
        while self._atual().tipo == TipoTokenN3.OPERADOR and self._atual().texto == "|":
            op = self._avancar()
            direita = self._analisar_xor_bits()
            expr = ExpressaoBinaria("|", expr, direita, op.linha)
        return expr

    def _analisar_xor_bits(self) -> Expressao:
        expr = self._analisar_e_bits()
        while self._atual().tipo == TipoTokenN3.OPERADOR and self._atual().texto == "^":
            op = self._avancar()
            direita = self._analisar_e_bits()
            expr = ExpressaoBinaria("^", expr, direita, op.linha)
        return expr

    def _analisar_e_bits(self) -> Expressao:
        expr = self._analisar_deslocamento()
        while self._atual().tipo == TipoTokenN3.OPERADOR and self._atual().texto == "&":
            op = self._avancar()
            direita = self._analisar_deslocamento()
            expr = ExpressaoBinaria("&", expr, direita, op.linha)
        return expr

    def _analisar_deslocamento(self) -> Expressao:
        expr = self._analisar_soma()
        while self._atual().tipo == TipoTokenN3.OPERADOR and self._atual().texto in {"<<", ">>"}:
            op = self._avancar()
            direita = self._analisar_soma()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_soma(self) -> Expressao:
        expr = self._analisar_termo()
        while self._atual().tipo == TipoTokenN3.OPERADOR and self._atual().texto in {"+", "-"}:
            op = self._avancar()
            direita = self._analisar_termo()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_termo(self) -> Expressao:
        expr = self._analisar_unario()
        while self._atual().tipo == TipoTokenN3.OPERADOR and self._atual().texto in {"*", "/", "%"}:
            op = self._avancar()
            direita = self._analisar_unario()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_unario(self) -> Expressao:
        if self._atual().tipo == TipoTokenN3.OPERADOR and self._atual().texto in {"-", "~"}:
            op = self._avancar()
            operando = self._analisar_unario()
            if op.texto == "-" and isinstance(operando, LiteralInteiro) and operando.valor >= 0:
                return LiteralInteiro(-operando.valor, op.linha)
            if op.texto == "-" and isinstance(operando, LiteralDecimal):
                return LiteralDecimal(-operando.valor, op.linha)
            return ExpressaoUnaria(op.texto, operando, op.linha)
        return self._analisar_posfixo()

    def _analisar_posfixo(self) -> Expressao:
        expr = self._analisar_primario()
        while True:
            tok = self._atual()
            if tok.tipo == TipoTokenN3.ABRE_COLCHETE:
                self._avancar()
                indice = self._analisar_expressao()
                self._consumir(TipoTokenN3.FECHA_COLCHETE, msg="Esperado ']'.")
                expr = AcessoIndice(alvo=expr, indice=indice, linha=tok.linha)
            elif tok.tipo == TipoTokenN3.PONTO:
                self._avancar()
                tok_campo = self._consumir(TipoTokenN3.IDENTIFICADOR, msg="Esperado nome do campo após '.'.")
                expr = AcessoCampo(alvo=expr, campo=tok_campo.texto, linha=tok.linha)
            else:
                break
        return expr

    def _analisar_primario(self) -> Expressao:
        tok = self._atual()

        if tok.tipo == TipoTokenN3.INTEIRO:
            self._avancar()
            limpo = tok.texto.replace("_", "")
            base = 16 if limpo.lower().startswith("0x") else (2 if limpo.lower().startswith("0b") else 10)
            return LiteralInteiro(int(limpo, base), tok.linha)

        if tok.tipo == TipoTokenN3.DECIMAL:
            self._avancar()
            return LiteralDecimal(float(tok.texto.replace("_", "")), tok.linha)

        if tok.tipo == TipoTokenN3.CARACTERE:
            self._avancar()
            return LiteralCaractere(ord(tok.texto), tok.linha)

        if tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto in {"VERDADEIRO", "FALSO"}:
            self._avancar()
            return LiteralBooleano(tok.texto == "VERDADEIRO", tok.linha)

        if tok.tipo == TipoTokenN3.TEXTO_LITERAL:
            self._avancar()
            return LiteralTexto(tok.texto, tok.linha)

        if tok.tipo == TipoTokenN3.ABRE_COLCHETE:
            self._avancar()
            elementos: list[Expressao] = []
            if self._atual().tipo != TipoTokenN3.FECHA_COLCHETE:
                while True:
                    elementos.append(self._analisar_expressao())
                    if self._atual().tipo == TipoTokenN3.VIRGULA:
                        self._avancar()
                        continue
                    break
            self._consumir(TipoTokenN3.FECHA_COLCHETE, msg="Esperado ']' a fechar lista.")
            return LiteralLista(elementos=tuple(elementos), linha=tok.linha)

        if tok.tipo == TipoTokenN3.ABRE_CHAVE:
            self._avancar()
            pares: list[tuple[Expressao, Expressao]] = []
            if self._atual().tipo != TipoTokenN3.FECHA_CHAVE:
                while True:
                    chave = self._analisar_expressao()
                    self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' entre chave e valor no dicionário.")
                    valor = self._analisar_expressao()
                    pares.append((chave, valor))
                    if self._atual().tipo == TipoTokenN3.VIRGULA:
                        self._avancar()
                        continue
                    break
            self._consumir(TipoTokenN3.FECHA_CHAVE, msg="Esperado '}' a fechar dicionário.")
            return LiteralDicionario(pares=tuple(pares), linha=tok.linha)

        if tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto == "ALOCAR_MEMÓRIA":
            self._avancar()
            self._consumir(TipoTokenN3.ABRE_PARENTESE, msg="Esperado '(' após ALOCAR_MEMÓRIA.")
            tamanho = self._analisar_expressao()
            self._consumir(TipoTokenN3.FECHA_PARENTESE, msg="Esperado ')' após tamanho.")
            return AlocarMemoria(tamanho=tamanho, linha=tok.linha)

        if tok.tipo == TipoTokenN3.ABRE_PARENTESE:
            self._avancar()
            expr = self._analisar_expressao()
            self._consumir(TipoTokenN3.FECHA_PARENTESE, msg="Esperado ')' a fechar expressão.")
            return expr

        if tok.tipo == TipoTokenN3.IDENTIFICADOR:
            self._avancar()
            if self._atual().tipo == TipoTokenN3.ABRE_PARENTESE:
                self._avancar()
                args: list[Expressao] = []
                if self._atual().tipo != TipoTokenN3.FECHA_PARENTESE:
                    while True:
                        args.append(self._analisar_expressao())
                        if self._atual().tipo == TipoTokenN3.VIRGULA:
                            self._avancar()
                            continue
                        break
                self._consumir(TipoTokenN3.FECHA_PARENTESE, msg="Esperado ')' após argumentos.")
                return ChamadaFuncao(nome=tok.texto, argumentos=tuple(args), linha=tok.linha)
            return ReferenciaVariavel(nome=tok.texto, linha=tok.linha)

        raise ErroSintatico(
            f"Expressão inesperada '{tok.texto}'.",
            linha=tok.linha,
            coluna=tok.coluna,
        )


def analisar_nivel3(codigo_fonte: str) -> ProgramaN3:
    """Analisa código-fonte Nível 3 e devolve a AST."""
    tokens = analisar_lexico_nivel3(codigo_fonte)
    return _AnalisadorSintaticoN3(tokens).analisar_programa()
