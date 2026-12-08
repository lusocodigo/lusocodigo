# LusoCódigo (`.luso`)

**Compilador multinível em Português de Portugal Clássico com tabelas externas de arquiteturas e zero dependências de runtime.**

LusoCódigo separa rigorosamente a linguagem da máquina: o núcleo binário não contém *opcodes* nem registos *hardcoded* — toda a semântica de codificação, largura de bits, extensões modulares e perfis de CPU reside em ficheiros JSON validados por esquema.

---

## Principais Características

- **Português de Portugal Clássico com rigor ortográfico:** palavras-chave, mnemónicas e identificadores padrão validados pelo léxico (com sugestões automáticas e corretor `lusocodigo corrigir`).
- **Compilador multinível real:**
  - **Nível 0.1 / 0.2 / 0.3 / 1 (Montagem):** registos universais (`ACUMULADOR`, `CONTADOR`, `DADOS`, `BASE`, `PONTEIRO_PILHA`, …) ou registos nativos de hardware, com síntese portátil opcional no Nível 1 e rigor literal no Nível 0.3.
  - **Nível 2 (Estruturado):** tipagem estática (`INTEIRO_8/16/32/64`, `DECIMAL`, `PONTEIRO`, `CARACTERE`, `BOOLEANO`), funções, `SE`/`SE_NÃO_SE`/`SE_NÃO`, `ENQUANTO`, `PARA_CADA`, alocação por arena, otimizador de IR (*linear scan*) e blocos `MONTADOR_INÍCIO` embutidos.
  - **Nível 3 (Alto Nível):** `ESTRUTURA`, `LISTA`, `DICIONÁRIO`, `TEXTO`, `DECIMAL`, referências `FRACO`, gestão automática de memória por contagem de referências (**ARC**), biblioteca padrão (`biblioteca/`) e interoperabilidade C (`EXTERNO`).
- **Multi-arquitetura orientada a dados:** `x86_64`, `arm64`, `riscv64`, `avr`, `z80`, `mos6502` — com extensões modulares (ex.: `bits`, `sem_sinal`, `enderecamento_indexado`, `sse2`, `avx2`, `aes`, `mmx`, `decimal_sse2`, `neon`, `decimal_fp64`, `hardware_completo`) e perfis de CPU com herança (`perfis_cpu/`).
- **Empacotadores nativos integrados:** `pe`, `elf`, `obj` (ELF64 relocável), `coff`, `macho`, `macho-obj`, `bin` (binário puro) e `hex` (Intel HEX).
- **Ferramentas de primeira classe:** CLI completa, simulador passo-a-passo, desmontador (`DesmontadorBinario`), Raio-X Pedagógico (ascendente e descendente), servidor LSP 3.17 (`lusocodigo-lsp`), e validação cruzada contra `objdump`/`llvm-mc`/`qemu`.

---

## Arquitetura do Compilador

```
  Código .luso (Nível 3)
        │  [lexico_n3 -> sintatico_n3 -> verificador_n3 -> tradutor_n3 + runtime_n3]
        ▼
  Código .luso (Nível 2)  ◄── (ou entrada direta Nível 2)
        │  [lexico_n2 -> sintatico_n2 -> verificador_n2 -> ir_otimizador -> gerador_n2 + runtime_n2]
        ▼
  IR de Montagem (Nível 1) ◄── (ou entrada direta Nível 0.1–1 via montador + sintese_nivel1)
        │  [motor_binario + tabela + perfis]
        ▼
  Código Máquina + Símbolos + Relocações
        │  [empacotadores: elf, pe, macho, objeto_elf, objeto_coff, binario_puro]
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
- `lusocodigo` — interface de linha de comandos principal
- `lusocodigo-lsp` — servidor Language Server Protocol (stdio)

---

## Exemplos Rápidos

### Nível 1 — Soma portátil (`exemplos/nivel1_soma_portatil.luso`)

```luso
.nível "1"
.arquitetura "x86_64"

inicio:
    MOVER_VALOR(ACUMULADOR, 15)
    MOVER_VALOR(CONTADOR, 27)
    SOMAR(ACUMULADOR, CONTADOR)
    RETORNAR()
```

### Nível 2 — Fatorial (`exemplos/nivel2_fatorial.luso`)

```luso
FUNÇÃO fatorial(INTEIRO_64 n) -> INTEIRO_64:
    SE n <= 1:
        DEVOLVER 1
    DEVOLVER n * fatorial(n - 1)

FUNÇÃO principal() -> INTEIRO_64:
    DEVOLVER fatorial(5)
```

### Nível 3 — Gestor de Inventário com Biblioteca Padrão (`exemplos/nivel3_gestor_inventario.luso`)

```luso
IMPORTAR "std/matematica.luso" COMO mat
IMPORTAR "std/colecoes.luso" COMO col
IMPORTAR "std/texto.luso" COMO txt
IMPORTAR "std/formatacao.luso" COMO fmt

ESTRUTURA Produto:
    TEXTO codigo
    TEXTO nome
    INTEIRO_64 quantidade
    DECIMAL preco_unitario
```

Veja também [nivel3_ola_mundo.luso](file:///c:/Users/JPara/Desktop/Luso_Código/exemplos/nivel3_ola_mundo.luso) e [nivel3_gestor_energia_solar.luso](file:///c:/Users/JPara/Desktop/Luso_Código/exemplos/nivel3_gestor_energia_solar.luso).

---

## Utilização da CLI (`lusocodigo`)

| Subcomando | Descrição | Exemplo |
|------------|-----------|---------|
| `compilar` | Compila `.luso` para executável, objeto, binário ou HEX | `lusocodigo compilar exemplos/nivel2_fatorial.luso --alvo x86_64 --formato elf -o fatorial` |
| `traduzir` | Traduz Nível 3 para Nível 2 | `lusocodigo traduzir exemplos/nivel3_ola_mundo.luso -o out_n2.luso` |
| `verificar` | Verifica ortografia, sintaxe, tipos e codificação | `lusocodigo verificar exemplos/nivel3_gestor_inventario.luso --modelo x86_64_moderno` |
| `corrigir` | Corrige acentuação de palavras-chave/mnemónicas | `lusocodigo corrigir ficheiro.luso --aplicar` |
| `simular` | Executa passo-a-passo no simulador interno | `lusocodigo simular exemplos/nivel2_fatorial.luso --alvo x86_64` |
| `inspecionar` | Relatório Raio-X Pedagógico (código, bytes e bits) | `lusocodigo inspecionar exemplos/nivel1_soma_portatil.luso` |
| `desmontar` | Desmonta um binário puro para LusoCódigo Nível 1 | `lusocodigo desmontar prog.bin --alvo avr --bits` |
| `ajuda` | Lista modelos de CPU, categorias ou instruções | `lusocodigo ajuda --modelo x86_64_moderno` |
| `comparar` | Compara dois perfis de CPU | `lusocodigo comparar --modelos x86_pentium4 x86_64_moderno` |
| `lsp` | Inicia o servidor LSP via `stdio` | `lusocodigo lsp` |

---

## Arquiteturas, Perfis e Formatos Suportados

### Arquiteturas em `tabelas_arquitetura/`

| Arquitetura | Largura | Extensões modulares disponíveis |
|-------------|---------|---------------------------------|
| `x86_64` | 64-bit | `bits`, `sem_sinal`, `enderecamento_indexado`, `sub_larguras`, `mmx`, `sse2`, `avx2`, `aes`, `decimal_sse2` |
| `arm64` | 64-bit | `bits`, `sem_sinal`, `enderecamento_indexado`, `neon`, `decimal_fp64` |
| `riscv64` | 64-bit | Base + extensão M (`MULTIPLICAR`, `DIVIDIR`, `RESTO_DIVISÃO`) |
| `avr` | 8-bit | Base + `hardware_completo` |
| `z80` | 8-bit | Base (inclui portas E/S e `COPIAR_BLOCO`) |
| `mos6502` | 8-bit | Base (acumulador, transporte, deslocamentos e interrupções) |

### Perfis de CPU em `perfis_cpu/`

`x86_64_generico`, `x86_64_moderno`, `x86_pentium4`, `arm64_generico`, `arm64_neon`, `riscv64_generico`, `avr_generico`, `z80_generico`, `mos6502_generico`.

### Biblioteca Padrão (`biblioteca/`)

Importável via `IMPORTAR "std/<modulo>.luso" [COMO alias]`:
- `std/matematica.luso` — `potencia`, `fatorial`, `mdc`, `mmc`, `eh_par`, `limitar_intervalo`, `media_lista`
- `std/colecoes.luso` — `maximo_lista`, `minimo_lista`, `contem_inteiro`, `contar_ocorrencias`, `indice_de`, `inverter_lista`, `filtrar_maiores_que`
- `std/texto.luso` — `texto_vazio`, `comeca_com`, `termina_com`, `contar_caractere`, `repetir_texto`
- `std/formatacao.luso` — `escrever_inteiro`, `escrever_inteiro_linha`, `escrever_decimal_2`, `escrever_decimal_linha`, `escrever_separador`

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

- [ESPECIFICACAO.md](file:///c:/Users/JPara/Desktop/Luso_Código/docs/ESPECIFICACAO.md) — Especificação formal da linguagem, gramática, tipos, ARC e contrato das tabelas JSON.
- [CONTRIBUTING.md](file:///c:/Users/JPara/Desktop/Luso_Código/CONTRIBUTING.md) — Guia de contribuição, arquitetura de módulos e como adicionar arquiteturas/instruções.
