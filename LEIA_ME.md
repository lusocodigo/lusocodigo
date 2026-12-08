# LusoCódigo (`.luso`)

**Compilador multinível em Português de Portugal Clássico com tabelas externas de arquiteturas e zero dependências de runtime.**

O LusoCódigo separa rigorosamente a linguagem da máquina: o núcleo binário não contém *opcodes* nem registos *hardcoded* — toda a semântica de codificação, largura de bits, extensões modulares e perfis de processador reside em ficheiros JSON validados por esquema.

---

## Principais Características

- **100% Português de Portugal com rigor ortográfico obrigatório:** palavras-chave, diretivas, mnemónicas, registos, funções padrão, nomes de módulos e ficheiros do projeto estão integralmente em Português correto com acentos e cedilhas (sem siglas em inglês na linguagem). Escritas sem diacríticos ou termos legados são detetadas e corrigidas com `lusocodigo corrigir`.
- **100% Minúsculas uniformes em toda a linguagem `.luso`:** diretivas (`.nível`, `.arquitetura`, `.modelo`, `.global`), dados (`origem`, `octetos`, `palavras`), blocos (`montagem`, `montador_início`, `montador_fim`), palavras-chave (`função`, `inteiro_64`, `se_não`), instruções (`mover_valor`, `cifrar_bloco_128`), registos (`acumulador`, `registo_acumulador_64`) e biblioteca padrão (`importar "padrão/..."`, `é_par`, `potência`, `máximo_lista`) usam exclusivamente minúsculas.
- **Consola Windows em UTF-8 automático e comentários pedagógicos:** `ferramentas/terminal_utf8.py` ativa a página de código UTF-8 (`65001`) no arranque para exibir acentos sem corrupção. Nos comentários do código-fonte e exemplos, prioriza-se o Português completo para autoaprendizagem (siglas internacionais aparecem apenas entre parênteses como referência educativa).
- **Compilador multinível real (`0.1` a `3`):**
  - **Nível 0.1 / 0.2 / 0.3 / 1 (Montagem):** registos universais (`acumulador`, `contador`, `dados`, `base`, `ponteiro_pilha`, …) ou registos nativos de hardware (ex.: `registo_acumulador_64`), com síntese portátil opcional no Nível 1 e rigor literal 1-para-1 no Nível 0.3 (sem ciclos ocultos).
  - **Nível 2 (Estruturado):** tipagem estática (`inteiro_8`, `inteiro_16`, `inteiro_32`, `inteiro_64`, `decimal`, `ponteiro`, `caractere`, `booleano`), funções, `se`/`se_não_se`/`se_não`, `enquanto`, `para_cada`, alocação por blocos, otimizador de representação intermédia (varrimento linear) e blocos `montador_início` ... `montador_fim` embutidos.
  - **Nível 3 (Alto Nível):** `estrutura`, `lista`, `dicionário`, `texto`, `decimal`, referências `fraco`, gestão automática de memória por contagem automática de referências (ARC), biblioteca padrão (`biblioteca/`) e interoperabilidade C (`externo`).
- **Multi-arquitetura orientada a dados:** `x86_64`, `arm64`, `riscv64`, `avr`, `z80`, `mos6502` — com extensões modulares (`bits`, `sem_sinal`, `enderecamento_indexado`, `sub_larguras`, `multimedia_64`, `vetores_128`, `vetores_256`, `cifra_bloco`, `decimal_64`, `circuito_completo`) e perfis de processador com herança (`perfis_processador/`).
- **Empacotadores nativos integrados:** `pe`, `elf`, `obj` (objeto relocável Linux), `coff` (objeto relocável Windows), `macho`, `macho-obj`, `bin` (binário puro) e `hex` (Intel HEX).
- **Ferramentas de primeira classe:** interface de linha de comandos (`linha_comandos.py`) com configuração UTF-8 automática (`terminal_utf8.py`), simulador passo-a-passo, desmontador (`DesmontadorBinario`), Raio-X Pedagógico (`raio_x.py`), servidor de editor (`servidor_editor.py` / `lusocodigo-editor`), e validação cruzada contra ferramentas externas (`objdump`/`llvm-mc`/`qemu`).

---

## Arquitetura do Compilador

```
  Código .luso (Nível 3)
        │  [lexico_n3 -> sintatico_n3 -> verificador_n3 -> tradutor_n3 + execucao_n3]
        ▼
  Código .luso (Nível 2)  ◄── (ou entrada direta Nível 2)
        │  [lexico_n2 -> sintatico_n2 -> verificador_n2 -> otimizador_n2 -> gerador_n2 + execucao_n2]
        ▼
  IR de Montagem (Nível 1) ◄── (ou entrada direta Nível 0.1–1 via montador + sintese_nivel1)
        │  [motor_binario + tabela + perfis]
        ▼
  Código Máquina + Símbolos + Relocações
        │  [empacotadores: executavel_linux, executavel_windows, executavel_macos,
        │                  objeto_linux, objeto_windows, binario_puro, convencao_chamada]
        ▼
  Executável / Objeto / Binário / Intel HEX
```

---

## Instalação

Requer **Python >= 3.12**. O compilador em si tem **zero dependências externas de runtime**.

```bash
# Instalação em modo editável com ferramentas de desenvolvimento e testes
pip install -e ".[dev]"
```

Comandos instalados:
- `lusocodigo` — interface de linha de comandos principal (`ferramentas/linha_comandos.py`)
- `lusocodigo-editor` — servidor Language Server Protocol (`ferramentas/servidor_editor.py`, stdio)

> No Windows, `lusocodigo` configura automaticamente o terminal para UTF-8 (página de código `65001`) através de `ferramentas/terminal_utf8.py` para exibir acentos e cedilhas corretamente.

---

## Exemplos Rápidos

### Nível 1 — Soma portátil (`exemplos/nivel1_soma_portatil.luso`)

```luso
.nível "1"
.arquitetura "x86_64"

inicio:
    mover_valor(acumulador, 15)
    mover_valor(contador, 27)
    somar(acumulador, contador)
    retornar()
```

### Nível 2 — Fatorial (`exemplos/nivel2_fatorial.luso`)

```luso
função fatorial(inteiro_64 n) -> inteiro_64:
    se n <= 1:
        devolver 1
    se_não:
        devolver n * fatorial(n - 1)

função principal() -> inteiro_64:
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

Veja também [nivel3_ola_mundo.luso](file:///c:/Users/JPara/Desktop/Luso_Código/exemplos/nivel3_ola_mundo.luso), [nivel3_gestor_energia_solar.luso](file:///c:/Users/JPara/Desktop/Luso_Código/exemplos/nivel3_gestor_energia_solar.luso) e [nivel3_frota_mobilidade_eletrica.luso](file:///c:/Users/JPara/Desktop/Luso_Código/exemplos/nivel3_frota_mobilidade_eletrica.luso).

---

## Utilização da CLI (`lusocodigo`)

| Subcomando | Descrição | Exemplo |
|------------|-----------|---------|
| `compilar` | Compila `.luso` para executável, objeto, binário ou HEX (aceita `--sem-otimizacao`, `--biblioteca`, `--formato`) | `lusocodigo compilar exemplos/nivel2_fatorial.luso --alvo x86_64 --formato elf -o fatorial` |
| `traduzir` | Traduz Nível 3 para Nível 2 | `lusocodigo traduzir exemplos/nivel3_ola_mundo.luso -o out_n2.luso` |
| `verificar` | Verifica ortografia, sintaxe, tipos e codificação | `lusocodigo verificar exemplos/nivel3_gestor_inventario.luso --modelo x86_64_moderno` |
| `corrigir` | Corrige acentuação de palavras-chave/mnemónicas | `lusocodigo corrigir ficheiro.luso --aplicar` |
| `simular` | Executa passo-a-passo no simulador interno (aceita `--rastreio`) | `lusocodigo simular exemplos/nivel2_fatorial.luso --alvo x86_64 --rastreio` |
| `inspecionar` | Relatório Raio-X Pedagógico (código, octetos e bits) | `lusocodigo inspecionar exemplos/nivel1_soma_portatil.luso` |
| `desmontar` | Desmonta um binário puro para LusoCódigo Nível 1 (aceita `--largura-bits`) | `lusocodigo desmontar prog.bin --alvo avr --largura-bits` |
| `ajuda` | Lista modelos de processador, categorias ou instruções | `lusocodigo ajuda --modelo x86_64_moderno` |
| `comparar` | Compara dois perfis de processador | `lusocodigo comparar --modelos x86_64_classico x86_64_moderno` |
| `servidor-editor` | Inicia o servidor LSP via `stdio` | `lusocodigo servidor-editor` |

---

## Arquiteturas, Perfis e Formatos Suportados

### Arquiteturas em `tabelas_arquitetura/`

| Arquitetura | Largura | Extensões modulares disponíveis |
|-------------|---------|---------------------------------|
| `x86_64` | 64 bits | `bits`, `sem_sinal`, `enderecamento_indexado`, `sub_larguras`, `multimedia_64`, `vetores_128`, `vetores_256`, `cifra_bloco`, `decimal_64` |
| `arm64` | 64 bits | `bits`, `sem_sinal`, `enderecamento_indexado`, `vetores_128`, `decimal_64` |
| `riscv64` | 64-bit | Base + extensão M (`multiplicar`, `dividir`, `resto_divisão`) |
| `avr` | 8-bit | Base + `circuito_completo` |
| `z80` | 8-bit | Base (inclui portas E/S e `copiar_bloco`) |
| `mos6502` | 8-bit | Base (acumulador, transporte, deslocamentos e interrupções) |

### Perfis de Processador em `perfis_processador/`

`x86_64_generico`, `x86_64_moderno`, `x86_64_classico`, `arm64_generico`, `arm64_vetorial`, `riscv64_generico`, `avr_generico`, `z80_generico`, `mos6502_generico`.

### Biblioteca Padrão (`biblioteca/`)

Importável via `importar "padrão/<modulo>.luso" [como alias]`:
- `padrão/matematica.luso` — `potência`, `fatorial`, `máximo_divisor_comum`, `mínimo_múltiplo_comum`, `é_par`, `limitar_intervalo`, `média_lista`
- `padrão/colecoes.luso` — `máximo_lista`, `mínimo_lista`, `contém_inteiro`, `contar_ocorrências`, `índice_de`, `inverter_lista`, `filtrar_maiores_que`
- `padrão/texto.luso` — `texto_vazio`, `começa_com`, `termina_com`, `contar_caractere`, `repetir_texto`
- `padrão/formatacao.luso` — `escrever_inteiro`, `escrever_inteiro_linha`, `escrever_decimal_2`, `escrever_decimal_linha`, `escrever_separador`

---

## Testes e Verificação Estática

```bash
# Verificação de tipos estrita
mypy nucleo empacotadores ferramentas

# Suíte completa de testes
pytest -q
```

---

## Documentação Adicional

- [MANUAL_INICIANTE.md](file:///c:/Users/JPara/Desktop/Luso_Código/documentacao/MANUAL_INICIANTE.md) — Manual passo a passo para iniciantes (com configuração de terminal Windows, biblioteca padrão, Raio-X e exercícios resolvidos).
- [ESPECIFICACAO.md](file:///c:/Users/JPara/Desktop/Luso_Código/documentacao/ESPECIFICACAO.md) — Especificação formal da linguagem, gramática, tipos, ARC e contrato das tabelas JSON.
- [CONTRIBUIR.md](file:///c:/Users/JPara/Desktop/Luso_Código/CONTRIBUIR.md) — Guia de contribuição, arquitetura de módulos e como adicionar arquiteturas/instruções.
