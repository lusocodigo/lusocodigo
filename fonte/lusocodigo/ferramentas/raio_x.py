"""Modo Raio-X Pedagógico, conversão direta entre níveis e verificação 1-para-1.

Este módulo educativo concretiza a escada pedagógica do LusoCódigo
(`Nível 3 → Nível 2 → Nível 1 ↔ Nível 0.4 ↔ Nível 0.3 ↔ Nível 0.2 ↔ Nível 0.1`),
incluindo tradução bidirecional com linguagem de montagem clássica em inglês:
- **Inspeção descendente** (`inspecionar_descendente`): parte de código-fonte (Nível 3, 2,
  1, 0.4, 0.3, 0.2 ou 0.1), mostra as representações intermédias geradas, compila para código
  máquina e apresenta cada instrução alinhada com o seu equivalente literal (Nível 0.3),
  hexadecimal (Nível 0.2), binário com mapa de dígitos binários (Nível 0.1) e, opcionalmente, a vista
  binária visual gráfica em texto (`formatar_binario_visual`, com `█` para `1` e `░` para `0`).
- **Inspeção ascendente** (`inspecionar_ascendente`): parte de octetos ou dígitos binários em bruto
  (Nível 0.1), descodifica-os em hexadecimal (Nível 0.2) e mnemónicas nativas (Nível 0.3),
  e reconstrói uma aproximação portátil em Nível 1 com registos universais.
- **Conversão direta livre** (`converter_para_nivel`): converte código `.luso` para o nível
  pedido (`2`, `1`, `0.4`, `0.3`, `0.2`, `0.1` ou `ingles`) segundo a arquitetura e o modelo
  de processador escolhidos, sem modificar o ficheiro original.
- **Verificação contra o Nível 0.3/0.4** (`verificar_contra_nivel03` e `comparar_com_referencia`):
  valida se um ficheiro Nível 0.1/0.2 descodifica integralmente em instruções válidas para o
  modelo de processador escolhido, ou compara-o 1-para-1 com um ficheiro de referência.
"""

from __future__ import annotations

from pathlib import Path

from lusocodigo.ferramentas.dicionario_ortografico import detetar_nivel_codigo
from lusocodigo.nucleo.desmontador import DesmontadorBinario, InstrucaoDesmontada, _formatar_operando
from lusocodigo.nucleo.erros import ErroCodificacao, ErroLusoCodigo
from lusocodigo.nucleo.representacao_intermedia import (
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
from lusocodigo.nucleo.modulos import resolver_importacoes
from lusocodigo.nucleo.montador import (
    DiretivasCabecalho,
    analisar_montagem,
    extrair_diretivas_cabecalho,
    montar_codigo_fonte,
    resolver_perfil_cpu,
)
from lusocodigo.nucleo.motor_binario import MotorBinario
from lusocodigo.nucleo.nivel2.gerador_n2 import _GeradorNivel2
from lusocodigo.nucleo.nivel2.otimizador_n2 import otimizar_programa_n2
from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
from lusocodigo.nucleo.nivel2.verificador_n2 import verificar_tipos
from lusocodigo.nucleo.nivel3 import traduzir_nivel3_para_nivel2
from lusocodigo.nucleo.recursos import obter_diretorio_perfis
from lusocodigo.nucleo.tabela import TabelaArquitetura
from lusocodigo.nucleo.tradutor_classico import (
    escolher_preposicao_nivel_04,
    formatar_instrucao_classica,
    formatar_instrucao_luso_nivel,
    ordenar_operandos_de_canonica,
)

_DIR_PERFIS_PADRAO = obter_diretorio_perfis()


def _formatar_mnemonica_luso(inst: InstrucaoDesmontada) -> str:
    """Formata uma instrução desmontada na sintaxe LusoCódigo sem parênteses."""
    if inst.operandos_texto:
        return f"{inst.mnemonica} {inst.operandos_texto}"
    return inst.mnemonica


def _formatar_item_ir_n1(
    item: ItemPrograma,
    tabela: TabelaArquitetura | None = None,
    usar_preposicoes: bool = True,
) -> str:
    """Converte um item da representação intermédia de Nível 1 para texto legível sem parênteses."""
    if isinstance(item, DefinicaoEtiqueta):
        return f"{item.nome}:"
    if isinstance(item, DiretivaOrigem):
        return f"origem 0x{item.endereco:X}"
    if isinstance(item, DiretivaDados):
        bytes_txt = ", ".join(f"0x{b:02X}" for b in item.dados)
        return f"octetos {bytes_txt}"
    if item.operandos:
        ops = item.operandos
        def_inst = tabela.instrucoes.get(item.mnemonica) if tabela is not None else None
        if tabela is not None and def_inst is not None and len(ops) >= 2:
            var = next((v for v in def_inst.variantes if len(v.operandos) == len(ops)), None)
            if var is not None:
                ops = ordenar_operandos_de_canonica(ops, def_inst, var, tabela, "1")
        elif len(ops) == 2 and item.mnemonica not in {"comparar", "comparar_decimal"}:
            ops = (ops[1], ops[0])
        elif len(ops) == 3 and item.mnemonica not in {"saltar_se_igual", "saltar_se_diferente", "saltar_se_menor", "saltar_se_maior_igual"}:
            ops = (ops[1], ops[2], ops[0])
        textos = [_formatar_operando(op) for op in ops]
        if usar_preposicoes and def_inst is not None and len(textos) >= 2:
            partes = [textos[0]]
            for idx in range(1, len(textos)):
                prep = escolher_preposicao_nivel_04(def_inst, idx - 1, len(textos))
                partes.append(prep)
                partes.append(textos[idx])
            return f"    {item.mnemonica} " + " ".join(partes)
        return f"    {item.mnemonica} {', '.join(textos)}"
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
    tabela: TabelaArquitetura | None = None,
    usar_preposicoes: bool = False,
) -> str:
    """Reconstrói uma instrução desmontada em Nível 0.3 para a forma portátil de Nível 1 (sem parênteses)."""
    if not inst.operandos:
        return inst.mnemonica
    ops_base = inst.operandos
    def_inst = tabela.instrucoes.get(inst.mnemonica) if tabela is not None else None
    if tabela is not None and def_inst is not None:
        var = next((v for v in def_inst.variantes if v.identificador == inst.variante_id), None)
        if var is not None:
            ops_base = ordenar_operandos_de_canonica(inst.operandos, def_inst, var, tabela, "1")
    ops_elev = [_elevar_operando_para_nivel1(op, mapa_inverso) for op in ops_base]
    textos = [_formatar_operando(op) for op in ops_elev]
    if usar_preposicoes and def_inst is not None and len(textos) >= 2:
        partes = [textos[0]]
        for idx in range(1, len(textos)):
            prep = escolher_preposicao_nivel_04(def_inst, idx - 1, len(textos))
            partes.append(prep)
            partes.append(textos[idx])
        return f"{inst.mnemonica} " + " ".join(partes)
    return f"{inst.mnemonica} {', '.join(textos)}"


def formatar_binario_visual(dados: bytes | bytearray) -> str:
    """Representa octetos em binário gráfico textual (`█` para `1`, `░` para `0`)."""
    return " ".join(
        "".join("█" if ch == "1" else "░" for ch in f"{b:08b}")
        for b in dados
    )


def _normalizar_entrada_binaria(entrada_binaria: bytes | bytearray | str) -> bytes:
    """Converte uma sequência de octetos (sequência imutável ou mutável de octetos) ou uma cadeia de dígitos binários (`'0'`/`'1'`) para octetos puros."""
    if isinstance(entrada_binaria, (bytes, bytearray)):
        return bytes(entrada_binaria)
    if isinstance(entrada_binaria, str):
        bits = "".join(ch for ch in entrada_binaria if ch not in " \t\r\n_")
        if not bits:
            return b""
        if any(ch not in ("0", "1") for ch in bits):
            raise ErroLusoCodigo("A cadeia binária deve conter apenas os dígitos '0' e '1'.")
        if len(bits) % 8 != 0:
            raise ErroLusoCodigo("A cadeia binária deve ter um comprimento múltiplo de 8 dígitos binários.")
        return bytes(int(bits[i : i + 8], 2) for i in range(0, len(bits), 8))
    raise TypeError("A entrada binária deve ser uma sequência de octetos ou uma cadeia de dígitos binários.")
def _filtrar_funcoes_utilizador_n2(codigo_n2: str) -> tuple[list[str], int]:
    """Separa as funções escritas pelo utilizador das rotinas internas (`__...`) do ambiente de execução."""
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
    """Compila código de Nível 2 devolvendo o binário final, a representação intermédia e os nomes das funções."""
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
    tabela: TabelaArquitetura | None = None,
    usar_preposicoes: bool = True,
) -> list[str]:
    """Filtra os itens da representação intermédia de Nível 1 para destacar apenas o código do utilizador."""
    linhas: list[str] = []
    em_rt = False
    for item in itens:
        if isinstance(item, DefinicaoEtiqueta):
            if item.nome in nomes_usr:
                em_rt = False
            elif item.nome in nomes_rt:
                em_rt = True
        if not em_rt:
            linhas.append(_formatar_item_ir_n1(item, tabela=tabela, usar_preposicoes=usar_preposicoes))
    if not linhas and itens:
        return [_formatar_item_ir_n1(item, tabela=tabela, usar_preposicoes=usar_preposicoes) for item in itens]
    return linhas


def gerar_relatorio_raio_x(
    codigo_fonte: str,
    tabela: TabelaArquitetura,
    nivel: str = "auto",
    alvo_so: str | None = None,
    diretorio_base: Path | None = None,
    incluir_mapa_bits: bool = True,
    binario_visual: bool = False,
) -> str:
    """Compila e desmonta um programa, gerando um relatório pedagógico completo passo a passo."""
    # 1. Resolver importações e diretivas de cabeçalho (.arquitetura,.modelo,.nível).
    codigo_res = resolver_importacoes(codigo_fonte, diretorio_base=diretorio_base)
    try:
        cabecalho, _ = extrair_diretivas_cabecalho(codigo_res)
    except ErroLusoCodigo:
        cabecalho = DiretivasCabecalho()

    nivel_str = str(nivel).strip()
    if nivel_str == "auto":
        if cabecalho.nivel in {"0.1", "0.2", "0.3", "0.4"}:
            nivel_exibicao = cabecalho.nivel
            nivel_efetivo = 1
        else:
            nivel_efetivo = detetar_nivel_codigo(codigo_res)
            nivel_exibicao = str(nivel_efetivo)
    elif nivel_str in {"0.1", "0.2", "0.3", "0.4"}:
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
            if nivel_exibicao in {"0.1", "0.2", "0.3", "0.4"} and cabecalho.nivel is None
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
                linhas_ir_n1 = [_formatar_item_ir_n1(item, tabela=resultado.tabela) for item in itens_n1]
    elif nivel_efetivo == 2:
        resultado, itens_n1, nomes_usr, nomes_rt = _compilar_n2_com_ir(
            codigo_res, tabela, so_efetivo, diretorio_base=diretorio_base
        )
        linhas_ir_n1 = _filtrar_ir_utilizador_n1(itens_n1, nomes_usr, nomes_rt, tabela=resultado.tabela)
    else:
        codigo_n2 = traduzir_nivel3_para_nivel2(codigo_res, alvo_so=so_efetivo, diretorio_base=diretorio_base)
        resultado, itens_n1, nomes_usr, nomes_rt = _compilar_n2_com_ir(
            codigo_n2, tabela, so_efetivo
        )
        linhas_ir_n1 = _filtrar_ir_utilizador_n1(itens_n1, nomes_usr, nomes_rt, tabela=resultado.tabela)

    # 3. Desmontar o binário gerado para obter mnemónicas literais, hexadecimal e campos de dígitos binários.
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
        f"Tamanho     : {len(resultado.codigo)} octeto(s) | {len(instrucoes)} instrução(ões)",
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
        secoes.append(f"--- Camada Intermédia Nível 2 (código do utilizador; {qtd_rt} rotinas internas omitidas) ---")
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
        mnem_luso = formatar_instrucao_luso_nivel(inst, tabela_efetiva, nivel="0.3")
        hex_str = " ".join(f"{b:02X}" for b in inst.bytes_brutos)
        bits_str = " ".join(f"{b:08b}" for b in inst.bytes_brutos)
        secoes.append(f"0x{inst.endereco:08X} | 0.3: {mnem_luso} | 0.2: {hex_str} | 0.1: {bits_str}")
        if nivel_exibicao == "0.4":
            mnem_04 = formatar_instrucao_luso_nivel(inst, tabela_efetiva, nivel="0.4", usar_preposicoes=True)
            secoes.append(f"             0.4: {mnem_04}")
        if binario_visual:
            secoes.append(f"             visual (0.1): {formatar_binario_visual(inst.bytes_brutos)}")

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
    binario_visual: bool = False,
) -> str:
    """Executa a inspeção descendente completa: Nível 3/2/1 -> Nível 0.3 -> Nível 0.2 -> Nível 0.1."""
    return gerar_relatorio_raio_x(
        codigo_fonte=codigo_fonte,
        tabela=tabela,
        nivel=nivel,
        alvo_so=alvo_so,
        diretorio_base=diretorio_base,
        incluir_mapa_bits=incluir_mapa_bits,
        binario_visual=binario_visual,
    )


def converter_para_nivel(
    codigo_fonte: str,
    nivel_destino: str,
    tabela: TabelaArquitetura,
    modelo: str | None = None,
    visual: bool = False,
    usar_preposicoes: bool = False,
    alvo_so: str | None = None,
    diretorio_base: Path | None = None,
) -> str:
    """Converte código `.luso` para o nível pedido (`2`, `1`, `0.4`, `0.3`, `0.2`, `0.1` ou `ingles`)."""
    destino = str(nivel_destino).strip().lower()
    if destino not in {"2", "1", "0.4", "0.3", "0.2", "0.1", "ingles"}:
        raise ErroLusoCodigo(
            f"Nível de destino inválido '{nivel_destino}'. "
            "Use um dos destinos suportados: '2', '1', '0.4', '0.3', '0.2', '0.1' ou 'ingles'."
        )

    codigo_res = resolver_importacoes(codigo_fonte, diretorio_base=diretorio_base)
    try:
        cabecalho, _ = extrair_diretivas_cabecalho(codigo_res)
    except ErroLusoCodigo:
        cabecalho = DiretivasCabecalho()

    if cabecalho.nivel in {"0.1", "0.2", "0.3", "0.4"}:
        nivel_origem_str = cabecalho.nivel
    else:
        nivel_origem_str = str(detetar_nivel_codigo(codigo_res))

    if destino == "2":
        if nivel_origem_str == "3":
            return traduzir_nivel3_para_nivel2(
                codigo_res,
                alvo_so=alvo_so or ("linux_arm64" if tabela.metadados.identificador == "arm64" else "windows_pe"),
                diretorio_base=diretorio_base,
            )
        if nivel_origem_str == "2":
            return codigo_fonte
        raise ErroLusoCodigo(
            f"Conversão direta de Nível {nivel_origem_str} para Nível 2 não é aplicável."
        )

    so_efetivo = alvo_so or ("linux_arm64" if tabela.metadados.identificador == "arm64" else "windows_pe")
    arq_id = tabela.metadados.identificador
    modelo_efetivo = modelo or cabecalho.modelo
    if not modelo_efetivo:
        candidato_generico = f"{arq_id}_generico"
        if (_DIR_PERFIS_PADRAO / f"{candidato_generico}.json").is_file():
            modelo_efetivo = candidato_generico

    if nivel_origem_str == "1" and destino == "1":
        return codigo_fonte

    itens_n1: list[ItemPrograma] | None = None
    if nivel_origem_str == "3":
        codigo_n2 = traduzir_nivel3_para_nivel2(codigo_res, alvo_so=so_efetivo, diretorio_base=diretorio_base)
        resultado, itens_n1, nomes_usr, nomes_rt = _compilar_n2_com_ir(codigo_n2, tabela, so_efetivo)
        if destino == "1":
            linhas_ir = _filtrar_ir_utilizador_n1(itens_n1, nomes_usr, nomes_rt, tabela=resultado.tabela, usar_preposicoes=usar_preposicoes)
            return f".nível 1\n.arquitetura {arq_id}\n\n" + "\n".join(linhas_ir) + "\n"
    elif nivel_origem_str == "2":
        resultado, itens_n1, nomes_usr, nomes_rt = _compilar_n2_com_ir(
            codigo_res, tabela, so_efetivo, diretorio_base=diretorio_base
        )
        if destino == "1":
            linhas_ir = _filtrar_ir_utilizador_n1(itens_n1, nomes_usr, nomes_rt, tabela=resultado.tabela, usar_preposicoes=usar_preposicoes)
            return f".nível 1\n.arquitetura {arq_id}\n\n" + "\n".join(linhas_ir) + "\n"
    elif nivel_origem_str == "1":
        perfil_ativo = resolver_perfil_cpu(modelo_efetivo) if modelo_efetivo else None
        _, corpo_limpo = extrair_diretivas_cabecalho(codigo_res)
        codigo_n1 = f".nível 1\n.arquitetura {arq_id}\n{corpo_limpo}"
        resultado = montar_codigo_fonte(codigo_n1, tabela, perfil=perfil_ativo)
    else:
        perfil_ativo = resolver_perfil_cpu(modelo_efetivo) if modelo_efetivo else None
        _, corpo_limpo = extrair_diretivas_cabecalho(codigo_res)
        codigo_baixo = f".nível {nivel_origem_str}\n.arquitetura {arq_id}\n"
        if modelo_efetivo:
            codigo_baixo += f".modelo {modelo_efetivo}\n"
        codigo_baixo += corpo_limpo
        resultado = montar_codigo_fonte(codigo_baixo, tabela, perfil=perfil_ativo)

    tabela_efetiva = resultado.tabela
    desmontador = DesmontadorBinario(tabela_efetiva)
    instrucoes = desmontador.desmontar(
        resultado.codigo,
        endereco_base=resultado.endereco_base,
        simbolos=resultado.simbolos,
    )

    if destino in {"0.3", "0.4", "ingles"} and nivel_origem_str in {"0.1", "0.2"}:
        for inst in instrucoes:
            if inst.variante_id == "dados_brutos":
                hex_inv = " ".join(f"{b:02X}" for b in inst.bytes_brutos)
                modelo_desc = modelo_efetivo or "padrão"
                raise ErroCodificacao(
                    f"Os octetos [{hex_inv}] em 0x{inst.endereco:08X} não correspondem a nenhuma instrução "
                    f"válida de Nível 0.3 na arquitetura '{arq_id}' (modelo '{modelo_desc}')."
                )

    etiquetas_referenciadas: set[str] = set()
    for inst in instrucoes:
        for op in inst.operandos:
            if isinstance(op, OperandoEtiqueta):
                etiquetas_referenciadas.add(op.nome)

    simb_por_endereco: dict[int, list[str]] = {}
    for nome_s, end_s in resultado.simbolos.items():
        if nome_s in etiquetas_referenciadas or destino in {"0.3", "0.4", "1", "ingles"}:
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

    if destino == "1":
        mapa_inverso: dict[str, str] = {}
        for reg_univ, reg_esp in tabela_efetiva.registos_universais.items():
            if reg_esp is not None and reg_esp not in mapa_inverso:
                mapa_inverso[reg_esp] = reg_univ
        linhas = [".nível 1", f".arquitetura {arq_id}", ""]
        for inst in instrucoes:
            for etq in _etiquetas_para_instrucao(inst):
                linhas.append(f"{etq}:")
            linhas.append(
                f"    {_formatar_instrucao_nivel1_elevada(inst, mapa_inverso, tabela=tabela_efetiva, usar_preposicoes=usar_preposicoes)}"
            )
        return "\n".join(linhas) + "\n"

    if destino in {"0.3", "0.4"}:
        linhas = [f".nível {destino}", f".arquitetura {arq_id}"]
        if modelo_efetivo:
            linhas.append(f".modelo {modelo_efetivo}")
        linhas.append("")
        for inst in instrucoes:
            for etq in _etiquetas_para_instrucao(inst):
                linhas.append(f"{etq}:")
            linhas.append(
                f"    {formatar_instrucao_luso_nivel(inst, tabela_efetiva, nivel=destino, usar_preposicoes=usar_preposicoes)}"
            )
        return "\n".join(linhas) + "\n"

    if destino == "ingles":
        dialeto = tabela_efetiva.metadados.sintaxe_classica.dialeto
        linhas = [f"; Exportado de LusoCódigo ({arq_id}, dialeto {dialeto})"]
        if dialeto == "intel":
            linhas.append(".intel_syntax noprefix")
        linhas.append("")
        for inst in instrucoes:
            for etq in _etiquetas_para_instrucao(inst):
                linhas.append(f"{etq}:")
            linhas.append(f"    {formatar_instrucao_classica(inst, tabela_efetiva)}")
        return "\n".join(linhas) + "\n"

    if destino == "0.2":
        linhas = [".nível 0.2", f".arquitetura {arq_id}"]
        if modelo_efetivo:
            linhas.append(f".modelo {modelo_efetivo}")
        linhas.append("")
        for inst in instrucoes:
            hex_str = " ".join(f"{b:02X}" for b in inst.bytes_brutos)
            mnem_luso = _formatar_mnemonica_luso(inst)
            linhas.append(f"{hex_str:<24} ; {mnem_luso}")
        return "\n".join(linhas) + "\n"

    # destino == "0.1"
    linhas = [".nível 0.1", f".arquitetura {arq_id}"]
    if modelo_efetivo:
        linhas.append(f".modelo {modelo_efetivo}")
    linhas.append("")
    for inst in instrucoes:
        bits_str = " ".join(f"{b:08b}" for b in inst.bytes_brutos)
        hex_str = " ".join(f"{b:02X}" for b in inst.bytes_brutos)
        mnem_luso = _formatar_mnemonica_luso(inst)
        if visual:
            vis_str = formatar_binario_visual(inst.bytes_brutos)
            linhas.append(f"{bits_str}  ; {hex_str} | {mnem_luso} | {vis_str}")
        else:
            linhas.append(f"{bits_str}  ; {hex_str} | {mnem_luso}")
    return "\n".join(linhas) + "\n"


def _compilar_qualquer_nivel(
    codigo_fonte: str,
    tabela: TabelaArquitetura,
    modelo: str | None = None,
    alvo_so: str | None = None,
    diretorio_base: Path | None = None,
) -> ResultadoBinario:
    """Compila ou monta qualquer nível (`3`, `2`, `1`, `0.3`, `0.2`, `0.1`) para octetos binários."""
    codigo_res = resolver_importacoes(codigo_fonte, diretorio_base=diretorio_base)
    try:
        cabecalho, corpo_limpo = extrair_diretivas_cabecalho(codigo_res)
    except ErroLusoCodigo:
        cabecalho = DiretivasCabecalho()
        corpo_limpo = codigo_res

    nivel_str = cabecalho.nivel if cabecalho.nivel in {"0.1", "0.2", "0.3", "0.4"} else str(detetar_nivel_codigo(codigo_res))
    so_efetivo = alvo_so or ("linux_arm64" if tabela.metadados.identificador == "arm64" else "windows_pe")
    arq_id = tabela.metadados.identificador
    modelo_efetivo = modelo or cabecalho.modelo
    perfil_ativo = resolver_perfil_cpu(modelo_efetivo) if modelo_efetivo else None

    if nivel_str == "3":
        codigo_n2 = traduzir_nivel3_para_nivel2(codigo_res, alvo_so=so_efetivo, diretorio_base=diretorio_base)
        resultado, _, _, _ = _compilar_n2_com_ir(codigo_n2, tabela, so_efetivo)
        return resultado
    if nivel_str == "2":
        resultado, _, _, _ = _compilar_n2_com_ir(codigo_res, tabela, so_efetivo, diretorio_base=diretorio_base)
        return resultado

    cab_recomp = f".nível {nivel_str}\n.arquitetura {arq_id}\n"
    if modelo_efetivo:
        cab_recomp += f".modelo {modelo_efetivo}\n"
    return montar_codigo_fonte(cab_recomp + corpo_limpo, tabela, perfil=perfil_ativo)


def verificar_contra_nivel03(
    codigo_fonte: str,
    tabela: TabelaArquitetura,
    modelo: str | None = None,
    diretorio_base: Path | None = None,
) -> list[InstrucaoDesmontada]:
    """Verifica se código Nível 0.1/0.2/0.3/0.4/1 descodifica integralmente em instruções válidas de Nível 0.3."""
    resultado = _compilar_qualquer_nivel(
        codigo_fonte=codigo_fonte,
        tabela=tabela,
        modelo=modelo,
        diretorio_base=diretorio_base,
    )
    desmontador = DesmontadorBinario(resultado.tabela)
    instrucoes = desmontador.desmontar(
        resultado.codigo,
        endereco_base=resultado.endereco_base,
        simbolos=resultado.simbolos,
    )
    arq_id = resultado.tabela.metadados.identificador
    modelo_desc = modelo or "padrão"
    for inst in instrucoes:
        if inst.variante_id == "dados_brutos":
            hex_inv = " ".join(f"{b:02X}" for b in inst.bytes_brutos)
            raise ErroCodificacao(
                f"Os octetos [{hex_inv}] em 0x{inst.endereco:08X} não correspondem a nenhuma instrução "
                f"válida de Nível 0.3 na arquitetura '{arq_id}' (modelo '{modelo_desc}')."
            )
    return instrucoes


def comparar_com_referencia(
    codigo_fonte: str,
    codigo_referencia: str,
    tabela: TabelaArquitetura,
    modelo: str | None = None,
    diretorio_base: Path | None = None,
    diretorio_ref: Path | None = None,
) -> tuple[bool, str]:
    """Compara um ficheiro (por exemplo, Nível 0.1 ou 0.2) contra outro (por exemplo, Nível 0.3) na arquitetura/modelo ativos."""
    res_a = _compilar_qualquer_nivel(
        codigo_fonte=codigo_fonte,
        tabela=tabela,
        modelo=modelo,
        diretorio_base=diretorio_base,
    )
    res_b = _compilar_qualquer_nivel(
        codigo_fonte=codigo_referencia,
        tabela=tabela,
        modelo=modelo,
        diretorio_base=diretorio_ref,
    )
    arq_id = res_a.tabela.metadados.identificador
    modelo_desc = modelo or "padrão"

    if res_a.codigo == res_b.codigo:
        return (
            True,
            f"Verificação 1-para-1 concluída ({arq_id}, modelo '{modelo_desc}'): "
            f"equivalência exata em {len(res_a.codigo)} octeto(s).",
        )

    limite = min(len(res_a.codigo), len(res_b.codigo))
    pos_div = limite
    for i in range(limite):
        if res_a.codigo[i] != res_b.codigo[i]:
            pos_div = i
            break

    hex_a = " ".join(f"{b:02X}" for b in res_a.codigo[pos_div : pos_div + 8]) or "(fim)"
    hex_b = " ".join(f"{b:02X}" for b in res_b.codigo[pos_div : pos_div + 8]) or "(fim)"
    bits_a = " ".join(f"{b:08b}" for b in res_a.codigo[pos_div : pos_div + 4]) or "(fim)"
    bits_b = " ".join(f"{b:08b}" for b in res_b.codigo[pos_div : pos_div + 4]) or "(fim)"
    return (
        False,
        f"Divergência detetada no octeto 0x{pos_div:04X} ({arq_id}, modelo '{modelo_desc}'):\n"
        f"  Ficheiro    : {len(res_a.codigo)} octeto(s) | hexadecimal: {hex_a} | binário: {bits_a}\n"
        f"  Referência  : {len(res_b.codigo)} octeto(s) | hexadecimal: {hex_b} | binário: {bits_b}",
    )


def inspecionar_ascendente(
    entrada_binaria: bytes | bytearray | str,
    tabela: TabelaArquitetura,
    endereco_base: int = 0,
    simbolos: dict[str, int] | None = None,
    incluir_mapa_bits: bool = True,
) -> str:
    """Executa a inspeção ascendente: Nível 0.1 (dígitos binários/octetos) -> Nível 0.2 (hexadecimal) -> Nível 0.3 e Nível 1."""
    # 1. Normalizar a entrada (dígitos binários em texto ou octetos) e desmontar instrução a instrução.
    dados = _normalizar_entrada_binaria(entrada_binaria)
    desmontador = DesmontadorBinario(tabela)
    instrucoes = desmontador.desmontar(dados, endereco_base=endereco_base, simbolos=simbolos)

    secoes: list[str] = [
        "=== RAIO-X ASCENDENTE (NÍVEL 0.1 -> NÍVEL 0.3) ===",
        f"Arquitetura : {tabela.metadados.nome_completo} ({tabela.metadados.identificador})",
        f"Endereço    : 0x{endereco_base:08X}",
        f"Tamanho     : {len(dados)} octeto(s) ({len(dados) * 8} dígito(s) binário(s)) | {len(instrucoes)} instrução(ões)",
        "",
        "--- Correspondência Literal (Nível 0.1 -> Nível 0.2 -> Nível 0.3) ---",
    ]
    if not instrucoes:
        secoes.append("  (sem instruções para desmontar)")
    else:
        for inst in instrucoes:
            bits_str = " ".join(f"{b:08b}" for b in inst.bytes_brutos)
            hex_str = " ".join(f"{b:02X}" for b in inst.bytes_brutos)
            mnem_luso = formatar_instrucao_luso_nivel(inst, tabela, nivel="0.3")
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
        secoes.append(_formatar_instrucao_nivel1_elevada(inst, mapa_inverso, tabela=tabela))
    return "\n".join(secoes) + "\n"
