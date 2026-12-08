# Especificação Formal — LusoCódigo (`.luso`)

Versão de referência: **0.1.0**

Este documento define as regras léxicas, sintáticas, de tipagem, de gestão de memória e o contrato das tabelas externas de arquitetura do compilador LusoCódigo.

---

## 1. Léxico e Rigor Ortográfico

1. **Codificação:** todos os ficheiros `.luso` devem estar em **UTF-8**.
2. **Rigor ortográfico obrigatório:** palavras-chave, mnemónicas, diretivas e funções padrão com diacríticos devem ser escritas com a acentuação exata em Português de Portugal Clássico.
   - Exemplos: `FUNÇÃO`, `SE_NÃO`, `SE_NÃO_SE`, `NÃO`, `DICIONÁRIO`, `ALOCAR_MEMÓRIA`, `LIBERTAR_MEMÓRIA`, `MONTADOR_INÍCIO`, `PONTEIRO_BASE`, `ÍNDICE_ORIGEM`, `.nível`, `máximo`, `mínimo`, `contém_chave`, `contagem_referências`.
   - Escritas sem diacríticos (ex.: `FUNCAO`, `SE_NAO`, `.nivel`, `minimo`) produzem `ErroLexico` / `ErroCodificacao` com sugestão da grafia correta.
3. **Comentários:**
   - Linha: `; ...`, `# ...` ou `// ...` até ao fim da linha.
4. **Indentação significativa (Níveis 2 e 3):**
   - Blocos são delimitados por `:` seguido de aumento de indentação (`INDENTAR` / `DESINDENTAR`), à semelhança de Python.
   - Quebras de linha dentro de listas de parâmetros ou expressões não são combinadas implicitamente como continuação de linha.
5. **Literais:**
   - Inteiros: decimais (`42`, `-7`) ou hexadecimais (`0x2A`).
   - Decimais (vírgula flutuante 64-bit IEEE-754): `3.14`, `0.5`.
   - Caractere: `'a'`, `'\n'`.
   - Texto: `"Olá, mundo!"`.
   - Booleanos: `VERDADEIRO`, `FALSO`.

---

## 2. Diretivas e Módulos

### 2.1 Diretivas de Cabeçalho (Nível 0.1–1)

```luso
.nível "1"                 ; Valores válidos: "0.1", "0.2", "0.3", "1", "2", "3"
.arquitetura "x86_64"      ; Identificador de arquitetura em tabelas_arquitetura/
.modelo "x86_64_moderno"   ; Perfil de CPU em perfis_cpu/
.global simbolo1, simbolo2 ; Exportação de símbolos para ficheiros objeto
```

### 2.2 Importação de Módulos (`nucleo/modulos.py`)

```luso
IMPORTAR "caminho/modulo.luso"
IMPORTAR "std/matematica.luso" COMO mat
```

Ordem de resolução:
1. Caminhos absolutos são resolvidos diretamente.
2. Prefixos `std/` ou `biblioteca/` são resolvidos contra `<raiz>/biblioteca/` (com fallback para o diretório do ficheiro atual).
3. Outros caminhos relativos são procurados primeiro no diretório do ficheiro atual e, caso não existam, em `<raiz>/biblioteca/`.
4. Ciclos de importação geram `ErroSintatico`. Quando `COMO alias` é usado, as declarações `FUNÇÃO` e `ESTRUTURA` do módulo importado (exceto `principal`) são isoladas sob `alias__nome` e referências `alias.simbolo` são reescritas automaticamente.

---

## 3. Gramática Resumida (EBNF)

### 3.1 Nível 0.1–1 (Montagem)

```ebnf
programa_n1   ::= { diretiva | etiqueta_def | instrucao_n1 | diretiva_dados } ;
etiqueta_def  ::= IDENTIFICADOR ":" ;
instrucao_n1  ::= MNEMONICA [ "(" [ operando { "," operando } ] ")" ] ;
operando      ::= REGISTO
                | IMEDIATO
                | IDENTIFICADOR
                | "[" REGISTO [ ("+" | "-") IMEDIATO ] "]"
                | "[" REGISTO "+" REGISTO [ "*" (1|2|4|8) ] [ ("+" | "-") IMEDIATO ] "]"
                | "[" IMEDIATO "]" ;
diretiva_dados ::= "ORIGEM" IMEDIATO | "BYTES" lista_bytes | "PALAVRAS" lista_palavras ;
```

Sub-níveis de montagem:
- **0.1 / 0.2:** montagem estrita por tabela sem síntese portátil.
- **0.3 (Nativo Literal):** proíbe síntese portátil oculta e instruções/módulos desativados no perfil de CPU ativo.
- **1 (Portátil):** permite registos universais e síntese automática de instruções ausentes via bloco `portatil.sequencia_equivalente` da tabela JSON.

### 3.2 Nível 2 (Estruturado)

```ebnf
programa_n2   ::= { declaracao_fn } ;
declaracao_fn ::= [ "EXTERNO" ] "FUNÇÃO" IDENT "(" [ params ] ")" "->" tipo ( ":" bloco_n2 | NEWLINE ) ;
params        ::= tipo IDENT { "," tipo IDENT } ;
instrucao_n2  ::= tipo IDENT "=" expr
                | IDENT "=" expr
                | IDENT "[" expr "]" "=" expr
                | "SE" expr ":" bloco_n2 { "SE_NÃO_SE" expr ":" bloco_n2 } [ "SE_NÃO" ":" bloco_n2 ]
                | "ENQUANTO" expr ":" bloco_n2
                | "PARA_CADA" IDENT "EM" expr ".." expr ":" bloco_n2
                | "DEVOLVER" [ expr ]
                | "QUEBRAR" | "CONTINUAR"
                | "LIBERTAR_MEMÓRIA" "(" expr ")"
                | "MONTADOR_INÍCIO" [ "(" TEXTO ")" ] ":" bloco_asm "MONTADOR_FIM"
                | expr ;
```

### 3.3 Nível 3 (Alto Nível)

Estende o Nível 2 com:
- `ESTRUTURA Nome:` seguida de campos `tipo nome` ou `FRACO tipo nome`.
- Tipos dinâmicos: `TEXTO`, `LISTA`, `DICIONÁRIO` e tipos de `ESTRUTURA` definidos pelo utilizador.
- Literais compostos: `[e1, e2, ...]`, `{k1: v1, ...}`, `NomeEstrutura(arg1, ...)`.
- `PARA_CADA tipo var EM colecao:` além de intervalos `inicio..fim`.
- Acesso e atribuição de campos: `obj.campo`, `obj.campo = valor`.

---

## 4. Sistema de Tipos e Limites Inteiros

| Tipo | Largura / Representação | Intervalo / Semântica |
|------|--------------------------|-----------------------|
| `INTEIRO_8` | 8 bits com sinal | `-128 .. 127` |
| `INTEIRO_16` | 16 bits com sinal | `-32768 .. 32767` |
| `INTEIRO_32` | 32 bits com sinal | `-2147483648 .. 2147483647` |
| `INTEIRO_64` | 64 bits com sinal | `-9223372036854775808 .. 9223372036854775807` |
| `CARACTERE` | 8 bits sem sinal | `0 .. 255` |
| `BOOLEANO` | 8/64 bits | `0` (`FALSO`) ou `1` (`VERDADEIRO`) |
| `DECIMAL` | IEEE-754 64-bit | Ponto flutuante de precisão dupla |
| `PONTEIRO` | 64 bits | Endereço de memória (`0` aceite como nulo) |
| `VAZIO` | — | Apenas tipo de retorno de função |
| `TEXTO`, `LISTA`, `DICIONÁRIO`, `<Estrutura>` | Ponteiro gerido por ARC (N3) | Cabeçalho com contador de referências |

Literais inteiros fora do intervalo do tipo de destino geram `ErroTipo` em tempo de compilação.

---

## 5. Gestão de Memória (Arena N2 + ARC N3)

- **Nível 2:** `ALOCAR_MEMÓRIA(bytes)` e `LIBERTAR_MEMÓRIA(ptr)` utilizam um gestor de arena por *slabs* de 4080 bytes (`runtime_n2.py`) com chamadas de sistema nativas por SO (`mmap`/`munmap` em POSIX, `VirtualAlloc`/`VirtualFree` em Windows PE).
- **Nível 3 (ARC):** objetos `TEXTO`, `LISTA`, `DICIONÁRIO` e `ESTRUTURA` possuem cabeçalho gerido por contagem de referências (`__arc_reter`, `__arc_libertar`, `__arc_libertar_estrutura`).
  - Atribuições e passagens incrementam/decrementam referências automaticamente.
  - Campos marcados com `FRACO` numa `ESTRUTURA` não incrementam a contagem de referências, evitando ciclos de retenção.
  - A função embutida `contagem_referências(obj)` devolve o contador atual para inspeção e testes.

---

## 6. Contrato das Tabelas JSON e Perfis de CPU

- **Esquema de arquiteturas:** [esquema_tabela.json](file:///c:/Users/JPara/Desktop/Luso_Código/tabelas_arquitetura/esquema_tabela.json)
  - `metadados`: `identificador`, `arquitetura`, `largura_bits`, `ordem_bytes` (`little`/`big`).
  - `registos`: mapeamento de `universais` (ex.: `ACUMULADOR`) e `especificos` (código hardware, largura em bits, alias parcial).
  - `instrucoes`: variantes com lista de `operandos` e `codificacao` declarativa (`opcode_base`, `modrm`, `rex`, `mascara_bits`, `campos`, `deslocamento`, `relativo_pc`).
  - Blocos opcionais `nativo` (`suportado`, `requer_modulo`) e `portatil` (`sequencia_equivalente`) para síntese no Nível 1.
- **Esquema de perfis de CPU:** [esquema_perfil.json](file:///c:/Users/JPara/Desktop/Luso_Código/perfis_cpu/esquema_perfil.json)
  - Suporta `herda_de`, `modulos_ativos`, `circuitos_extra` e `circuitos_desativados`.

---

## 7. Biblioteca Padrão (`biblioteca/`)

- `std/matematica.luso`: `potencia`, `fatorial`, `mdc`, `mmc`, `eh_par`, `limitar_intervalo`, `media_lista`.
- `std/colecoes.luso`: `maximo_lista`, `minimo_lista`, `contem_inteiro`, `contar_ocorrencias`, `indice_de`, `inverter_lista`, `filtrar_maiores_que`.
- `std/texto.luso`: `texto_vazio`, `comeca_com`, `termina_com`, `contar_caractere`, `repetir_texto`.
- `std/formatacao.luso`: `escrever_inteiro`, `escrever_inteiro_linha`, `escrever_decimal_2`, `escrever_decimal_linha`, `escrever_separador`.
- Embutidas no Nível 3 (`FUNCOES_PADRAO_N3`): `comprimento`, `comprimento_bytes`, `adicionar`, `remover_último`, `somar_lista`, `contém_chave`, `caractere_em`, `concatenar`, `textos_iguais`, `contagem_referências`, `máximo`, `mínimo`, `valor_absoluto`, `escrever`, `escrever_linha`, `ler_linha`, `inteiro_para_texto`, `decimal_para_texto`, `para_decimal`, `para_inteiro`.
