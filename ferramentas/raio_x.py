"""Modo Raio-X Pedagógico: relaciona código-fonte, camadas intermédias, código máquina e campos de bits.

Este módulo educativo permite observar como o compilador transforma código de alto nível
em bits executáveis pelo processador e vice-versa:
- **Inspeção descendente** (`inspecionar_descendente`): parte de código-fonte (Nível 3, 2,
  1 ou 0.3), mostra as representações intermédias geradas, compila para código máquina e
  apresenta cada instrução alinhada com o seu equivalente literal (Nível 0.3), hexadecimal
  (Nível 0.2) e binário com mapa de bits (Nível 0.1).
- **Inspeção ascendente** (`inspecionar_ascendente`): parte de octetos ou bits em bruto
  (Nível 0.1), descodifica-os em hexadecimal (Nível 0.2) e mnemónicas nativas (Nível 0.3),
  e reconstrói uma aproximação portátil em Nível 1 com registos universais.
"""

from __future__ import annotations

from pathlib import Path

from ferramentas.dicionario_ortografico import detetar_nivel_codigo
from nucleo.desmontador import DesmontadorBinario, InstrucaoDesmontada, _formatar_operando
from nucleo.erros import ErroLusoCodigo
from nucleo.representacao_intermedia import (
    DefinicaoEtiqueta,
    DiretivaDados,
    DiretivaOrigem,
    InstrucaoMontagem,
    ItemPrograma,
    Operando,
    OperandoEtiqueta,
    OperandoMemoriaBaseDeslocamento,
    OperandoMemoriaIndexada,
    OperandoMemoriaIndireta,
    OperandoRegisto,
    ResultadoBinario,
)
from nucleo.modulos import resolver_importacoes
from nucleo.montador import (
    DiretivasCabecalho,
    analisar_montagem,
    extrair_diretivas_cabecalho,
    montar_codigo_fonte,
)
from nucleo.motor_binario import MotorBinario
from nucleo.nivel2.gerador_n2 import _GeradorNivel2
from nucleo.nivel2.otimizador_n2 import otimizar_programa_n2
from nucleo.nivel2.sintatico_n2 import analisar_nivel2
from nucleo.nivel2.verificador_n2 import verificar_tipos
from nucleo.nivel3 import traduzir_nivel3_para_nivel2
from nucleo.tabela import TabelaArquitetura

_DIR_PERFIS_PADRAO = Path(__file__).resolve().parent.parent / "perfis_processador"


def _formatar_mnemonica_luso(inst: InstrucaoDesmontada) -> str:
    """Formata uma instrução desmontada na sintaxe LusoCódigo (`mnemónica(operandos)`)."""
    if inst.operandos_texto:
        return f"{inst.mnemonica}({inst.operandos_texto})"
    return inst.mnemonica


def _formatar_item_ir_n1(item: ItemPrograma) -> str:
    """Converte um item da representação intermédia (IR) de Nível 1 para texto legível."""
    if isinstance(item, DefinicaoEtiqueta):
        return f"{item.nome}:"
    if isinstance(item, DiretivaOrigem):
        return f"origem 0x{item.endereco:X}"
    if isinstance(item, DiretivaDados):
        bytes_txt = ", ".join(f"0x{b:02X}" for b in item.dados)
        return f"octetos {bytes_txt}"
    if item.operandos:
        ops_txt = ", ".join(_formatar_operando(op) for op in item.operandos)
        return f"    {item.mnemonica}({ops_txt})"
    return f"    {item.mnemonica}"


def _elevar_operando_para_nivel1(op: Operando, mapa_inverso: dict[str, str]) -> Operando:
    """Substitui registos específicos da arquitetura pelos respetivos registos universais."""
    if isinstance(op, OperandoRegisto):
        return OperandoRegisto(nome=mapa_inverso.get(op.nome, op.nome))
    if isinstance(op, OperandoMemoriaIndireta):
        return OperandoMemoriaIndireta(registo_base=mapa_inverso.get(op.registo_base, op.registo_base))
    if isinstance(op, OperandoMemoriaBaseDeslocamento):
        return OperandoMemoriaBaseDeslocamento(
            registo_base=mapa_inverso.get(op.registo_base, op.registo_base),
            deslocamento=op.deslocamento,
        )
    if isinstance(op, OperandoMemoriaIndexada):
        return OperandoMemoriaIndexada(
            registo_base=mapa_inverso.get(op.registo_base, op.registo_base),
            registo_indice=mapa_inverso.get(op.registo_indice, op.registo_indice),
            escala=op.escala,
            deslocamento=op.deslocamento,
        )
    return op


def _formatar_instrucao_nivel1_elevada(
    inst: InstrucaoDesmontada,
    mapa_inverso: dict[str, str],
) -> str:
    """Reconstrói uma instrução desmontada em Nível 0.3 para a forma portátil de Nível 1."""
    if not inst.operandos:
        return inst.mnemonica
    ops_elev = [_elevar_operando_para_nivel1(op, mapa_inverso) for op in inst.operandos]
    ops_txt = ", ".join(_formatar_operando(op) for op in ops_elev)
    return f"{inst.mnemonica}({ops_txt})"


def _normalizar_entrada_binaria(entrada_binaria: bytes | bytearray | str) -> bytes:
    """Converte uma sequência de octetos (`bytes`/`bytearray`) ou uma cadeia de bits (`'0'`/`'1'`) para octetos puros."""
    if isinstance(entrada_binaria, (bytes, bytearray)):
        return bytes(entrada_binaria)
    if isinstance(entrada_binaria, str):
        bits = "".join(ch for ch in entrada_binaria if ch not in " \t\r\n_")
        if not bits:
            return b""
        if any(ch not in ("0", "1") for ch in bits):
            raise ErroLusoCodigo("A cadeia binária deve conter apenas os dígitos '0' e '1'.")
        if len(bits) % 8 != 0:
            raise ErroLusoCodigo("A cadeia binária deve ter um comprimento múltiplo de 8 bits.")
        return bytes(int(bits[i : i + 8], 2) for i in range(0, len(bits), 8))
    raise TypeError("A entrada binária deve ser do tipo bytes, bytearray ou cadeia de bits.")
def _filtrar_funcoes_utilizador_n2(codigo_n2: str) -> tuple[list[str], int]:
    """Separa as funções escritas pelo utilizador das rotinas internas (`__...`) do ambiente de execução (runtime)."""
    linhas_utilizador: list[str] = []
    funcoes_runtime = 0
    em_runtime = False
    for linha in codigo_n2.splitlines():
        if linha.startswith("função "):
            em_runtime = linha.startswith("função __")
            if em_runtime:
                funcoes_runtime += 1
                continue
        if not em_runtime:
            linhas_utilizador.append(linha)
    return linhas_utilizador, funcoes_runtime


def _compilar_n2_com_ir(
    codigo_fonte: str,
    tabela: TabelaArquitetura,
    alvo_so: str,
    diretorio_base: Path | None = None,
) -> tuple[ResultadoBinario, list[ItemPrograma], set[str], set[str]]:
    """Compila código de Nível 2 devolvendo o binário final, a representação intermédia (IR) e os nomes das funções."""
    codigo_resolvido = resolver_importacoes(codigo_fonte, diretorio_base=diretorio_base)
    programa = analisar_nivel2(codigo_resolvido)
    tipos = verificar_tipos(programa, exigir_principal=True)
    programa, _ = otimizar_programa_n2(programa)
    tipos = verificar_tipos(programa, exigir_principal=True)
    itens = _GeradorNivel2(tabela, tipos, alvo_so=alvo_so).gerar(programa, emitir_arranque=True)
    externos = {fn.nome for fn in programa.funcoes if fn.eh_externa}
    resultado = MotorBinario(tabela).codificar_programa(itens, simbolos_externos=externos)
    nomes_usr = {fn.nome for fn in programa.funcoes if not fn.nome.startswith("__")}
    nomes_rt = {fn.nome for fn in programa.funcoes if fn.nome.startswith("__")} | {
        "__inicio_lusocodigo",
        "__alocar_memoria",
        "__libertar_memoria",
    }
    return resultado, itens, nomes_usr, nomes_rt


def _filtrar_ir_utilizador_n1(
    itens: list[ItemPrograma],
    nomes_usr: set[str],
    nomes_rt: set[str],
) -> list[str]:
    """Filtra os itens da representação intermédia (IR) de Nível 1 para destacar apenas o código do utilizador."""
    linhas: list[str] = []
    em_rt = False
    for item in itens:
        if isinstance(item, DefinicaoEtiqueta):
            if item.nome in nomes_usr:
                em_rt = False
            elif item.nome in nomes_rt:
                em_rt = True
        if not em_rt:
            linhas.append(_formatar_item_ir_n1(item))
    if not linhas and itens:
        return [_formatar_item_ir_n1(item) for item in itens]
    return linhas


def gerar_relatorio_raio_x(
    codigo_fonte: str,
    tabela: TabelaArquitetura,
    nivel: str = "auto",
    alvo_so: str | None = None,
    diretorio_base: Path | None = None,
    incluir_mapa_bits: bool = True,
) -> str:
    """Compila e desmonta um programa, gerando um relatório pedagógico completo passo a passo."""
    # 1. Resolver importações e diretivas de cabeçalho (.arquitetura, .modelo, .nível).
    codigo_res = resolver_importacoes(codigo_fonte, diretorio_base=diretorio_base)
    try:
        cabecalho, _ = extrair_diretivas_cabecalho(codigo_res)
    except ErroLusoCodigo:
        cabecalho = DiretivasCabecalho()

    nivel_str = str(nivel).strip()
    if nivel_str == "auto":
        if cabecalho.nivel in {"0.1", "0.2", "0.3"}:
            nivel_exibicao = cabecalho.nivel
            nivel_efetivo = 1
        else:
            nivel_efetivo = detetar_nivel_codigo(codigo_res)
            nivel_exibicao = str(nivel_efetivo)
    elif nivel_str in {"0.1", "0.2", "0.3"}:
        nivel_exibicao = nivel_str
        nivel_efetivo = 1
    else:
        nivel_efetivo = int(nivel_str)
        nivel_exibicao = str(nivel_efetivo)

    so_efetivo = alvo_so or ("linux_arm64" if tabela.metadados.identificador == "arm64" else "windows_pe")

    # 2. Compilar até código máquina retendo as camadas intermédias relevantes para o relatório.
    codigo_n2: str | None = None
    linhas_ir_n1: list[str] | None = None
    if nivel_efetivo == 1:
        codigo_para_montar = (
            f".nível {nivel_exibicao}\n{codigo_res}"
            if nivel_exibicao in {"0.1", "0.2", "0.3"} and cabecalho.nivel is None
            else codigo_res
        )
        resultado = montar_codigo_fonte(codigo_para_montar, tabela)
        if nivel_exibicao == "1":
            itens_n1 = analisar_montagem(codigo_para_montar, resultado.tabela)
            contagem_linha: dict[int, int] = {}
            houve_sintese = False
            linhas_src = codigo_para_montar.splitlines()
            for item in itens_n1:
                if isinstance(item, InstrucaoMontagem):
                    contagem_linha[item.linha] = contagem_linha.get(item.linha, 0) + 1
                    if contagem_linha[item.linha] > 1:
                        houve_sintese = True
                    if 1 <= item.linha <= len(linhas_src) and item.mnemonica not in linhas_src[item.linha - 1]:
                        houve_sintese = True
            if houve_sintese:
                linhas_ir_n1 = [_formatar_item_ir_n1(item) for item in itens_n1]
    elif nivel_efetivo == 2:
        resultado, itens_n1, nomes_usr, nomes_rt = _compilar_n2_com_ir(
            codigo_res, tabela, so_efetivo, diretorio_base=diretorio_base
        )
        linhas_ir_n1 = _filtrar_ir_utilizador_n1(itens_n1, nomes_usr, nomes_rt)
    else:
        codigo_n2 = traduzir_nivel3_para_nivel2(codigo_res, alvo_so=so_efetivo, diretorio_base=diretorio_base)
        resultado, itens_n1, nomes_usr, nomes_rt = _compilar_n2_com_ir(
            codigo_n2, tabela, so_efetivo
        )
        linhas_ir_n1 = _filtrar_ir_utilizador_n1(itens_n1, nomes_usr, nomes_rt)

    # 3. Desmontar o binário gerado para obter mnemónicas literais, hexadecimal e campos de bits.
    tabela_efetiva = resultado.tabela
    desmontador = DesmontadorBinario(tabela_efetiva)
    instrucoes = desmontador.desmontar(
        resultado.codigo,
        endereco_base=resultado.endereco_base,
        simbolos=resultado.simbolos,
    )

    secoes: list[str] = [
        "=== RAIO-X PEDAGÓGICO LUSOCÓDIGO ===",
        f"Arquitetura : {tabela_efetiva.metadados.nome_completo} ({tabela_efetiva.metadados.identificador})",
        f"Nível       : {nivel_exibicao}",
        f"Endereço    : 0x{resultado.endereco_base:08X}",
        f"Tamanho     : {len(resultado.codigo)} byte(s) | {len(instrucoes)} instrução(ões)",
        "",
        "--- Símbolos ---",
    ]
    if resultado.simbolos:
        for nome, end in sorted(resultado.simbolos.items(), key=lambda kv: kv[1]):
            secoes.append(f"  0x{end:08X}  {nome}")
    else:
        secoes.append("  (sem símbolos definidos)")

    if codigo_n2 is not None:
        linhas_usr, qtd_rt = _filtrar_funcoes_utilizador_n2(codigo_n2)
        secoes.append("")
        secoes.append(f"--- Camada Intermédia Nível 2 (código do utilizador; {qtd_rt} rotinas runtime omitidas) ---")
        secoes.extend(linhas_usr[:60])
        if len(linhas_usr) > 60:
            secoes.append(f"  ... ({len(linhas_usr) - 60} linhas omitidas)")

    if linhas_ir_n1 is not None:
        secoes.append("")
        secoes.append("--- Camada Intermédia Nível 1 ---")
        secoes.extend(linhas_ir_n1[:60])
        if len(linhas_ir_n1) > 60:
            secoes.append(f"  ... ({len(linhas_ir_n1) - 60} linhas omitidas)")

    secoes.append("")
    secoes.append("--- Correspondência Descendente (Nível 0.3 -> Nível 0.2 -> Nível 0.1) ---")
    for inst in instrucoes:
        mnem_luso = _formatar_mnemonica_luso(inst)
        hex_str = " ".join(f"{b:02X}" for b in inst.bytes_brutos)
        bits_str = " ".join(f"{b:08b}" for b in inst.bytes_brutos)
        secoes.append(f"0x{inst.endereco:08X} | 0.3: {mnem_luso} | 0.2: {hex_str} | 0.1: {bits_str}")

    secoes.append("")
    secoes.append("--- Código Máquina e Mapa de Bits ---")
    secoes.append(desmontador.formatar_listagem(instrucoes, incluir_mapa_bits=incluir_mapa_bits))
    return "\n".join(secoes) + "\n"


def inspecionar_descendente(
    codigo_fonte: str,
    tabela: TabelaArquitetura,
    nivel: str = "auto",
    alvo_so: str | None = None,
    diretorio_base: Path | None = None,
    incluir_mapa_bits: bool = True,
) -> str:
    """Executa a inspeção descendente completa: Nível 3/2/1 -> Nível 0.3 -> Nível 0.2 -> Nível 0.1."""
    return gerar_relatorio_raio_x(
        codigo_fonte=codigo_fonte,
        tabela=tabela,
        nivel=nivel,
        alvo_so=alvo_so,
        diretorio_base=diretorio_base,
        incluir_mapa_bits=incluir_mapa_bits,
    )


def inspecionar_ascendente(
    entrada_binaria: bytes | bytearray | str,
    tabela: TabelaArquitetura,
    endereco_base: int = 0,
    simbolos: dict[str, int] | None = None,
    incluir_mapa_bits: bool = True,
) -> str:
    """Executa a inspeção ascendente: Nível 0.1 (bits/octetos) -> Nível 0.2 (hexadecimal) -> Nível 0.3 e Nível 1."""
    # 1. Normalizar a entrada (bits em texto ou octetos) e desmontar instrução a instrução.
    dados = _normalizar_entrada_binaria(entrada_binaria)
    desmontador = DesmontadorBinario(tabela)
    instrucoes = desmontador.desmontar(dados, endereco_base=endereco_base, simbolos=simbolos)

    secoes: list[str] = [
        "=== RAIO-X ASCENDENTE (NÍVEL 0.1 -> NÍVEL 0.3) ===",
        f"Arquitetura : {tabela.metadados.nome_completo} ({tabela.metadados.identificador})",
        f"Endereço    : 0x{endereco_base:08X}",
        f"Tamanho     : {len(dados)} byte(s) ({len(dados) * 8} bit(s)) | {len(instrucoes)} instrução(ões)",
        "",
        "--- Correspondência Literal (Nível 0.1 -> Nível 0.2 -> Nível 0.3) ---",
    ]
    if not instrucoes:
        secoes.append("  (sem instruções para desmontar)")
    else:
        for inst in instrucoes:
            bits_str = " ".join(f"{b:08b}" for b in inst.bytes_brutos)
            hex_str = " ".join(f"{b:02X}" for b in inst.bytes_brutos)
            mnem_luso = _formatar_mnemonica_luso(inst)
            secoes.append(f"0x{inst.endereco:08X} | 0.1: {bits_str} | 0.2: {hex_str} | 0.3: {mnem_luso}")
            if incluir_mapa_bits:
                for campo in inst.mapa_bits:
                    secoes.append(
                        f"             [{campo.segmento}] {campo.bits} -> {campo.descricao} = {campo.valor}"
                    )

    # 2. Identificar etiquetas referenciadas por saltos ou chamadas para reconstruir a listagem.
    etiquetas_referenciadas: set[str] = set()
    for inst in instrucoes:
        for op in inst.operandos:
            if isinstance(op, OperandoEtiqueta):
                etiquetas_referenciadas.add(op.nome)

    simb_por_endereco: dict[int, list[str]] = {}
    if simbolos:
        for nome_s, end_s in simbolos.items():
            if nome_s in etiquetas_referenciadas:
                simb_por_endereco.setdefault(end_s, []).append(nome_s)

    def _etiquetas_para_instrucao(inst_atual: InstrucaoDesmontada) -> list[str]:
        nomes: list[str] = []
        for nome_s in simb_por_endereco.get(inst_atual.endereco, ()):
            if nome_s not in nomes:
                nomes.append(nome_s)
        etq_padrao = f"etq_0x{inst_atual.endereco:X}"
        if etq_padrao in etiquetas_referenciadas and etq_padrao not in nomes:
            nomes.append(etq_padrao)
        return nomes

    # 3. Emitir a reconstrução literal (Nível 0.3) e a reconstrução portátil (Nível 1).
    arq_id = tabela.metadados.identificador
    modelo_generico = f"{arq_id}_generico"
    tem_modelo_generico = (_DIR_PERFIS_PADRAO / f"{modelo_generico}.json").is_file()

    secoes.append("")
    secoes.append("--- Reconstrução Literal Nível 0.3 ---")
    secoes.append(f".arquitetura {arq_id}")
    if tem_modelo_generico:
        secoes.append(f".modelo {modelo_generico}")
    secoes.append(".nível 0.3")
    for inst in instrucoes:
        for etq_def in _etiquetas_para_instrucao(inst):
            secoes.append(f"{etq_def}:")
        secoes.append(_formatar_mnemonica_luso(inst))

    mapa_inverso: dict[str, str] = {}
    for reg_univ, reg_esp in tabela.registos_universais.items():
        if reg_esp is not None and reg_esp not in mapa_inverso:
            mapa_inverso[reg_esp] = reg_univ

    secoes.append("")
    secoes.append("--- Reconstrução Equivalente Nível 1 (0.1 -> 0.2 -> 0.3 -> 1) ---")
    secoes.append(f".arquitetura {arq_id}")
    secoes.append(".nível 1")
    for inst in instrucoes:
        for etq_def in _etiquetas_para_instrucao(inst):
            secoes.append(f"{etq_def}:")
        secoes.append(_formatar_instrucao_nivel1_elevada(inst, mapa_inverso))
    return "\n".join(secoes) + "\n"
