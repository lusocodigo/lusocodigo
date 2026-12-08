"""Motor ortográfico, completamento e diagnóstico para LusoCódigo (.luso)."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from nucleo.erros import ErroLusoCodigo
from nucleo.modulos import resolver_importacoes_com_mapa
from nucleo.montador import montar_codigo_fonte
from nucleo.nivel2.sintatico_n2 import analisar_nivel2
from nucleo.nivel2.verificador_n2 import verificar_tipos
from nucleo.nivel3.ast_n3 import TIPOS_BASE_N3
from nucleo.nivel3.lexico_n3 import PALAVRAS_CHAVE_N3
from nucleo.nivel3.sintatico_n3 import analisar_nivel3
from nucleo.nivel3.verificador_n3 import FUNCOES_PADRAO_N3, verificar_tipos_nivel3
from nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo

_DIR_RAIZ_PADRAO = Path(__file__).resolve().parent.parent
_PADRAO_IDENTIFICADOR = re.compile(
    r"[A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç_][A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç0-9_]*"
)
_PALAVRAS_INGLESAS_PROIBIDAS: frozenset[str] = frozenset(
    {
        "if",
        "else",
        "while",
        "for",
        "return",
        "def",
        "class",
        "struct",
        "void",
        "mov",
        "add",
        "push",
        "pop",
        "jmp",
    }
)

_DESCRICOES_PALAVRAS: dict[str, str] = {
    "FUNÇÃO": "Declara uma função tipada.",
    "EXTERNO": "Declara uma função externa resolvida na ligação (FFI).",
    "FRACO": "Marca um campo de estrutura como referência fraca sem retenção ARC.",
    "ESTRUTURA": "Declara um tipo estruturado composto por campos.",
    "DEVOLVER": "Retorna da função atual com ou sem valor.",
    "SE": "Bloco condicional.",
    "SE_NÃO_SE": "Ramo condicional intermédio após SE.",
    "SE_NÃO": "Ramo alternativo de uma condição SE.",
    "ENQUANTO": "Ciclo condicional.",
    "PARA_CADA": "Ciclo por intervalo (inicio..fim) ou coleção (LISTA/TEXTO).",
    "QUEBRAR": "Interrompe imediatamente o ciclo atual.",
    "CONTINUAR": "Avança imediatamente para a próxima iteração do ciclo.",
    "EM": "Associa a variável ao intervalo ou coleção em PARA_CADA.",
    "E": "Conjunção lógica com curto-circuito.",
    "OU": "Disjunção lógica com curto-circuito.",
    "NÃO": "Negação lógica.",
    "IMPORTAR": "Importa funções e estruturas de outro ficheiro .luso.",
    "ALOCAR_MEMÓRIA": "Aloca um bloco de memória em bytes e devolve PONTEIRO.",
    "LIBERTAR_MEMÓRIA": "Liberta um bloco previamente alocado.",
    "MONTADOR_INÍCIO": "Inicia um bloco embutido de Assembly Nível 1 (aceita alvo opcional).",
    "MONTADOR_FIM": "Termina o bloco embutido de Assembly Nível 1.",
    "INTEIRO_8": "Inteiro com sinal de 8 bits.",
    "INTEIRO_16": "Inteiro com sinal de 16 bits.",
    "INTEIRO_32": "Inteiro com sinal de 32 bits.",
    "INTEIRO_64": "Inteiro com sinal de 64 bits.",
    "DECIMAL": "Número em vírgula flutuante.",
    "PONTEIRO": "Endereço de memória.",
    "CARACTERE": "Código de caractere (8 bits).",
    "BOOLEANO": "Tipo lógico booleano (VERDADEIRO ou FALSO).",
    "VERDADEIRO": "Literal booleano verdadeiro (1).",
    "FALSO": "Literal booleano falso (0).",
    "VAZIO": "Ausência de valor de retorno.",
    "TEXTO": "Cadeia de caracteres UTF-8 gerida por ARC.",
    "LISTA": "Lista dinâmica de inteiros gerida por ARC.",
    "DICIONÁRIO": "Mapa associativo dinâmico gerido por ARC.",
}

_DESCRICOES_STDLIB: dict[str, str] = {
    "comprimento": "Devolve o número de elementos/caracteres de TEXTO, LISTA ou DICIONÁRIO.",
    "comprimento_bytes": "Devolve o número de bytes UTF-8 de um TEXTO.",
    "adicionar": "Adiciona um elemento inteiro no fim da LISTA.",
    "remover_ultimo": "Remove e devolve o último elemento da LISTA.",
    "somar_lista": "Soma todos os elementos inteiros de uma LISTA.",
    "contém_chave": "Verifica (1 ou 0) se a chave existe no DICIONÁRIO.",
    "caractere_em": "Obtém o caractere na posição indicada do TEXTO.",
    "concatenar": "Concatena dois valores TEXTO e devolve um novo TEXTO.",
    "textos_iguais": "Compara dois valores TEXTO (1 se iguais, 0 caso contrário).",
    "contagem_referencias": "Devolve a contagem de referências ARC atual do objeto.",
    "máximo": "Devolve o maior de dois inteiros.",
    "mínimo": "Devolve o menor de dois inteiros.",
    "valor_absoluto": "Devolve o valor absoluto de um inteiro.",
    "escrever": "Escreve um valor TEXTO na saída padrão (stdout).",
    "escrever_linha": "Escreve um valor TEXTO seguido de quebra de linha na saída padrão.",
    "ler_linha": "Lê uma linha de texto da entrada padrão (stdin) e devolve TEXTO.",
    "inteiro_para_texto": "Converte um inteiro de 64 bits para TEXTO decimal.",
    "decimal_para_texto": "Converte um valor DECIMAL para TEXTO.",
    "para_decimal": "Converte um inteiro de 64 bits para DECIMAL (vírgula flutuante IEEE-754).",
    "para_inteiro": "Converte um valor DECIMAL para INTEIRO_64 (com truncatura).",
}


def remover_diacriticos(texto: str) -> str:
    """Remove acentos e cedilhas mantendo as letras base."""
    normalizado = unicodedata.normalize("NFD", texto)
    return "".join(ch for ch in normalizado if unicodedata.category(ch) != "Mn")


@dataclass(frozen=True)
class EntradaVocabulario:
    """Entrada oficial do vocabulário da linguagem LusoCódigo."""

    termo: str
    categoria: str
    descricao: str


@dataclass(frozen=True)
class DiagnosticoLuso:
    """Diagnóstico estruturado (posições 0-based compatíveis com LSP)."""

    linha: int
    col_inicio: int
    col_fim: int
    mensagem: str
    severidade: int = 1
    codigo: str = "erro"
    sugestao: str | None = None
    texto_original: str | None = None


def _remover_comentarios_para_detecao(codigo_fonte: str) -> str:
    """Remove comentários fora de strings para evitar falsos positivos na deteção de nível."""
    linhas_limpas: list[str] = []
    for linha in codigo_fonte.splitlines():
        ignorados = _intervalos_ignorados_na_linha(linha)
        corte = len(linha)
        for ini, fim in ignorados:
            if fim == len(linha) and linha[ini : ini + 1] in {";", "#"} or linha[ini : ini + 2] == "//":
                corte = min(corte, ini)
        linhas_limpas.append(linha[:corte])
    return "\n".join(linhas_limpas)


def detetar_nivel_codigo(codigo_fonte: str) -> int:
    """Infere o nível da linguagem (1, 2 ou 3) a partir do código-fonte."""
    codigo_sem_comentarios = _remover_comentarios_para_detecao(codigo_fonte)
    m_nivel = re.search(
        r"^\s*\.n[íi]vel\s+[\"']?(0\.1|0\.2|0\.3|1|2|3)[\"']?(?:\s|$)",
        codigo_sem_comentarios,
        flags=re.MULTILINE,
    )
    if m_nivel:
        val_nivel = m_nivel.group(1)
        if val_nivel in {"0.1", "0.2", "0.3", "1"}:
            return 1
        return int(val_nivel)

    marcadores_n3_tipos = (
        "ESTRUTURA",
        "TEXTO",
        "LISTA",
        "DICIONÁRIO",
        "DICIONARIO",
    )
    for marcador in marcadores_n3_tipos:
        if re.search(rf"\b{re.escape(marcador)}\b", codigo_sem_comentarios):
            return 3
    marcadores_n3_chamadas = (
        "comprimento",
        "comprimento_bytes",
        "adicionar",
        "remover_último",
        "remover_ultimo",
        "somar_lista",
        "contém_chave",
        "contem_chave",
        "caractere_em",
        "concatenar",
        "textos_iguais",
        "contagem_referências",
        "contagem_referencias",
        "máximo",
        "maximo",
        "mínimo",
        "minimo",
        "valor_absoluto",
        "escrever",
        "escrever_linha",
        "ler_linha",
        "inteiro_para_texto",
        "decimal_para_texto",
        "para_decimal",
        "para_inteiro",
    )
    for marcador in marcadores_n3_chamadas:
        if re.search(rf"\b{re.escape(marcador)}\s*\(", codigo_sem_comentarios):
            return 3
    codigo_sem_cabecalho_asm = re.sub(
        r'MONTADOR_IN[ÍI]CIO\s*\(\s*"[^"]*"\s*\)\s*:?|^\s*IMPORTAR\s+"[^"]*"|^\s*BYTES\b.*$|^\s*\.(?:arquitetura|modelo|n[íi]vel|glob(?:al|l))\b.*$',
        "",
        codigo_sem_comentarios,
        flags=re.MULTILINE,
    )
    if '"' in codigo_sem_cabecalho_asm or "{" in codigo_sem_cabecalho_asm:
        return 3
    if re.search(r"\bFUN(?:ÇÃO|CAO)\b", codigo_sem_comentarios):
        return 2
    return 1


def _intervalos_ignorados_na_linha(linha_texto: str) -> list[tuple[int, int]]:
    """Devolve intervalos [inicio, fim) correspondentes a strings e comentários."""
    intervalos: list[tuple[int, int]] = []
    pos = 0
    comp = len(linha_texto)
    while pos < comp:
        ch = linha_texto[pos]
        if ch in {";", "#"} or (ch == "/" and pos + 1 < comp and linha_texto[pos + 1] == "/"):
            intervalos.append((pos, comp))
            break
        if ch in {'"', "'"}:
            delim = ch
            inicio = pos
            pos += 1
            while pos < comp:
                if linha_texto[pos] == "\\":
                    pos += 2
                    continue
                if linha_texto[pos] == delim:
                    pos += 1
                    break
                pos += 1
            intervalos.append((inicio, pos))
            continue
        pos += 1
    return intervalos


def _esta_em_intervalos(inicio: int, fim: int, intervalos: list[tuple[int, int]]) -> bool:
    return any(i <= inicio and fim <= f for i, f in intervalos)


class VocabularioLusoCodigo:
    """Dicionário ortográfico dinâmico alimentado pelas tabelas externas e pela linguagem."""

    def __init__(self, diretorio_tabelas: Path | None = None) -> None:
        self.diretorio_tabelas = diretorio_tabelas or (_DIR_RAIZ_PADRAO / "tabelas_arquitetura")
        self.tabelas: dict[str, TabelaArquitetura] = {}
        self.entradas: dict[str, EntradaVocabulario] = {}
        self._indice_sem_acento: dict[str, str] = {}
        self._carregar()

    def _registar(self, termo: str, categoria: str, descricao: str) -> None:
        if termo not in self.entradas:
            self.entradas[termo] = EntradaVocabulario(termo=termo, categoria=categoria, descricao=descricao)
        chave_norm = remover_diacriticos(termo).casefold()
        if chave_norm not in self._indice_sem_acento:
            self._indice_sem_acento[chave_norm] = termo

    def _carregar(self) -> None:
        for palavra in sorted(PALAVRAS_CHAVE_N3):
            categoria = "tipo" if palavra in TIPOS_BASE_N3 else "palavra_chave"
            self._registar(palavra, categoria, _DESCRICOES_PALAVRAS.get(palavra, "Palavra reservada LusoCódigo."))

        for fn in sorted(FUNCOES_PADRAO_N3):
            self._registar(fn, "funcao_padrao", _DESCRICOES_STDLIB.get(fn, "Função da biblioteca padrão."))

        if self.diretorio_tabelas.is_dir():
            for caminho in sorted(self.diretorio_tabelas.glob("*.json")):
                if caminho.name == "esquema_tabela.json":
                    continue
                tabela = carregar_tabela_arquivo(caminho)
                self.tabelas[tabela.metadados.identificador] = tabela
                for mnem, def_inst in tabela.instrucoes.items():
                    self._registar(mnem, "instrucao", def_inst.descricao)
                for reg_univ, alvo in tabela.registos_universais.items():
                    desc = f"Registo universal (mapeado para {alvo or 'não disponível'} em {tabela.metadados.identificador})."
                    self._registar(reg_univ, "registo", desc)
                for reg_esp, def_reg in tabela.registos_especificos.items():
                    desc = def_reg.descricao or f"Registo específico de {tabela.metadados.identificador}."
                    self._registar(reg_esp, "registo", desc)

            for caminho_mod in sorted(self.diretorio_tabelas.glob("*/*.json")):
                try:
                    dados_mod = json.loads(caminho_mod.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if not isinstance(dados_mod, dict):
                    continue
                ext_info = dados_mod.get("extensao")
                arq_mod = (
                    str(ext_info.get("arquitetura_alvo"))
                    if isinstance(ext_info, dict) and ext_info.get("arquitetura_alvo")
                    else caminho_mod.parent.name
                )
                insts_mod = dados_mod.get("instrucoes")
                if isinstance(insts_mod, dict):
                    for mnem, info_inst in insts_mod.items():
                        desc_inst = (
                            str(info_inst.get("descricao", ""))
                            if isinstance(info_inst, dict)
                            else ""
                        ) or f"Instrução de extensão ({arq_mod})."
                        self._registar(str(mnem), "instrucao", desc_inst)
                regs_mod = dados_mod.get("registos")
                if isinstance(regs_mod, dict):
                    univs_mod = regs_mod.get("universais")
                    if isinstance(univs_mod, dict):
                        for reg_univ, alvo in univs_mod.items():
                            desc_u = f"Registo universal (mapeado para {alvo or 'não disponível'} em {arq_mod})."
                            self._registar(str(reg_univ), "registo", desc_u)
                    esps_mod = regs_mod.get("especificos")
                    if isinstance(esps_mod, dict):
                        for reg_esp, info_reg in esps_mod.items():
                            desc_r = (
                                str(info_reg.get("descricao", ""))
                                if isinstance(info_reg, dict) and info_reg.get("descricao")
                                else f"Registo específico de {arq_mod}."
                            )
                            self._registar(str(reg_esp), "registo", desc_r)

    def obter_entrada(self, termo: str) -> EntradaVocabulario | None:
        """Devolve a entrada exata do vocabulário ou None."""
        return self.entradas.get(termo)

    def corrigir_palavra(self, palavra: str, nivel: int | None = None) -> str | None:
        """Devolve a grafia oficial com acentuação se a palavra corresponder sem diacríticos."""
        if palavra in self.entradas:
            return None
        chave_norm = remover_diacriticos(palavra).casefold()
        oficial = self._indice_sem_acento.get(chave_norm)
        if oficial is None or oficial == palavra:
            return None
        entrada = self.entradas[oficial]
        if entrada.categoria == "funcao_padrao":
            if nivel is not None and nivel != 3:
                return None
            return oficial if palavra == palavra.lower() else None
        if palavra == palavra.upper():
            return oficial
        return None

    def completar_prefixo(self, prefixo: str) -> list[EntradaVocabulario]:
        """Devolve sugestões oficiais cujo prefixo coincide ignorando acentos e caixa."""
        pref_norm = remover_diacriticos(prefixo).casefold()
        if not pref_norm:
            return sorted(self.entradas.values(), key=lambda e: e.termo)
        correspondencias = [
            entrada
            for entrada in self.entradas.values()
            if remover_diacriticos(entrada.termo).casefold().startswith(pref_norm)
        ]
        return sorted(correspondencias, key=lambda e: e.termo)

    def encontrar_erros_acentuacao(
        self,
        codigo_fonte: str,
        nivel: int | None = None,
    ) -> list[DiagnosticoLuso]:
        """Deteta palavras reservadas, instruções, registos ou stdlib sem acentuação exata."""
        nivel_efetivo = detetar_nivel_codigo(codigo_fonte) if nivel is None else nivel
        diagnosticos: list[DiagnosticoLuso] = []
        for idx_linha, linha in enumerate(codigo_fonte.splitlines()):
            if re.fullmatch(
                r'MONTADOR_INÍCIO(?:\s*\(\s*"[^"]*"\s*\))?\s*:?|MONTADOR_FIM',
                linha.strip(),
            ):
                continue
            ignorados = _intervalos_ignorados_na_linha(linha)
            m_dir_nivel = re.match(r"^\s*(\.nivel)\b", linha)
            if m_dir_nivel:
                ini_d, fim_d = m_dir_nivel.span(1)
                if not _esta_em_intervalos(ini_d, fim_d, ignorados):
                    diagnosticos.append(
                        DiagnosticoLuso(
                            linha=idx_linha,
                            col_inicio=ini_d,
                            col_fim=fim_d,
                            mensagem=(
                                "Ortografia sem acentuação exata: '.nivel'. "
                                "Deve escrever '.nível'."
                            ),
                            severidade=1,
                            codigo="acentuacao",
                            sugestao=".nível",
                            texto_original=".nivel",
                        )
                    )
            for match in _PADRAO_IDENTIFICADOR.finditer(linha):
                ini, fim = match.span()
                if _esta_em_intervalos(ini, fim, ignorados):
                    continue
                palavra = match.group(0)
                sugestao = self.corrigir_palavra(palavra, nivel=nivel_efetivo)
                if sugestao is not None:
                    diagnosticos.append(
                        DiagnosticoLuso(
                            linha=idx_linha,
                            col_inicio=ini,
                            col_fim=fim,
                            mensagem=(
                                f"Ortografia sem acentuação exata: '{palavra}'. "
                                f"Deve escrever '{sugestao}'."
                            ),
                            severidade=1,
                            codigo="acentuacao",
                            sugestao=sugestao,
                            texto_original=palavra,
                        )
                    )
        return diagnosticos

    def corrigir_texto_completo(self, codigo_fonte: str) -> str:
        """Substitui todas as ocorrências sem acentuação pela forma oficial."""
        erros = self.encontrar_erros_acentuacao(codigo_fonte)
        if not erros:
            return codigo_fonte

        por_linha: dict[int, list[DiagnosticoLuso]] = {}
        for erro in erros:
            por_linha.setdefault(erro.linha, []).append(erro)

        linhas = codigo_fonte.splitlines(keepends=True)
        for idx_linha, lista_erros in por_linha.items():
            linha = linhas[idx_linha]
            for erro in sorted(lista_erros, key=lambda d: d.col_inicio, reverse=True):
                if erro.sugestao is not None:
                    linha = linha[: erro.col_inicio] + erro.sugestao + linha[erro.col_fim :]
            linhas[idx_linha] = linha
        return "".join(linhas)

    def _encontrar_estrangeirismos_e_delimitadores(self, codigo_fonte: str) -> list[DiagnosticoLuso]:
        """Deteta palavras reservadas inglesas no início de instruções e ';' isolado no fim."""
        diagnosticos: list[DiagnosticoLuso] = []
        for idx_linha, linha in enumerate(codigo_fonte.splitlines()):
            pos = 0
            comp = len(linha)
            fim_codigo = comp
            while pos < comp:
                ch = linha[pos]
                if ch in {'"', "'"}:
                    delim = ch
                    pos += 1
                    while pos < comp:
                        if linha[pos] == "\\":
                            pos += 2
                            continue
                        if linha[pos] == delim:
                            pos += 1
                            break
                        pos += 1
                    continue
                if ch == ";":
                    if linha[:pos].strip() and not linha[pos + 1 :].strip():
                        diagnosticos.append(
                            DiagnosticoLuso(
                                linha=idx_linha,
                                col_inicio=pos,
                                col_fim=pos + 1,
                                mensagem=(
                                    "Delimitador ';' inválido no fim da instrução "
                                    "(em LusoCódigo ';' inicia comentário)."
                                ),
                                severidade=1,
                                codigo="delimitador_invalido",
                            )
                        )
                    fim_codigo = pos
                    break
                if ch == "#" or (ch == "/" and pos + 1 < comp and linha[pos + 1] == "/"):
                    fim_codigo = pos
                    break
                pos += 1

            trecho = linha[:fim_codigo]
            m_ini = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\b", trecho)
            if not m_ini:
                continue
            palavra = m_ini.group(1)
            if palavra.casefold() in _PALAVRAS_INGLESAS_PROIBIDAS:
                diagnosticos.append(
                    DiagnosticoLuso(
                        linha=idx_linha,
                        col_inicio=m_ini.start(1),
                        col_fim=m_ini.end(1),
                        mensagem=(
                            f"Palavra reservada inglesa '{palavra}' não suportada em LusoCódigo; "
                            "utilize a palavra-chave oficial em português."
                        ),
                        severidade=1,
                        codigo="estrangeirismo",
                    )
                )
            else:
                m_apos = re.match(r"^\s*:\s*([A-Za-z_][A-Za-z0-9_]*)\b", trecho[m_ini.end() :])
                if m_apos and m_apos.group(1).casefold() in _PALAVRAS_INGLESAS_PROIBIDAS:
                    p2 = m_apos.group(1)
                    diagnosticos.append(
                        DiagnosticoLuso(
                            linha=idx_linha,
                            col_inicio=m_ini.end() + m_apos.start(1),
                            col_fim=m_ini.end() + m_apos.end(1),
                            mensagem=(
                                f"Palavra reservada inglesa '{p2}' não suportada em LusoCódigo; "
                                "utilize a instrução oficial em português."
                            ),
                            severidade=1,
                            codigo="estrangeirismo",
                        )
                    )
        return diagnosticos

    def analisar_documento(
        self,
        codigo_fonte: str,
        nivel: str = "auto",
        identificador_alvo: str = "x86_64",
        diretorio_base: Path | None = None,
    ) -> list[DiagnosticoLuso]:
        """Executa diagnóstico ortográfico e validação sintática/semântica completa."""
        nivel_str = str(nivel).strip()
        if nivel_str == "auto":
            nivel_resolvido = detetar_nivel_codigo(codigo_fonte)
        elif nivel_str in {"0.1", "0.2", "0.3"}:
            nivel_resolvido = 1
        else:
            nivel_resolvido = int(nivel_str)

        diagnosticos = self.encontrar_erros_acentuacao(codigo_fonte, nivel=nivel_resolvido)
        diagnosticos.extend(self._encontrar_estrangeirismos_e_delimitadores(codigo_fonte))
        linhas_com_diagnostico = {d.linha for d in diagnosticos}

        tabela = self.tabelas.get(identificador_alvo)
        if tabela is None and self.tabelas:
            tabela = next(iter(self.tabelas.values()))

        deslocamento_linhas = 0
        try:
            if nivel_resolvido == 1:
                if tabela is not None:
                    montar_codigo_fonte(codigo_fonte, tabela)
            elif nivel_resolvido == 2:
                codigo_res, deslocamento_linhas = resolver_importacoes_com_mapa(
                    codigo_fonte, diretorio_base=diretorio_base
                )
                prog2 = analisar_nivel2(codigo_res)
                verificar_tipos(prog2)
            elif nivel_resolvido == 3:
                codigo_res, deslocamento_linhas = resolver_importacoes_com_mapa(
                    codigo_fonte, diretorio_base=diretorio_base
                )
                prog3 = analisar_nivel3(codigo_res)
                verificar_tipos_nivel3(prog3)
        except ErroLusoCodigo as erro:
            linha_1 = getattr(erro, "linha", None)
            coluna_1 = getattr(erro, "coluna", None)
            if isinstance(linha_1, int) and linha_1 > 0:
                linha_ajustada = max(1, linha_1 - deslocamento_linhas)
                linha_0 = linha_ajustada - 1
            else:
                linha_0 = 0
            col_0 = max(0, (coluna_1 - 1)) if isinstance(coluna_1, int) and coluna_1 > 0 else 0
            if linha_0 not in linhas_com_diagnostico:
                diagnosticos.append(
                    DiagnosticoLuso(
                        linha=linha_0,
                        col_inicio=col_0,
                        col_fim=col_0 + 1,
                        mensagem=str(erro),
                        severidade=1,
                        codigo="compilador",
                    )
                )
        return diagnosticos
