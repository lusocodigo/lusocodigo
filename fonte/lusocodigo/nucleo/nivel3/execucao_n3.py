"""Biblioteca de execução em Nível 2 para o Nível 3.

Este módulo carrega os blocos de código-fonte Nível 2 em ``tempo_execucao/*.luso``
incorporados pelo tradutor nos programas Nível 3 para assegurar:
- gestão automática de memória por contagem automática de referências;
- manipulação de cadeias de texto em formato universal, listas
  dinâmicas e dicionários na memória dinâmica;
- conversão de inteiros e decimais para texto e operações matemáticas básicas;
- entrada e saída na consola específica de cada sistema operativo.

Disposição em memória dos objetos geridos por contagem automática de referências (palavras de 64 dígitos binários):
- ``obj[0]``: contagem de referências fortes ativa (destrói o conteúdo ao atingir 0);
- ``obj[1]``: nos 32 dígitos binários inferiores, a etiqueta de tipo (``1`` = ``texto``, ``2`` = ``lista``,
  ``3`` = ``dicionário``, ``4`` = ``lista[Tipo]`` com elementos geridos por contagem automática de referências,
  ``>= 100`` = ``estrutura`` definida pelo utilizador); nos 32 dígitos binários superiores,
  a contagem de referências ``fraco`` (a memória do bloco só é libertada quando fortes e fracas chegam a 0);
- ``obj[2]``: comprimento (em octetos no ``texto``; número de elementos nas coleções);
- ``obj[3]``: capacidade reservada (em ``lista`` e ``dicionário``) ou início dos
  octetos de texto a partir do deslocamento 24;
- ``obj[4]``: ponteiro para a área de dados (``lista``) ou tabela de entradas
  (``dicionário``).
"""

from __future__ import annotations

from functools import lru_cache

from lusocodigo.nucleo.recursos import obter_diretorio_recurso


@lru_cache(maxsize=16)
def _carregar_bloco_n2(nome_ficheiro: str) -> str:
    """Carrega um módulo de execução em Nível 2 a partir dos recursos do pacote."""
    caminho = obter_diretorio_recurso("nucleo/nivel3/tempo_execucao") / nome_ficheiro
    return caminho.read_text(encoding="utf-8").strip()


_RUNTIME_ARC_E_STDLIB_N2: str = _carregar_bloco_n2("arc_e_biblioteca.luso")
_RUNTIME_DECIMAL_N2: str = _carregar_bloco_n2("decimal.luso")
_RUNTIME_IO_WINDOWS_PE_N2: str = _carregar_bloco_n2("io_windows_pe.luso")
_RUNTIME_IO_LINUX_X86_64_N2: str = _carregar_bloco_n2("io_linux_x86_64.luso")
_RUNTIME_IO_LINUX_ARM64_N2: str = _carregar_bloco_n2("io_linux_arm64.luso")
_RUNTIME_IO_LINUX_RISCV64_N2: str = _carregar_bloco_n2("io_linux_riscv64.luso")
_RUNTIME_IO_MACHO_N2: str = _carregar_bloco_n2("io_macho.luso")
_RUNTIME_IO_WEB_N2: str = _carregar_bloco_n2("io_web.luso")
