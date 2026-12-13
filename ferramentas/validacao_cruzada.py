"""Validação cruzada de código máquina e executáveis Linux com desmontador externo (GNU objdump)."""

from __future__ import annotations

import argparse
import functools
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Sequence
from pathlib import Path

from ferramentas.terminal_utf8 import configurar_terminal_utf8
from nucleo.montador import montar_codigo_fonte
from nucleo.recursos import obter_diretorio_tabelas
from nucleo.tabela import TabelaArquitetura, carregar_tabela_arquivo


def _caminho_para_wsl(caminho: Path) -> str:
    """Converte um caminho Windows (C:\\...) para o formato do Subsistema Windows para Linux (WSL)."""
    resolvido = caminho.resolve()
    drive = resolvido.drive.rstrip(":").lower()
    if drive:
        resto = resolvido.as_posix().split(":", 1)[1]
        return f"/mnt/{drive}{resto}"
    return resolvido.as_posix()


@functools.lru_cache(maxsize=1)
def objdump_disponivel() -> tuple[bool, tuple[str, ...]]:
    """Deteta se o desmontador binário GNU existe nativamente ou via Subsistema Windows para Linux."""
    for nome_bin in ("gobjdump", "objdump"):
        nativo = shutil.which(nome_bin)
        if nativo:
            try:
                proc = subprocess.run(
                    [nativo, "--version"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                if proc.returncode == 0 and "gnu" in proc.stdout.lower():
                    return True, (nativo,)
            except (OSError, subprocess.SubprocessError):
                continue

    wsl = shutil.which("wsl")
    if wsl:
        candidatos = (
            ([wsl, "-d", "Ubuntu", "--", "which", "objdump"], (wsl, "-d", "Ubuntu", "--", "objdump")),
            ([wsl, "--", "which", "objdump"], (wsl, "--", "objdump")),
        )
        for cmd_teste, cmd_exec in candidatos:
            try:
                proc = subprocess.run(
                    cmd_teste,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    return True, cmd_exec
            except (OSError, subprocess.SubprocessError):
                continue

    return False, ()


def _executar_objdump(args: list[str], caminho_ficheiro: Path) -> str:
    """Executa o desmontador binário sobre um ficheiro, adaptando o caminho se usar WSL."""
    disponivel, prefixo = objdump_disponivel()
    if not disponivel:
        raise RuntimeError("GNU objdump não está disponível neste ambiente.")

    eh_wsl = Path(prefixo[0]).stem.lower() == "wsl"
    alvo_arg = _caminho_para_wsl(caminho_ficheiro) if eh_wsl else str(caminho_ficheiro)
    proc = subprocess.run(
        [*prefixo, *args, alvo_arg],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        check=True,
    )
    return proc.stdout


def desmontar_binario_x86_64(codigo: bytes, pasta_temp: Path) -> str:
    """Desmonta octetos crus da arquitetura x86-64 usando sintaxe Intel no desmontador externo."""
    caminho = pasta_temp / f"codigo_x86_64_{uuid.uuid4().hex}.bin"
    caminho.write_bytes(codigo)
    try:
        return _executar_objdump(["-D", "-b", "binary", "-m", "i386:x86-64", "-M", "intel"], caminho)
    finally:
        caminho.unlink(missing_ok=True)


def desmontar_elf(caminho_elf: Path) -> str:
    """Inspeciona cabeçalhos e desmonta um ficheiro em formato executável e ligável de 64 bits."""
    return _executar_objdump(["-f", "-d", "-M", "intel"], caminho_elf)


def _normalizar_espacos(texto: str) -> str:
    """Colapsa sequências de espaços em branco para facilitar a comparação textual."""
    return re.sub(r"\s+", " ", texto).strip()


def validar_lote_x86_64(
    casos: Sequence[tuple[str, str]],
    tabela: TabelaArquitetura,
    pasta_temp: Path,
) -> list[str]:
    """Monta e valida um lote de instruções x86-64 comparando o binário com o desmontador externo."""
    saidas: list[str] = []
    falhas: list[str] = []
    for indice, (codigo_luso, esperado_intel) in enumerate(casos):
        resultado = montar_codigo_fonte(codigo_luso, tabela)
        saida = desmontar_binario_x86_64(resultado.codigo, pasta_temp)
        saidas.append(saida)
        saida_norm = _normalizar_espacos(saida)
        esperado_norm = _normalizar_espacos(esperado_intel)
        if esperado_norm not in saida_norm:
            falhas.append(
                f"[{indice}] Código: {codigo_luso!r} | Hex: {resultado.codigo.hex().upper()} | "
                f"Esperado: {esperado_intel!r} | Objdump: {saida.strip()!r}"
            )
    if falhas:
        raise AssertionError("Divergências na validação cruzada objdump:\n" + "\n".join(falhas))
    return saidas


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada na interface de linha de comandos para validação cruzada com desmontador externo."""
    configurar_terminal_utf8()
    parser = argparse.ArgumentParser(
        prog="lusocodigo-validacao-cruzada",
        description="Validação cruzada de código máquina e ELF64 contra GNU objdump.",
    )
    parser.add_argument(
        "ficheiro",
        nargs="?",
        type=Path,
        default=None,
        help="Ficheiro .luso, .bin ou .elf/.o a desmontar (por omissão: verifica disponibilidade do objdump).",
    )
    parser.add_argument(
        "--elf",
        action="store_true",
        help="Trata o ficheiro de entrada como ELF64.",
    )
    parser.add_argument(
        "--tabela",
        type=Path,
        default=obter_diretorio_tabelas() / "x86_64.json",
        help="Tabela de arquitetura JSON para ficheiros .luso.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.ficheiro is None:
        disponivel, cmd = objdump_disponivel()
        if disponivel:
            print(f"objdump disponível: {' '.join(cmd)}")
            return 0
        print("GNU objdump não está disponível neste ambiente.", file=sys.stderr)
        return 1

    caminho: Path = args.ficheiro
    if not caminho.is_file():
        print(f"Erro: ficheiro não encontrado: {caminho}", file=sys.stderr)
        return 1

    try:
        if args.elf or caminho.suffix.lower() in {".elf", ".o"}:
            print(desmontar_elf(caminho), end="")
        elif caminho.suffix.lower() == ".luso":
            tabela = carregar_tabela_arquivo(args.tabela)
            res = montar_codigo_fonte(caminho.read_text(encoding="utf-8"), tabela)
            with tempfile.TemporaryDirectory() as tmp:
                print(desmontar_binario_x86_64(res.codigo, Path(tmp)), end="")
        else:
            with tempfile.TemporaryDirectory() as tmp:
                print(desmontar_binario_x86_64(caminho.read_bytes(), Path(tmp)), end="")
        return 0
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as erro:
        print(f"Erro na validação cruzada: {erro}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
