<p align="center">
  <img src="https://lusocodigo.org/assets/logotipo_lusocodigo.png" alt="Logótipo LusoCódigo" width="220" />
</p>

# LusoCódigo (`.luso`)

[![Integração Contínua](https://github.com/lusocodigo/lusocodigo/actions/workflows/ci.yml/badge.svg)](https://github.com/lusocodigo/lusocodigo/actions/workflows/ci.yml)
[![Página Oficial](https://img.shields.io/badge/página-lusocodigo.org-0d9488)](https://lusocodigo.org)
[![PyPI](https://img.shields.io/pypi/v/lusocodigo?label=PyPI&color=0d9488)](https://pypi.org/project/lusocodigo/)
[![Versão](https://img.shields.io/badge/versão-0.4.3-blue)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/python-%3E%3D3.12-blue)](pyproject.toml)
[![Licença MIT](https://img.shields.io/badge/licença-MIT-green)](LICENSE)

**Aprende a programar em Português — do código simples ao funcionamento real do computador.**

O **LusoCódigo** é uma linguagem de programação e um compilador 100% em Português. Foi criado para quem quer aprender a programar sem a barreira do inglês: podes começar com programas simples em LusoCódigo (Nível 3) e, quando quiseres, descer passo a passo até ao binário que o processador executa (Nível 0.1). Um único ficheiro `.luso` compila para Windows, Linux, macOS, Android (`.apk`) e navegador (WebAssembly), com **zero dependências externas em tempo de execução**.

> **Estado do Projeto (`0.4.3` — pré-lançamento experimental):** o compilador, a extensão de editor e os seis alvos de processador estão funcionais e validados em Integração Contínua (Ubuntu, Windows e macOS). O projeto está aberto a quem quiser testar, dar opinião ou ajudar a melhorar. Consulta o [Registo de Alterações](CHANGELOG.md).

---

## Principais Características

- **Linguagem 100% Português com rigor ortográfico obrigatório e léxico uniformizado:** palavras-chave, diretivas, mnemónicas, registos, funções padrão, nomes de módulos e ficheiros do projeto seguem integralmente um léxico uniformizado em Português com acentos e cedilhas (sem siglas em inglês na linguagem). Escritas sem diacríticos ou termos legados são detetadas e corrigidas com `lusocodigo corrigir`.
- **100% Minúsculas uniformes em toda a linguagem `.luso`:** diretivas (`.nível`, `.arquitetura`, `.modelo`, `.global`), dados (`origem`, `octetos`, `palavras`), blocos (`montagem`, `montador_início`, `montador_fim`), palavras-chave (`função`, `inteiro_64`, `se_não`), instruções (`mover_valor`, `cifrar_bloco_128`), registos (`acumulador`, `registo_acumulador_64`) e biblioteca padrão (`importar "padrão/..."`, `é_par`, `potência`, `máximo_lista`) usam exclusivamente minúsculas.
- **Consola Windows em codificação universal automática e comentários pedagógicos:** `fonte/lusocodigo/ferramentas/terminal_utf8.py` ativa a página de código universal (`65001`) no arranque para exibir acentos sem corrupção. Nos comentários do código-fonte, documentação e exemplos, usa-se Português completo como termo principal, admitindo termos técnicos internacionais apenas entre parênteses como apoio secundário à aprendizagem de iniciantes (por exemplo, `código de operação (*opcode*)`).
- **Compilador multinível real (`0.1` a `3`) com conversão direta pedagógica:**
  - **Nível 3 (Alto Nível):** `estrutura`, `lista` e listas tipadas (`lista[texto]`, `lista[Estrutura]`, `lista[lista[Tipo]]`), `dicionário`, `texto`, `decimal`, referências `fraco` seguras, gestão automática de memória por contagem automática de referências, biblioteca padrão (`fonte/lusocodigo/biblioteca/`) e interoperabilidade com linguagem C (`externo`).
  - **Nível 2 (Estruturado):** tipagem estática (`inteiro_8`, `inteiro_16`, `inteiro_32`, `inteiro_64`, `decimal`, `ponteiro`, `caractere`, `booleano`), funções, `se`/`se_não_se`/`se_não`, `enquanto`, `para_cada`, alocação por blocos, otimizador de representação intermédia (varrimento linear) e blocos `montador_início` ... `montador_fim` embutidos.
  - **Nível 1 (Linguagem de Montagem Multi-Arquitetura / Portátil):** linguagem de montagem portátil com registos universais (`acumulador`, `contador`, `dados`, `base`, `ponteiro_pilha`, entre outros), síntese automática entre arquiteturas (`x86_64`, `arm64`, `riscv64`, `avr`, `z80`, `mos6502`), ordem uniforme `origem → destino` sem parênteses e separadores por preposições oficiais em minúsculas ou vírgulas (como no Nível 0.4).
  - **Nível 0.4 (Linguagem de Montagem Luso — Ordem Uniforme):** rigor literal 1-para-1 com uma arquitetura e um modelo específico de processador (`.arquitetura` e `.modelo`, sem síntese nem registos universais), mas com ordem fixa uniforme de operandos (destino sempre no fim: `origem → destino` e `esquerda, direita → destino`) e aceitando livremente vírgulas ou preposições em Português (`para`, `em`, `de`, `com`, entre outras).
  - **Nível 0.3 (Linguagem de Montagem Direta de Processador / Clássico):** linguagem de montagem direta 1-para-1 para **uma arquitetura e um modelo específico de processador** (`.arquitetura` e `.modelo`), usando exclusivamente vírgulas, os registos nativos, a ordem nativa dos operandos e os códigos de operação reais desse modelo (sem registos universais nem síntese oculta).
  - **Nível 0.2 (Hexadecimal Direto):** tradução direta, octeto a octeto, das instruções do Nível 0.3 para código hexadecimal literal (`0-9`, `A-F`).
  - **Nível 0.1 (Binário Direto e Visual):** conversão direta do Nível 0.2 ou 0.3 para binário puro (`0` e `1` em octetos de oito dígitos binários), com opção de representação visual gráfica em texto (`█`/`░`) para inspeção pedagógica.
- **Multi-arquitetura orientada a dados:** `x86_64`, `arm64`, `riscv64`, `avr`, `z80`, `mos6502` — com extensões modulares (`bits`, `sem_sinal`, `enderecamento_indexado`, `sub_larguras`, `multimedia_64`, `vetores_128`, `vetores_256`, `cifra_bloco`, `decimal_64`, `circuito_completo`) e perfis de processador com herança (`fonte/lusocodigo/perfis_processador/`).
- **Empacotadores nativos, Web e Android integrados:** `executavel_windows`, `executavel_linux`, `objeto_linux`, `objeto_windows`, `executavel_macos`, `objeto_macos`, `executavel_web`, `modulo_web`, `executavel_android` (`.apk` nativo assinado v1/v2 sem Android SDK nem Java, com ícone adaptativo e WebView), `binario_puro` e `hexadecimal_intel` — com chamadas `sistema_*` para janela 2D, áudio multi-timbre unificado e armazenamento local (`sistema_guardar_valor`, `sistema_ler_valor`) em Windows, Linux, macOS, Android e navegador.
- **Ferramentas incluídas:** interface de linha de comandos (`linha_comandos.py`) com configuração universal automática da consola (`terminal_utf8.py`), simulador passo-a-passo, desmontador (`DesmontadorBinario`), Raio-X Pedagógico (`raio_x.py`), servidor de editor (`servidor_editor.py` / `lusocodigo-editor`), e validação cruzada contra desmontador externo (`objdump`). Tudo organizado sob o pacote `fonte/lusocodigo/`.

---

## Arquitetura do Compilador

```
  Código .luso (Nível 3 — Alto Nível)
        │  [lexico_n3 → sintatico_n3 → verificador_n3 → tradutor_n3 + tempo_execucao/*.luso + sistema/*/*.luso]
        ▼
  Código .luso (Nível 2 — Estruturado)  ◄── (ou entrada direta Nível 2)
        │  [lexico_n2 → sintatico_n2 → verificador_n2 → otimizador_n2 → gerador_n2 + convencao_chamada + execucao_n2]
        ▼
  Nível 1 — Linguagem de Montagem Multi-Arquitetura (Portátil)
        ▲  │  [montador + montador_operandos + sintese_nivel1 | traduzir para nivel ... arquitetura ... modelo ...]
        │  ▼
  Nível 0.4 — Linguagem de Montagem Luso (1-para-1, destino no fim, vírgulas ou preposições)
        ▲  │  [tradutor_classico ◄──► linguagem de montagem clássica em inglês]
        │  ▼
  Nível 0.3 — Linguagem de Montagem Clássica de Processador (1-para-1, ordem nativa, só vírgulas)
        ▲  │  [motor_binario + tabela + perfis  ◄──►  desmontador + raio_x]
        │  ▼
  Nível 0.2 — Hexadecimal Direto (octeto a octeto)   ◄──►  verificação 1-para-1 contra 0.3
        ▲  │
        │  ▼
  Nível 0.1 — Binário Direto e Visual em Texto (0/1 e █/░)
        │  [empacotadores: executavel_linux, executavel_windows, executavel_macos,
        │                  executavel_web, modulo_web, executavel_android, objeto_linux,
        │                  objeto_windows, objeto_macos, binario_puro, hexadecimal_intel]
        ▼
  Executável / WebAssembly / Android APK / Objeto / Binário / Hexadecimal Intel
```

---

## Instalação

Podes instalar o compilador **sem Python** (download direto pelo navegador) ou através do **PyPI** (requer **Python >= 3.12**, validado continuamente em Python `3.12` e `3.15`). O compilador tem **zero dependências externas em tempo de execução**.

- **Sem Python (transferência direta pelo navegador):** descarrega o executável autónomo (`lusocodigo-windows.exe`, `lusocodigo-linux` ou `lusocodigo-macos`) na página [Transferências](https://lusocodigo.org/transferencias/) ou nos [Lançamentos do GitHub](https://github.com/lusocodigo/lusocodigo/releases/latest).

```bash
# Instalação rápida pelo PyPI (com Python >= 3.12)
python -m pip install lusocodigo

# Instalação em modo editável com ferramentas de desenvolvimento e testes (contribuidores)
pip install -e ".[dev]"
```

Comandos instalados:
- `lusocodigo` — interface de linha de comandos principal (`fonte/lusocodigo/ferramentas/linha_comandos.py`)
- `lusocodigo-editor` — servidor de protocolo de editor (`fonte/lusocodigo/ferramentas/servidor_editor.py`, entrada e saída padrão)

> No Windows, `lusocodigo` configura automaticamente o terminal para codificação universal de texto (página de código `65001`) através de `fonte/lusocodigo/ferramentas/terminal_utf8.py` para exibir acentos e cedilhas corretamente.

---

## Exemplos Rápidos

### Nível 1 → 0.4 → 0.3 → 0.2 → 0.1 — O mesmo programa em 5 camadas pedagógicas

O exemplo de soma (`1 + 2 + ... + 10 = 55`) existe em cinco ficheiros equivalentes octeto a octeto:
- **Nível 1 (Linguagem de Montagem Multi-Arquitetura):** [nivel1_soma_portatil.luso](exemplos/nivel1_soma_portatil.luso)
- **Nível 0.4 (Linguagem de Montagem Luso — ordem fixa e preposições):** [nivel04_soma_luso_x86_64.luso](exemplos/nivel04_soma_luso_x86_64.luso)
- **Nível 0.3 (Linguagem de Montagem Direta `x86_64_generico`):** [nivel03_soma_nativa_x86_64.luso](exemplos/nivel03_soma_nativa_x86_64.luso)
- **Nível 0.2 (Hexadecimal Direto):** [nivel02_soma_hexadecimal.luso](exemplos/nivel02_soma_hexadecimal.luso)
- **Nível 0.1 (Binário Direto e Visual `█`/`░`):** [nivel01_soma_binario.luso](exemplos/nivel01_soma_binario.luso)

```luso
; Nível 1 (portátil) — exemplos/nivel1_soma_portatil.luso
.nível 1

inicio:
    mover_valor 0 para acumulador
    mover_valor 10 para contador
ciclo:
    somar contador em acumulador
    decrementar contador
    comparar contador com 0
    saltar_se_diferente ciclo
    retornar
```

> **Conversão sem alterar o ficheiro original:** `lusocodigo traduzir` nunca modifica o ficheiro de entrada — sem `saida` imprime diretamente no ecrã; com `saida novo.luso` cria um novo ficheiro.

### Nível 2 — Fatorial (`exemplos/nivel2_fatorial.luso`)

```luso
função fatorial(inteiro_64 n) devolve inteiro_64:
    se n menor_ou_igual 1:
        devolver 1
    se_não:
        devolver n * fatorial(n - 1)

função principal devolve inteiro_64:
    devolver fatorial(5)
```

### Nível 3 — Gestor de Inventário com Biblioteca Padrão (`exemplos/nivel3_gestor_inventario.luso`)

```luso
importar "padrão/matematica.luso" como mat
importar "padrão/colecoes.luso" como col
importar "padrão/texto.luso" como txt
importar "padrão/formatacao.luso" como fmt

estrutura Produto:
    texto codigo
    texto nome
    inteiro_64 quantidade
    decimal preco_unitario
```

Vê também [nivel2_fibonacci.luso](exemplos/nivel2_fibonacci.luso), [nivel2_estatisticas_memoria.luso](exemplos/nivel2_estatisticas_memoria.luso), [nivel3_ola_mundo.luso](exemplos/nivel3_ola_mundo.luso), [nivel3_gestor_tarefas.luso](exemplos/nivel3_gestor_tarefas.luso), [nivel3_gestor_energia_solar.luso](exemplos/nivel3_gestor_energia_solar.luso) e [nivel3_frota_mobilidade_eletrica.luso](exemplos/nivel3_frota_mobilidade_eletrica.luso).

---

## Utilização da Linha de Comandos (`lusocodigo`)

| Subcomando | Descrição | Exemplo |
|------------|-----------|---------|
| `compilar` | Compila `.luso` para executável, objeto, binário ou hexadecimal (aceita `sem otimizacao`, `com biblioteca`, `formato`) | `lusocodigo compilar exemplos/nivel2_fatorial.luso arquitetura x86_64 formato executavel_linux saida fatorial` |
| `traduzir` | Converte livremente entre níveis (`3 → 2 → 1 ↔ 0.4 ↔ 0.3 ↔ 0.2 ↔ 0.1`) e inglês clássico (`para nivel`, `de ingles`, `com preposicoes`, `arquitetura`, `modelo`, `com visual`) | `lusocodigo traduzir programa.s de ingles para nivel 0.4 com preposicoes arquitetura x86_64` |
| `verificar` | Verifica ortografia, tipos, codificação e equivalência de `0.1`/`0.2` contra `0.3` (`contra`, `arquitetura`, `modelo`) | `lusocodigo verificar exemplos/nivel01_soma_binario.luso contra exemplos/nivel03_soma_nativa_x86_64.luso` |
| `corrigir` | Corrige acentuação de palavras-chave e mnemónicas | `lusocodigo corrigir ficheiro.luso aplicar` |
| `simular` | Executa passo-a-passo no simulador interno (aceita `com rastreio`) | `lusocodigo simular exemplos/nivel2_fatorial.luso arquitetura x86_64 com rastreio` |
| `inspecionar` | Relatório Raio-X Pedagógico (código, octetos, dígitos binários e `com visual`) | `lusocodigo inspecionar exemplos/nivel1_soma_portatil.luso com visual` |
| `desmontar` | Desmonta executáveis Linux, Windows, macOS ou binários puros para Raio-X, `0.2`, `0.3`, `0.4`, `1` ou `ingles` (`para nivel`, `com preposicoes`) | `lusocodigo desmontar prog.elf para nivel 0.4 com preposicoes` |
| `ajuda` | Lista modelos de processador, categorias ou instruções | `lusocodigo ajuda modelo x86_64_moderno` |
| `comparar` | Compara dois modelos de processador | `lusocodigo comparar modelos x86_64_classico x86_64_moderno` |
| `servidor-editor` | Inicia o servidor de editor via entrada e saída padrão | `lusocodigo servidor-editor` |

### Extensão para VS Code e Antigravity IDE (`extensao_editor/`) e Outros Editores (`integracoes_editores/`)

A pasta `extensao_editor/` contém a extensão oficial para **Visual Studio Code**, **Antigravity IDE**, **Cursor**, **Windsurf** e **VSCodium** com coloração de sintaxe `.luso`, destaque visual em itálico suave para as preposições dos Níveis `0.4` e `1`, diagnósticos em tempo real, autocompletar, ações rápidas (`Ctrl+.`) e correção automática ao guardar (ligada ao servidor `lusocodigo-editor`).

```powershell
cd extensao_editor
npm install
npm run empacotar
code --install-extension lusocodigo-editor-0.4.3.vsix --force
# Ou no Antigravity IDE:
antigravity-ide --install-extension lusocodigo-editor-0.4.3.vsix --force
```

Para **Neovim**, **JetBrains** (PyCharm, IntelliJ IDEA, CLion), **Helix**, **Zed** e **Sublime Text**, consulta as integrações prontas em [integracoes_editores/](integracoes_editores/README.md).

---

## Arquiteturas, Perfis e Formatos Suportados

### Arquiteturas em `fonte/lusocodigo/tabelas_arquitetura/`

| Arquitetura | Largura | Extensões modulares disponíveis |
|-------------|---------|---------------------------------|
| `x86_64` | 64 dígitos binários | `bits`, `sem_sinal`, `enderecamento_indexado`, `sub_larguras`, `multimedia_64`, `vetores_128`, `vetores_256`, `cifra_bloco`, `decimal_64` |
| `arm64` | 64 dígitos binários | `bits`, `sem_sinal`, `enderecamento_indexado`, `vetores_128`, `decimal_64` |
| `riscv64` | 64 dígitos binários | Base e extensão multiplicação (`multiplicar`, `dividir`, `resto_divisão`) |
| `avr` | 8 dígitos binários | Base e `circuito_completo` |
| `z80` | 8 dígitos binários | Base (inclui portas de entrada e saída e `copiar_bloco`) |
| `mos6502` | 8 dígitos binários | Base (acumulador, transporte, deslocamentos e interrupções) |

### Perfis de Processador em `fonte/lusocodigo/perfis_processador/`

`x86_64_generico`, `x86_64_moderno`, `x86_64_classico`, `arm64_generico`, `arm64_vetorial`, `riscv64_generico`, `avr_generico`, `z80_generico`, `mos6502_generico`.

### Biblioteca Padrão (`fonte/lusocodigo/biblioteca/`)

Importável via `importar "padrão/<modulo>.luso" [como pseudonimo]`:
- `padrão/matematica.luso` — `potência`, `fatorial`, `máximo_divisor_comum`, `mínimo_múltiplo_comum`, `é_par`, `limitar_intervalo`, `média_lista`
- `padrão/colecoes.luso` — `máximo_lista`, `mínimo_lista`, `contém_inteiro`, `contar_ocorrências`, `índice_de`, `inverter_lista`, `filtrar_maiores_que`
- `padrão/texto.luso` — `texto_vazio`, `começa_com`, `termina_com`, `contar_caractere`, `repetir_texto`
- `padrão/formatacao.luso` — `escrever_inteiro`, `escrever_inteiro_linha`, `escrever_decimal_2`, `escrever_decimal_linha`, `escrever_separador`

---

## Testes e Verificação Estática

```bash
# Verificação de tipos estrita
mypy fonte/lusocodigo

# Suíte completa de testes
pytest -q
```

---

## Documentação Adicional

- [Mapa de Arquitetura (`ARQUITETURA.md`)](documentacao/ARQUITETURA.md) — Fluxo de compilação, camadas, recursos do pacote e guia rápido de ficheiros e testes.
- [Manual do Iniciante (`MANUAL_INICIANTE.md`)](documentacao/MANUAL_INICIANTE.md) — Guia passo a passo para iniciantes (com configuração de terminal Windows, biblioteca padrão, Raio-X e exercícios resolvidos).
- [Especificação Formal (`ESPECIFICACAO.md`)](documentacao/ESPECIFICACAO.md) — Gramática formal, tipos, contagem automática de referências, contrato das tabelas estruturadas e [limitações conhecidas (`0.4.3`)](documentacao/ESPECIFICACAO.md#8-limitações-conhecidas-pré-lançamento-043).
- [Exemplo de Referência Nível 3 (`nivel3_gestor_tarefas.luso`)](exemplos/nivel3_gestor_tarefas.luso) — Gestor de tarefas completo com `estrutura`, `lista[Tarefa]`, `fraco`, `para_cada` e relatório formatado.
- [Visão do Projeto e Sustentabilidade (`VISAO_INSTITUCIONAL.md`)](documentacao/VISAO_INSTITUCIONAL.md) — Objetivo do projeto, uso de Inteligência Artificial e plano de sustentabilidade.
- [Guia de Contribuição (`CONTRIBUTING.md`)](CONTRIBUTING.md) — Princípios de engenharia, fluxo de contribuição e como adicionar arquiteturas ou instruções.
- [Regras para Agentes de Inteligência Artificial (`AGENTS.md`)](AGENTS.md) — Regras obrigatórias de comportamento, arquitetura, verificação e Pedidos de Integração para IAs.
- [Registo de Alterações (`CHANGELOG.md`)](CHANGELOG.md) — Histórico de versões do projeto.
- [Política de Segurança (`SECURITY.md`)](SECURITY.md) — Como comunicar vulnerabilidades de segurança.
- [Código de Conduta (`CODE_OF_CONDUCT.md`)](CODE_OF_CONDUCT.md) — Normas de convivência da comunidade.

---

## Comunidade e Canais Oficiais

- **Página Oficial e Guia para Iniciantes:** [lusocodigo.org](https://lusocodigo.org)
- **Discussões no GitHub (*Discussions*):** [github.com/lusocodigo/lusocodigo/discussions](https://github.com/lusocodigo/lusocodigo/discussions) — perguntas, apresentações, ideias e apoio a docentes
- **Registos Abertos (*Issues*):** [Primeiros contributos (*good first issue*)](https://github.com/lusocodigo/lusocodigo/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)
- **Discord da Comunidade:** [discord.gg/ZHUwz3UFt9](https://discord.gg/ZHUwz3UFt9)
- **Redes Sociais:** [X (`@Lusocodigo`)](https://x.com/Lusocodigo) · [Bluesky (`@lusocodigo.bsky.social`)](https://bsky.app/profile/lusocodigo.bsky.social) · [TikTok (`@lusocodigo`)](https://www.tiktok.com/@lusocodigo)
- **Contacto Institucional:** `geral@lusocodigo.org`

---

## Licença

Distribuído sob a **Licença MIT** ([LICENSE](LICENSE)).
