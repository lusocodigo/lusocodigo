"""Motor ortográfico, de completamento automático e de diagnóstico para LusoCódigo (`.luso`).

Para quem está a começar, este módulo funciona como um revisor e dicionário vivo da
linguagem:
- carrega todas as palavras reservadas, tipos de dados, diretivas de montagem, funções da
  biblioteca padrão e instruções/registos das tabelas em `tabelas_arquitetura/`;
- normaliza acentos e cedilhas apenas para comparação, conseguindo assim sugerir a grafia
  oficial correta quando alguém escreve sem acentos ou usa termos antigos;
- deteta o nível da linguagem do código-fonte (`0.1`, `0.2`, `0.3`, `0.4`, `1`, `2` ou `3`)
  ignorando comentários e cadeias de texto;
- executa a análise léxica, sintática, de tipos e — nos níveis `0.1` e `0.2` — a verificação
  de descodificação contra o Nível `0.3` do modelo de processador ativo, devolvendo diagnósticos
  estruturados prontos para a linha de comandos e para o servidor de editor.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from lusocodigo.nucleo.desmontador import DesmontadorBinario
from lusocodigo.nucleo.erros import ErroCodificacao, ErroLusoCodigo
from lusocodigo.nucleo.modulos import resolver_importacoes_com_mapa
from lusocodigo.nucleo.montador import (
    DiretivasCabecalho,
    PerfilCPUResolvido,
    extrair_diretivas_cabecalho,
    montar_codigo_fonte,
)
from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
from lusocodigo.nucleo.nivel2.verificador_n2 import verificar_tipos
from lusocodigo.nucleo.nivel3.arvore_n3 import TIPOS_BASE_N3
from lusocodigo.nucleo.nivel3.lexico_n3 import PALAVRAS_CHAVE_N3
from lusocodigo.nucleo.nivel3.sintatico_n3 import analisar_nivel3
from lusocodigo.nucleo.nivel3.verificador_n3 import FUNCOES_PADRAO_N3, verificar_tipos_nivel3
from lusocodigo.nucleo.recursos import obter_diretorio_tabelas
from lusocodigo.nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo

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
    "função": "Declara uma função tipada.",
    "externo": "Declara uma função externa resolvida na ligação.",
    "fraco": "Marca um campo de estrutura como referência fraca sem retenção automática.",
    "estrutura": "Declara um tipo estruturado composto por campos.",
    "devolver": "Retorna da função atual com ou sem valor.",
    "devolve": "Indica o tipo de retorno na declaração de uma função.",
    "se": "Bloco condicional.",
    "se_não_se": "Ramo condicional intermédio após se.",
    "se_não": "Ramo alternativo de uma condição se.",
    "enquanto": "Ciclo condicional.",
    "para_cada": "Ciclo por intervalo (de início até fim) ou coleção (em lista/texto).",
    "de": "Inicia o limite inferior de um intervalo em para_cada.",
    "até": "Indica o limite superior de um intervalo em para_cada.",
    "quebrar": "Interrompe imediatamente o ciclo atual.",
    "continuar": "Avança imediatamente para a próxima iteração do ciclo.",
    "em": "Associa a variável à coleção em para_cada.",
    "e": "Conjunção lógica com curto-circuito.",
    "ou": "Disjunção lógica com curto-circuito.",
    "não": "Negação lógica.",
    "igual": "Operador de comparação de igualdade.",
    "diferente": "Operador de comparação de desigualdade.",
    "menor_que": "Operador de comparação menor que.",
    "maior_que": "Operador de comparação maior que.",
    "menor_ou_igual": "Operador de comparação menor ou igual.",
    "maior_ou_igual": "Operador de comparação maior ou igual.",
    "resto": "Operador de resto da divisão inteira.",
    "e_bit": "Operador bit a bit E.",
    "ou_bit": "Operador bit a bit OU inclusivo.",
    "ou_exclusivo_bit": "Operador bit a bit OU exclusivo.",
    "inverter_bits": "Operador unário de inversão de dígitos binários.",
    "deslocar_esquerda": "Operador de deslocamento de dígitos binários para a esquerda.",
    "deslocar_direita": "Operador de deslocamento de dígitos binários para a direita.",
    "importar": "Importa funções e estruturas de outro ficheiro .luso.",
    "como": "Define um pseudónimo de módulo numa diretiva importar.",
    "alocar_memória": "Aloca um bloco de memória em octetos e devolve ponteiro.",
    "libertar_memória": "Liberta um bloco previamente alocado.",
    "montagem": "Inicia um bloco de código de montagem literal.",
    "fim": "Termina um bloco montagem.",
    "montador_início": "Inicia um bloco embutido de Linguagem de Montagem Nível 1 (aceita arquitetura opcional).",
    "montador_fim": "Termina o bloco embutido de Linguagem de Montagem Nível 1.",
    "inteiro_8": "Inteiro com sinal de 8 dígitos binários.",
    "inteiro_16": "Inteiro com sinal de 16 dígitos binários.",
    "inteiro_32": "Inteiro com sinal de 32 dígitos binários.",
    "inteiro_64": "Inteiro com sinal de 64 dígitos binários.",
    "decimal": "Número em vírgula flutuante.",
    "ponteiro": "Endereço de memória.",
    "caractere": "Código de caractere (8 dígitos binários).",
    "booleano": "Tipo lógico booleano (verdadeiro ou falso).",
    "verdadeiro": "Literal booleano verdadeiro (1).",
    "falso": "Literal booleano falso (0).",
    "vazio": "Ausência de valor de retorno.",
    "texto": "Cadeia de caracteres em codificação universal de texto gerida por contagem de referências.",
    "lista": "Lista dinâmica de inteiros gerida por contagem de referências.",
    "dicionário": "Mapa associativo dinâmico gerido por contagem de referências.",
}

_TIPOS_OFICIAIS_N3: frozenset[str] = frozenset(
    {
        "inteiro_8",
        "inteiro_16",
        "inteiro_32",
        "inteiro_64",
        "decimal",
        "ponteiro",
        "caractere",
        "booleano",
        "vazio",
        "texto",
        "lista",
        "dicionário",
    }
    | {t.lower() for t in TIPOS_BASE_N3}
)

_DESCRICOES_DIRETIVAS_MONTAGEM: dict[str, str] = {
    "origem": "Define ou avança o endereço base de montagem.",
    "octetos": "Emite literais de octetos (8 dígitos binários) ou cadeias em codificação universal de texto.",
    "palavras": "Emite literais de palavras de 16 dígitos binários em dados.",
}

_DESCRICOES_STDLIB: dict[str, str] = {
    "comprimento": "Devolve o número de elementos/caracteres de texto, lista ou dicionário.",
    "comprimento_octetos": "Devolve o número de octetos em codificação universal de um texto.",
    "adicionar": "Adiciona um elemento inteiro no fim da lista.",
    "remover_último": "Remove e devolve o último elemento da lista.",
    "somar_lista": "Soma todos os elementos inteiros de uma lista.",
    "contém_chave": "Verifica (1 ou 0) se a chave existe no dicionário.",
    "caractere_em": "Obtém o caractere na posição indicada do texto.",
    "concatenar": "Concatena dois valores texto e devolve um novo texto.",
    "textos_iguais": "Compara dois valores texto (1 se iguais, 0 caso contrário).",
    "contagem_referências": "Devolve a contagem de referências atual do objeto.",
    "máximo": "Devolve o maior de dois inteiros.",
    "mínimo": "Devolve o menor de dois inteiros.",
    "valor_absoluto": "Devolve o valor absoluto de um inteiro.",
    "escrever": "Escreve um valor texto na saída padrão.",
    "escrever_linha": "Escreve um valor texto seguido de quebra de linha na saída padrão.",
    "ler_linha": "Lê uma linha de texto da entrada padrão e devolve texto.",
    "inteiro_para_texto": "Converte um inteiro de 64 dígitos binários para texto decimal.",
    "decimal_para_texto": "Converte um valor decimal para texto.",
    "para_decimal": "Converte um inteiro de 64 dígitos binários para decimal (vírgula flutuante de precisão dupla).",
    "para_inteiro": "Converte um valor decimal para inteiro_64 (com truncatura).",
    "é_par": "Verifica se um inteiro é par (verdadeiro ou falso).",
    "sistema_criar_janela": "Chamada ao sistema: cria uma janela gráfica 2D nativa e devolve o respetivo ponteiro.",
    "sistema_janela_ativa": "Chamada ao sistema: processa eventos da janela gráfica 2D e indica se continua aberta.",
    "sistema_limpar_janela": "Chamada ao sistema: preenche toda a memória de píxeis da janela 2D com uma cor RGB.",
    "sistema_desenhar_retângulo": "Chamada ao sistema: desenha um retângulo preenchido na janela gráfica 2D.",
    "sistema_mostrar_janela": "Chamada ao sistema: apresenta no ecrã a memória de píxeis atual da janela gráfica 2D.",
    "sistema_tecla_premida": "Chamada ao sistema: indica se a tecla correspondente ao código virtual indicado está premida.",
    "sistema_esperar_milissegundos": "Chamada ao sistema: suspende a execução durante o número de milissegundos indicado.",
    "sistema_tocar_som": "Chamada ao sistema: emite um tom sonoro na frequência (Hz) e duração (ms) indicadas.",
    "sistema_guardar_valor": "Chamada ao sistema: guarda um valor inteiro associado a uma chave numérica na sessão local.",
    "sistema_ler_valor": "Chamada ao sistema: lê um valor inteiro guardado na sessão local, devolvendo o valor padrão se não existir.",
}

_CORRECOES_VOCABULARIO: dict[str, str] = {
    "sistema_desenhar_retangulo": "sistema_desenhar_retângulo",
    "bytes": "octetos",
    "comprimento_bytes": "comprimento_octetos",
    "eh_par": "é_par",
    "e_par": "é_par",
    "carregar_flash": "carregar_memória_permanente",
    "cifrar_aes_128": "cifrar_bloco_128",
    "cifrar_aes_ultimo_128": "cifrar_último_bloco_128",
    "decifrar_aes_128": "decifrar_bloco_128",
    "decifrar_aes_ultimo_128": "decifrar_último_bloco_128",
    "inverter_colunas_aes_128": "inverter_colunas_bloco_128",
    "carregar_byte_sem_sinal": "carregar_octeto_sem_sinal",
    "guardar_byte": "guardar_octeto",
    "ler_porta_es": "ler_porta_entrada_saída",
    "escrever_porta_es": "escrever_porta_entrada_saída",
    "mover_mmx": "mover_multimédia_64",
    "somar_mmx_32": "somar_multimédia_32",
    "subtrair_mmx_32": "subtrair_multimédia_32",
    "ou_exclusivo_mmx": "ou_exclusivo_multimédia_64",
    "esvaziar_mmx": "esvaziar_multimédia",
    "mover_neon_128": "mover_vetor_avançado_128",
    "somar_neon_128_32": "somar_vetor_avançado_128_32",
    "subtrair_neon_128_32": "subtrair_vetor_avançado_128_32",
    "ou_exclusivo_neon_128": "ou_exclusivo_vetor_avançado_128",
}

_DIRETIVAS_OFICIAIS_PONTO: dict[str, str] = {
    "nivel": ".nível",
    "arquitetura": ".arquitetura",
    "modelo": ".modelo",
    "global": ".global",
    "globl": ".global",
}


def remover_diacriticos(texto: str) -> str:
    """Remove acentos e cedilhas mantendo apenas as letras base para comparação ortográfica."""
    normalizado = unicodedata.normalize("NFD", texto)
    return "".join(ch for ch in normalizado if unicodedata.category(ch) != "Mn")


@dataclass(frozen=True)
class EntradaVocabulario:
    """Representa uma entrada oficial registada no vocabulário da linguagem LusoCódigo."""

    termo: str
    categoria: str
    descricao: str


@dataclass(frozen=True)
class DiagnosticoLuso:
    """Diagnóstico estruturado com posições indexadas a partir de zero compatíveis com o servidor de editor."""

    linha: int
    col_inicio: int
    col_fim: int
    mensagem: str
    severidade: int = 1
    codigo: str = "erro"
    sugestao: str | None = None
    texto_original: str | None = None


def _remover_comentarios_para_detecao(codigo_fonte: str) -> str:
    """Remove comentários fora de cadeias de texto para evitar falsos positivos ao detetar o nível."""
    linhas_limpas: list[str] = []
    for linha in codigo_fonte.splitlines():
        ignorados = _intervalos_ignorados_na_linha(linha)
        corte = len(linha)
        for ini, fim in ignorados:
            if fim == len(linha) and linha[ini : ini + 1] == ";":
                corte = min(corte, ini)
        linhas_limpas.append(linha[:corte])
    return "\n".join(linhas_limpas)


def detetar_nivel_codigo(codigo_fonte: str) -> int:
    """Infere o nível da linguagem (1, 2 ou 3) a partir das construções presentes no código-fonte."""
    codigo_sem_comentarios = _remover_comentarios_para_detecao(codigo_fonte)
    m_nivel = re.search(
        r"^\s*\.n[íi]vel\s+[\"']?(0\.1|0\.2|0\.3|0\.4|1|2|3)[\"']?(?:\s|$)",
        codigo_sem_comentarios,
        flags=re.MULTILINE,
    )
    if m_nivel:
        val_nivel = m_nivel.group(1)
        if val_nivel in {"0.1", "0.2", "0.3", "0.4", "1"}:
            return 1
        return int(val_nivel)

    marcadores_n3_tipos = (
        r"estrutura",
        r"texto",
        r"lista",
        r"dicion[áa]rio",
    )
    for marcador in marcadores_n3_tipos:
        if re.search(rf"\b{marcador}\b", codigo_sem_comentarios, flags=re.IGNORECASE):
            return 3
    marcadores_n3_chamadas = (
        "comprimento",
        "comprimento_octetos",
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
        "é_par",
        "eh_par",
        "sistema_criar_janela",
        "sistema_janela_ativa",
        "sistema_limpar_janela",
        "sistema_desenhar_retângulo",
        "sistema_desenhar_retangulo",
        "sistema_mostrar_janela",
        "sistema_tecla_premida",
        "sistema_esperar_milissegundos",
        "sistema_tocar_som",
        "sistema_guardar_valor",
        "sistema_ler_valor",
    )
    for marcador in marcadores_n3_chamadas:
        if re.search(rf"\b{re.escape(marcador)}\s*\(", codigo_sem_comentarios, flags=re.IGNORECASE):
            return 3
    codigo_sem_cabecalho_asm = re.sub(
        r'(?:montador_in[íi]cio|MONTADOR_IN[ÍI]CIO)(?:\s+[a-z0-9_]+)?\s*:?'
        r'|^\s*(?:importar|IMPORTAR)\s+"[^"]*"(?:\s+(?:como|COMO)\s+\w+)?'
        r'|^\s*(?:octetos|OCTETOS|bytes|BYTES)\b.*$'
        r'|^\s*\.(?:arquitetura|modelo|n[íi]vel|glob(?:al|l))\b.*$',
        "",
        codigo_sem_comentarios,
        flags=re.MULTILINE | re.IGNORECASE,
    )
    if '"' in codigo_sem_cabecalho_asm or "{" in codigo_sem_cabecalho_asm:
        return 3
    if re.search(r"\bfun(?:ção|cao)\b", codigo_sem_comentarios, flags=re.IGNORECASE):
        return 2
    return 1


def _intervalos_ignorados_na_linha(linha_texto: str) -> list[tuple[int, int]]:
    """Devolve intervalos `[inicio, fim)` correspondentes a cadeias de texto e comentários numa linha."""
    intervalos: list[tuple[int, int]] = []
    pos = 0
    comp = len(linha_texto)
    while pos < comp:
        ch = linha_texto[pos]
        if ch == ";":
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
    """Indica se um intervalo `[inicio, fim)` está inteiramente contido nalgum intervalo ignorado."""
    return any(i <= inicio and fim <= f for i, f in intervalos)


class VocabularioLusoCodigo:
    """Dicionário ortográfico dinâmico alimentado pelas tabelas de arquitetura e pela linguagem.

    Mantém um índice de termos oficiais e um índice auxiliar sem acentuação para detetar
    rapidamente gralhas, sinónimos antigos e palavras reservadas estrangeiras.
    """

    def __init__(self, diretorio_tabelas: Path | None = None) -> None:
        """Inicializa os índices e carrega o vocabulário base e as tabelas de arquitetura."""
        self.diretorio_tabelas = diretorio_tabelas or obter_diretorio_tabelas()
        self.tabelas: dict[str, TabelaArquitetura] = {}
        self.entradas: dict[str, EntradaVocabulario] = {}
        self._indice_sem_acento: dict[str, str] = {}
        self._aliases_registos: dict[str, str] = {}
        self._carregar()

    def _registar(self, termo: str, categoria: str, descricao: str) -> None:
        """Regista um termo oficial e a sua versão normalizada sem diacríticos."""
        if termo not in self.entradas:
            self.entradas[termo] = EntradaVocabulario(termo=termo, categoria=categoria, descricao=descricao)
        chave_norm = remover_diacriticos(termo).casefold()
        if chave_norm not in self._indice_sem_acento:
            self._indice_sem_acento[chave_norm] = termo

    def _registar_alias_registo_nativo(
        self,
        nome_oficial: str,
        nome_nativo: str | None,
        largura_bits: int | None,
    ) -> None:
        """Regista um sinónimo alternativo (por exemplo, `registo_rax_64`) apontando para o registo oficial."""
        if not nome_nativo or not largura_bits:
            return
        alias = f"registo_{nome_nativo.strip().lower()}_{int(largura_bits)}"
        if alias != nome_oficial and alias not in self.entradas:
            self._aliases_registos.setdefault(alias, nome_oficial)

    def _carregar(self) -> None:
        """Carrega palavras-chave, diretivas, biblioteca padrão, tabelas base e módulos de extensão."""
        palavras_base = sorted(
            set(_DESCRICOES_PALAVRAS)
            | {p.lower() for p in PALAVRAS_CHAVE_N3}
        )
        for palavra in palavras_base:
            categoria = "tipo" if palavra in _TIPOS_OFICIAIS_N3 else "palavra_chave"
            self._registar(palavra, categoria, _DESCRICOES_PALAVRAS.get(palavra, "Palavra reservada LusoCódigo."))

        for diretiva, desc_dir in sorted(_DESCRICOES_DIRETIVAS_MONTAGEM.items()):
            self._registar(diretiva, "diretiva_montagem", desc_dir)

        funcoes_base = sorted(
            set(_DESCRICOES_STDLIB)
            | {fn.lower() for fn in FUNCOES_PADRAO_N3}
        )
        for fn in funcoes_base:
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
                    self._registar_alias_registo_nativo(
                        reg_esp,
                        def_reg.nome_nativo_referencia,
                        def_reg.largura_bits,
                    )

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
                            if isinstance(info_reg, dict):
                                self._registar_alias_registo_nativo(
                                    str(reg_esp),
                                    info_reg.get("nome_nativo_referencia"),
                                    info_reg.get("largura_bits"),
                                )

    def obter_entrada(self, termo: str) -> EntradaVocabulario | None:
        """Devolve a entrada exata do vocabulário ou nulo (`None`) se o termo não existir."""
        return self.entradas.get(termo)

    def corrigir_palavra(self, palavra: str, nivel: int | None = None) -> str | None:
        """Devolve a grafia oficial em minúsculas com acentuação para termos antigos, sem acento ou em maiúsculas."""
        if palavra in self.entradas:
            return None
        if palavra != palavra.lower() and palavra != palavra.upper():
            return None

        chave_norm = remover_diacriticos(palavra).casefold()
        if chave_norm in _CORRECOES_VOCABULARIO:
            if chave_norm == "bytes" and palavra != "BYTES" and nivel not in (None, 1):
                return None
            return _CORRECOES_VOCABULARIO[chave_norm]
        if chave_norm in self._aliases_registos:
            return self._aliases_registos[chave_norm]

        oficial = self._indice_sem_acento.get(chave_norm)
        if oficial is None or oficial == palavra:
            return None
        entrada = self.entradas[oficial]
        if entrada.categoria == "funcao_padrao" and nivel is not None and nivel != 3:
            return None
        return oficial

    def completar_prefixo(self, prefixo: str) -> list[EntradaVocabulario]:
        """Devolve sugestões oficiais cujo prefixo coincide, ignorando acentos e maiúsculas/minúsculas."""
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
        """Deteta palavras reservadas, diretivas, instruções, registos ou biblioteca padrão fora da norma oficial."""
        nivel_efetivo = detetar_nivel_codigo(codigo_fonte) if nivel is None else nivel
        diagnosticos: list[DiagnosticoLuso] = []
        for idx_linha, linha in enumerate(codigo_fonte.splitlines()):
            ignorados = _intervalos_ignorados_na_linha(linha)
            span_diretiva: tuple[int, int] | None = None

            m_dir = re.match(
                r"^\s*(\.[A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç_]+)\b",
                linha,
            )
            if m_dir:
                ini_d, fim_d = m_dir.span(1)
                dir_orig = m_dir.group(1)
                if not _esta_em_intervalos(ini_d, fim_d, ignorados):
                    dir_norm = remover_diacriticos(dir_orig[1:]).casefold()
                    oficial_dir = _DIRETIVAS_OFICIAIS_PONTO.get(dir_norm)
                    if oficial_dir is not None:
                        span_diretiva = (ini_d, fim_d)
                        if dir_orig != oficial_dir:
                            diagnosticos.append(
                                DiagnosticoLuso(
                                    linha=idx_linha,
                                    col_inicio=ini_d,
                                    col_fim=fim_d,
                                    mensagem=(
                                        f"Diretiva fora da norma oficial: '{dir_orig}'. "
                                        f"Deve escrever '{oficial_dir}'."
                                    ),
                                    severidade=1,
                                    codigo="acentuacao",
                                    sugestao=oficial_dir,
                                    texto_original=dir_orig,
                                )
                            )

            m_std = re.match(r'^\s*(?:importar|IMPORTAR)\s+"(std/)', linha)
            if m_std:
                ini_s, fim_s = m_std.span(1)
                corte_coment = min(
                    (i for i, f in ignorados if f == len(linha) and linha[i : i + 1] == ";"),
                    default=len(linha),
                )
                if fim_s <= corte_coment:
                    diagnosticos.append(
                        DiagnosticoLuso(
                            linha=idx_linha,
                            col_inicio=ini_s,
                            col_fim=fim_s,
                            mensagem="Prefixo com sigla em inglês: 'std/'. Deve escrever 'padrão/'.",
                            severidade=1,
                            codigo="acentuacao",
                            sugestao="padrão/",
                            texto_original="std/",
                        )
                    )

            for match in _PADRAO_IDENTIFICADOR.finditer(linha):
                ini, fim = match.span()
                if _esta_em_intervalos(ini, fim, ignorados):
                    continue
                if span_diretiva is not None and span_diretiva[0] <= ini and fim <= span_diretiva[1]:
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
                                f"Ortografia fora da norma oficial: '{palavra}'. "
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
        """Substitui todas as ocorrências sem acentuação ou fora da norma pela forma oficial."""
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
        """Deteta palavras reservadas em inglês no início de instruções e ponto e vírgula `;` isolado no fim."""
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
        perfil: PerfilCPUResolvido | None = None,
    ) -> list[DiagnosticoLuso]:
        """Executa o diagnóstico ortográfico completo seguido da validação sintática, semântica e de máquina."""
        nivel_str = str(nivel).strip()
        try:
            cabecalho_doc, _ = extrair_diretivas_cabecalho(codigo_fonte)
        except ErroLusoCodigo:
            cabecalho_doc = DiretivasCabecalho()

        eh_baixo_bruto = nivel_str in {"0.1", "0.2"} or (
            nivel_str == "auto" and cabecalho_doc.nivel in {"0.1", "0.2"}
        )

        if nivel_str == "auto":
            nivel_resolvido = detetar_nivel_codigo(codigo_fonte)
        elif nivel_str in {"0.1", "0.2", "0.3", "0.4"}:
            nivel_resolvido = 1
        else:
            nivel_resolvido = int(nivel_str)

        # Nos Níveis 0.1 (binário) e 0.2 (hexadecimal), o corpo contém dígitos literais
        # e comentários, pelo que validamos diretamente a sintaxe de dígitos binários/hexadecimal e a sua
        # correspondência 1-para-1 com instruções válidas de Nível 0.3/0.4 na tabela/modelo ativo.
        if eh_baixo_bruto:
            diagnosticos: list[DiagnosticoLuso] = []
        else:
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
                    resultado = montar_codigo_fonte(codigo_fonte, tabela, perfil=perfil)
                    if eh_baixo_bruto:
                        instrucoes_dec = DesmontadorBinario(resultado.tabela).desmontar(
                            resultado.codigo,
                            endereco_base=resultado.endereco_base,
                            simbolos=resultado.simbolos,
                        )
                        for inst in instrucoes_dec:
                            if inst.variante_id == "dados_brutos":
                                hex_inv = " ".join(f"{b:02X}" for b in inst.bytes_brutos)
                                arq_id = resultado.tabela.metadados.identificador
                                raise ErroCodificacao(
                                    f"Os octetos [{hex_inv}] em 0x{inst.endereco:08X} não correspondem "
                                    f"a nenhuma instrução válida de Nível 0.3 na arquitetura '{arq_id}'."
                                )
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
