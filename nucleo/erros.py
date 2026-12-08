"""Hierarquia de exceções do compilador LusoCódigo."""

from __future__ import annotations


class ErroLusoCodigo(Exception):
    """Exceção base para todos os erros do compilador LusoCódigo."""


class ErroTabelaArquitetura(ErroLusoCodigo):
    """Erro ao carregar ou validar uma tabela externa de arquitetura."""


class ErroLexico(ErroLusoCodigo):
    """Erro detetado durante a análise léxica do código-fonte."""

    def __init__(
        self,
        mensagem: str,
        linha: int | None = None,
        coluna: int | None = None,
    ) -> None:
        self.linha = linha
        self.coluna = coluna
        prefixo = ""
        if linha is not None and coluna is not None:
            prefixo = f"[Linha {linha}, Coluna {coluna}] "
        elif linha is not None:
            prefixo = f"[Linha {linha}] "
        super().__init__(f"{prefixo}{mensagem}")


class ErroSintatico(ErroLusoCodigo):
    """Erro detetado durante a análise sintática do código-fonte."""

    def __init__(
        self,
        mensagem: str,
        linha: int | None = None,
        coluna: int | None = None,
    ) -> None:
        self.linha = linha
        self.coluna = coluna
        prefixo = ""
        if linha is not None and coluna is not None:
            prefixo = f"[Linha {linha}, Coluna {coluna}] "
        elif linha is not None:
            prefixo = f"[Linha {linha}] "
        super().__init__(f"{prefixo}{mensagem}")


class ErroCodificacao(ErroLusoCodigo):
    """Erro ao resolver registos, símbolos ou codificar instruções binárias."""

    def __init__(self, mensagem: str, linha: int | None = None) -> None:
        self.linha = linha
        prefixo = f"[Linha {linha}] " if linha is not None else ""
        super().__init__(f"{prefixo}{mensagem}")


class ErroTipo(ErroLusoCodigo):
    """Erro de tipagem estática ou semântica no Nível 2."""

    def __init__(self, mensagem: str, linha: int | None = None) -> None:
        self.linha = linha
        prefixo = f"[Linha {linha}] " if linha is not None else ""
        super().__init__(f"{prefixo}{mensagem}")


class ErroEmpacotamento(ErroLusoCodigo):
    """Erro ao gerar o ficheiro binário ou executável final."""


def formatar_erro_com_contexto(
    erro: ErroLusoCodigo,
    codigo_fonte: str,
    caminho: str | None = None,
) -> str:
    """Formata um `ErroLusoCodigo` com excerto do código-fonte e marcador de coluna."""
    mensagem_base = str(erro)
    linha_num = getattr(erro, "linha", None)
    coluna_num = getattr(erro, "coluna", None)
    if not isinstance(linha_num, int) or linha_num < 1:
        if caminho:
            return f"{caminho}: {mensagem_base}"
        return mensagem_base

    linhas = codigo_fonte.splitlines()
    if linha_num > len(linhas):
        if caminho:
            return f"{caminho}:{linha_num}: {mensagem_base}"
        return mensagem_base

    conteudo_linha = linhas[linha_num - 1].rstrip("\r\n")
    cabecalho = f"{caminho}:{linha_num}: " if caminho else ""
    numero_str = str(linha_num)
    margem = " " * len(numero_str)
    if isinstance(coluna_num, int) and coluna_num >= 1:
        col_clamped = min(coluna_num, len(conteudo_linha) + 1)
        ponteiro = " " * (col_clamped - 1) + "^"
    else:
        ponteiro = "^" * max(1, len(conteudo_linha.strip()))
        espacos_ini = len(conteudo_linha) - len(conteudo_linha.lstrip(" \t"))
        ponteiro = (" " * espacos_ini) + ponteiro

    return (
        f"{cabecalho}{mensagem_base}\n"
        f"  {numero_str} | {conteudo_linha}\n"
        f"  {margem} | {ponteiro}"
    )
