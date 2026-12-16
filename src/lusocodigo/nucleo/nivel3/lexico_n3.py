"""Analisador léxico com indentação e rigor ortográfico para o Nível 3.

A análise léxica é a primeira fase do compilador: lê o texto bruto do
código-fonte caractere a caractere e agrupa-o em unidades léxicas,
como palavras-chave, identificadores, números, textos, operadores e marcas de
indentação.

No Nível 3, o analisador léxico também:
- controla blocos através de uma pilha de indentação (semelhante a Python);
- impõe rigor ortográfico na língua portuguesa, sugerindo a forma acentuada
  correta caso o programador omita diacríticos em palavras reservadas;
- preserva blocos embutidos de linguagem de montagem delimitados
  por ``montador_início`` e ``montador_fim``.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import Enum

from lusocodigo.nucleo.erros import ErroLexico

# Letras válidas em identificadores, incluindo vogais acentuadas e cedilha do português.
_CARACTERES_ALFABETO_PT = (
    "abcdefghijklmnopqrstuvwxyz"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "áàâãéêíóôõúç"
    "ÁÀÂÃÉÊÍÓÔÕÚÇ"
)

# Conjunto fechado de palavras reservadas da sintaxe do Nível 3.
PALAVRAS_CHAVE_N3: frozenset[str] = frozenset(
    {
        "função",
        "externo",
        "fraco",
        "estrutura",
        "devolver",
        "devolve",
        "se",
        "se_não_se",
        "se_não",
        "enquanto",
        "para_cada",
        "de",
        "até",
        "quebrar",
        "continuar",
        "em",
        "e",
        "ou",
        "não",
        "igual",
        "diferente",
        "menor_que",
        "maior_que",
        "menor_ou_igual",
        "maior_ou_igual",
        "resto",
        "e_bit",
        "ou_bit",
        "ou_exclusivo_bit",
        "inverter_bits",
        "deslocar_esquerda",
        "deslocar_direita",
        "importar",
        "alocar_memória",
        "libertar_memória",
        "montador_início",
        "montador_fim",
        "inteiro_8",
        "inteiro_16",
        "inteiro_32",
        "inteiro_64",
        "decimal",
        "ponteiro",
        "caractere",
        "booleano",
        "verdadeiro",
        "falso",
        "vazio",
        "texto",
        "lista",
        "dicionário",
    }
)

# Funções da biblioteca padrão cujos nomes exigem acentuação correta.
_FUNCOES_PADRAO_ACENTUADAS: frozenset[str] = frozenset(
    {
        "contém_chave",
        "máximo",
        "mínimo",
        "contagem_referências",
        "remover_último",
    }
)


def _remover_diacriticos(texto: str) -> str:
    """Devolve o texto sem acentos nem cedilha para detetar erros ortográficos comuns."""
    normalizado = unicodedata.normalize("NFD", texto)
    return "".join(ch for ch in normalizado if unicodedata.category(ch) != "Mn")


# Tabelas auxiliares que mapeiam grafias sem acento para a grafia oficial acentuada.
_MAPA_SUGESTOES_PALAVRAS: dict[str, str] = {
    _remover_diacriticos(palavra).lower(): palavra
    for palavra in PALAVRAS_CHAVE_N3
    if _remover_diacriticos(palavra) != palavra
}

_MAPA_SUGESTOES_STDLIB: dict[str, str] = {
    _remover_diacriticos(fn).lower(): fn
    for fn in _FUNCOES_PADRAO_ACENTUADAS
}


class TipoTokenN3(Enum):
    """Categorias de unidades léxicas reconhecidas no Nível 3."""

    PALAVRA_CHAVE = "PALAVRA_CHAVE"
    IDENTIFICADOR = "IDENTIFICADOR"
    INTEIRO = "INTEIRO"
    DECIMAL = "DECIMAL"
    CARACTERE = "CARACTERE"
    TEXTO_LITERAL = "TEXTO_LITERAL"
    BLOCO_MAQUINA = "BLOCO_MAQUINA"
    OPERADOR = "OPERADOR"
    PONTO = "PONTO"
    ABRE_PARENTESE = "ABRE_PARENTESE"
    FECHA_PARENTESE = "FECHA_PARENTESE"
    ABRE_COLCHETE = "ABRE_COLCHETE"
    FECHA_COLCHETE = "FECHA_COLCHETE"
    ABRE_CHAVE = "ABRE_CHAVE"
    FECHA_CHAVE = "FECHA_CHAVE"
    VIRGULA = "VIRGULA"
    DOIS_PONTOS = "DOIS_PONTOS"
    NOVA_LINHA = "NOVA_LINHA"
    INDENTAR = "INDENTAR"
    DESINDENTAR = "DESINDENTAR"
    FIM_FICHEIRO = "FIM_FICHEIRO"


@dataclass(frozen=True)
class TokenN3:
    """Unidade léxica produzida pelo analisador com posição de origem."""

    tipo: TipoTokenN3
    texto: str
    linha: int
    coluna: int
    extra: str | None = None


# Expressão regular para reconhecer o cabeçalho de um bloco de montagem embutido.
_PADRAO_CABECALHO_MONTADOR_N3 = re.compile(
    r'^(montador_in[íi]cio)(?:\s+(\(.*\)|[A-Za-z0-9_]+))?\s*:?$'
)


def _analisar_cabecalho_montador_n3(
    conteudo: str,
    num_linha: int,
    coluna: int,
) -> tuple[bool, str | None]:
    """Verifica se a linha abre um bloco ``montador_início [arquitetura]:`` e extrai a arquitetura alvo."""
    limpo = conteudo.strip()
    if re.match(r'^montador_in[íi]cio\s*\(', limpo):
        raise ErroLexico(
            "Sintaxe antiga com parênteses em 'montador_início' não é permitida; "
            "use 'montador_início x86_64:' ou 'montador_início:'.",
            linha=num_linha,
            coluna=coluna,
        )
    m = _PADRAO_CABECALHO_MONTADOR_N3.fullmatch(limpo)
    if m is None:
        return False, None
    palavra = m.group(1)
    if palavra != "montador_início":
        raise ErroLexico(
            f"Palavra reservada '{palavra}' escrita sem rigor ortográfico. "
            "Use exatamente 'montador_início'.",
            linha=num_linha,
            coluna=coluna,
        )
    arg = m.group(2)
    if arg is None:
        return True, None
    alvo = arg.strip()
    if not alvo:
        return True, None
    return True, alvo


def _eh_inicio_id(ch: str) -> bool:
    """Indica se o caractere pode iniciar um identificador (letra portuguesa ou ``_``)."""
    return ch in _CARACTERES_ALFABETO_PT or ch == "_"


def _eh_cont_id(ch: str) -> bool:
    """Indica se o caractere pode continuar um identificador (letra, ``_`` ou dígito)."""
    return _eh_inicio_id(ch) or ("0" <= ch <= "9")


def _validar_palavra_ou_sugerir(texto: str, linha: int, coluna: int) -> None:
    """Verifica se uma palavra escrita em minúsculas omitiu acentos de uma palavra reservada."""
    if texto in PALAVRAS_CHAVE_N3 or texto in _FUNCOES_PADRAO_ACENTUADAS:
        return
    if texto == texto.lower():
        chave_lower = _remover_diacriticos(texto).lower()
        if chave_lower in _MAPA_SUGESTOES_PALAVRAS:
            raise ErroLexico(
                f"Palavra reservada '{texto}' escrita sem rigor ortográfico. "
                f"Use exatamente '{_MAPA_SUGESTOES_PALAVRAS[chave_lower]}'.",
                linha=linha,
                coluna=coluna,
            )
        if chave_lower in _MAPA_SUGESTOES_STDLIB:
            raise ErroLexico(
                f"Identificador '{texto}' escrito sem rigor ortográfico. "
                f"Use exatamente '{_MAPA_SUGESTOES_STDLIB[chave_lower]}'.",
                linha=linha,
                coluna=coluna,
            )


def _expandir_indentacao_tabs_n3(linha_texto: str) -> str:
    """Converte tabulações iniciais em quatro espaços para uniformizar o cálculo da indentação."""
    sem_cr = linha_texto.rstrip("\r")
    i = 0
    comp = len(sem_cr)
    while i < comp and sem_cr[i] in {" ", "\t"}:
        i += 1
    return sem_cr[:i].replace("\t", "    ") + sem_cr[i:]


def _linha_vazia_ou_comentario(linha_texto: str) -> bool:
    """Indica se a linha contém apenas espaços ou começa por um comentário (`;`)."""
    s = linha_texto.lstrip(" ")
    return s == "" or s.startswith(";")


def analisar_lexico_nivel3(codigo_fonte: str) -> list[TokenN3]:
    """Analisa o código-fonte Nível 3 e devolve a lista sequencial de unidades léxicas.

    O processo percorre o código linha a linha mantendo uma pilha de níveis de
    indentação para gerar ``INDENTAR`` e ``DESINDENTAR``, captura blocos literais
    de montagem e segmenta cada linha em literais, símbolos, operadores e nomes.
    """
    linhas = codigo_fonte.splitlines()
    tokens: list[TokenN3] = []
    # A pilha começa no nível 0 (margem esquerda) e guarda a largura de cada bloco ativo.
    pilha_indentacao: list[int] = [0]

    idx_linha = 0
    total_linhas = len(linhas)

    while idx_linha < total_linhas:
        bruta = _expandir_indentacao_tabs_n3(linhas[idx_linha])
        num_linha = idx_linha + 1

        if _linha_vazia_ou_comentario(bruta):
            idx_linha += 1
            continue

        indent = len(bruta) - len(bruta.lstrip(" "))
        conteudo = bruta[indent:]

        # Atualiza a pilha de indentação: recuos maiores abrem blocos; menores fecham blocos.
        if indent > pilha_indentacao[-1]:
            pilha_indentacao.append(indent)
            tokens.append(TokenN3(TipoTokenN3.INDENTAR, "", num_linha, 1))
        elif indent < pilha_indentacao[-1]:
            while pilha_indentacao and indent < pilha_indentacao[-1]:
                pilha_indentacao.pop()
                tokens.append(TokenN3(TipoTokenN3.DESINDENTAR, "", num_linha, 1))
            if not pilha_indentacao or pilha_indentacao[-1] != indent:
                raise ErroLexico("Indentação inconsistente.", linha=num_linha, coluna=1)

        # Blocos de montagem são capturados em bruto até 'montador_fim' sem conversão em unidades léxicas de Nível 3.
        eh_montador, arquitetura_alvo = _analisar_cabecalho_montador_n3(
            conteudo, num_linha, indent + 1
        )
        if eh_montador:
            linha_inicio = num_linha
            linhas_maquina: list[str] = []
            idx_linha += 1
            encontrou_fim = False
            while idx_linha < total_linhas:
                linha_m = linhas[idx_linha].rstrip("\r")
                if linha_m.strip() == "montador_fim":
                    encontrou_fim = True
                    idx_linha += 1
                    break
                linhas_maquina.append(linha_m)
                idx_linha += 1
            if not encontrou_fim:
                raise ErroLexico(
                    "Bloco 'montador_início' sem 'montador_fim' correspondente.",
                    linha=linha_inicio,
                    coluna=indent + 1,
                )
            tokens.append(
                TokenN3(
                    TipoTokenN3.BLOCO_MAQUINA,
                    "\n".join(linhas_maquina),
                    linha_inicio,
                    indent + 1,
                    extra=arquitetura_alvo,
                )
            )
            tokens.append(TokenN3(TipoTokenN3.NOVA_LINHA, "\n", linha_inicio, indent + 1))
            continue

        pos = 0
        comp = len(conteudo)
        tokens_inicio_linha = len(tokens)
        while pos < comp:
            ch = conteudo[pos]
            col = indent + pos + 1

            if ch in {" ", "\t"}:
                pos += 1
                continue

            # Comentários de fim de linha: ';' só é rejeitado se tentar terminar uma instrução.
            if ch == ";":
                if len(tokens) > tokens_inicio_linha and conteudo[pos + 1 :].strip(" \t") == "":
                    raise ErroLexico(
                        "Delimitador ';' estilo C não é permitido em LusoCódigo.",
                        linha=num_linha,
                        coluna=col,
                    )
                break
            if ch == "#" or (ch == "/" and pos + 1 < comp and conteudo[pos + 1] == "/"):
                marcador = "#" if ch == "#" else "//"
                raise ErroLexico(
                    f"Marcador de comentário '{marcador}' não é permitido; use ';' para comentários.",
                    linha=num_linha,
                    coluna=col,
                )

            # Operadores e delimitadores simbólicos substituídos por palavras em português são rejeitados.
            dois = conteudo[pos : pos + 2]
            _mensagens_dois = {
                "->": "Símbolo '->' não é permitido; use 'devolve'.",
                "..": "Operador '..' não é permitido; use 'de <início> até <fim>'.",
                "==": "Operador '==' não é permitido; use 'igual'.",
                "!=": "Operador '!=' não é permitido; use 'diferente'.",
                "<=": "Operador '<=' não é permitido; use 'menor_ou_igual'.",
                ">=": "Operador '>=' não é permitido; use 'maior_ou_igual'.",
                "<<": "Operador '<<' não é permitido; use 'deslocar_esquerda'.",
                ">>": "Operador '>>' não é permitido; use 'deslocar_direita'.",
            }
            if dois in _mensagens_dois:
                raise ErroLexico(_mensagens_dois[dois], linha=num_linha, coluna=col)

            if ch == ".":
                tokens.append(TokenN3(TipoTokenN3.PONTO, ".", num_linha, col))
                pos += 1
                continue

            _mensagens_um = {
                "<": "Operador '<' não é permitido; use 'menor_que'.",
                ">": "Operador '>' não é permitido; use 'maior_que'.",
                "%": "Operador '%' não é permitido; use 'resto'.",
                "&": "Operador '&' não é permitido; use 'e_bit'.",
                "|": "Operador '|' não é permitido; use 'ou_bit'.",
                "^": "Operador '^' não é permitido; use 'ou_exclusivo_bit'.",
                "~": "Operador '~' não é permitido; use 'inverter_bits'.",
            }
            if ch in _mensagens_um:
                raise ErroLexico(_mensagens_um[ch], linha=num_linha, coluna=col)

            if ch in {"+", "-", "*", "/", "="}:
                tokens.append(TokenN3(TipoTokenN3.OPERADOR, ch, num_linha, col))
                pos += 1
                continue

            simples = {
                "(": TipoTokenN3.ABRE_PARENTESE,
                ")": TipoTokenN3.FECHA_PARENTESE,
                "[": TipoTokenN3.ABRE_COLCHETE,
                "]": TipoTokenN3.FECHA_COLCHETE,
                "{": TipoTokenN3.ABRE_CHAVE,
                "}": TipoTokenN3.FECHA_CHAVE,
                ",": TipoTokenN3.VIRGULA,
                ":": TipoTokenN3.DOIS_PONTOS,
            }
            if ch in simples:
                tokens.append(TokenN3(simples[ch], ch, num_linha, col))
                pos += 1
                continue

            # Literais de texto ("...") com suporte a sequências de controlo (escape) como \n e \t.
            if ch == '"':
                pos += 1
                chars: list[str] = []
                fechou = False
                while pos < comp:
                    c = conteudo[pos]
                    if c == '"':
                        fechou = True
                        pos += 1
                        break
                    if c == "\\":
                        pos += 1
                        if pos >= comp:
                            raise ErroLexico("Sequência de escape incompleta em texto.", linha=num_linha, coluna=col)
                        escapes = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\", '"': '"'}
                        if conteudo[pos] not in escapes:
                            raise ErroLexico(
                                f"Sequência de escape desconhecida '\\{conteudo[pos]}'.",
                                linha=num_linha,
                                coluna=col,
                            )
                        chars.append(escapes[conteudo[pos]])
                        pos += 1
                    else:
                        chars.append(c)
                        pos += 1
                if not fechou:
                    raise ErroLexico("Literal de texto não terminado.", linha=num_linha, coluna=col)
                tokens.append(TokenN3(TipoTokenN3.TEXTO_LITERAL, "".join(chars), num_linha, col))
                continue

            # Literais de caractere único ('a' ou '\n').
            if ch == "'":
                pos += 1
                if pos >= comp:
                    raise ErroLexico("Literal de caractere não terminado.", linha=num_linha, coluna=col)
                if conteudo[pos] == "\\":
                    pos += 1
                    if pos >= comp:
                        raise ErroLexico("Sequência de escape incompleta.", linha=num_linha, coluna=col)
                    escapes_c = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\", "'": "'"}
                    if conteudo[pos] not in escapes_c:
                        raise ErroLexico(
                            f"Sequência de escape desconhecida '\\{conteudo[pos]}'.",
                            linha=num_linha,
                            coluna=col,
                        )
                    valor_char = escapes_c[conteudo[pos]]
                    pos += 1
                else:
                    valor_char = conteudo[pos]
                    pos += 1
                if pos >= comp or conteudo[pos] != "'":
                    raise ErroLexico("Esperado \"'\" a fechar literal de caractere.", linha=num_linha, coluna=col)
                pos += 1
                tokens.append(TokenN3(TipoTokenN3.CARACTERE, valor_char, num_linha, col))
                continue

            # Literais numéricos: hexadecimais (0x), binários (0b), inteiros e decimais.
            if "0" <= ch <= "9":
                inicio = pos
                if ch == "0" and pos + 1 < comp and conteudo[pos + 1] in {"x", "X", "b", "B"}:
                    pref = conteudo[pos + 1].lower()
                    pos += 2
                    digs = "0123456789abcdefABCDEF" if pref == "x" else "01"
                    contagem_digs = 0
                    while pos < comp and (conteudo[pos] in digs or conteudo[pos] == "_"):
                        if conteudo[pos] != "_":
                            contagem_digs += 1
                        pos += 1
                    if contagem_digs == 0:
                        raise ErroLexico(
                            f"Literal numérico inválido '{conteudo[inicio:pos]}'.",
                            linha=num_linha,
                            coluna=col,
                        )
                    tokens.append(TokenN3(TipoTokenN3.INTEIRO, conteudo[inicio:pos], num_linha, col))
                    continue
                while pos < comp and ("0" <= conteudo[pos] <= "9" or conteudo[pos] == "_"):
                    pos += 1
                eh_decimal = False
                # Garante que '1..10' aciona o erro explícito do operador legado '..' em vez de ser lido como número decimal.
                if (
                    pos + 1 < comp
                    and conteudo[pos] == "."
                    and conteudo[pos + 1] != "."
                    and ("0" <= conteudo[pos + 1] <= "9")
                ):
                    eh_decimal = True
                    pos += 1
                    while pos < comp and ("0" <= conteudo[pos] <= "9" or conteudo[pos] == "_"):
                        pos += 1
                if pos < comp and conteudo[pos] in {"e", "E"}:
                    exp_pos = pos + 1
                    if exp_pos < comp and conteudo[exp_pos] in {"+", "-"}:
                        exp_pos += 1
                    if exp_pos < comp and "0" <= conteudo[exp_pos] <= "9":
                        eh_decimal = True
                        pos = exp_pos
                        while pos < comp and ("0" <= conteudo[pos] <= "9" or conteudo[pos] == "_"):
                            pos += 1
                if eh_decimal:
                    tokens.append(TokenN3(TipoTokenN3.DECIMAL, conteudo[inicio:pos], num_linha, col))
                else:
                    tokens.append(TokenN3(TipoTokenN3.INTEIRO, conteudo[inicio:pos], num_linha, col))
                continue

            # Identificadores e palavras reservadas da linguagem.
            if _eh_inicio_id(ch):
                inicio = pos
                while pos < comp and _eh_cont_id(conteudo[pos]):
                    pos += 1
                palavra = conteudo[inicio:pos]
                _validar_palavra_ou_sugerir(palavra, num_linha, col)
                tipo_tok = (
                    TipoTokenN3.PALAVRA_CHAVE if palavra in PALAVRAS_CHAVE_N3 else TipoTokenN3.IDENTIFICADOR
                )
                tokens.append(TokenN3(tipo_tok, palavra, num_linha, col))
                continue

            raise ErroLexico(f"Caractere inesperado '{ch}'.", linha=num_linha, coluna=col)

        tokens.append(TokenN3(TipoTokenN3.NOVA_LINHA, "\n", num_linha, indent + comp + 1))
        idx_linha += 1

    # No fim do ficheiro, fecha todos os blocos ainda abertos na pilha de indentação.
    while len(pilha_indentacao) > 1:
        pilha_indentacao.pop()
        tokens.append(TokenN3(TipoTokenN3.DESINDENTAR, "", total_linhas + 1, 1))

    tokens.append(TokenN3(TipoTokenN3.FIM_FICHEIRO, "", total_linhas + 1, 1))
    return tokens
