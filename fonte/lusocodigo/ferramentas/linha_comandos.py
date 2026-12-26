"""Interface de linha de comandos oficial do compilador LusoCódigo (`.luso`).

Este módulo é o ponto de entrada principal para quem utiliza o compilador no terminal
com uma sintaxe única em português controlado (sem opções iniciadas por ``-`` ou ``--``):
- interpreta verbos em português (``compilar``, ``traduzir``, ``verificar``, ``corrigir``,
  ``inspecionar``, ``simular``, ``desmontar``, ``servidor-editor``, ``ajuda`` e ``comparar``);
- permite converter livremente entre níveis (``3 → 2 → 1 ↔ 0.4 ↔ 0.3 ↔ 0.2 ↔ 0.1``) e
  traduzir bidirecionalmente com linguagem de montagem clássica em inglês (``para ingles``
  e ``de ingles``) através de ``traduzir`` (sem alterar o ficheiro original; imprime no
  terminal ou grava novo ficheiro com ``saida``), incluindo preposições nos Níveis ``0.4``
  e ``1`` (``com preposicoes``), binário visual em texto (``com visual``), verificação de
  ``0.1``/``0.2`` contra ``0.3``/``0.4`` (``verificar ... contra ...``) e desmontagem de
  executáveis (``desmontar ... para ...``);
- resolve automaticamente o nível da linguagem, a arquitetura (``arquitetura``) e o modelo
  de processador (``modelo``) em ``perfis_processador/``;
- garante que o terminal está configurado em codificação universal de texto antes
  de imprimir qualquer diagnóstico ou relatório pedagógico.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from lusocodigo.ferramentas.analisador_comandos import (
    _FORMATOS_CANONICOS as _FORMATOS_CANONICOS,
    _NIVEIS_OPCOES as _NIVEIS_OPCOES,
    _NOMES_PUBLICOS_FORMATOS as _NOMES_PUBLICOS_FORMATOS,
    ComandoCLI as ComandoCLI,
    _formatar_ajuda_geral as _formatar_ajuda_geral,
    _norm_kw as _norm_kw,
    _normalizar_formato_cli as _normalizar_formato_cli,
    analisar_argumentos_cli as analisar_argumentos_cli,
)

from lusocodigo.empacotadores.binario_puro import gravar_binario_puro, gravar_intel_hex
from lusocodigo.empacotadores.leitor_binarios import ler_imagem_binaria
from lusocodigo.empacotadores.executavel_linux import gravar_elf64_executavel
from lusocodigo.empacotadores.executavel_macos import gravar_macho64_executavel, gravar_macho64_objeto
from lusocodigo.empacotadores.executavel_android import gravar_executavel_android
from lusocodigo.empacotadores.executavel_web import gravar_executavel_web, gravar_modulo_web
from lusocodigo.empacotadores.objeto_windows import gravar_coff64_objeto
from lusocodigo.empacotadores.objeto_linux import gravar_elf64_objeto
from lusocodigo.empacotadores.executavel_windows import gravar_pe_executavel
from lusocodigo.ferramentas.dicionario_ortografico import (
    VocabularioLusoCodigo,
    detetar_nivel_codigo,
    remover_diacriticos,
)
from lusocodigo.ferramentas.raio_x import (
    comparar_com_referencia,
    converter_para_nivel,
    inspecionar_ascendente,
    inspecionar_descendente,
    verificar_contra_nivel03,
)
from lusocodigo.ferramentas.servidor_editor import executar_servidor_stdio
from lusocodigo.ferramentas.terminal_utf8 import configurar_terminal_utf8
from lusocodigo.nucleo.erros import ErroLusoCodigo, formatar_erro_com_contexto
from lusocodigo.nucleo.recursos import obter_diretorio_perfis, obter_diretorio_tabelas
from lusocodigo.nucleo.montador import (
    DiretivasCabecalho,
    PerfilCPUResolvido,
    _modulo_requerido_instrucao,
    _obter_metadados_arquitetura,
    carregar_tabela_para_perfil,
    extrair_diretivas_cabecalho,
    montar_codigo_fonte,
    resolver_perfil_cpu,
)
from lusocodigo.nucleo.nivel2 import compilar_ficheiro_nivel2
from lusocodigo.nucleo.nivel3 import compilar_ficheiro_nivel3
from lusocodigo.nucleo.simulador import simular_codigo_nivel1, simular_codigo_nivel2, simular_codigo_nivel3
from lusocodigo.nucleo.tabela import DefinicaoInstrucao, TabelaArquitetura, carregar_tabela_arquivo
from lusocodigo.nucleo.tradutor_classico import formatar_imagem_desmontada, importar_assembly_classico

_DIR_TABELAS_PADRAO = obter_diretorio_tabelas()
_DIR_PERFIS_PADRAO = obter_diretorio_perfis()


def _listar_modelos_disponiveis() -> list[str]:
    """Percorre `perfis_processador/` e devolve os nomes dos modelos de processador válidos."""
    if not _DIR_PERFIS_PADRAO.is_dir():
        return []
    modelos: list[str] = []
    for caminho in sorted(_DIR_PERFIS_PADRAO.glob("*.json")):
        if not caminho.is_file() or caminho.stem.startswith("esquema_"):
            continue
        try:
            resolver_perfil_cpu(caminho.stem, diretorio_perfis=_DIR_PERFIS_PADRAO)
        except ErroLusoCodigo:
            continue
        modelos.append(caminho.stem)
    return modelos


def _instrucao_permitida_no_perfil(
    mnem: str,
    perfil: PerfilCPUResolvido,
    instrucoes_meta: dict[str, dict[str, Any]],
) -> bool:
    """Verifica se uma instrução está ativa no modelo de processador selecionado."""
    desativados = {remover_diacriticos(m).casefold() for m in perfil.circuitos_desativados}
    if remover_diacriticos(mnem).casefold() in desativados:
        return False
    mod_req = _modulo_requerido_instrucao(mnem, instrucoes_meta)
    if mod_req is not None:
        if mod_req in perfil.circuitos_desativados:
            return False
        if mod_req not in perfil.modulos_ativos and mnem not in perfil.circuitos_extra:
            return False
    return True


def _carregar_definicao_instrucao_desativada(
    arquitetura: str,
    mnem_alvo: str,
    instrucoes_meta: dict[str, dict[str, Any]],
) -> tuple[str, DefinicaoInstrucao] | None:
    """Carrega a definição de uma instrução desativada para a poder documentar na ajuda."""
    cam_base = _DIR_TABELAS_PADRAO / f"{arquitetura}.json"
    if not cam_base.is_file():
        return None
    mod_req = _modulo_requerido_instrucao(mnem_alvo, instrucoes_meta)
    extensoes = [mod_req] if mod_req is not None else None
    try:
        tabela_ext = carregar_tabela_arquivo(cam_base, extensoes_extras=extensoes)
    except (ErroLusoCodigo, OSError):
        return None
    inst_norm = remover_diacriticos(mnem_alvo).casefold()
    for mnem, def_inst in tabela_ext.instrucoes.items():
        if remover_diacriticos(mnem).casefold() == inst_norm:
            return mnem, def_inst
    return None


def _formatar_ajuda_modelo(
    modelo: str | None,
    categoria: str | None = None,
    instrucao: str | None = None,
) -> str:
    """Formata a ajuda detalhada de um modelo de processador ou lista os modelos disponíveis."""
    if modelo is None or modelo.strip().casefold() == "todos":
        if categoria is not None or instrucao is not None:
            raise ErroLusoCodigo(
                "Indique um modelo específico com 'modelo <nome>' ao utilizar 'categoria' ou 'instrucao'."
            )
        modelos = _listar_modelos_disponiveis()
        if not modelos:
            return "Não foram encontrados perfis de processador disponíveis.\n"
        linhas = [
            "=== MODELOS DE PROCESSADOR DISPONÍVEIS ===",
            "Utilize 'lusocodigo ajuda modelo <nome>' para consultar os detalhes de um modelo.",
            "Utilize 'lusocodigo ajuda comandos' para ver todos os comandos da consola.",
            "",
        ]
        for nome in modelos:
            perfil = resolver_perfil_cpu(nome, diretorio_perfis=_DIR_PERFIS_PADRAO)
            heranca = f" (herda de {perfil.herda_de})" if perfil.herda_de else ""
            linhas.append(f"  - {perfil.modelo}: arquitetura {perfil.arquitetura}{heranca}")
        return "\n".join(linhas) + "\n"

    perfil = resolver_perfil_cpu(modelo, diretorio_perfis=_DIR_PERFIS_PADRAO)
    tabela = carregar_tabela_para_perfil(perfil)
    instrucoes_meta, _ = _obter_metadados_arquitetura(
        perfil.arquitetura, str(_DIR_TABELAS_PADRAO.resolve())
    )
    desativados = {m.casefold() for m in perfil.circuitos_desativados}
    desativados_norm = {remover_diacriticos(m).casefold(): m for m in perfil.circuitos_desativados}

    modulos_txt = ", ".join(perfil.modulos_ativos) if perfil.modulos_ativos else "(nenhum)"
    extra_txt = ", ".join(perfil.circuitos_extra) if perfil.circuitos_extra else "(nenhum)"
    desat_txt = ", ".join(perfil.circuitos_desativados) if perfil.circuitos_desativados else "(nenhum)"

    linhas = [
        f"=== AJUDA DO MODELO DE PROCESSADOR: {perfil.modelo} ===",
        f"Arquitetura          : {tabela.metadados.nome_completo} ({perfil.arquitetura})",
        f"Herança              : {perfil.herda_de or '(nenhuma)'}",
        f"Módulos ativos       : {modulos_txt}",
        f"Circuitos adicionais : {extra_txt}",
        f"Circuitos desativados: {desat_txt}",
    ]

    if instrucao is not None:
        inst_norm = remover_diacriticos(instrucao).casefold()
        encontrada = next(
            (
                (mnem, def_inst)
                for mnem, def_inst in tabela.instrucoes.items()
                if remover_diacriticos(mnem).casefold() == inst_norm
            ),
            None,
        )
        if encontrada is None and inst_norm in desativados_norm:
            mnem_desat = desativados_norm[inst_norm]
            encontrada_desat = _carregar_definicao_instrucao_desativada(
                perfil.arquitetura, mnem_desat, instrucoes_meta
            )
            if encontrada_desat is not None:
                encontrada = encontrada_desat
            else:
                linhas.append(f"Instrução            : {mnem_desat} (desativada neste modelo)")
                return "\n".join(linhas) + "\n"

        if encontrada is None:
            linhas.append(f"Instrução '{instrucao}': não disponível no modelo '{perfil.modelo}'.")
            return "\n".join(linhas) + "\n"

        mnem, def_inst = encontrada
        permitida = _instrucao_permitida_no_perfil(mnem, perfil, instrucoes_meta)
        if mnem.casefold() in desativados or inst_norm in desativados_norm:
            estado = "desativada neste modelo"
        elif not permitida:
            linhas.append(f"Instrução '{instrucao}': não disponível no modelo '{perfil.modelo}'.")
            return "\n".join(linhas) + "\n"
        else:
            estado = "ativa neste modelo"
        linhas.extend(
            [
                f"Instrução            : {mnem} ({estado})",
                f"Categoria            : {def_inst.categoria}",
                f"Descrição            : {def_inst.descricao}",
                f"Variantes ({len(def_inst.variantes)}):",
            ]
        )
        for var in def_inst.variantes:
            ops = ", ".join(
                f"{op.nome}: {op.tipo}"
                + (f" ({op.largura_bits} dígitos binários)" if op.largura_bits is not None else "")
                for op in var.operandos
            ) or "(sem operandos)"
            linhas.append(f"  - {var.identificador}: {ops}")
        return "\n".join(linhas) + "\n"

    cat_norm = remover_diacriticos(categoria).casefold() if categoria is not None else None
    instrucoes_ativas = [
        (mnem, def_inst.descricao)
        for mnem, def_inst in sorted(tabela.instrucoes.items(), key=lambda kv: kv[0])
        if _instrucao_permitida_no_perfil(mnem, perfil, instrucoes_meta)
        and (cat_norm is None or remover_diacriticos(def_inst.categoria).casefold() == cat_norm)
    ]

    titulo_lista = (
        f"Instruções disponíveis na categoria '{categoria}' ({len(instrucoes_ativas)}):"
        if categoria is not None
        else f"Instruções disponíveis ({len(instrucoes_ativas)}):"
    )
    linhas.append(titulo_lista)
    if not instrucoes_ativas:
        linhas.append("  (nenhuma instrução encontrada)")
    else:
        for mnem, desc in instrucoes_ativas:
            linhas.append(f"  - {mnem}: {desc}")
    return "\n".join(linhas) + "\n"


def _formatar_comparacao_modelos(modelo_a: str, modelo_b: str) -> str:
    """Compara dois modelos de processador quanto a módulos, circuitos exclusivos e desativados."""
    perfil_a = resolver_perfil_cpu(modelo_a, diretorio_perfis=_DIR_PERFIS_PADRAO)
    perfil_b = resolver_perfil_cpu(modelo_b, diretorio_perfis=_DIR_PERFIS_PADRAO)
    tabela_a = carregar_tabela_para_perfil(perfil_a)
    tabela_b = carregar_tabela_para_perfil(perfil_b)
    meta_a, _ = _obter_metadados_arquitetura(
        perfil_a.arquitetura, str(_DIR_TABELAS_PADRAO.resolve())
    )
    meta_b, _ = _obter_metadados_arquitetura(
        perfil_b.arquitetura, str(_DIR_TABELAS_PADRAO.resolve())
    )

    mod_a = list(perfil_a.modulos_ativos)
    mod_b = list(perfil_b.modulos_ativos)
    set_mod_a = set(mod_a)
    set_mod_b = set(mod_b)

    ativas_a = {
        m
        for m in tabela_a.instrucoes
        if _instrucao_permitida_no_perfil(m, perfil_a, meta_a)
    }
    ativas_b = {
        m
        for m in tabela_b.instrucoes
        if _instrucao_permitida_no_perfil(m, perfil_b, meta_b)
    }

    exclusivos_a = sorted(ativas_a - ativas_b)
    exclusivos_b = sorted(ativas_b - ativas_a)

    linhas = [
        f"=== COMPARAÇÃO DE MODELOS DE PROCESSADOR: {perfil_a.modelo} vs {perfil_b.modelo} ===",
        f"Arquitetura ({perfil_a.modelo}): {tabela_a.metadados.nome_completo} ({perfil_a.arquitetura})",
        f"Arquitetura ({perfil_b.modelo}): {tabela_b.metadados.nome_completo} ({perfil_b.arquitetura})",
        "",
        "--- Módulos Ativos ---",
        f"  {perfil_a.modelo}: {', '.join(mod_a) if mod_a else '(nenhum)'}",
        f"  {perfil_b.modelo}: {', '.join(mod_b) if mod_b else '(nenhum)'}",
        f"  Comuns              : {', '.join(sorted(set_mod_a & set_mod_b)) or '(nenhum)'}",
        f"  Exclusivos de {perfil_a.modelo}: {', '.join(sorted(set_mod_a - set_mod_b)) or '(nenhum)'}",
        f"  Exclusivos de {perfil_b.modelo}: {', '.join(sorted(set_mod_b - set_mod_a)) or '(nenhum)'}",
        "",
        "--- Circuitos Exclusivos ---",
        f"  Exclusivos de {perfil_a.modelo} ({len(exclusivos_a)}): {', '.join(exclusivos_a) if exclusivos_a else '(nenhum)'}",
        f"  Exclusivos de {perfil_b.modelo} ({len(exclusivos_b)}): {', '.join(exclusivos_b) if exclusivos_b else '(nenhum)'}",
        "",
        "--- Circuitos Desativados ---",
        f"  {perfil_a.modelo}: {', '.join(sorted(perfil_a.circuitos_desativados)) or '(nenhum)'}",
        f"  {perfil_b.modelo}: {', '.join(sorted(perfil_b.circuitos_desativados)) or '(nenhum)'}",
    ]
    return "\n".join(linhas) + "\n"


def _carregar_alvo(
    alvo: str,
    extensoes_extras: Sequence[str] | None = None,
) -> TabelaArquitetura:
    """Carrega a tabela de arquitetura por identificador (por exemplo, `x86_64`) ou caminho de ficheiro."""
    caminho = Path(alvo)
    if caminho.suffix.lower() == ".json" or caminho.is_file():
        return carregar_tabela_arquivo(caminho, extensoes_extras=extensoes_extras)
    return carregar_tabela_arquivo(
        _DIR_TABELAS_PADRAO / f"{alvo}.json",
        extensoes_extras=extensoes_extras,
    )


def _formato_padrao_para_alvo(tabela: TabelaArquitetura) -> str:
    """Escolhe o formato binário por omissão adequado à arquitetura alvo."""
    if tabela.metadados.identificador == "x86_64":
        return "pe"
    if "elf" in tabela.formatos_binarios:
        return "elf"
    return "bin"


def _resolver_alvo_so(tabela: TabelaArquitetura, formato: str) -> str:
    """Determina o sistema operativo alvo a partir da arquitetura e do formato de saída."""
    id_arq = tabela.metadados.identificador
    if formato in {"macho", "macho-obj"}:
        return "macho"
    if id_arq == "arm64":
        return "linux_arm64"
    if id_arq == "riscv64":
        return "linux_riscv64"
    if formato in {"elf", "obj"}:
        return "linux_x86_64"
    return "windows_pe"


def _extensao_para_formato(formato: str) -> str:
    """Devolve a extensão de ficheiro associada ao formato binário escolhido."""
    return {
        "pe": ".exe",
        "elf": ".elf",
        "obj": ".o",
        "coff": ".obj",
        "macho": ".macho",
        "macho-obj": ".o",
        "web": ".html",
        "apk": ".apk",
        "wasm": ".wasm",
        "bin": ".bin",
        "hex": ".hex",
    }[formato]


def _resolver_tabela_e_perfil_cli(
    alvo_cli: str | None,
    modelo_cli: str | None,
    extensoes: Sequence[str] | None,
    codigo: str | None = None,
) -> tuple[TabelaArquitetura, PerfilCPUResolvido | None, DiretivasCabecalho]:
    """Resolve a tabela de arquitetura e o perfil de processador combinando argumentos e diretivas do ficheiro."""
    cabecalho = DiretivasCabecalho()
    if codigo is not None:
        try:
            cabecalho, _ = extrair_diretivas_cabecalho(codigo)
        except ErroLusoCodigo:
            cabecalho = DiretivasCabecalho()

    modelo_nome = modelo_cli
    if modelo_nome is None and cabecalho.modelo is not None:
        perfil_cab = resolver_perfil_cpu(cabecalho.modelo, diretorio_perfis=_DIR_PERFIS_PADRAO)
        if alvo_cli is None or perfil_cab.arquitetura == alvo_cli:
            modelo_nome = cabecalho.modelo
    if modelo_nome:
        perfil = resolver_perfil_cpu(modelo_nome, diretorio_perfis=_DIR_PERFIS_PADRAO)
        if alvo_cli is not None:
            tabela_base = _carregar_alvo(alvo_cli, extensoes)
            tabela = carregar_tabela_para_perfil(perfil, tabela_base=tabela_base)
        elif extensoes:
            exts = list(perfil.modulos_ativos)
            for ext in extensoes:
                if ext not in exts:
                    exts.append(ext)
            tabela = carregar_tabela_arquivo(
                _DIR_TABELAS_PADRAO / f"{perfil.arquitetura}.json",
                extensoes_extras=exts,
            )
        else:
            tabela = carregar_tabela_para_perfil(perfil)
        return tabela, perfil, cabecalho

    alvo_efetivo = alvo_cli or cabecalho.arquitetura or "x86_64"
    return _carregar_alvo(alvo_efetivo, extensoes), None, cabecalho


def executar_cli(argv: Sequence[str] | None = None) -> int:
    """Executa a interface de linha de comandos e devolve o código de saída (`0` indica sucesso)."""
    configurar_terminal_utf8()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    try:
        args = analisar_argumentos_cli(raw_argv)
    except ErroLusoCodigo as erro:
        print(f"Erro LusoCódigo: {erro}", file=sys.stderr)
        return 1

    # Subcomandos que não recebem um ficheiro de entrada diretamente.
    if args.subcomando == "ajuda_comandos":
        print(_formatar_ajuda_geral(), end="")
        return 0

    if args.subcomando == "servidor-editor":
        return executar_servidor_stdio()

    if args.subcomando == "ajuda":
        try:
            print(
                _formatar_ajuda_modelo(
                    args.modelo,
                    categoria=args.categoria,
                    instrucao=args.instrucao,
                ),
                end="",
            )
            return 0
        except ErroLusoCodigo as erro:
            print(f"Erro LusoCódigo: {erro}", file=sys.stderr)
            return 1

    if args.subcomando == "comparar":
        if args.modelos is None:
            print("Erro LusoCódigo: indique dois modelos para comparar.", file=sys.stderr)
            return 1
        try:
            print(_formatar_comparacao_modelos(args.modelos[0], args.modelos[1]), end="")
            return 0
        except ErroLusoCodigo as erro:
            print(f"Erro LusoCódigo: {erro}", file=sys.stderr)
            return 1

    # Subcomandos baseados num ficheiro fonte ou binário de entrada.
    if args.ficheiro is None:
        print("Erro: caminho de ficheiro em falta.", file=sys.stderr)
        return 1
    caminho: Path = args.ficheiro
    if not caminho.is_file():
        print(f"Erro: ficheiro não encontrado: {caminho}", file=sys.stderr)
        return 1

    codigo_contexto: str | None = None
    try:
        if args.subcomando == "compilar":
            if caminho.suffix.lower() != ".luso":
                raise ErroLusoCodigo(
                    f"Extensão de ficheiro inválida '{caminho.suffix}'. "
                    "Os ficheiros LusoCódigo devem usar a extensão '.luso'."
                )
            codigo = caminho.read_text(encoding="utf-8")
            codigo_contexto = codigo
            tabela, perfil, cabecalho = _resolver_tabela_e_perfil_cli(
                args.alvo, args.modelo, args.extensao, codigo=codigo
            )
            nivel_arg = str(args.nivel)
            if nivel_arg == "auto":
                if cabecalho.nivel in {"0.1", "0.2", "0.3", "0.4"}:
                    nivel_exib = cabecalho.nivel
                    nivel = 1
                else:
                    nivel = detetar_nivel_codigo(codigo)
                    nivel_exib = str(nivel)
            elif nivel_arg in {"0.1", "0.2", "0.3", "0.4"}:
                nivel_exib = nivel_arg
                nivel = 1
            else:
                nivel = int(nivel_arg)
                nivel_exib = str(nivel)

            formato = args.formato or _formato_padrao_para_alvo(tabela)
            if formato in {"web", "wasm", "apk"}:
                if nivel == 1:
                    raise ErroLusoCodigo(
                        "Os formatos 'executavel_web', 'executavel_android' e 'modulo_web' compilam programas de Nível 2 ou Nível 3."
                    )
                from lusocodigo.nucleo.nivel2.gerador_wasm import compilar_programa_n2_para_wasm
                from lusocodigo.nucleo.nivel2.sintatico_n2 import analisar_nivel2
                from lusocodigo.nucleo.nivel3.tradutor_n3 import traduzir_nivel3_para_nivel2

                codigo_n2 = (
                    traduzir_nivel3_para_nivel2(
                        codigo,
                        alvo_so="web",
                        diretorio_base=caminho.parent,
                        emitir_arranque=not args.biblioteca,
                    )
                    if nivel == 3
                    else codigo
                )
                prog_n2 = analisar_nivel2(codigo_n2)
                wasm_bytes = compilar_programa_n2_para_wasm(prog_n2)
                saida = args.saida or caminho.with_suffix(_extensao_para_formato(formato))
                titulo_app = caminho.stem.replace("_", " ").title()
                if formato == "web":
                    gravar_executavel_web(wasm_bytes, saida, titulo=titulo_app)
                elif formato == "apk":
                    gravar_executavel_android(wasm_bytes, saida, titulo=titulo_app)
                else:
                    gravar_modulo_web(wasm_bytes, saida)
                nome_fmt = _NOMES_PUBLICOS_FORMATOS.get(formato, formato)
                print(f"Compilado (Nível {nivel_exib}, wasm32, {nome_fmt}): {saida}")
                return 0

            alvo_so = _resolver_alvo_so(tabela, formato)

            if nivel == 1:
                codigo_mont = (
                    f".nível {nivel_exib}\n{codigo}"
                    if nivel_arg in {"0.1", "0.2", "0.3", "0.4"} and cabecalho.nivel is None
                    else codigo
                )
                resultado = montar_codigo_fonte(codigo_mont, tabela, perfil=perfil)
            elif nivel == 2:
                resultado = compilar_ficheiro_nivel2(
                    caminho,
                    tabela,
                    alvo_so=alvo_so,
                    emitir_arranque=not args.biblioteca,
                    otimizar=not args.sem_otimizacao,
                )
            else:
                resultado = compilar_ficheiro_nivel3(
                    caminho,
                    tabela,
                    alvo_so=alvo_so,
                    emitir_arranque=not args.biblioteca,
                    otimizar=not args.sem_otimizacao,
                )

            saida = args.saida or caminho.with_suffix(_extensao_para_formato(formato))

            if formato == "pe":
                gravar_pe_executavel(resultado, saida, ponto_entrada_simbolo=args.entrada)
            elif formato == "elf":
                gravar_elf64_executavel(resultado, saida, ponto_entrada_simbolo=args.entrada)
            elif formato == "obj":
                gravar_elf64_objeto(resultado, saida)
            elif formato == "coff":
                gravar_coff64_objeto(resultado, saida)
            elif formato == "macho":
                gravar_macho64_executavel(resultado, saida, ponto_entrada_simbolo=args.entrada)
            elif formato == "macho-obj":
                gravar_macho64_objeto(resultado, saida)
            elif formato == "bin":
                gravar_binario_puro(resultado, saida)
            elif formato == "hex":
                gravar_intel_hex(resultado, saida)

            nome_fmt = _NOMES_PUBLICOS_FORMATOS.get(formato, formato)
            print(f"Compilado (Nível {nivel_exib}, {tabela.metadados.identificador}, {nome_fmt}): {saida}")
            return 0

        if args.subcomando == "traduzir":
            para_efetivo = args.para or ("0.3" if args.de_ingles else "2")
            if not args.de_ingles and caminho.suffix.lower() != ".luso":
                raise ErroLusoCodigo(
                    f"Extensão inválida '{caminho.suffix}'. Use ficheiros '.luso' (ou indique 'de ingles')."
                )
            codigo_orig = caminho.read_text(encoding="utf-8")
            codigo_contexto = codigo_orig

            if args.de_ingles:
                tabela, perfil, _ = _resolver_tabela_e_perfil_cli(
                    args.alvo, args.modelo, args.extensao
                )
                modelo_efetivo = args.modelo or (perfil.modelo if perfil is not None else None)
                if para_efetivo in {"0.3", "0.4"}:
                    codigo_convertido = importar_assembly_classico(
                        codigo_orig,
                        tabela=tabela,
                        modelo=modelo_efetivo,
                        nivel_destino=para_efetivo,
                        usar_preposicoes=args.preposicoes,
                    )
                else:
                    codigo_03 = importar_assembly_classico(
                        codigo_orig,
                        tabela=tabela,
                        modelo=modelo_efetivo,
                        nivel_destino="0.3",
                    )
                    codigo_convertido = converter_para_nivel(
                        codigo_03,
                        nivel_destino=para_efetivo,
                        tabela=tabela,
                        modelo=modelo_efetivo,
                        visual=args.visual,
                        usar_preposicoes=args.preposicoes,
                        diretorio_base=caminho.parent,
                    )
            else:
                tabela, perfil, cabecalho = _resolver_tabela_e_perfil_cli(
                    args.alvo, args.modelo, args.extensao, codigo=codigo_orig
                )
                modelo_efetivo = args.modelo or (perfil.modelo if perfil is not None else cabecalho.modelo)
                codigo_convertido = converter_para_nivel(
                    codigo_orig,
                    nivel_destino=para_efetivo,
                    tabela=tabela,
                    modelo=modelo_efetivo,
                    visual=args.visual,
                    usar_preposicoes=args.preposicoes,
                    diretorio_base=caminho.parent,
                )
            if args.saida is not None:
                args.saida.parent.mkdir(parents=True, exist_ok=True)
                args.saida.write_text(codigo_convertido, encoding="utf-8")
                rotulo_dest = "inglês clássico" if para_efetivo == "ingles" else f"Nível {para_efetivo}"
                print(f"Traduzido para {rotulo_dest}: {args.saida}")
            else:
                print(codigo_convertido, end="")
            return 0

        if args.subcomando == "verificar":
            vocab = VocabularioLusoCodigo()
            codigo = caminho.read_text(encoding="utf-8")
            codigo_contexto = codigo
            tabela, perfil, cabecalho_ver = _resolver_tabela_e_perfil_cli(
                args.alvo, args.modelo, args.extensao, codigo=codigo
            )
            id_alvo = tabela.metadados.identificador
            modelo_efetivo = args.modelo or (perfil.modelo if perfil is not None else cabecalho_ver.modelo)

            if args.contra is not None:
                if not args.contra.is_file():
                    raise ErroLusoCodigo(f"Ficheiro de referência não encontrado: {args.contra}")
                codigo_ref = args.contra.read_text(encoding="utf-8")
                iguais, mensagem = comparar_com_referencia(
                    codigo,
                    codigo_ref,
                    tabela=tabela,
                    modelo=modelo_efetivo,
                    diretorio_base=caminho.parent,
                    diretorio_ref=args.contra.parent,
                )
                if iguais:
                    print(mensagem)
                    return 0
                print(mensagem, file=sys.stderr)
                return 1

            nivel_ver = cabecalho_ver.nivel if args.nivel == "auto" else args.nivel
            if nivel_ver in {"0.1", "0.2"}:
                verificar_contra_nivel03(
                    codigo,
                    tabela=tabela,
                    modelo=modelo_efetivo,
                    diretorio_base=caminho.parent,
                )
                modelo_txt = f", modelo '{modelo_efetivo}'" if modelo_efetivo else ""
                print(
                    f"Sem erros (Nível {nivel_ver} verificado contra Nível 0.3 em {id_alvo}{modelo_txt}): {caminho}"
                )
                return 0

            if args.extensao or perfil is not None:
                vocab.tabelas[id_alvo] = tabela
                for mnem, def_inst in tabela.instrucoes.items():
                    vocab._registar(mnem, "instrucao", def_inst.descricao)
                for reg_esp, def_reg in tabela.registos_especificos.items():
                    vocab._registar(reg_esp, "registo", def_reg.descricao or "")
            diags = vocab.analisar_documento(
                codigo,
                nivel=args.nivel,
                identificador_alvo=id_alvo,
                diretorio_base=caminho.parent,
                perfil=perfil,
            )
            if not diags:
                print(f"Sem erros: {caminho}")
                return 0
            for d in diags:
                print(f"{caminho}:{d.linha + 1}:{d.col_inicio + 1}: {d.mensagem}", file=sys.stderr)
            return 1

        if args.subcomando == "corrigir":
            vocab = VocabularioLusoCodigo()
            original = caminho.read_text(encoding="utf-8")
            corrigido = vocab.corrigir_texto_completo(original)
            if args.aplicar:
                caminho.write_text(corrigido, encoding="utf-8")
                print(f"Acentuação corrigida em: {caminho}")
            else:
                print(corrigido, end="")
            return 0

        if args.subcomando == "inspecionar":
            codigo = caminho.read_text(encoding="utf-8")
            codigo_contexto = codigo
            tabela, _, cabecalho = _resolver_tabela_e_perfil_cli(
                args.alvo, args.modelo, args.extensao, codigo=codigo
            )
            codigo_insp = (
                f".modelo {args.modelo}\n{codigo}"
                if args.modelo and cabecalho.modelo is None and (args.nivel in {"0.3", "0.4"} or cabecalho.nivel in {"0.3", "0.4"})
                else codigo
            )
            relatorio = inspecionar_descendente(
                codigo_insp,
                tabela,
                nivel=args.nivel,
                diretorio_base=caminho.parent,
                binario_visual=args.visual,
            )
            print(relatorio, end="")
            return 0

        if args.subcomando == "simular":
            codigo_orig = caminho.read_text(encoding="utf-8")
            codigo_contexto = codigo_orig
            tabela, _, cabecalho = _resolver_tabela_e_perfil_cli(
                args.alvo, args.modelo, args.extensao, codigo=codigo_orig
            )
            nivel_arg = str(args.nivel)
            if nivel_arg == "auto":
                if cabecalho.nivel in {"0.1", "0.2"}:
                    raise ErroLusoCodigo(
                        f"Simulação passo-a-passo não suportada diretamente para o Nível {cabecalho.nivel}."
                    )
                nivel = detetar_nivel_codigo(codigo_orig)
            elif nivel_arg in {"0.1", "0.2"}:
                raise ErroLusoCodigo(
                    f"Simulação passo-a-passo não suportada diretamente para o Nível {nivel_arg}."
                )
            elif nivel_arg in {"0.3", "0.4"}:
                nivel = 1
            else:
                nivel = int(nivel_arg)

            if nivel == 1:
                codigo_sim = codigo_orig
                if nivel_arg in {"0.3", "0.4"} and cabecalho.nivel is None:
                    codigo_sim = f".nível {nivel_arg}\n{codigo_sim}"
                if args.modelo and cabecalho.modelo is None and (nivel_arg in {"0.3", "0.4"} or cabecalho.nivel in {"0.3", "0.4"}):
                    codigo_sim = f".modelo {args.modelo}\n{codigo_sim}"
                res_sim = simular_codigo_nivel1(codigo_sim, tabela, passos_max=args.passos_max)
            elif nivel == 2:
                res_sim = simular_codigo_nivel2(
                    codigo_orig,
                    tabela,
                    passos_max=args.passos_max,
                    diretorio_base=caminho.parent,
                )
            else:
                res_sim = simular_codigo_nivel3(
                    codigo_orig,
                    tabela,
                    passos_max=args.passos_max,
                    diretorio_base=caminho.parent,
                )
            acc_nome = tabela.registos_universais.get("acumulador")
            acc_val = res_sim.estado.registos.get(acc_nome, 0) if acc_nome else 0
            print(
                f"Simulação ({tabela.metadados.identificador}): "
                f"{res_sim.passos_executados} passo(s), acumulador={acc_val}, "
                f"normal={res_sim.parou_normalmente}"
            )
            if args.rastreio:
                passos_rastreio: Sequence[Any] = getattr(
                    res_sim, "rastreio", getattr(res_sim, "trace", ())
                )
                for p in passos_rastreio:
                    print(f"  #{p.passo:04d} PC={p.pc_antes}->{p.pc_depois} {p.mnemonica}")
            return 0

        if args.subcomando == "desmontar":
            base = int(str(args.base), 0)
            dados_bin = caminho.read_bytes()
            imagem = ler_imagem_binaria(dados_bin, endereco_base_padrao=base)
            alvo_efetivo = args.alvo or imagem.arquitetura_inferida
            tabela, perfil, _ = _resolver_tabela_e_perfil_cli(alvo_efetivo, args.modelo, args.extensao)
            modelo_efetivo = args.modelo or (perfil.modelo if perfil is not None else None)

            nivel_desm = args.para or "raiox"
            if nivel_desm == "raiox":
                if imagem.regioes_executaveis:
                    reg0 = imagem.regioes_executaveis[0]
                    relatorio = inspecionar_ascendente(
                        reg0.dados,
                        tabela,
                        endereco_base=reg0.endereco_virtual,
                        simbolos=imagem.simbolos or None,
                        incluir_mapa_bits=args.largura_bits,
                    )
                else:
                    relatorio = inspecionar_ascendente(
                        dados_bin,
                        tabela,
                        endereco_base=base,
                        incluir_mapa_bits=args.largura_bits,
                    )
                saida_txt = relatorio
            else:
                saida_txt = formatar_imagem_desmontada(
                    imagem,
                    tabela,
                    nivel_saida=nivel_desm,
                    modelo=modelo_efetivo,
                    usar_preposicoes=args.preposicoes,
                )

            if args.saida is not None:
                args.saida.parent.mkdir(parents=True, exist_ok=True)
                args.saida.write_text(saida_txt, encoding="utf-8")
                formato_pub = _NOMES_PUBLICOS_FORMATOS.get(imagem.formato, imagem.formato)
                print(f"Desmontado ({formato_pub}, {nivel_desm}): {args.saida}")
            else:
                print(saida_txt, end="")
            return 0

    except ErroLusoCodigo as erro:
        if codigo_contexto is not None:
            print(
                f"Erro LusoCódigo: {formatar_erro_com_contexto(erro, codigo_contexto, str(caminho))}",
                file=sys.stderr,
            )
        else:
            print(f"Erro LusoCódigo: {erro}", file=sys.stderr)
        return 1
    except (ValueError, OSError, UnicodeDecodeError) as erro:
        print(f"Erro LusoCódigo: {erro}", file=sys.stderr)
        return 1

    return 1


def main() -> None:
    """Ponto de entrada do comando `lusocodigo` instalado no sistema."""
    configurar_terminal_utf8()
    raise SystemExit(executar_cli())


if __name__ == "__main__":
    main()
