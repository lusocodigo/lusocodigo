"""Analisador de argumentos da consola em português controlado para o compilador LusoCódigo."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from lusocodigo.ferramentas.dicionario_ortografico import remover_diacriticos
from lusocodigo.nucleo.erros import ErroLusoCodigo

_NIVEIS_OPCOES: list[str] = ["auto", "0.1", "0.2", "0.3", "0.4", "1", "2", "3"]

_FORMATOS_CANONICOS: dict[str, str] = {
    "executavel_linux": "elf",
    "executavel_windows": "pe",
    "executavel_macos": "macho",
    "executavel_web": "web",
    "executavel_android": "apk",
    "modulo_web": "wasm",
    "objeto_linux": "obj",
    "objeto_windows": "coff",
    "objeto_macos": "macho-obj",
    "binario_puro": "bin",
    "hexadecimal_intel": "hex",
}

_NOMES_PUBLICOS_FORMATOS: dict[str, str] = {
    "elf": "executavel_linux",
    "pe": "executavel_windows",
    "macho": "executavel_macos",
    "web": "executavel_web",
    "apk": "executavel_android",
    "wasm": "modulo_web",
    "obj": "objeto_linux",
    "coff": "objeto_windows",
    "macho-obj": "objeto_macos",
    "bin": "binario_puro",
    "hex": "hexadecimal_intel",
}


def _norm_kw(texto: str) -> str:
    """Normaliza uma palavra-chave da consola ignorando acentos e maiúsculas."""
    return remover_diacriticos(texto).strip().casefold()


def _normalizar_formato_cli(texto: str) -> str:
    """Converte um nome de formato em português para o identificador interno correspondente."""
    chave = _norm_kw(texto)
    formato = _FORMATOS_CANONICOS.get(chave)
    if formato is None:
        validos = ", ".join(_NOMES_PUBLICOS_FORMATOS.values())
        raise ErroLusoCodigo(
            f"Formato desconhecido '{texto}'. Formatos válidos: {validos}."
        )
    return formato


@dataclass
class ComandoCLI:
    """Representação estruturada de um comando invocado na consola LusoCódigo."""

    subcomando: str
    ficheiro: Path | None = None
    alvo: str | None = None
    modelo: str | None = None
    nivel: str = "auto"
    formato: str | None = None
    saida: Path | None = None
    entrada: str | None = None
    extensao: list[str] = field(default_factory=list)
    biblioteca: bool = False
    sem_otimizacao: bool = False
    para: str | None = None
    de_ingles: bool = False
    preposicoes: bool = False
    visual: bool = False
    contra: Path | None = None
    aplicar: bool = False
    passos_max: int = 200000
    rastreio: bool = False
    base: str = "0x0"
    largura_bits: bool = False
    categoria: str | None = None
    instrucao: str | None = None
    modelos: tuple[str, str] | None = None


def _formatar_ajuda_geral() -> str:
    """Devolve o guia completo da consola em Português controlado sem opções com hífen."""
    linhas = [
        "=== LUSOCÓDIGO — INTERFACE DE LINHA DE COMANDOS ===",
        "Sintaxe: lusocodigo <verbo> [ficheiro] [complementos em Português]",
        "",
        "Verbos disponíveis:",
        "  compilar <ficheiro>      Compila .luso para executável, objeto, binário ou hexadecimal",
        "    Complementos: arquitetura <X>, modelo <X>, formato <F>, saída <F>, nível <N>,",
        "                  entrada <E>, extensão <X>, com biblioteca, sem otimização",
        "    Formatos    : executavel_linux, executavel_windows, executavel_macos, executavel_web,",
        "                  executavel_android, modulo_web, objeto_linux, objeto_windows, objeto_macos,",
        "                  binario_puro, hexadecimal_intel",
        "",
        "  traduzir <ficheiro>      Converte entre níveis (3 -> 2 -> 1 <-> 0.4 <-> 0.3 <-> 0.2 <-> 0.1) e inglês",
        "    Complementos: de inglês, para nível <N> | para inglês, com preposições, com visual,",
        "                  arquitetura <X>, modelo <X>, extensão <X>, saída <F>",
        "",
        "  verificar <ficheiro>     Verifica ortografia, tipos e equivalência 0.1/0.2 contra 0.3",
        "    Complementos: contra <F>, arquitetura <X>, modelo <X>, nível <N>, extensão <X>",
        "",
        "  corrigir <ficheiro>      Corrige acentuação de palavras-chave e mnemónicas",
        "    Complementos: aplicar",
        "",
        "  simular <ficheiro>       Executa passo-a-passo no simulador interno",
        "    Complementos: arquitetura <X>, modelo <X>, nível <N>, passos <N>, com rastreio, extensão <X>",
        "",
        "  inspecionar <ficheiro>   Gera relatório Raio-X Pedagógico",
        "    Complementos: arquitetura <X>, modelo <X>, nível <N>, com visual, extensão <X>",
        "",
        "  desmontar <ficheiro>     Desmonta executáveis ou binários puros",
        "    Complementos: para nível <N> | para inglês | para raiox, com preposições,",
        "                  arquitetura <X>, modelo <X>, base <B>, com mapa_bits, extensão <X>, saída <F>",
        "",
        "  ajuda                    Lista modelos disponíveis (ou 'ajuda comandos' / 'ajuda modelo <X>')",
        "    Complementos: comandos | modelo <X> [categoria <C>] [instrucao <I>]",
        "",
        "  comparar                 Compara dois modelos de processador",
        "    Complementos: modelos <MODELO_A> <MODELO_B>",
        "",
        "  servidor-editor          Inicia o servidor de editor via entrada e saída padrão",
        "",
        "Exemplos:",
        "  lusocodigo compilar exemplos/nivel2_fatorial.luso arquitetura x86_64 formato executavel_linux saida fatorial",
        "  lusocodigo traduzir exemplos/nivel1_soma_portatil.luso para nivel 0.4 com preposicoes",
        "  lusocodigo verificar exemplos/nivel01_soma_binario.luso contra exemplos/nivel03_soma_nativa_x86_64.luso",
        "  lusocodigo simular exemplos/nivel2_fatorial.luso com rastreio",
        "  lusocodigo inspecionar exemplos/nivel1_soma_portatil.luso com visual",
        "  lusocodigo desmontar prog.elf para nivel 0.4 com preposicoes",
        "  lusocodigo ajuda modelo x86_64_moderno",
        "  lusocodigo comparar modelos x86_64_classico x86_64_moderno",
    ]
    return "\n".join(linhas) + "\n"


def _exigir_valor(tokens: Sequence[str], indice: int, palavra: str) -> tuple[str, int]:
    """Lê o valor obrigatório após uma palavra-chave da consola."""
    if indice >= len(tokens):
        raise ErroLusoCodigo(f"A palavra-chave '{palavra}' exige um valor a seguir.")
    val = tokens[indice]
    if val.startswith("-"):
        raise ErroLusoCodigo(
            f"Opção '{val}' inválida: a consola LusoCódigo usa palavras-chave em português sem '-' nem '--'."
        )
    return val, indice + 1


def _exigir_nivel_valido(valor: str, permitidos: Sequence[str]) -> str:
    """Valida e normaliza um nível indicado na consola."""
    norm = _norm_kw(valor)
    if norm not in permitidos:
        raise ErroLusoCodigo(
            f"Nível inválido '{valor}'. Valores permitidos: {', '.join(permitidos)}."
        )
    return norm


def analisar_argumentos_cli(argv: Sequence[str]) -> ComandoCLI:
    """Analisa os argumentos da consola segundo a gramática controlada em português."""
    tokens = list(argv)
    for tok in tokens:
        if tok.startswith("-"):
            raise ErroLusoCodigo(
                f"Opção '{tok}' inválida: a consola LusoCódigo não utiliza opções com '-' ou '--'. "
                "Consulte 'lusocodigo ajuda comandos'."
            )

    if not tokens:
        return ComandoCLI(subcomando="ajuda_comandos")

    verbo = _norm_kw(tokens[0])
    if verbo in {"servidor-editor", "servidor_editor"}:
        if len(tokens) > 1:
            raise ErroLusoCodigo(f"Argumento inesperado em 'servidor-editor': '{tokens[1]}'.")
        return ComandoCLI(subcomando="servidor-editor")

    if verbo == "ajuda":
        cmd = ComandoCLI(subcomando="ajuda")
        i = 1
        while i < len(tokens):
            kw = _norm_kw(tokens[i])
            if kw == "comandos":
                cmd.subcomando = "ajuda_comandos"
                i += 1
            elif kw == "modelo":
                cmd.modelo, i = _exigir_valor(tokens, i + 1, "modelo")
            elif kw == "categoria":
                cmd.categoria, i = _exigir_valor(tokens, i + 1, "categoria")
            elif kw == "instrucao":
                cmd.instrucao, i = _exigir_valor(tokens, i + 1, "instrucao")
            else:
                raise ErroLusoCodigo(
                    f"Complemento desconhecido '{tokens[i]}' em 'ajuda'. "
                    "Use 'ajuda', 'ajuda comandos' ou 'ajuda modelo <nome>'."
                )
        return cmd

    if verbo == "comparar":
        if len(tokens) != 4 or _norm_kw(tokens[1]) != "modelos":
            raise ErroLusoCodigo(
                "Sintaxe inválida para 'comparar'. Use: lusocodigo comparar modelos <MODELO_A> <MODELO_B>"
            )
        return ComandoCLI(subcomando="comparar", modelos=(tokens[2], tokens[3]))

    verbos_ficheiro = {
        "compilar",
        "traduzir",
        "verificar",
        "corrigir",
        "simular",
        "inspecionar",
        "desmontar",
    }
    if verbo not in verbos_ficheiro:
        raise ErroLusoCodigo(
            f"Comando desconhecido '{tokens[0]}'. Consulte 'lusocodigo ajuda comandos'."
        )

    if len(tokens) < 2:
        raise ErroLusoCodigo(f"O comando '{verbo}' exige o caminho de um ficheiro.")

    cmd = ComandoCLI(subcomando=verbo, ficheiro=Path(tokens[1]))
    i = 2
    while i < len(tokens):
        kw = _norm_kw(tokens[i])

        if kw == "arquitetura" and verbo in {"compilar", "traduzir", "verificar", "simular", "inspecionar", "desmontar"}:
            cmd.alvo, i = _exigir_valor(tokens, i + 1, "arquitetura")
        elif kw == "modelo" and verbo in {"compilar", "traduzir", "verificar", "simular", "inspecionar", "desmontar"}:
            cmd.modelo, i = _exigir_valor(tokens, i + 1, "modelo")
        elif kw == "extensao" and verbo in {"compilar", "traduzir", "verificar", "simular", "inspecionar", "desmontar"}:
            ext, i = _exigir_valor(tokens, i + 1, "extensao")
            cmd.extensao.append(ext)
        elif kw == "nivel" and verbo in {"compilar", "verificar", "simular", "inspecionar"}:
            niv, i = _exigir_valor(tokens, i + 1, "nivel")
            cmd.nivel = _exigir_nivel_valido(niv, _NIVEIS_OPCOES)
        elif kw == "saida" and verbo in {"compilar", "traduzir", "desmontar"}:
            s_val, i = _exigir_valor(tokens, i + 1, "saida")
            cmd.saida = Path(s_val)
        elif kw == "formato" and verbo == "compilar":
            fmt_val, i = _exigir_valor(tokens, i + 1, "formato")
            cmd.formato = _normalizar_formato_cli(fmt_val)
        elif kw == "entrada" and verbo == "compilar":
            cmd.entrada, i = _exigir_valor(tokens, i + 1, "entrada")
        elif kw == "sem" and i + 1 < len(tokens) and _norm_kw(tokens[i + 1]) == "otimizacao" and verbo == "compilar":
            cmd.sem_otimizacao = True
            i += 2
        elif kw == "de" and i + 1 < len(tokens) and _norm_kw(tokens[i + 1]) == "ingles" and verbo == "traduzir":
            cmd.de_ingles = True
            i += 2
        elif kw == "para" and verbo in {"traduzir", "desmontar"}:
            if i + 1 >= len(tokens):
                raise ErroLusoCodigo("A palavra-chave 'para' exige 'nivel <N>' ou 'ingles'.")
            alvo_para = _norm_kw(tokens[i + 1])
            if alvo_para == "ingles":
                cmd.para = "ingles"
                i += 2
            elif alvo_para == "raiox" and verbo == "desmontar":
                cmd.para = "raiox"
                i += 2
            elif alvo_para == "nivel":
                niv_p, i = _exigir_valor(tokens, i + 2, "para nivel")
                permitidos_para = (
                    ("0.2", "0.3", "0.4", "1")
                    if verbo == "desmontar"
                    else ("2", "1", "0.4", "0.3", "0.2", "0.1")
                )
                cmd.para = _exigir_nivel_valido(niv_p, permitidos_para)
            else:
                raise ErroLusoCodigo(
                    f"Destino inválido '{tokens[i + 1]}' após 'para'. "
                    "Usa 'para nível <N>', 'para inglês' ou 'para raiox'."
                )
        elif kw == "com":
            if i + 1 >= len(tokens):
                raise ErroLusoCodigo(
                    "A palavra-chave 'com' exige um complemento (por exemplo: 'com visual', 'com rastreio')."
                )
            comp = _norm_kw(tokens[i + 1])
            if comp == "biblioteca" and verbo == "compilar":
                cmd.biblioteca = True
                i += 2
            elif comp == "preposicoes" and verbo in {"traduzir", "desmontar"}:
                cmd.preposicoes = True
                i += 2
            elif comp == "visual" and verbo in {"traduzir", "inspecionar"}:
                cmd.visual = True
                i += 2
            elif comp == "rastreio" and verbo == "simular":
                cmd.rastreio = True
                i += 2
            elif comp == "mapa_bits" and verbo == "desmontar":
                cmd.largura_bits = True
                i += 2
            else:
                raise ErroLusoCodigo(f"Complemento 'com {tokens[i + 1]}' inválido para o comando '{verbo}'.")
        elif kw == "contra" and verbo == "verificar":
            c_val, i = _exigir_valor(tokens, i + 1, "contra")
            cmd.contra = Path(c_val)
        elif kw == "aplicar" and verbo == "corrigir":
            cmd.aplicar = True
            i += 1
        elif kw == "passos" and verbo == "simular":
            p_val, i = _exigir_valor(tokens, i + 1, "passos")
            try:
                cmd.passos_max = int(p_val)
            except ValueError as erro:
                raise ErroLusoCodigo(f"Valor inválido para 'passos': '{p_val}'.") from erro
        elif kw == "base" and verbo == "desmontar":
            cmd.base, i = _exigir_valor(tokens, i + 1, "base")
        else:
            raise ErroLusoCodigo(
                f"Complemento desconhecido ou inválido '{tokens[i]}' para o comando '{verbo}'. "
                "Consulte 'lusocodigo ajuda comandos'."
            )

    if verbo == "desmontar" and cmd.para is None:
        cmd.para = "raiox"
    return cmd
