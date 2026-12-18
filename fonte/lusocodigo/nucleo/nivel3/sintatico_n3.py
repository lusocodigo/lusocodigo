"""Analisador sintático de descida recursiva (recursive descent) para o Nível 3.

A análise sintática constitui a segunda fase do compilador: recebe a lista
linear de unidades léxicas produzida pelo analisador léxico e verifica
se obedecem à gramática da linguagem, construindo a árvore sintática abstrata.

Cada regra gramatical corresponde a um método da classe privada, respeitando
naturalmente a precedência dos operadores (do ``ou`` lógico, menos prioritário,
até aos acessos ``[...]`` e ``.campo`` e literais primários, mais prioritários).
"""

from __future__ import annotations

from lusocodigo.nucleo.erros import ErroSintatico
from lusocodigo.nucleo.nivel3.arvore_n3 import (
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
from lusocodigo.nucleo.nivel3.lexico_n3 import TipoTokenN3, TokenN3, analisar_lexico_nivel3


class _AnalisadorSintaticoN3:
    """Analisador sintático interno que consome unidades léxicas para construir o programa."""

    def __init__(self, tokens: list[TokenN3]) -> None:
        self.tokens = tokens
        self.pos = 0

    def _atual(self) -> TokenN3:
        """Devolve a unidade léxica na posição corrente sem avançar."""
        return self.tokens[self.pos]

    def _proximo(self, deslocamento: int = 1) -> TokenN3:
        """Espreita uma unidade léxica à frente por previsão."""
        idx = min(self.pos + deslocamento, len(self.tokens) - 1)
        return self.tokens[idx]

    def _avancar(self) -> TokenN3:
        """Consome a unidade léxica corrente e avança para a seguinte."""
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def _consumir(self, tipo: TipoTokenN3, texto: str | None = None, msg: str | None = None) -> TokenN3:
        """Exige que a unidade léxica corrente tenha o tipo e texto esperados."""
        tok = self._atual()
        if tok.tipo != tipo or (texto is not None and tok.texto != texto):
            detalhe = msg or f"Esperado {texto or tipo.value}, encontrado '{tok.texto}'."
            raise ErroSintatico(detalhe, linha=tok.linha, coluna=tok.coluna)
        self.pos += 1
        return tok

    def _saltar_novas_linhas(self) -> None:
        """Ignora quebras de linha consecutivas entre declarações ou instruções."""
        while self._atual().tipo == TipoTokenN3.NOVA_LINHA:
            self._avancar()

    def analisar_programa(self) -> ProgramaN3:
        """Analisa todas as declarações globais (``estrutura`` e ``função``) até ao fim do ficheiro."""
        estruturas: list[DeclaracaoEstrutura] = []
        funcoes: list[DeclaracaoFuncao] = []
        self._saltar_novas_linhas()
        while self._atual().tipo != TipoTokenN3.FIM_FICHEIRO:
            tok = self._atual()
            if tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto == "estrutura":
                estruturas.append(self._analisar_estrutura())
            elif tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto in {"função", "externo"}:
                funcoes.append(self._analisar_funcao())
            else:
                raise ErroSintatico(
                    f"Esperada declaração 'estrutura' ou 'função', encontrado '{tok.texto}'.",
                    linha=tok.linha,
                    coluna=tok.coluna,
                )
            self._saltar_novas_linhas()
        return ProgramaN3(estruturas=tuple(estruturas), funcoes=tuple(funcoes))

    def _analisar_tipo(self) -> str:
        """Analisa um nome de tipo primitivo, dinâmico (incluindo ``lista[Tipo]``) ou estrutura."""
        tok = self._atual()
        if (tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto in TIPOS_BASE_N3) or (
            tok.tipo == TipoTokenN3.IDENTIFICADOR
        ):
            self._avancar()
            if tok.texto == "lista" and self._atual().tipo == TipoTokenN3.ABRE_COLCHETE:
                self._avancar()
                tipo_elem = self._analisar_tipo()
                self._consumir(TipoTokenN3.FECHA_COLCHETE, msg="Esperado ']' após tipo dos elementos da lista.")
                return f"lista[{tipo_elem}]"
            return tok.texto
        raise ErroSintatico(
            f"Esperado tipo válido, encontrado '{tok.texto}'.",
            linha=tok.linha,
            coluna=tok.coluna,
        )

    def _analisar_estrutura(self) -> DeclaracaoEstrutura:
        """Analisa uma declaração ``estrutura Nome:`` e os seus campos indentados (com eventual ``fraco``)."""
        tok_est = self._consumir(TipoTokenN3.PALAVRA_CHAVE, "estrutura")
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
            if self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "fraco":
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
        """Analisa uma função normal ou uma assinatura ``externo função`` sem corpo."""
        eh_externa = False
        if self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "externo":
            self._avancar()
            eh_externa = True
        tok_fn = self._consumir(TipoTokenN3.PALAVRA_CHAVE, "função")
        tok_nome = self._consumir(TipoTokenN3.IDENTIFICADOR, msg="Esperado nome da função.")

        parametros: list[Parametro] = []
        if self._atual().tipo == TipoTokenN3.ABRE_PARENTESE:
            self._avancar()
            if self._atual().tipo == TipoTokenN3.FECHA_PARENTESE:
                raise ErroSintatico(
                    "Declaração de função sem parâmetros não usa '()'; escreva 'função nome devolve tipo:'.",
                    linha=self._atual().linha,
                    coluna=self._atual().coluna,
                )
            while True:
                tipo_p = self._analisar_tipo()
                tok_p = self._consumir(TipoTokenN3.IDENTIFICADOR, msg="Esperado nome do parâmetro.")
                parametros.append(Parametro(nome=tok_p.texto, tipo=tipo_p, linha=tok_p.linha))
                if self._atual().tipo == TipoTokenN3.VIRGULA:
                    self._avancar()
                    continue
                break
            self._consumir(TipoTokenN3.FECHA_PARENTESE, msg="Esperado ')' após parâmetros.")

        tipo_retorno = "vazio"
        if self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "devolve":
            self._avancar()
            tipo_retorno = self._analisar_tipo()

        if eh_externa:
            if self._atual().tipo == TipoTokenN3.NOVA_LINHA:
                self._avancar()
            elif self._atual().tipo != TipoTokenN3.FIM_FICHEIRO:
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
        """Analisa um bloco de instruções delimitado por ``INDENTAR`` e ``DESINDENTAR``."""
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
        """Analisa uma única instrução (declaração, atribuição, ciclo, condição, retorno ou expressão)."""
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
            if tok.texto in TIPOS_BASE_N3 and tok.texto != "vazio":
                tipo = self._analisar_tipo()
                tok_nome = self._consumir(TipoTokenN3.IDENTIFICADOR, msg="Esperado nome da variável.")
                self._consumir(TipoTokenN3.OPERADOR, "=", "Esperado '=' na declaração de variável.")
                valor = self._analisar_expressao()
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
                return DeclaracaoVariavel(tipo=tipo, nome=tok_nome.texto, valor=valor, linha=tok.linha)

            if tok.texto == "se":
                return self._analisar_se()

            if tok.texto == "enquanto":
                self._avancar()
                condicao = self._analisar_expressao()
                self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após condição de 'enquanto'.")
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
                corpo = self._analisar_bloco()
                return InstrucaoEnquanto(condicao=condicao, corpo=corpo, linha=tok.linha)

            if tok.texto == "para_cada":
                self._avancar()
                tipo_var = self._analisar_tipo()
                tok_var = self._consumir(TipoTokenN3.IDENTIFICADOR, msg="Esperado nome da variável do ciclo.")
                prep = self._atual()
                if prep.tipo == TipoTokenN3.PALAVRA_CHAVE and prep.texto == "de":
                    self._avancar()
                    inicio = self._analisar_expressao()
                    self._consumir(TipoTokenN3.PALAVRA_CHAVE, "até", "Esperada palavra-chave 'até' no intervalo de 'para_cada'.")
                    fim = self._analisar_expressao()
                    self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após intervalo.")
                    self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
                    corpo = self._analisar_bloco()
                    return InstrucaoParaCadaIntervalo(
                        tipo_variavel=tipo_var,
                        nome_variavel=tok_var.texto,
                        inicio=inicio,
                        fim=fim,
                        corpo=corpo,
                        linha=tok.linha,
                    )
                if prep.tipo == TipoTokenN3.PALAVRA_CHAVE and prep.texto == "em":
                    self._avancar()
                    colecao = self._analisar_expressao()
                    self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após coleção em 'para_cada'.")
                    self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
                    corpo = self._analisar_bloco()
                    return InstrucaoParaCadaColecao(
                        tipo_variavel=tipo_var,
                        nome_variavel=tok_var.texto,
                        colecao=colecao,
                        corpo=corpo,
                        linha=tok.linha,
                    )
                raise ErroSintatico(
                    "Esperado 'de <início> até <fim>' ou 'em <coleção>' em 'para_cada'.",
                    linha=prep.linha,
                    coluna=prep.coluna,
                )

            if tok.texto == "devolver":
                self._avancar()
                valor_ret: Expressao | None = None
                if self._atual().tipo != TipoTokenN3.NOVA_LINHA:
                    valor_ret = self._analisar_expressao()
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha após 'devolver'.")
                return InstrucaoDevolver(valor=valor_ret, linha=tok.linha)

            if tok.texto == "quebrar":
                self._avancar()
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha após 'quebrar'.")
                return InstrucaoQuebrar(linha=tok.linha)

            if tok.texto == "continuar":
                self._avancar()
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha após 'continuar'.")
                return InstrucaoContinuar(linha=tok.linha)

            if tok.texto == "libertar_memória":
                self._avancar()
                self._consumir(TipoTokenN3.ABRE_PARENTESE, msg="Esperado '(' após 'libertar_memória'.")
                ponteiro = self._analisar_expressao()
                self._consumir(TipoTokenN3.FECHA_PARENTESE, msg="Esperado ')' após ponteiro.")
                self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
                return InstrucaoLibertarMemoria(ponteiro=ponteiro, linha=tok.linha)

        if tok.tipo == TipoTokenN3.IDENTIFICADOR:
            # Previsão de 2 posições para distinguir 'TipoVar nome = expr' de 'nome = expr'.
            if self._proximo(1).tipo == TipoTokenN3.IDENTIFICADOR and self._proximo(2).tipo == TipoTokenN3.OPERADOR and self._proximo(2).texto == "=":
                tipo_est = self._avancar().texto
                tok_nome = self._avancar()
                self._avancar()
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
        """Analisa uma instrução condicional ``se`` e os eventuais ramos ``se_não_se`` / ``se_não``."""
        tok = self._consumir(TipoTokenN3.PALAVRA_CHAVE, "se")
        condicao = self._analisar_expressao()
        self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após condição de 'se'.")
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
        """Converte ramos encadeados ``se_não_se`` e ``se_não`` numa árvore aninhada de ``InstrucaoSe``."""
        self._saltar_novas_linhas()
        tok = self._atual()
        if tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto == "se_não_se":
            self._avancar()
            condicao = self._analisar_expressao()
            self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após condição de 'se_não_se'.")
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
        if tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto == "se_não":
            self._avancar()
            self._consumir(TipoTokenN3.DOIS_PONTOS, msg="Esperado ':' após 'se_não'.")
            self._consumir(TipoTokenN3.NOVA_LINHA, msg="Esperada quebra de linha.")
            return self._analisar_bloco()
        return ()

    # Cadeia de precedência de expressões (da menor prioridade para a maior):
    # ou → e → não → comparação → ou_bit → ou_exclusivo_bit → e_bit → deslocar_esquerda/deslocar_direita → + - → * / resto → unário → pós-fixo → primário.

    def _analisar_expressao(self) -> Expressao:
        """Ponto de entrada para analisar qualquer expressão completa."""
        return self._analisar_ou()

    def _analisar_ou(self) -> Expressao:
        """Analisa disjunções lógicas ``ou`` (menor precedência)."""
        expr = self._analisar_e()
        while self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "ou":
            op = self._avancar()
            direita = self._analisar_e()
            expr = ExpressaoBinaria("ou", expr, direita, op.linha)
        return expr

    def _analisar_e(self) -> Expressao:
        """Analisa conjunções lógicas ``e``."""
        expr = self._analisar_nao()
        while self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "e":
            op = self._avancar()
            direita = self._analisar_nao()
            expr = ExpressaoBinaria("e", expr, direita, op.linha)
        return expr

    def _analisar_nao(self) -> Expressao:
        """Analisa negações lógicas prefixadas ``não``."""
        if self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "não":
            op = self._avancar()
            operando = self._analisar_nao()
            return ExpressaoUnaria("não", operando, op.linha)
        return self._analisar_comparacao()

    def _analisar_comparacao(self) -> Expressao:
        """Analisa operadores relacionais (``igual``, ``diferente``, ``menor_que``, ``menor_ou_igual``, ``maior_que``, ``maior_ou_igual``)."""
        expr = self._analisar_ou_bits()
        while (
            self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE
            and self._atual().texto in {"igual", "diferente", "menor_que", "menor_ou_igual", "maior_que", "maior_ou_igual"}
        ):
            op = self._avancar()
            direita = self._analisar_ou_bits()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_ou_bits(self) -> Expressao:
        """Analisa o operador bit a bit OU inclusivo (``ou_bit``)."""
        expr = self._analisar_xor_bits()
        while self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "ou_bit":
            op = self._avancar()
            direita = self._analisar_xor_bits()
            expr = ExpressaoBinaria("ou_bit", expr, direita, op.linha)
        return expr

    def _analisar_xor_bits(self) -> Expressao:
        """Analisa o operador bit a bit OU exclusivo (``ou_exclusivo_bit``)."""
        expr = self._analisar_e_bits()
        while self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "ou_exclusivo_bit":
            op = self._avancar()
            direita = self._analisar_e_bits()
            expr = ExpressaoBinaria("ou_exclusivo_bit", expr, direita, op.linha)
        return expr

    def _analisar_e_bits(self) -> Expressao:
        """Analisa o operador bit a bit E (``e_bit``)."""
        expr = self._analisar_deslocamento()
        while self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "e_bit":
            op = self._avancar()
            direita = self._analisar_deslocamento()
            expr = ExpressaoBinaria("e_bit", expr, direita, op.linha)
        return expr

    def _analisar_deslocamento(self) -> Expressao:
        """Analisa deslocamentos de dígitos binários para a esquerda ou direita (``deslocar_esquerda``, ``deslocar_direita``)."""
        expr = self._analisar_soma()
        while (
            self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE
            and self._atual().texto in {"deslocar_esquerda", "deslocar_direita"}
        ):
            op = self._avancar()
            direita = self._analisar_soma()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_soma(self) -> Expressao:
        """Analisa adições e subtrações binárias (``+``, ``-``)."""
        expr = self._analisar_termo()
        while self._atual().tipo == TipoTokenN3.OPERADOR and self._atual().texto in {"+", "-"}:
            op = self._avancar()
            direita = self._analisar_termo()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_termo(self) -> Expressao:
        """Analisa multiplicações, divisões e restos da divisão inteira (``*``, ``/``, ``resto``)."""
        expr = self._analisar_unario()
        while (
            (self._atual().tipo == TipoTokenN3.OPERADOR and self._atual().texto in {"*", "/"})
            or (self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "resto")
        ):
            op = self._avancar()
            direita = self._analisar_unario()
            expr = ExpressaoBinaria(op.texto, expr, direita, op.linha)
        return expr

    def _analisar_unario(self) -> Expressao:
        """Analisa operadores unários prefixados (``-`` e ``inverter_bits``), dobrando sinais em literais."""
        if (
            (self._atual().tipo == TipoTokenN3.OPERADOR and self._atual().texto == "-")
            or (self._atual().tipo == TipoTokenN3.PALAVRA_CHAVE and self._atual().texto == "inverter_bits")
        ):
            op = self._avancar()
            operando = self._analisar_unario()
            if op.texto == "-" and isinstance(operando, LiteralInteiro) and operando.valor >= 0:
                return LiteralInteiro(-operando.valor, op.linha)
            if op.texto == "-" and isinstance(operando, LiteralDecimal):
                return LiteralDecimal(-operando.valor, op.linha)
            return ExpressaoUnaria(op.texto, operando, op.linha)
        return self._analisar_posfixo()

    def _analisar_posfixo(self) -> Expressao:
        """Analisa operadores pós-fixos encadeados: indexação ``[...]`` e acesso a campos ``.campo``."""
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
        """Analisa átomos de expressão: literais, listas, dicionários, chamadas e parênteses."""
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

        if tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto in {"verdadeiro", "falso"}:
            self._avancar()
            return LiteralBooleano(tok.texto == "verdadeiro", tok.linha)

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

        if tok.tipo == TipoTokenN3.PALAVRA_CHAVE and tok.texto == "alocar_memória":
            self._avancar()
            self._consumir(TipoTokenN3.ABRE_PARENTESE, msg="Esperado '(' após 'alocar_memória'.")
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
    """Analisa código-fonte Nível 3 e devolve a sua árvore sintática abstrata."""
    tokens = analisar_lexico_nivel3(codigo_fonte)
    return _AnalisadorSintaticoN3(tokens).analisar_programa()
