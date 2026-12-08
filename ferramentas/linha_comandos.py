"""Interface de linha de comandos oficial do compilador LusoCódigo (`.luso`).

Este módulo é o ponto de entrada principal para quem utiliza o compilador no terminal:
- interpreta subcomandos (`compilar`, `traduzir`, `verificar`, `corrigir`, `inspecionar`,
  `simular`, `desmontar`, `servidor-editor`, `ajuda` e `comparar`);
- permite converter livremente entre níveis (`3 → 2 → 1 ↔ 0.3 ↔ 0.2 ↔ 0.1`) via `traduzir`
  (sem alterar o ficheiro original; imprime no terminal ou grava novo ficheiro com `-o`),
  incluindo binário visual em texto (`--visual`) e verificação de `0.1`/`0.2` contra `0.3`
  (`verificar` / `--contra`);
- resolve automaticamente o nível da linguagem, a arquitetura alvo (`--alvo`) e o modelo de
  processador (`--modelo`) em `perfis_processador/`;
- garante que o terminal está configurado em codificação universal de texto antes
  de imprimir qualquer diagnóstico ou relatório pedagógico.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from empacotadores.binario_puro import gravar_binario_puro, gravar_intel_hex
from empacotadores.executavel_linux import gravar_elf64_executavel
from empacotadores.executavel_macos import gravar_macho64_executavel, gravar_macho64_objeto
from empacotadores.objeto_windows import gravar_coff64_objeto
from empacotadores.objeto_linux import gravar_elf64_objeto
from empacotadores.executavel_windows import gravar_pe_executavel
from ferramentas.dicionario_ortografico import (
    VocabularioLusoCodigo,
    detetar_nivel_codigo,
    remover_diacriticos,
)
from ferramentas.raio_x import (
    comparar_com_referencia,
    converter_para_nivel,
    inspecionar_ascendente,
    inspecionar_descendente,
    verificar_contra_nivel03,
)
from ferramentas.servidor_editor import executar_servidor_stdio
from ferramentas.terminal_utf8 import configurar_terminal_utf8
from nucleo.erros import ErroLusoCodigo, formatar_erro_com_contexto
from nucleo.montador import (
    DiretivasCabecalho,
    PerfilCPUResolvido,
    _modulo_requerido_instrucao,
    _obter_metadados_arquitetura,
    carregar_tabela_para_perfil,
    extrair_diretivas_cabecalho,
    montar_codigo_fonte,
    resolver_perfil_cpu,
)
from nucleo.nivel2 import compilar_ficheiro_nivel2
from nucleo.nivel3 import compilar_ficheiro_nivel3, traduzir_nivel3_para_nivel2
from nucleo.simulador import simular_codigo_nivel1, simular_codigo_nivel2, simular_codigo_nivel3
from nucleo.tabela import DefinicaoInstrucao, TabelaArquitetura, carregar_tabela_arquivo

_DIR_TABELAS_PADRAO = Path(__file__).resolve().parent.parent / "tabelas_arquitetura"
_DIR_PERFIS_PADRAO = Path(__file__).resolve().parent.parent / "perfis_processador"
_NIVEIS_OPCOES: list[str] = ["auto", "0.1", "0.2", "0.3", "1", "2", "3"]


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
                "Indique um modelo específico com '--modelo <nome>' ao utilizar '--categoria' ou '--instrucao'."
            )
        modelos = _listar_modelos_disponiveis()
        if not modelos:
            return "Não foram encontrados perfis de processador disponíveis.\n"
        linhas = [
            "=== MODELOS DE PROCESSADOR DISPONÍVEIS ===",
            "Utilize 'lusocodigo ajuda --modelo <nome>' para consultar os detalhes de um modelo.",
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
                + (f" ({op.largura_bits} bits)" if op.largura_bits is not None else "")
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


def construir_parser() -> argparse.ArgumentParser:
    """Constrói o analisador de argumentos da interface de linha de comandos `lusocodigo`."""
    parser = argparse.ArgumentParser(
        prog="lusocodigo",
        description="Compilador multinível LusoCódigo (.luso) em Português de Portugal Clássico.",
    )
    sub = parser.add_subparsers(dest="subcomando", required=True)

    p_comp = sub.add_parser("compilar", help="Compila um ficheiro .luso para executável ou binário.")
    p_comp.add_argument("ficheiro", type=Path, help="Caminho para o ficheiro fonte (.luso).")
    p_comp.add_argument(
        "--alvo",
        default=None,
        help="Arquitetura alvo ('x86_64', 'arm64' ou caminho para tabela .json; por omissão: diretiva ou x86_64).",
    )
    p_comp.add_argument(
        "--modelo",
        default=None,
        help="Modelo de processador em perfis_processador/ (ex.: x86_64_moderno).",
    )
    p_comp.add_argument(
        "--nivel",
        choices=_NIVEIS_OPCOES,
        default="auto",
        help="Nível da linguagem (por omissão: auto).",
    )
    p_comp.add_argument(
        "--formato",
        choices=["pe", "elf", "obj", "coff", "macho", "macho-obj", "bin", "hex"],
        default=None,
        help="Formato de saída (pe, elf, obj, coff, macho, macho-obj, bin, hex).",
    )
    p_comp.add_argument("-o", "--saida", type=Path, default=None, help="Ficheiro de saída.")
    p_comp.add_argument("--entrada", default=None, help="Etiqueta de ponto de entrada (Nível 1).")
    p_comp.add_argument(
        "--extensao",
        action="append",
        default=None,
        help="Módulo JSON de extensão adicional a compor sobre a arquitetura alvo.",
    )
    p_comp.add_argument(
        "--biblioteca",
        action="store_true",
        default=False,
        help="Compila como biblioteca objeto sem exigir função 'principal' nem arranque.",
    )
    p_comp.add_argument(
        "--sem-otimizacao",
        "--sem-otimização",
        dest="sem_otimizacao",
        action="store_true",
        default=False,
        help="Desativa as otimizações de IR/AST Nível 2.",
    )

    p_trad = sub.add_parser(
        "traduzir",
        help="Converte diretamente um ficheiro (.luso) entre níveis (3 -> 2 -> 1 -> 0.3 -> 0.2 -> 0.1).",
    )
    p_trad.add_argument("ficheiro", type=Path, help="Caminho para o ficheiro fonte (.luso).")
    p_trad.add_argument(
        "--para",
        choices=["2", "1", "0.3", "0.2", "0.1"],
        default="2",
        help="Nível de destino da conversão pedagógica (por omissão: 2).",
    )
    p_trad.add_argument("--alvo", "--arquitetura", dest="alvo", default=None, help="Arquitetura alvo.")
    p_trad.add_argument("--modelo", default=None, help="Modelo de processador.")
    p_trad.add_argument("--extensao", action="append", default=None, help="Extensão JSON adicional.")
    p_trad.add_argument(
        "--visual",
        action="store_true",
        help="No Nível 0.1, inclui representação binária visual gráfica em texto (█/░).",
    )
    p_trad.add_argument("-o", "--saida", type=Path, default=None, help="Ficheiro .luso de saída.")

    p_ver = sub.add_parser("verificar", help="Verifica ortografia, erros de compilação ou equivalência 0.1/0.2 com 0.3.")
    p_ver.add_argument("ficheiro", type=Path, help="Caminho para o ficheiro fonte (.luso).")
    p_ver.add_argument("--alvo", "--arquitetura", dest="alvo", default=None, help="Arquitetura alvo para validação.")
    p_ver.add_argument("--modelo", default=None, help="Modelo de processador para validação.")
    p_ver.add_argument(
        "--contra",
        type=Path,
        default=None,
        help="Ficheiro .luso de referência (ex.: Nível 0.3) para verificar equivalência 1-para-1.",
    )
    p_ver.add_argument(
        "--nivel",
        choices=_NIVEIS_OPCOES,
        default="auto",
        help="Nível da linguagem.",
    )
    p_ver.add_argument(
        "--extensao",
        action="append",
        default=None,
        help="Módulo JSON de extensão adicional a compor sobre a arquitetura alvo.",
    )

    p_cor = sub.add_parser("corrigir", help="Corrige automaticamente a acentuação de um ficheiro .luso.")
    p_cor.add_argument("ficheiro", type=Path, help="Caminho para o ficheiro fonte (.luso).")
    p_cor.add_argument(
        "--aplicar",
        action="store_true",
        help="Grava as correções diretamente no ficheiro original.",
    )

    p_insp = sub.add_parser("inspecionar", help="Gera relatório Raio-X Pedagógico (código, binário e bits).")
    p_insp.add_argument("ficheiro", type=Path, help="Caminho para o ficheiro fonte (.luso).")
    p_insp.add_argument("--alvo", "--arquitetura", dest="alvo", default=None, help="Arquitetura alvo.")
    p_insp.add_argument("--modelo", default=None, help="Modelo de processador.")
    p_insp.add_argument("--nivel", choices=_NIVEIS_OPCOES, default="auto", help="Nível da linguagem.")
    p_insp.add_argument("--extensao", action="append", default=None, help="Extensão JSON adicional.")
    p_insp.add_argument(
        "--visual",
        action="store_true",
        help="Inclui representação binária visual gráfica em texto (█/░) no relatório.",
    )

    p_sim = sub.add_parser("simular", help="Simula passo-a-passo um programa Nível 1, 2 ou 3.")
    p_sim.add_argument("ficheiro", type=Path, help="Caminho para o ficheiro fonte (.luso).")
    p_sim.add_argument("--alvo", default=None, help="Arquitetura alvo.")
    p_sim.add_argument("--modelo", default=None, help="Modelo de processador.")
    p_sim.add_argument("--nivel", choices=_NIVEIS_OPCOES, default="auto", help="Nível (0.3, 1, 2 ou 3).")
    p_sim.add_argument("--passos-max", type=int, default=200000, help="Limite de passos.")
    p_sim.add_argument("--rastreio", action="store_true", help="Imprime o rasto passo-a-passo.")
    p_sim.add_argument("--extensao", action="append", default=None, help="Extensão JSON adicional.")

    p_des = sub.add_parser("desmontar", help="Desmonta um binário puro (.bin) na cadeia ascendente 0.1 -> 0.2 -> 0.3 -> 1.")
    p_des.add_argument("ficheiro", type=Path, help="Caminho para o ficheiro binário (.bin).")
    p_des.add_argument("--alvo", "--arquitetura", dest="alvo", default=None, help="Arquitetura alvo.")
    p_des.add_argument("--modelo", default=None, help="Modelo de processador.")
    p_des.add_argument("--base", default="0x0", help="Endereço base em hexadecimal ou decimal (por omissão: 0x0).")
    p_des.add_argument("--largura-bits", action="store_true", help="Inclui o mapa de campos de bits por instrução.")
    p_des.add_argument("--extensao", action="append", default=None, help="Extensão JSON adicional.")

    sub.add_parser("servidor-editor", help="Inicia o servidor LSP (stdio) para editores e IDEs.")

    p_ajuda = sub.add_parser(
        "ajuda",
        help="Apresenta informação sobre os modelos de processador disponíveis.",
    )
    p_ajuda.add_argument(
        "--modelo",
        default=None,
        help="Nome do modelo de processador a consultar (ou 'todos' para listar todos).",
    )
    p_ajuda.add_argument(
        "--categoria",
        default=None,
        help="Filtra as instruções por categoria (ex.: aritmetica, vetor, criptografia).",
    )
    p_ajuda.add_argument(
        "--instrucao",
        default=None,
        help="Apresenta os detalhes de uma instrução específica do modelo.",
    )

    p_comp_mod = sub.add_parser(
        "comparar",
        help="Compara dois modelos de processador (módulos, circuitos exclusivos e desativados).",
    )
    p_comp_mod.add_argument(
        "--modelos",
        nargs=2,
        metavar=("MODELO_A", "MODELO_B"),
        required=True,
        help="Dois modelos de processador a comparar.",
    )
    return parser


def executar_cli(argv: Sequence[str] | None = None) -> int:
    """Executa a interface de linha de comandos e devolve o código de saída (`0` indica sucesso)."""
    configurar_terminal_utf8()
    parser = construir_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    # Subcomandos que não recebem um ficheiro de entrada diretamente.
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
        try:
            print(_formatar_comparacao_modelos(args.modelos[0], args.modelos[1]), end="")
            return 0
        except ErroLusoCodigo as erro:
            print(f"Erro LusoCódigo: {erro}", file=sys.stderr)
            return 1

    # Subcomandos baseados num ficheiro fonte ou binário de entrada.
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
                if cabecalho.nivel in {"0.1", "0.2", "0.3"}:
                    nivel_exib = cabecalho.nivel
                    nivel = 1
                else:
                    nivel = detetar_nivel_codigo(codigo)
                    nivel_exib = str(nivel)
            elif nivel_arg in {"0.1", "0.2", "0.3"}:
                nivel_exib = nivel_arg
                nivel = 1
            else:
                nivel = int(nivel_arg)
                nivel_exib = str(nivel)

            formato = args.formato or _formato_padrao_para_alvo(tabela)
            alvo_so = _resolver_alvo_so(tabela, formato)

            if nivel == 1:
                codigo_mont = (
                    f".nível {nivel_exib}\n{codigo}"
                    if nivel_arg in {"0.1", "0.2", "0.3"} and cabecalho.nivel is None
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

            print(f"Compilado (Nível {nivel_exib}, {tabela.metadados.identificador}, {formato}): {saida}")
            return 0

        if args.subcomando == "traduzir":
            if caminho.suffix.lower() != ".luso":
                raise ErroLusoCodigo(
                    f"Extensão inválida '{caminho.suffix}'. Use ficheiros '.luso'."
                )
            codigo_orig = caminho.read_text(encoding="utf-8")
            codigo_contexto = codigo_orig
            if args.para == "2":
                codigo_convertido = traduzir_nivel3_para_nivel2(
                    codigo_orig,
                    diretorio_base=caminho.parent,
                )
            else:
                tabela, perfil, cabecalho = _resolver_tabela_e_perfil_cli(
                    args.alvo, args.modelo, args.extensao, codigo=codigo_orig
                )
                modelo_efetivo = args.modelo or (perfil.modelo if perfil is not None else cabecalho.modelo)
                codigo_convertido = converter_para_nivel(
                    codigo_orig,
                    nivel_destino=args.para,
                    tabela=tabela,
                    modelo=modelo_efetivo,
                    visual=args.visual,
                    diretorio_base=caminho.parent,
                )
            if args.saida is not None:
                args.saida.parent.mkdir(parents=True, exist_ok=True)
                args.saida.write_text(codigo_convertido, encoding="utf-8")
                print(f"Traduzido para Nível {args.para}: {args.saida}")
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
                if args.modelo and cabecalho.modelo is None and (args.nivel == "0.3" or cabecalho.nivel == "0.3")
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
            elif nivel_arg == "0.3":
                nivel = 1
            else:
                nivel = int(nivel_arg)

            if nivel == 1:
                codigo_sim = (
                    f".nível 0.3\n{codigo_orig}"
                    if nivel_arg == "0.3" and cabecalho.nivel is None
                    else codigo_orig
                )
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
            tabela, _, _ = _resolver_tabela_e_perfil_cli(args.alvo, args.modelo, args.extensao)
            base = int(str(args.base), 0)
            dados_bin = caminho.read_bytes()
            relatorio = inspecionar_ascendente(
                dados_bin,
                tabela,
                endereco_base=base,
                incluir_mapa_bits=args.largura_bits,
            )
            print(relatorio, end="")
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
