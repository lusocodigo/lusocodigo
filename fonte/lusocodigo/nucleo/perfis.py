"""Diretivas de cabeçalho e resolução de perfis de unidade central de processamento e tabelas modulares.

Antes de montar um programa de Nível 0.x ou Nível 1, o compilador lê as diretivas
de cabeçalho (`.nível`, `.arquitetura`, `.modelo`, `.global`) e resolve qual o
perfil exato de processador em `perfis_processador/`. Um perfil pode herdar de outro
(`herda_de`), ativar módulos de extensão (`modulos_ativos`), ativar instruções
isoladas (`circuitos_extra`) ou desativar circuitos (`circuitos_desativados`).
"""

from __future__ import annotations

import functools
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lusocodigo.nucleo.erros import ErroCodificacao, ErroSintatico, ErroTabelaArquitetura
from lusocodigo.nucleo.recursos import obter_diretorio_perfis, obter_diretorio_tabelas
from lusocodigo.nucleo.tabela import (
    TabelaArquitetura,
    _aplicar_modulos_base,
    _ler_json_tabela,
    _mesclar_fragmento_dados,
    _resolver_caminho_extensao,
    carregar_tabela_arquivo,
    carregar_tabela_dados,
)

NIVEIS_SUPORTADOS: tuple[str, ...] = ("0.1", "0.2", "0.3", "0.4", "1", "2", "3")
_DIR_PERFIS_PADRAO = obter_diretorio_perfis()
_DIR_TABELAS_PADRAO = obter_diretorio_tabelas()


@dataclass(frozen=True)
class DiretivasCabecalho:
    """Diretivas de configuração extraídas do código-fonte LusoCódigo."""

    nivel: str | None = None
    arquitetura: str | None = None
    modelo: str | None = None
    linha_nivel: int = 1
    linha_arquitetura: int = 1
    linha_modelo: int = 1
    simbolos_globais: tuple[str, ...] = ()


@dataclass(frozen=True)
class PerfilCPUResolvido:
    """Perfil de processador resolvido após herança e subtração de circuitos desativados."""

    modelo: str
    arquitetura: str
    modulos_ativos: tuple[str, ...]
    circuitos_extra: tuple[str, ...]
    circuitos_desativados: tuple[str, ...]
    herda_de: str | None = None


def _unir_ordenado(*sequencias: Iterable[str]) -> tuple[str, ...]:
    """Une múltiplas sequências preservando a ordem da primeira ocorrência sem duplicados."""
    resultado: list[str] = []
    vistos: set[str] = set()
    for seq in sequencias:
        for item in seq:
            if item not in vistos:
                vistos.add(item)
                resultado.append(item)
    return tuple(resultado)


def _limpar_argumento_diretiva(texto: str) -> str:
    """Remove comentários de fim de linha e aspas opcionais num argumento de diretiva."""
    em_aspas: str | None = None
    chars: list[str] = []
    i = 0
    while i < len(texto):
        ch = texto[i]
        if em_aspas is not None:
            chars.append(ch)
            if ch == em_aspas:
                em_aspas = None
            i += 1
            continue
        if ch in {'"', "'"}:
            em_aspas = ch
            chars.append(ch)
            i += 1
            continue
        if ch == ";":
            break
        chars.append(ch)
        i += 1
    limpo = "".join(chars).strip()
    if len(limpo) >= 2 and limpo[0] == limpo[-1] and limpo[0] in {'"', "'"}:
        limpo = limpo[1:-1].strip()
    return limpo


def extrair_diretivas_cabecalho(codigo_fonte: str) -> tuple[DiretivasCabecalho, str]:
    """Extrai `.nível`, `.arquitetura`, `.modelo` e `.global`, preservando o número das linhas.

    Cada linha ocupada por uma diretiva é substituída por uma linha vazia no texto
    resultante, garantindo que as mensagens de erro nas fases seguintes reportem
    exatamente os mesmos números de linha do ficheiro original.
    """
    nivel: str | None = None
    arquitetura: str | None = None
    modelo: str | None = None
    linha_nivel = 1
    linha_arquitetura = 1
    linha_modelo = 1
    simbolos_globais: list[str] = []
    vistos_globais: set[str] = set()
    linhas_limpas: list[str] = []

    for num_linha, linha in enumerate(codigo_fonte.splitlines(), start=1):
        recortada = linha.strip()
        if not recortada.startswith("."):
            linhas_limpas.append(linha)
            continue

        partes = recortada.split(None, 1)
        diretiva = partes[0]
        # Rejeita explicitamente '.nivel' sem acento para reforçar o rigor ortográfico.
        if diretiva == ".nivel":
            raise ErroCodificacao(
                "Diretiva '.nivel' escrita sem rigor ortográfico. Use exatamente '.nível'.",
                linha=num_linha,
            )
        if diretiva not in {".nível", ".arquitetura", ".modelo", ".global"}:
            raise ErroSintatico(
                f"Diretiva desconhecida '{diretiva}'.",
                linha=num_linha,
                coluna=1,
            )
        if len(partes) < 2:
            raise ErroSintatico(
                f"A diretiva '{diretiva}' requer um argumento.",
                linha=num_linha,
                coluna=1,
            )
        argumento = _limpar_argumento_diretiva(partes[1])
        if not argumento:
            raise ErroSintatico(
                f"A diretiva '{diretiva}' requer um argumento válido.",
                linha=num_linha,
                coluna=1,
            )

        if diretiva == ".nível":
            if argumento not in NIVEIS_SUPORTADOS:
                raise ErroSintatico(
                    f"Nível inválido '{argumento}' na diretiva '.nível'. "
                    "Valores suportados: 0.1, 0.2, 0.3, 0.4, 1, 2, 3.",
                    linha=num_linha,
                    coluna=1,
                )
            nivel = argumento
            linha_nivel = num_linha
        elif diretiva == ".arquitetura":
            arquitetura = argumento
            linha_arquitetura = num_linha
        elif diretiva == ".modelo":
            modelo = argumento
            linha_modelo = num_linha
        else:
            itens_simb = [s.strip() for s in argumento.split(",")]
            if not itens_simb or any(not s for s in itens_simb):
                raise ErroSintatico(
                    f"A diretiva '{diretiva}' requer pelo menos um símbolo válido.",
                    linha=num_linha,
                    coluna=1,
                )
            for simb in itens_simb:
                if not simb.isidentifier():
                    raise ErroSintatico(
                        f"Símbolo inválido '{simb}' na diretiva '{diretiva}'.",
                        linha=num_linha,
                        coluna=1,
                    )
                if simb not in vistos_globais:
                    vistos_globais.add(simb)
                    simbolos_globais.append(simb)

        linhas_limpas.append("")

    codigo_sem_diretivas = "\n".join(linhas_limpas)
    if codigo_fonte.endswith("\n"):
        codigo_sem_diretivas += "\n"
    return (
        DiretivasCabecalho(
            nivel=nivel,
            arquitetura=arquitetura,
            modelo=modelo,
            linha_nivel=linha_nivel,
            linha_arquitetura=linha_arquitetura,
            linha_modelo=linha_modelo,
            simbolos_globais=tuple(simbolos_globais),
        ),
        codigo_sem_diretivas,
    )


def resolver_perfil_cpu(
    modelo: str,
    diretorio_perfis: Path | None = None,
    _visitados: tuple[str, ...] = (),
) -> PerfilCPUResolvido:
    """Resolve um perfil de unidade central de processamento em `perfis_processador/` com herança, deteção de ciclos e filtros de circuitos."""
    if modelo in _visitados:
        cadeia = " -> ".join([*_visitados, modelo])
        raise ErroCodificacao(
            f"Ciclo de herança detetado nos perfis de processador: {cadeia}."
        )

    dir_base = diretorio_perfis or _DIR_PERFIS_PADRAO
    caminho = dir_base / f"{modelo}.json"
    if not caminho.is_file():
        raise ErroCodificacao(
            f"Perfil de processador '{modelo}' não encontrado em '{dir_base}'."
        )

    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except json.JSONDecodeError as erro:
        raise ErroCodificacao(
            f"Formato de dados inválido no perfil de processador '{caminho}': {erro}"
        ) from erro

    if not isinstance(dados, dict) or "arquitetura" not in dados:
        raise ErroCodificacao(
            f"Perfil de processador '{modelo}' inválido: campo 'arquitetura' em falta."
        )

    arquitetura = str(dados["arquitetura"])
    herda_de = dados.get("herda_de")
    pai: PerfilCPUResolvido | None = None
    if herda_de is not None:
        pai = resolver_perfil_cpu(
            str(herda_de),
            diretorio_perfis=dir_base,
            _visitados=(*_visitados, modelo),
        )
        if pai.arquitetura != arquitetura:
            raise ErroCodificacao(
                f"Perfil '{modelo}' ({arquitetura}) não pode herdar de "
                f"'{pai.modelo}' ({pai.arquitetura})."
            )

    desativados = _unir_ordenado(
        pai.circuitos_desativados if pai else (),
        [str(x) for x in (dados.get("circuitos_desativados") or ())],
    )
    desativados_set = set(desativados)

    modulos_brutos = _unir_ordenado(
        pai.modulos_ativos if pai else (),
        [str(x) for x in (dados.get("modulos_ativos") or ())],
    )
    extras_brutos = _unir_ordenado(
        pai.circuitos_extra if pai else (),
        [str(x) for x in (dados.get("circuitos_extra") or ())],
    )

    # A subtração de `circuitos_desativados` prevalece sempre sobre os módulos e extras herdados.
    modulos_ativos = tuple(m for m in modulos_brutos if m not in desativados_set)
    circuitos_extra = tuple(c for c in extras_brutos if c not in desativados_set)

    return PerfilCPUResolvido(
        modelo=str(dados.get("modelo", modelo)),
        arquitetura=arquitetura,
        modulos_ativos=modulos_ativos,
        circuitos_extra=circuitos_extra,
        circuitos_desativados=desativados,
        herda_de=str(herda_de) if herda_de is not None else None,
    )


def _identificador_extensao_modulo(caminho_mod: Path) -> str:
    """Lê o identificador declarado no bloco `extensao` de um módulo ou usa o nome do ficheiro."""
    try:
        dados = json.loads(caminho_mod.read_text(encoding="utf-8"))
        ext = dados.get("extensao")
        if isinstance(ext, dict) and "identificador" in ext:
            return str(ext["identificador"])
    except (OSError, json.JSONDecodeError):
        pass
    return caminho_mod.stem


def _carregar_dados_base_sem_extensoes(caminho: Path, visitados: set[Path]) -> dict[str, Any]:
    """Carrega apenas a tabela base da arquitetura (seguindo `estende`), sem extensões opcionais."""
    resolvido = caminho.resolve()
    if resolvido in visitados:
        raise ErroCodificacao(f"Ciclo de herança detetado ao carregar '{caminho}'.")
    visitados.add(resolvido)
    dados_proprios = _ler_json_tabela(resolvido)
    if "estende" in dados_proprios:
        caminho_pai = (resolvido.parent / str(dados_proprios["estende"])).resolve()
        dados_base = _carregar_dados_base_sem_extensoes(caminho_pai, visitados)
        dados_atuais, _ = _mesclar_fragmento_dados(dados_base, dados_proprios, str(caminho))
    else:
        dados_atuais = dados_proprios
    dados_atuais = _aplicar_modulos_base(dados_atuais, resolvido.parent, caminho)
    visitados.remove(resolvido)
    return dados_atuais


def carregar_tabela_para_perfil(
    perfil: PerfilCPUResolvido,
    tabela_base: TabelaArquitetura | None = None,
    diretorio_tabelas: Path | None = None,
) -> TabelaArquitetura:
    """Carrega a tabela da arquitetura ativando apenas os módulos suportados pelo perfil de processador."""
    dir_tabs = diretorio_tabelas or _DIR_TABELAS_PADRAO
    caminho_base = dir_tabs / f"{perfil.arquitetura}.json"

    if tabela_base is not None and tabela_base.metadados.identificador != perfil.arquitetura:
        raise ErroCodificacao(
            f"Arquitetura da tabela '{tabela_base.metadados.identificador}' incompatível "
            f"com o perfil '{perfil.modelo}' ({perfil.arquitetura})."
        )

    modulos_desejados: list[str] = list(perfil.modulos_ativos)
    if perfil.circuitos_extra:
        instrucoes_meta, _ = _obter_metadados_arquitetura(
            perfil.arquitetura,
            str(dir_tabs.resolve()),
        )
        for mnem in perfil.circuitos_extra:
            if mnem in perfil.circuitos_desativados:
                continue
            mod_req = _modulo_requerido_instrucao(mnem, instrucoes_meta)
            if (
                mod_req is not None
                and mod_req not in perfil.circuitos_desativados
                and mod_req not in modulos_desejados
            ):
                modulos_desejados.append(mod_req)

    extensoes_existentes: list[tuple[str, str]] = []
    for mod in modulos_desejados:
        cam_mod = dir_tabs / perfil.arquitetura / f"{mod}.json"
        if cam_mod.is_file():
            extensoes_existentes.append((mod, _identificador_extensao_modulo(cam_mod)))

    # Quando `tabela_base` não foi fornecida, carregamos a arquitetura de raiz e aplicamos
    # exclusivamente os módulos solicitados pelo perfil (em vez de todos os da tabela base).
    if tabela_base is None:
        dados_atuais = _carregar_dados_base_sem_extensoes(caminho_base, set())
        id_arq = str(dados_atuais.get("metadados", {}).get("identificador", perfil.arquitetura))
        extensoes_carregadas: list[str] = []
        for mod, _ in extensoes_existentes:
            cam_ext = _resolver_caminho_extensao(dir_tabs, id_arq, mod)
            frag = _ler_json_tabela(cam_ext)
            dados_atuais, id_ext = _mesclar_fragmento_dados(dados_atuais, frag, str(cam_ext))
            nome_reg = id_ext or cam_ext.stem
            if nome_reg not in extensoes_carregadas:
                extensoes_carregadas.append(nome_reg)
        return carregar_tabela_dados(
            dados_atuais,
            extensoes_carregadas=tuple(extensoes_carregadas),
        )

    carregadas = set(tabela_base.extensoes_carregadas)
    faltantes = [
        mod
        for mod, id_ext in extensoes_existentes
        if mod not in carregadas and id_ext not in carregadas
    ]
    if faltantes and caminho_base.is_file():
        return carregar_tabela_arquivo(caminho_base, extensoes_extras=faltantes)
    return tabela_base


@functools.lru_cache(maxsize=16)
def _obter_metadados_arquitetura(
    arquitetura: str,
    diretorio_tabelas: str,
) -> tuple[dict[str, dict[str, Any]], frozenset[str]]:
    """Lê metadados `nativo`/`portatil` e registos de extensões da arquitetura com memória intermédia."""
    dir_tabs = Path(diretorio_tabelas)
    instrucoes_meta: dict[str, dict[str, Any]] = {}
    registos_extra: set[str] = set()

    ficheiros: list[tuple[Path, str | None]] = []
    cam_base = dir_tabs / f"{arquitetura}.json"
    if cam_base.is_file():
        ficheiros.append((cam_base, None))
        try:
            dados_raiz = json.loads(cam_base.read_text(encoding="utf-8"))
            mods_base = dados_raiz.get("modulos_base")
            if isinstance(mods_base, list):
                for ref_base in mods_base:
                    cam_frag = _resolver_caminho_extensao(dir_tabs, arquitetura, str(ref_base))
                    ficheiros.append((cam_frag, None))
        except (OSError, json.JSONDecodeError, ErroTabelaArquitetura):
            pass
    dir_ext = dir_tabs / arquitetura
    if dir_ext.is_dir():
        for fich_ext in sorted(dir_ext.glob("*.json")):
            ficheiros.append((fich_ext, fich_ext.stem))

    mnems_base: set[str] = set()
    for fich, mod_id in ficheiros:
        try:
            dados = json.loads(fich.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(dados, dict):
            continue

        regs = dados.get("registos", {}).get("especificos", {})
        if isinstance(regs, dict):
            registos_extra.update(regs.keys())

        insts = dados.get("instrucoes", {})
        if isinstance(insts, dict):
            if mod_id is None:
                mnems_base.update(insts.keys())
            for mnem, info in insts.items():
                if not isinstance(info, dict):
                    continue
                atual = instrucoes_meta.setdefault(mnem, {})
                if "nativo" in info:
                    atual["nativo"] = info["nativo"]
                if "portatil" in info:
                    atual["portatil"] = info["portatil"]
                if mod_id is not None and mnem not in mnems_base and "modulo" not in atual:
                    atual["modulo"] = mod_id

    return instrucoes_meta, frozenset(registos_extra)


def _modulo_requerido_instrucao(
    mnemonica: str,
    instrucoes_meta: dict[str, dict[str, Any]],
) -> str | None:
    """Determina o módulo de extensão necessário para executar nativamente uma instrução."""
    meta = instrucoes_meta.get(mnemonica, {})
    nativo = meta.get("nativo")
    if isinstance(nativo, dict) and nativo.get("requer_modulo") is not None:
        return str(nativo["requer_modulo"])
    modulo = meta.get("modulo")
    return str(modulo) if modulo is not None else None
