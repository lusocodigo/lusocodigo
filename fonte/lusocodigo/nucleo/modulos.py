"""Sistema de módulos e resolução de diretivas `importar` para LusoCódigo (.luso).

Este módulo expande recursivamente as diretivas `importar` antes da análise
sintática principal:
- Caminhos iniciados por `"padrão/"` ou `"biblioteca/"` apontam para a biblioteca
  padrão do compilador (diretório `biblioteca/`);
- Caminhos relativos locais procuram primeiro junto do ficheiro que importa e,
  caso não existam localmente, recorrem à biblioteca padrão;
- Quando é indicado um pseudónimo (`importar "..." como pseudonimo`), os símbolos de
  topo do módulo importado são isolados com o prefixo `pseudonimo__` para criar um
  espaço de nomes próprio sem colisões;
- É mantido um mapa linha-a-linha (`MapaOrigem`) para que quaisquer erros no
  código expandido apontem para o ficheiro e linha originais.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from lusocodigo.nucleo.erros import ErroSintatico
from lusocodigo.nucleo.recursos import obter_diretorio_biblioteca

_DIR_BIBLIOTECA_PADRAO = obter_diretorio_biblioteca()

_PADRAO_IMPORTAR = re.compile(
    r'^importar\s+"([^"]+)"(?:\s+como\s+([A-Za-z_ÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç]\w*))?\s*(?:;.*)?$'
)
_PADRAO_INICIO_MONTADOR = re.compile(r'^montador_início(?:\s+[a-z0-9_]+)?\s*:?$')
_PADRAO_DECL_SIMBOLO = re.compile(
    r'^(?:externo\s+)?(?:função|estrutura)\s+([A-Za-z_ÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç]\w*)\b'
)


@dataclass(frozen=True)
class MapaOrigem:
    """Mapeamento linha-a-linha entre o código expandido e os ficheiros originais.

    Como a resolução de `importar` insere o conteúdo dos módulos no início do
    programa, o número de linha no texto expandido deixa de coincidir com o
    ficheiro original; este mapa permite traduzir qualquer linha expandida de
    volta para `(caminho_original, linha_original)`.
    """

    linhas: tuple[tuple[Path | None, int], ...]

    def mapear(self, linha_1based: int) -> tuple[Path | None, int]:
        """Devolve `(ficheiro, linha)` originais para uma linha de base 1 do código expandido."""
        if 1 <= linha_1based <= len(self.linhas):
            return self.linhas[linha_1based - 1]
        return (None, linha_1based)


_PADRAO_TOK_SEGURO = re.compile(r'"(?:\\.|[^"])*"|\'(?:\\.|[^\'])*\'|(?:[;#]|//).*$')


def _substituir_fora_strings_comentarios(
    linha: str,
    padrao: re.Pattern[str],
    substituicao: str,
) -> str:
    """Aplica uma substituição por expressão regular ignorando literais de texto e comentários."""
    partes: list[str] = []
    pos = 0
    for m_tok in _PADRAO_TOK_SEGURO.finditer(linha):
        partes.append(padrao.sub(substituicao, linha[pos : m_tok.start()]))
        partes.append(m_tok.group(0))
        pos = m_tok.end()
    partes.append(padrao.sub(substituicao, linha[pos:]))
    return "".join(partes)


_PADRAO_CABECALHO_ESTRUTURA = re.compile(r"^estrutura\s+[A-Za-zÀ-ÿ_][A-Za-zÀ-ÿ0-9_]*\s*:")
_PADRAO_CAMPO_ESTRUTURA = re.compile(r"^(\s+(?:fraco\s+)?)(\S+)(\s+)([A-Za-zÀ-ÿ_][A-Za-zÀ-ÿ0-9_]*)(\s*(?:;.*)?\r?\n?)$")


def _aplicar_namespace_modulo(texto_mod: str, alias: str) -> str:
    """Isola funções e estruturas do módulo importado sob o prefixo `alias__` (espaço de nomes)."""
    simbolos: list[str] = []
    for linha in texto_mod.splitlines():
        m = _PADRAO_DECL_SIMBOLO.match(linha.strip())
        # Nunca renomeia o ponto de entrada 'principal'.
        if m and m.group(1) != "principal":
            simbolos.append(m.group(1))
    if not simbolos:
        return texto_mod
    padrao_sim = re.compile(r"(?<!\.)\b(" + "|".join(re.escape(s) for s in sorted(simbolos, key=len, reverse=True)) + r")\b")
    linhas_out: list[str] = []
    em_asm = False
    em_estrutura = False
    for linha in texto_mod.splitlines(keepends=True):
        limpa = linha.strip()
        # Preserva blocos embutidos de linguagem de montagem sem alterar mnemónicas ou registos.
        if em_asm:
            linhas_out.append(linha)
            if limpa == "montador_fim":
                em_asm = False
            continue
        if _PADRAO_INICIO_MONTADOR.fullmatch(limpa):
            em_asm = True
            em_estrutura = False
            linhas_out.append(linha)
            continue
        if _PADRAO_CABECALHO_ESTRUTURA.match(limpa):
            em_estrutura = True
            linhas_out.append(_substituir_fora_strings_comentarios(linha, padrao_sim, rf"{alias}__\1"))
            continue
        if em_estrutura:
            if limpa and not limpa.startswith(";") and not linha[0].isspace():
                em_estrutura = False
            else:
                m_campo = _PADRAO_CAMPO_ESTRUTURA.match(linha)
                if m_campo:
                    tipo_pref = _substituir_fora_strings_comentarios(m_campo.group(2), padrao_sim, rf"{alias}__\1")
                    linhas_out.append(
                        f"{m_campo.group(1)}{tipo_pref}{m_campo.group(3)}{m_campo.group(4)}{m_campo.group(5)}"
                    )
                    continue
        linhas_out.append(_substituir_fora_strings_comentarios(linha, padrao_sim, rf"{alias}__\1"))
    return "".join(linhas_out)


def _resolver_com_origem_rec(
    codigo_fonte: str,
    diretorio_base: Path | None,
    caminho_atual: Path | None,
    visitados_chaves: set[tuple[Path, str | None]],
    pilha: list[Path],
    raiz_permitida: Path | None = None,
) -> tuple[str, list[tuple[Path | None, int]], int]:
    """Expande `importar` recursivamente, detetando ciclos e construindo o mapa de origem."""
    base = (diretorio_base or Path.cwd()).resolve()
    raiz = raiz_permitida if raiz_permitida is not None else base
    dir_biblioteca = _DIR_BIBLIOTECA_PADRAO.resolve()
    blocos_importados: list[str] = []
    mapa_importados: list[tuple[Path | None, int]] = []
    linhas_proprias: list[str] = []
    mapa_proprias: list[tuple[Path | None, int]] = []
    aliases_ativos: list[str] = []
    em_montador = False

    for num_linha, linha in enumerate(codigo_fonte.splitlines(keepends=True), start=1):
        limpa = linha.strip()
        if em_montador:
            linhas_proprias.append(linha)
            mapa_proprias.append((caminho_atual, num_linha))
            if limpa == "montador_fim":
                em_montador = False
            continue
        if _PADRAO_INICIO_MONTADOR.fullmatch(limpa):
            em_montador = True
            linhas_proprias.append(linha)
            mapa_proprias.append((caminho_atual, num_linha))
            continue

        linha_sem_fim = linha.rstrip("\r\n")
        if linha_sem_fim == "importar" or linha_sem_fim.startswith(("importar ", "importar\t")):
            m = _PADRAO_IMPORTAR.fullmatch(linha_sem_fim)
            if m is None:
                raise ErroSintatico(
                    'Sintaxe inválida em importar. Use: importar "caminho/modulo.luso" [como pseudonimo]',
                    linha=num_linha,
                )
            relativo = m.group(1)
            alias = m.group(2)
            caminho_mod = Path(relativo)
            if not caminho_mod.suffix:
                caminho_mod = caminho_mod.with_suffix(".luso")
            if caminho_mod.is_absolute() or bool(caminho_mod.drive):
                raise ErroSintatico(
                    f"Caminho absoluto não permitido em importar: '{relativo}'. "
                    "Use caminhos relativos ao projeto ou à biblioteca padrão.",
                    linha=num_linha,
                )
            partes_rel = caminho_mod.parts
            # Os prefixos "padrão/" e "biblioteca/" apontam diretamente para a biblioteca padrão;
            # caso contrário, tenta primeiro o ficheiro relativo ao diretório atual e só depois
            # recorre à biblioteca padrão, mantendo sempre os caminhos dentro das raízes permitidas.
            if partes_rel and partes_rel[0] in {"padrão", "biblioteca"}:
                caminho_std = (dir_biblioteca / Path(*partes_rel[1:])).resolve()
                if not caminho_std.is_relative_to(dir_biblioteca):
                    raise ErroSintatico(
                        f"Caminho fora do diretório do projeto ou da biblioteca padrão não permitido em importar: '{relativo}'.",
                        linha=num_linha,
                    )
                caminho_local = (base / caminho_mod).resolve()
                if caminho_std.is_file():
                    caminho_res = caminho_std
                elif caminho_local.is_relative_to(raiz):
                    caminho_res = caminho_local
                else:
                    raise ErroSintatico(
                        f"Caminho fora do diretório do projeto ou da biblioteca padrão não permitido em importar: '{relativo}'.",
                        linha=num_linha,
                    )
            else:
                caminho_local = (base / caminho_mod).resolve()
                if not caminho_local.is_relative_to(raiz):
                    raise ErroSintatico(
                        f"Caminho fora do diretório do projeto ou da biblioteca padrão não permitido em importar: '{relativo}'.",
                        linha=num_linha,
                    )
                if caminho_local.is_file():
                    caminho_res = caminho_local
                else:
                    caminho_std = (dir_biblioteca / caminho_mod).resolve()
                    caminho_res = (
                        caminho_std
                        if caminho_std.is_relative_to(dir_biblioteca) and caminho_std.is_file()
                        else caminho_local
                    )

            # A pilha de importações ativas permite detetar ciclos diretos ou indiretos (A -> B -> A).
            if caminho_res in pilha:
                cadeia = " -> ".join(p.name for p in [*pilha, caminho_res])
                raise ErroSintatico(
                    f"Ciclo de importações detetado: {cadeia}.",
                    linha=num_linha,
                )
            if not caminho_res.is_file():
                raise ErroSintatico(
                    f"Módulo importado não encontrado: '{relativo}' ({caminho_res}).",
                    linha=num_linha,
                )
            if alias:
                aliases_ativos.append(alias)
            chave_visita: tuple[Path, str | None] = (caminho_res, alias)
            if chave_visita not in visitados_chaves:
                visitados_chaves.add(chave_visita)
                pilha.append(caminho_res)
                try:
                    conteudo_mod = caminho_res.read_text(encoding="utf-8")
                    resolvido_mod, mapa_mod, _ = _resolver_com_origem_rec(
                        conteudo_mod,
                        diretorio_base=caminho_res.parent,
                        caminho_atual=caminho_res,
                        visitados_chaves=visitados_chaves,
                        pilha=pilha,
                        raiz_permitida=dir_biblioteca if caminho_res.is_relative_to(dir_biblioteca) else raiz,
                    )
                finally:
                    pilha.pop()
                if alias:
                    resolvido_mod = _aplicar_namespace_modulo(resolvido_mod, alias)
                txt_mod = resolvido_mod.rstrip("\r\n") + "\n"
                blocos_importados.append(txt_mod)
                mapa_importados.extend(mapa_mod[: txt_mod.count("\n")])
                if len(mapa_importados) < sum(b.count("\n") for b in blocos_importados):
                    mapa_importados.append((caminho_res, max(1, len(mapa_mod))))
            # Substitui a linha da diretiva por uma linha em branco para preservar a numeração
            # das linhas restantes deste ficheiro no mapa de origem.
            linhas_proprias.append("\n")
            mapa_proprias.append((caminho_atual, num_linha))
            continue

        linha_out = linha
        # Converte referências qualificadas `pseudonimo.simbolo` para o identificador interno `pseudonimo__simbolo`.
        if aliases_ativos:
            for al in aliases_ativos:
                padrao_al = re.compile(
                    rf"\b{re.escape(al)}\.([A-Za-z_ÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç]\w*)"
                )
                linha_out = _substituir_fora_strings_comentarios(linha_out, padrao_al, rf"{al}__\1")
        linhas_proprias.append(linha_out)
        mapa_proprias.append((caminho_atual, num_linha))

    if not blocos_importados:
        if aliases_ativos:
            return "".join(linhas_proprias), mapa_proprias, 0
        return codigo_fonte, mapa_proprias, 0

    prefixo_partes: list[str] = []
    mapa_prefixo: list[tuple[Path | None, int]] = []
    pos_m = 0
    for idx_b, bloco in enumerate(blocos_importados):
        n_linhas_b = bloco.count("\n")
        prefixo_partes.append(bloco)
        mapa_prefixo.extend(mapa_importados[pos_m : pos_m + n_linhas_b])
        pos_m += n_linhas_b
        if idx_b < len(blocos_importados) - 1:
            prefixo_partes.append("\n")
            mapa_prefixo.append((None, 1))
    prefixo_partes.append("\n")
    mapa_prefixo.append((None, 1))
    prefixo = "".join(prefixo_partes)
    return prefixo + "".join(linhas_proprias), mapa_prefixo + mapa_proprias, prefixo.count("\n")


def resolver_importacoes_com_origem(
    codigo_fonte: str,
    diretorio_base: Path | None = None,
    caminho_principal: Path | None = None,
) -> tuple[str, MapaOrigem]:
    """Resolve `importar` e devolve `(codigo_resolvido, MapaOrigem)`."""
    texto, mapa, _ = _resolver_com_origem_rec(
        codigo_fonte,
        diretorio_base=diretorio_base,
        caminho_atual=caminho_principal,
        visitados_chaves=set(),
        pilha=[],
    )
    return texto, MapaOrigem(linhas=tuple(mapa))


def resolver_importacoes_com_mapa(
    codigo_fonte: str,
    diretorio_base: Path | None = None,
    _visitados: set[tuple[Path, str | None]] | None = None,
    _pilha: list[Path] | None = None,
) -> tuple[str, int]:
    """Resolve `importar` e devolve `(codigo_resolvido, deslocamento_linhas_prefixo)`."""
    texto, _, linhas_prefixo = _resolver_com_origem_rec(
        codigo_fonte,
        diretorio_base=diretorio_base,
        caminho_atual=None,
        visitados_chaves=_visitados if _visitados is not None else set(),
        pilha=_pilha if _pilha is not None else [],
    )
    return texto, linhas_prefixo


def resolver_importacoes(
    codigo_fonte: str,
    diretorio_base: Path | None = None,
    _visitados: set[tuple[Path, str | None]] | None = None,
    _pilha: list[Path] | None = None,
) -> str:
    """Resolve recursivamente diretivas `importar "ficheiro.luso"` no código-fonte."""
    codigo, _ = resolver_importacoes_com_mapa(
        codigo_fonte,
        diretorio_base=diretorio_base,
        _visitados=_visitados,
        _pilha=_pilha,
    )
    return codigo
