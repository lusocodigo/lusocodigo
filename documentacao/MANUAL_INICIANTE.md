# Manual do Iniciante — LusoCódigo (`.luso`)

Bem-vindo ao **LusoCódigo**! Este manual foi feito para quem fala Português aprender a programar **passo a passo**, em **LusoCódigo (linguagem 100% Português)** — desde o primeiro `"Olá, Mundo!"` até perceber como o computador executa o código por dentro.

> **Regra de ouro da sintaxe:** no LusoCódigo, toda a sintaxe da linguagem (palavras-chave, tipos, mnemónicas, diretivas e funções da biblioteca padrão) escreve-se **100% em minúsculas** e com **acentuação correta** (por exemplo, `função`, `inteiro_64`, `se_não`, `dicionário`).

---

## Índice

1. [O que é o LusoCódigo e os Níveis de Abstração (3 → 2 → 1 → 0.4 → 0.3 → 0.2 → 0.1)](#1-o-que-é-o-lusocódigo-e-os-níveis-de-abstração-3--2--1--04--03--02--01)
2. [Instalação e Configuração do Terminal Windows em Codificação Universal](#2-instalação-e-configuração-do-terminal-windows-em-codificação-universal)
3. [O Teu Primeiro Programa: "Olá, Mundo!"](#3-o-teu-primeiro-programa-olá-mundo)
4. [Variáveis, Tipos, Operadores e Conversões](#4-variáveis-tipos-operadores-e-conversões)
5. [Decisões e Repetições](#5-decisões-e-repetições)
6. [Funções, Listas, Dicionários e Estruturas](#6-funções-listas-dicionários-e-estruturas)
7. [Usar a Biblioteca Padrão](#7-usar-a-biblioteca-padrão)
8. [Ver Como o Código Chega à Máquina (Inspetor e Conversão Direta: Níveis 2, 1, 0.4, 0.3, 0.2 e 0.1)](#8-ver-como-o-código-chega-à-máquina-inspetor-e-conversão-direta-níveis-2-1-04-03-02-e-01)
9. [Guia de Erros Frequentes e Como os Resolver](#9-guia-de-erros-frequentes-e-como-os-resolver)
10. [5 Exercícios Práticos (com Soluções Completas)](#10-5-exercícios-práticos-com-soluções-completas)

---

## 1. O que é o LusoCódigo e os Níveis de Abstração (3 → 2 → 1 → 0.4 → 0.3 → 0.2 → 0.1)

O **LusoCódigo** é um compilador multinível escrito e desenhado para uma linguagem 100% Português. Ao contrário da maioria das linguagens que apenas têm um nível de programação, o LusoCódigo permite-te programar no nível mais confortável (**Nível 3**) e, quando tiveres curiosidade, descer degrau a degrau até às instruções reais do processador (**Nível 0.x**), sempre em português!

Os **níveis de abstração** funcionam como uma escada de conversão direta pedagógica (**3 → 2 → 1 → 0.4 → 0.3 → 0.2 → 0.1**):

| Nível | Nome | Para que serve? | Exemplo do que escreves |
|-------|------|-----------------|------------------------|
| **3** | **Alto Nível** | Programas completos no dia a dia: texto, listas dinâmicas, dicionários, estruturas e biblioteca padrão, com gestão automática de memória por contagem de referências. | `escrever_linha("Olá!")`, `estrutura Aluno:`, `lista notas = [15, 18]` |
| **2** | **Estruturado** | Programação próxima da máquina com funções, ciclos, tipos inteiros de largura fixa e gestão explícita de memória (`alocar_memória`). | `função soma(inteiro_64 a, inteiro_64 b) devolve inteiro_64:` |
| **1** | **Linguagem de Montagem Multi-Arquitetura (Portátil)** | Instruções de baixo nível usando **registos universais** (`acumulador`, `contador`, `dados`), com ordem uniforme (`origem → destino`) e separadores por preposições oficiais em minúsculas ou vírgulas, sem parênteses. O compilador traduz automaticamente para `x86_64`, `arm64`, `riscv64`, `avr`, entre outras arquiteturas. | `mover_valor 10 para acumulador` ou `somar contador em acumulador` |
| **0.4** | **Linguagem de Montagem Luso (Ordem Uniforme)** | Rigor 1-para-1 com um modelo de processador (`.arquitetura` e `.modelo`, sem síntese), com **ordem uniforme de destino no fim** (`origem → destino` e `esquerda, direita → destino`) e preposições oficiais (`para`, `em`, `com`, `de`) ou vírgulas, sem parênteses. | `.nível 0.4`, `mover_valor 42 para registo_acumulador_64` |
| **0.3** | **Linguagem de Montagem Direta de Processador (Clássico)** | Linguagem de montagem direta 1-para-1 para **uma arquitetura e um modelo específico de processador** (`.arquitetura` e `.modelo`). Usa apenas vírgulas, a ordem nativa dos operandos e os códigos de operação reais desse processador, sem registos universais, sem parênteses nem síntese oculta. | `.nível 0.3`, `.modelo x86_64_generico`, `mover_valor registo_acumulador_64, 42` |
| **0.2** | **Hexadecimal Direto** | Tradução direta, octeto a octeto, das instruções do Nível 0.3 para código hexadecimal (`0-9`, `A-F`). | `.nível 0.2`, `48 C7 C0 2A 00 00 00  C3` |
| **0.1** | **Binário Direto e Visual** | Conversão direta do Nível 0.2/0.3 para binário puro (`0` e `1` agrupados em octetos de 8 dígitos binários), com opção de visualização gráfica em texto (`█`/`░`). | `.nível 0.1`, `01001000 11000111 11000000 ...` |

> **Dica de aprendizagem:** começa sempre no **Nível 3**. Quando dominares variáveis, ciclos e funções, usa o comando `lusocodigo inspecionar` para veres o mesmo programa transformado em Nível 2, Nível 1 e octetos binários!

---

## 2. Instalação e Configuração do Terminal Windows em Codificação Universal

### 2.1 Instalar o LusoCódigo (sem Python pelo navegador ou via PyPI)

Tens duas formas simples de instalar o compilador:

1. **Transferência direta pelo navegador (sem Python):** vai a [lusocodigo.org/transferencias/](https://lusocodigo.org/transferencias/) e descarrega o executável autónomo do teu sistema (`lusocodigo-windows.exe`, `lusocodigo-linux` ou `lusocodigo-macos`). Não precisas de instalar Python.
2. **Pelo PyPI (com Python 3.12 ou superior):** abre a consola e executa:

```powershell
python -m pip install lusocodigo
```

*(Se fores contribuir para o código-fonte do compilador, na pasta raiz do repositório `Luso_Código` podes instalar em modo editável com `pip install -e ".[dev]"`.)*

Depois de instalar, ficas com dois comandos disponíveis no terminal:
- `lusocodigo` — o compilador, verificador, corretor, simulador e inspetor;
- `lusocodigo-editor` — o servidor de apoio inteligente para editores de código.

### 2.2 Ver acentos perfeitamente no terminal do Windows

Como o LusoCódigo usa acentos e cedilhas (`ç`, `ã`, `é`, `í`, `ó`, `ú`), todos os ficheiros `.luso` devem ser guardados em **codificação universal de texto de oito dígitos binários**.

No Windows, o comando `lusocodigo` configura **automaticamente** a consola para esta codificação através do módulo `fonte/lusocodigo/ferramentas/terminal_utf8.py` (que ativa a página de código `65001` no Windows e reconfigura os fluxos de entrada e saída).

Ainda assim, se executares programas compilados (`.exe`) diretamente ou usares terminais mais antigos (`cmd.exe` ou PowerShell 5.1) e vires símbolos estranhos como `OlÃ¡` ou `funÃ§Ã£o`, faz o seguinte:

1. **No `cmd.exe` (Linha de Comandos):**
   ```bat
   chcp 65001
   ```
2. **No Windows PowerShell 5.1:**
   ```powershell
   chcp 65001
   [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
   ```
3. **Escolher uma fonte compatível:**
   - Usa o **Terminal do Windows** ou certifica-te de que o tipo de letra da janela é **Cascadia Mono**, **Consolas** ou **Lucida Console** (tipos de letra antigos não mostram todos os acentos).

### 2.3 Corrigir acentuação automaticamente com `lusocodigo corrigir`

Se tiveres um teclado sem acentos fáceis ou te esqueceres de acentuar uma palavra-chave, o LusoCódigo traz um corretor automático!

- Para pré-visualizar a correção no ecrã:
  ```powershell
  lusocodigo corrigir meu_programa.luso
  ```
- Para aplicar as correções diretamente ao ficheiro:
  ```powershell
  lusocodigo corrigir meu_programa.luso aplicar
  ```

### 2.4 Usar no VS Code ou Antigravity IDE com correção automática

Podes ter coloração de sintaxe `.luso`, sublinhado de erros em tempo real, autocompletar e **correção automática ao guardar** diretamente no **Visual Studio Code** e no ambiente de desenvolvimento **Antigravity** (*Antigravity IDE*) usando a extensão em `extensao_editor/`:

```powershell
cd extensao_editor
npm install
npm run empacotar
code --install-extension lusocodigo-editor-0.4.4.vsix --force
# Ou no Antigravity IDE:
antigravity-ide --install-extension lusocodigo-editor-0.4.4.vsix --force
```

Depois de instalada, ao abrir qualquer ficheiro `.luso`, a extensão arranca o servidor `lusocodigo-editor` automaticamente, corrige palavras sem acentos ou termos antigos ao guardar (ou com `Ctrl+.`) e destaca toda a sintaxe (incluindo as preposições dos Níveis `0.4` e `1` em itálico suave). Se usares **Neovim**, **PyCharm / IntelliJ**, **Helix**, **Zed** ou **Sublime Text**, consulta a pasta [integracoes_editores/](../integracoes_editores/README.md).

---

## 3. O Teu Primeiro Programa: "Olá, Mundo!"

Cria um ficheiro chamado `ola.luso` (guardado em codificação universal de texto) com o seguinte conteúdo:

```luso
; O meu primeiro programa em LusoCódigo (Nível 3)

função principal devolve inteiro_64:
    escrever_linha("Olá, Mundo!")
    devolver 0
```

Vamos perceber cada parte:
- `; ...` — um **comentário** (o computador ignora; serve apenas para explicar o código a humanos).
- `função principal devolve inteiro_64:` — o ponto de entrada obrigatório do programa. Devolve um número inteiro (`inteiro_64`) ao sistema operativo.
- **Indentação (4 espaços):** as instruções dentro da função têm de estar avançadas (4 espaços à direita). É assim que o LusoCódigo sabe o que pertence à função.
- `escrever_linha("Olá, Mundo!")` — imprime a frase no ecrã e muda de linha.
- `devolver 0` — indica que o programa terminou sem erros (`0` significa sucesso).

### Verificar, simular e compilar

1. **Verificar erros ortográficos e de tipos:**
   ```powershell
   lusocodigo verificar ola.luso
   ```
2. **Testar no simulador interno (sem precisar de gerar executável):**
   ```powershell
   lusocodigo simular ola.luso
   ```
3. **Compilar para um executável nativo, navegador Web ou Android:**
   ```powershell
   # No Windows (gera ola.exe)
   lusocodigo compilar ola.luso formato executavel_windows saida ola.exe

   # No Linux x86-64 (gera ola.elf)
   lusocodigo compilar ola.luso arquitetura x86_64 formato executavel_linux saida ola.elf

   # No macOS x86-64 (gera ola)
   lusocodigo compilar ola.luso arquitetura x86_64 formato executavel_macos saida ola

   # Para o navegador Web (gera ola.html autónomo em WebAssembly)
   lusocodigo compilar ola.luso formato executavel_web saida ola.html

   # Para Android (gera ola.apk nativo)
   lusocodigo compilar ola.luso formato executavel_android saida ola.apk
   ```
   Depois, no Windows, podes correr `.\ola.exe` no terminal! No Nível 3, também dispões das funções embutidas `sistema_*` (`sistema_criar_janela`, `sistema_desenhar_retângulo`, `sistema_tocar_som`, `sistema_guardar_valor`, `sistema_ler_valor`, entre outras) para criar jogos e aplicações gráficas com o mesmo ficheiro `.luso`.

---

## 4. Variáveis, Tipos, Operadores e Conversões

Uma **variável** é uma caixa com nome e tipo fixo onde guardas um valor. No LusoCódigo declaras uma variável escrevendo `tipo nome = valor`.

### 4.1 Tipos principais do Nível 3

| Tipo | O que guarda | Exemplo |
|------|--------------|---------|
| `inteiro_64` | Números inteiros grandes com sinal (padrão recomendado) | `inteiro_64 idade = 21` |
| `inteiro_32`, `inteiro_16`, `inteiro_8` | Inteiros mais pequenos (úteis perto do processador e da memória) | `inteiro_8 temperatura = -5` |
| `decimal` | Números com casas decimais (vírgula flutuante de 64 dígitos binários) | `decimal preço = 12.50` |
| `booleano` | Verdade ou mentira (`verdadeiro` ou `falso`) | `booleano ativo = verdadeiro` |
| `caractere` | Um único caractere entre aspas simples | `caractere letra = 'A'` |
| `texto` | Cadeia de caracteres em codificação universal entre aspas duplas | `texto cidade = "Coimbra"` |

### 4.2 Operadores

- **Aritméticos:** `+` (soma), `-` (subtração), `*` (multiplicação), `/` (divisão), `resto` (resto da divisão inteira).
- **Comparação (devolvem `booleano`):** `igual`, `diferente`, `menor_que`, `menor_ou_igual`, `maior_que`, `maior_ou_igual`.
- **Lógicos (sempre em português!):**
  - `e` — verdadeiro apenas se **ambas** as condições forem verdadeiras;
  - `ou` — verdadeiro se **pelo menos uma** condição for verdadeira;
  - `não` — inverte o valor lógico (`não falso` dá `verdadeiro`).
- **Bit a bit:** `e_bit`, `ou_bit`, `ou_exclusivo_bit`, `inverter_bits`, `deslocar_esquerda`, `deslocar_direita`.

```luso
função principal devolve inteiro_64:
    inteiro_64 idade = 20
    booleano tem_bilhete = verdadeiro

    se idade maior_ou_igual 18 e tem_bilhete:
        escrever_linha("Entrada permitida.")

    se não (idade menor_que 12) ou tem_bilhete:
        escrever_linha("Condição válida.")

    devolver 0
```

### 4.3 Conversões entre tipos

Como o LusoCódigo tem tipagem estática, não mistura números diretamente com texto sem conversão explícita:

- `inteiro_para_texto(n)` — converte um inteiro para `texto`;
- `decimal_para_texto(x)` — converte um `decimal` para `texto`;
- `para_decimal(n)` — converte um inteiro para `decimal`;
- `para_inteiro(x)` — converte um `decimal` para `inteiro_64` (trunca a parte decimal).

```luso
função principal devolve inteiro_64:
    inteiro_64 unidades = 3
    decimal preço = 4.50
    decimal total = para_decimal(unidades) * preço

    texto mensagem = "Total a pagar: " + decimal_para_texto(total) + " EUR"
    escrever_linha(mensagem)
    devolver 0
```

---

## 5. Decisões e Repetições

### 5.1 Decisões: `se`, `se_não_se` e `se_não`

```luso
função principal devolve inteiro_64:
    inteiro_64 nota = 16

    se nota maior_ou_igual 18:
        escrever_linha("Excelente!")
    se_não_se nota maior_ou_igual 10:
        escrever_linha("Aprovado.")
    se_não:
        escrever_linha("Reprovado.")

    devolver 0
```

### 5.2 Repetição condicional: `enquanto`

O bloco dentro de `enquanto` repete-se **enquanto** a condição for verdadeira:

```luso
função principal devolve inteiro_64:
    inteiro_64 contador = 1
    enquanto contador menor_ou_igual 5:
        escrever_linha("Passo: " + inteiro_para_texto(contador))
        contador = contador + 1
    devolver 0
```

### 5.3 Repetição por intervalo ou coleção: `para_cada`

Podes usar `para_cada` com um intervalo numérico (`de inicio até fim`, em que `fim` é exclusivo, ou seja, `de 1 até 6` percorre `1, 2, 3, 4, 5`) ou sobre uma `lista` / `texto` (`em coleção`):

- `quebrar` — sai imediatamente do ciclo;
- `continuar` — salta o resto da volta atual e passa à próxima iteração.

```luso
função principal devolve inteiro_64:
    para_cada inteiro_64 n de 1 até 11:
        se n igual 3:
            continuar    ; salta o 3
        se n igual 7:
            quebrar      ; termina o ciclo ao chegar ao 7
        escrever_linha(inteiro_para_texto(n))
    devolver 0
```

---

## 6. Funções, Listas, Dicionários e Estruturas

### 6.1 Funções

Uma função recebe parâmetros com tipo e devolve um resultado (ou `vazio` se não devolver nada):

```luso
função dobrar(inteiro_64 x) devolve inteiro_64:
    devolver x * 2

função saudar(texto nome) devolve vazio:
    escrever_linha("Bom dia, " + nome + "!")

função principal devolve inteiro_64:
    saudar("Inês")
    escrever_linha("Dobro de 7 = " + inteiro_para_texto(dobrar(7)))
    devolver 0
```

### 6.2 Listas (`lista` e `lista[Tipo]`)

No LusoCódigo, `lista` representa uma lista dinâmica de inteiros (`inteiro_64`) e `lista[Tipo]` (como `lista[texto]`, `lista[Estrutura]` ou até `lista[lista[texto]]`) representa uma lista dinâmica tipada, ambas geridas automaticamente por contagem de referências:

- `adicionar(minha_lista, valor)` — acrescenta um elemento no fim;
- `remover_último(minha_lista)` — remove e devolve o último elemento;
- `comprimento(minha_lista)` — devolve quantos elementos existem;
- `somar_lista(minha_lista)` — soma todos os elementos (em listas de inteiros).

```luso
função principal devolve inteiro_64:
    lista pontuações = [10, 20, 30]
    adicionar(pontuações, 40)
    inteiro_64 último = remover_último(pontuações)

    lista[texto] linguagens = ["Luso", "Código"]
    para_cada texto nome em linguagens:
        escrever_linha(nome)

    escrever_linha("Removido: " + inteiro_para_texto(último))
    escrever_linha("Tamanho atual: " + inteiro_para_texto(comprimento(pontuações)))
    escrever_linha("Primeiro elemento: " + inteiro_para_texto(pontuações[0]))
    devolver 0
```

### 6.3 Dicionários (`dicionário`)

O tipo `dicionário` representa um mapa associativo dinâmico: associa chaves (`texto` ou inteiros) a valores inteiros.

- `contém_chave(mapa, chave)` — verifica se a chave existe (`1` se existe, `0` se não existe).

```luso
função principal devolve inteiro_64:
    dicionário armazem = {"maçãs": 12, "peras": 8}
    armazem["laranjas"] = 15

    se contém_chave(armazem, "maçãs"):
        escrever_linha("Maçãs em armazém: " + inteiro_para_texto(armazem["maçãs"]))
    devolver 0
```

### 6.4 Estruturas (`estrutura`)

Uma `estrutura` permite agrupar vários dados relacionados num único tipo personalizado:

```luso
estrutura Livro:
    texto título
    inteiro_64 páginas
    decimal preço

função principal devolve inteiro_64:
    Livro obra = Livro("Os Lusíadas", 320, 14.90)
    escrever_linha("Título: " + obra.título)
    escrever_linha("Páginas: " + inteiro_para_texto(obra.páginas))
    devolver 0
```

---

## 7. Usar a Biblioteca Padrão

O LusoCódigo inclui 4 módulos oficiais na pasta `fonte/lusocodigo/biblioteca/`, que importas com o prefixo `"padrão/..."`:

- `importar "padrão/matematica.luso" como mat`
  - `mat.potência(base, exp)`, `mat.fatorial(n)`, `mat.máximo_divisor_comum(a, b)`, `mat.mínimo_múltiplo_comum(a, b)`, `mat.é_par(n)`, `mat.limitar_intervalo(valor, min, max)`, `mat.média_lista(valores)`
- `importar "padrão/colecoes.luso" como col`
  - `col.máximo_lista(valores)`, `col.mínimo_lista(valores)`, `col.contém_inteiro(valores, alvo)`, `col.contar_ocorrências(valores, alvo)`, `col.índice_de(valores, alvo)`, `col.inverter_lista(valores)`, `col.filtrar_maiores_que(valores, limite)`
- `importar "padrão/texto.luso" como txt`
  - `txt.texto_vazio(t)`, `txt.começa_com(t, prefixo)`, `txt.termina_com(t, sufixo)`, `txt.contar_caractere(t, alvo)`, `txt.repetir_texto(t, vezes)`
- `importar "padrão/formatacao.luso" como fmt`
  - `fmt.escrever_inteiro(n)`, `fmt.escrever_inteiro_linha(n)`, `fmt.escrever_decimal_2(valor)`, `fmt.escrever_decimal_linha(valor)`, `fmt.escrever_separador(largura)`

Exemplo completo combinando os 4 módulos:

```luso
importar "padrão/matematica.luso" como mat
importar "padrão/colecoes.luso" como col
importar "padrão/texto.luso" como txt
importar "padrão/formatacao.luso" como fmt

função principal devolve inteiro_64:
    texto código = "PT-2026"
    se txt.começa_com(código, "PT-"):
        escrever_linha("Código português válido!")

    lista valores = [4, 7, 12, 9]
    escrever("Maior valor: ")
    fmt.escrever_inteiro_linha(col.máximo_lista(valores))
    escrever("2 elevado a 6 = ")
    fmt.escrever_inteiro_linha(mat.potência(2, 6))

    se mat.é_par(12):
        escrever_linha("12 é par.")

    devolver 0
```

---

## 8. Ver Como o Código Chega à Máquina (Inspetor e Conversão Direta: Níveis 2, 1, 0.4, 0.3, 0.2 e 0.1)

No LusoCódigo podes ver **exatamente** como o teu código de alto nível se transforma até chegar a zeros e uns.

### 8.1 O Inspetor Raio-X Pedagógico (`lusocodigo inspecionar`)

Executa:

```powershell
lusocodigo inspecionar exemplos/nivel1_soma_portatil.luso
```

Ou num programa de Nível 3:

```powershell
lusocodigo inspecionar exemplos/nivel3_ola_mundo.luso
```

O inspetor mostra-te:
- O código traduzido para Nível 2 (se partires do Nível 3);
- A representação intermédia de Nível 1;
- Cada instrução desmontada, os seus **octetos em hexadecimal** e os **campos de dígitos binários**!

Podes também usar:
- `lusocodigo traduzir programa.luso para nivel <nível>` (ou `para ingles`) — para converter diretamente entre níveis (`2`, `1`, `0.4`, `0.3`, `0.2`, `0.1` ou `ingles`), imprimindo no ecrã ou gravando num novo ficheiro com `saida novo.luso` (sem nunca alterar o original);
- `lusocodigo simular programa.luso com rastreio` — para acompanhar cada instrução executada passo a passo.

### 8.2 Descer ao Nível 2 (Estruturado)

No Nível 2 não existem `estrutura`, `lista`, `dicionário` nem `texto` dinâmico com contagem automática de referências — trabalhas apenas com tipos primitivos, ponteiros e funções:

```luso
; Nível 2 — Soma do dobro de dois inteiros
função somar_dobro(inteiro_64 a, inteiro_64 b) devolve inteiro_64:
    devolver (a + b) * 2

função principal devolve inteiro_64:
    devolver somar_dobro(10, 11)
```

Podes simular com `lusocodigo simular ficheiro_n2.luso` e ver o registo `acumulador=42` no final!

### 8.3 Descer ao Nível 1 (Montagem Portátil)

No Nível 1 escreves diretamente instruções para registos universais como `acumulador` e `contador`, seguindo sempre a ordem uniforme (`origem → destino`) sem parênteses, com preposições oficiais em minúsculas ou vírgulas (`,`):

```luso
.nível 1
.arquitetura x86_64

inicio:
    mover_valor 10 para acumulador
    mover_valor 32 para contador
    somar contador em acumulador
    retornar
```

Se mudares `.arquitetura x86_64` para `.arquitetura arm64`, o **mesmo código** continua a funcionar!

### 8.4 Descer ao Nível 0.4 (Linguagem de Montagem Luso — Ordem Uniforme e Preposições)

O **Nível 0.4** mantém o mesmo rigor 1-para-1 com o processador escolhido (`.arquitetura` e `.modelo`, sem registos universais nem síntese), mas torna a leitura e escrita uniformes em todas as arquiteturas: o **destino fica sempre no fim** (`origem → destino` em 2 operandos; `esquerda, direita → destino` em 3 operandos) sem parênteses e podes separar operandos livremente com **preposições em Português ou vírgulas** (`para`, `em`, `de`, `com`, entre outras):

```luso
.nível 0.4
.arquitetura x86_64
.modelo x86_64_generico

inicio:
    mover_valor 42 para registo_acumulador_64
    retornar
```

### 8.5 Descer ao Nível 0.3 (Linguagem de Montagem Clássica de Processador)

No **Nível 0.3** falas diretamente com a lógica, registos nativos, **ordem nativa dos operandos** (incluindo `origem, destino` em `guardar_memória` no ARM64 e RISC-V) e códigos de operação reais de **uma arquitetura e um modelo específico de processador** (`.arquitetura` e `.modelo`), usando **apenas vírgulas (`,`)** como separador e sem parênteses:

```luso
.nível 0.3
.arquitetura x86_64
.modelo x86_64_generico

inicio:
    mover_valor registo_acumulador_64, 42
    retornar
```

Se tentares escrever `acumulador` nos Níveis 0.3 ou 0.4, o compilador recusa e explica que deves usar o registo nativo `registo_acumulador_64`. Se usares uma preposição no Nível 0.3, o compilador avisa que apenas os Níveis 0.4 e 1 aceitam preposições (o Nível 0.3 aceita exclusivamente vírgulas).

### 8.6 Descer ao Nível 0.2 (Tradução Direta para Hexadecimal)

O **Nível 0.2** é a tradução direta, octeto a octeto, das instruções do Nível 0.3 para dígitos hexadecimais. O mesmo programa de cima em `x86_64` traduz-se diretamente para:

```luso
.nível 0.2
.arquitetura x86_64

48 C7 C0 2A 00 00 00  ; mover_valor registo_acumulador_64, 42
C3                    ; retornar
```

Podes gerar este nível automaticamente a partir de qualquer ficheiro superior com:

```powershell
lusocodigo traduzir programa.luso para nivel 0.2
```

### 8.7 Descer ao Nível 0.1 (Binário Direto e Visual em Texto)

O **Nível 0.1** é a conversão direta do Nível 0.2/0.3 para dígitos binários (`0` e `1`, agrupados em octetos de 8 dígitos binários):

```luso
.nível 0.1
.arquitetura x86_64

01001000 11000111 11000000 00101010 00000000 00000000 00000000  ; 48 C7 C0 2A 00 00 00
11000011                                                        ; C3
```

Se quiseres ver a representação **visual gráfica em texto** (`█` para `1` e `░` para `0`) para estudar cada dígito binário visualmente:

```powershell
lusocodigo traduzir programa.luso para nivel 0.1 com visual
lusocodigo inspecionar programa.luso com visual
```

### 8.8 Liberdade Total de Conversão, Inglês Clássico e Verificação (`1 ↔ 0.4 ↔ 0.3 ↔ 0.2 ↔ 0.1`)

Podes escrever em **qualquer nível** (`0.1`, `0.2`, `0.3`, `0.4`, `1`, `2` ou `3`) e converter para cima ou para baixo escolhendo a arquitetura (`arquitetura`) e o modelo específico de processador (`modelo`):

> **Importante para iniciantes:** o comando `lusocodigo traduzir` **nunca modifica o ficheiro original**.
> - **Sem `saida`:** mostra o resultado diretamente no terminal (não cria ficheiros).
> - **Com `saida novo.luso`:** cria um **ficheiro novo** no caminho indicado, deixando o original intacto.

```powershell
# Descer de nível e guardar em novos ficheiros (3/2/1 → 0.4 → 0.3 → 0.2 → 0.1)
lusocodigo traduzir exemplos/nivel1_soma_portatil.luso para nivel 0.4 com preposicoes arquitetura x86_64 modelo x86_64_generico saida soma_04.luso
lusocodigo traduzir soma_04.luso para nivel 0.3 arquitetura x86_64 modelo x86_64_generico saida soma_03.luso
lusocodigo traduzir soma_03.luso para nivel 0.2 arquitetura x86_64 modelo x86_64_generico saida soma_02.luso
lusocodigo traduzir soma_02.luso para nivel 0.1 arquitetura x86_64 modelo x86_64_generico com visual saida soma_01.luso

# Subir de nível (0.1 → 0.2 → 0.3 → 1)
lusocodigo traduzir soma_01.luso para nivel 0.2 arquitetura x86_64 modelo x86_64_generico saida volta_02.luso
lusocodigo traduzir soma_02.luso para nivel 0.3 arquitetura x86_64 modelo x86_64_generico saida volta_03.luso
lusocodigo traduzir soma_03.luso para nivel 1 arquitetura x86_64 modelo x86_64_generico saida volta_1.luso

# Converter o mesmo código portátil de Nível 1 para outra arquitetura/modelo (ARM64) ou Nível 0.4 com preposições
lusocodigo traduzir exemplos/nivel1_soma_portatil.luso para nivel 0.3 arquitetura arm64 modelo arm64_generico
lusocodigo traduzir exemplos/nivel1_soma_portatil.luso para nivel 0.4 com preposicoes arquitetura x86_64 modelo x86_64_generico

# Tradução bidirecional com linguagem de montagem clássica em inglês
lusocodigo traduzir exemplos/nivel03_soma_nativa_x86_64.luso para ingles saida soma.s
lusocodigo traduzir soma.s de ingles para nivel 0.4 com preposicoes arquitetura x86_64 modelo x86_64_generico

# Desmontar executáveis (Linux, Windows, macOS ou binário puro) para 0.2, 0.3, 0.4 ou inglês
lusocodigo desmontar programa.elf para nivel 0.4 com preposicoes
lusocodigo desmontar programa.exe para ingles
```

#### Como visualizar os novos ficheiros gerados
- **No terminal (PowerShell):** `Get-Content soma_01.luso -Encoding UTF8` (ou abre diretamente o ficheiro `.luso` no teu editor de código).
- **Com o Raio-X Pedagógico (todas as camadas alinhadas):**
  ```powershell
  lusocodigo inspecionar soma_03.luso arquitetura x86_64 modelo x86_64_generico com visual
  ```

#### Verificar o Nível 0.3 a partir do Nível 0.1 ou 0.2
Os níveis **0.1** e **0.2** podem ser usados para **verificar o Nível 0.3** — garantindo que todos os dígitos binários ou octetos correspondem a instruções válidas desse modelo de processador, ou comparando 1-para-1 com um ficheiro `0.3` através de `contra`:

```powershell
lusocodigo verificar exemplos/nivel01_soma_binario.luso arquitetura x86_64 modelo x86_64_generico
lusocodigo verificar exemplos/nivel01_soma_binario.luso contra exemplos/nivel03_soma_nativa_x86_64.luso arquitetura x86_64 modelo x86_64_generico
```

---

## 9. Guia de Erros Frequentes e Como os Resolver

| Erro / Sintoma | Causa mais comum | Como resolver |
|----------------|------------------|---------------|
| `Palavra reservada 'funcao' escrita sem rigor ortográfico.` | Faltou acento, cedilha ou escreveste em maiúsculas (por exemplo, `FUNÇÃO`, `se_nao`, `minimo`). | Escreve em **minúsculas com acentos exatos** (`função`, `se_não`, `mínimo`) ou corre `lusocodigo corrigir ficheiro.luso aplicar`. |
| `Esperado bloco indentado.` / `ErroSintatico` após `:` | As linhas dentro de `função`, `se` ou `enquanto` não estão avançadas com espaços. | Indenta de forma consistente (recomendado: **4 espaços** por nível). |
| `Função com retorno inteiro_64 deve devolver valor.` | Esqueceste o `devolver ...` no final de uma função que promete devolver um valor. | Adiciona `devolver 0` (ou o valor adequado) em todos os caminhos da função. |
| `Palavra em inglês proibida` (por exemplo, `if`, `return`, `while`) | Usaste sintaxe de outra linguagem por hábito. | Troca para `se`, `devolver`, `enquanto`, entre outras. |
| `Registo universal abstrato 'acumulador' é proibido no Nível 0.3/0.4` | Usaste `acumulador` com `.nível 0.3` ou `.nível 0.4`. | Muda para `.nível 1` (se queres portabilidade) ou usa o registo nativo (por exemplo, `registo_acumulador_64`). |
| `Preposição 'para' não é permitida no Nível 0.3` | Usaste preposição em vez de vírgula num ficheiro `.nível 0.3`. | No Nível 0.3 usa apenas `,` (ordem nativa), ou muda para `.nível 0.4` ou `.nível 1` para usar preposições em minúsculas. |
| `Extensão de ficheiro inválida` | Tentaste compilar um ficheiro que não termina em `.luso`. | Renomeia o ficheiro para terminar em `.luso`. |

**Fluxo recomendado antes de compilar qualquer projeto:**

```powershell
lusocodigo corrigir meu_codigo.luso aplicar
lusocodigo verificar meu_codigo.luso
lusocodigo compilar meu_codigo.luso
```

---

## 10. 5 Exercícios Práticos (com Soluções Completas)

Tenta resolver cada exercício num ficheiro `.luso` antes de ver a solução!

### Exercício 1 — Calculadora de Média e Classificação

**Enunciado:** Cria um programa no Nível 3 que guarde duas notas inteiras (`14` e `17`), calcule a média em `decimal`, imprima a média com `decimal_para_texto` e classifique o resultado usando `se` / `se_não_se` / `se_não` (`Bom` se `maior_ou_igual 14.0`, `Suficiente` se `maior_ou_igual 10.0`, `Insuficiente` caso contrário).

<details>
<summary>Ver solução completa (<code>ex1_media.luso</code>)</summary>

```luso
função principal devolve inteiro_64:
    inteiro_64 nota1 = 14
    inteiro_64 nota2 = 17
    decimal média = para_decimal(nota1 + nota2) / 2.0

    escrever("Média: ")
    escrever_linha(decimal_para_texto(média))

    se média maior_ou_igual 14.0:
        escrever_linha("Classificação: Bom")
    se_não_se média maior_ou_igual 10.0:
        escrever_linha("Classificação: Suficiente")
    se_não:
        escrever_linha("Classificação: Insuficiente")

    devolver 0
```

</details>

---

### Exercício 2 — Soma de Números Pares com `para_cada`, `continuar` e `quebrar`

**Enunciado:** Importa `padrão/matematica.luso` como `mat`. Percorre os números de `1` até `11` (`de 1 até 11`). Se o número for `9`, interrompe o ciclo com `quebrar`. Se não for par (`mat.é_par`), salta com `continuar`. Soma os restantes números pares e devolve o total (`2 + 4 + 6 + 8 = 20`).

<details>
<summary>Ver solução completa (<code>ex2_pares.luso</code>)</summary>

```luso
importar "padrão/matematica.luso" como mat

função principal devolve inteiro_64:
    inteiro_64 soma_pares = 0

    para_cada inteiro_64 n de 1 até 11:
        se n igual 9:
            quebrar
        se não mat.é_par(n):
            continuar
        soma_pares = soma_pares + n

    escrever("Soma dos pares até 8: ")
    escrever_linha(inteiro_para_texto(soma_pares))
    devolver soma_pares
```

</details>

---

### Exercício 3 — Análise de Temperaturas com Listas e Biblioteca Padrão

**Enunciado:** Cria uma `lista` com `[18, 22, 25, 19]`. Adiciona `99` com `adicionar`, remove-o logo com `remover_último`, e usa `comprimento`, `col.máximo_lista`, `mat.média_lista` e `fmt` para apresentar os resultados.

<details>
<summary>Ver solução completa (<code>ex3_temperaturas.luso</code>)</summary>

```luso
importar "padrão/colecoes.luso" como col
importar "padrão/matematica.luso" como mat
importar "padrão/formatacao.luso" como fmt

função principal devolve inteiro_64:
    lista temperaturas = [18, 22, 25, 19]
    adicionar(temperaturas, 99)
    inteiro_64 descartada = remover_último(temperaturas)

    inteiro_64 total = comprimento(temperaturas)
    inteiro_64 máxima = col.máximo_lista(temperaturas)
    decimal média = mat.média_lista(temperaturas)

    escrever("Leituras válidas: ")
    fmt.escrever_inteiro_linha(total)
    escrever("Descartada: ")
    fmt.escrever_inteiro_linha(descartada)
    escrever("Máxima: ")
    fmt.escrever_inteiro_linha(máxima)
    escrever("Média: ")
    fmt.escrever_decimal_linha(média)
    devolver 0
```

</details>

---

### Exercício 4 — Ficha de Aluno com Estrutura e Dicionário

**Enunciado:** Define uma `estrutura Aluno` com campos `texto código` e `texto nome`. Cria um aluno `AL-101` chamado `"Mariana Silva"`, cria um `dicionário` de notas, verifica com `txt.começa_com` se o código começa por `"AL-"` e com `contém_chave` se o nome existe no dicionário, imprimindo a respetiva nota.

<details>
<summary>Ver solução completa (<code>ex4_aluno.luso</code>)</summary>

```luso
importar "padrão/texto.luso" como txt

estrutura Aluno:
    texto código
    texto nome

função principal devolve inteiro_64:
    Aluno a = Aluno("AL-101", "Mariana Silva")
    dicionário notas = {"Mariana Silva": 18, "João Costa": 15}

    se txt.começa_com(a.código, "AL-") e contém_chave(notas, a.nome):
        escrever(a.nome)
        escrever(" — Nota: ")
        escrever_linha(inteiro_para_texto(notas[a.nome]))
        devolver 0

    devolver 1
```

</details>

---

### Exercício 5 — Potência no Nível 3 e Soma em Ciclo no Nível 1

**Enunciado:**
- **Parte A (Nível 3):** Calcula `2` elevado a `5` usando `mat.potência(2, 5)` e devolve o resultado (`32`).
- **Parte B (Nível 1):** Escreve um programa portátil com `.nível 1` e `.arquitetura x86_64` que some os números de `5` até `1` (`5 + 4 + 3 + 2 + 1 = 15`) usando `mover_valor`, `somar`, `decrementar`, `comparar` e `saltar_se_diferente`, e testa-o com `lusocodigo simular ... com rastreio` e `lusocodigo inspecionar`.

<details>
<summary>Ver soluções completas (<code>ex5_potencia.luso</code> e <code>ex5_soma_n1.luso</code>)</summary>

**Parte A (`ex5_potencia.luso`):**

```luso
importar "padrão/matematica.luso" como mat

função principal devolve inteiro_64:
    inteiro_64 resultado = mat.potência(2, 5)
    escrever("2 elevado a 5 = ")
    escrever_linha(inteiro_para_texto(resultado))
    devolver resultado
```

**Parte B (`ex5_soma_n1.luso`):**

```luso
.nível 1
.arquitetura x86_64

inicio:
    mover_valor 0 para acumulador
    mover_valor 5 para contador
ciclo:
    somar contador em acumulador
    decrementar contador
    comparar contador com 0
    saltar_se_diferente ciclo
    retornar
```

Para veres o funcionamento passo a passo da Parte B:

```powershell
lusocodigo simular ex5_soma_n1.luso com rastreio
lusocodigo inspecionar ex5_soma_n1.luso
```

</details>

---

## Próximos Passos

- Explora os programas reais na pasta `exemplos/` (como `exemplos/nivel3_gestor_inventario.luso` e `exemplos/nivel3_gestor_energia_solar.luso`).
- Consulta a [ESPECIFICACAO.md](ESPECIFICACAO.md) sempre que quiseres ver a gramática formal completa ou todos os tipos e funções embutidas.
- Consulta o mapa de arquitetura em [ARQUITETURA.md](ARQUITETURA.md) se quiseres perceber como os módulos do compilador estão organizados.
