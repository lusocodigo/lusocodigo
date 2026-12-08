# Especificação Formal — LusoCódigo (`.luso`)

Versão de referência: **0.1.0**

Este documento define as regras léxicas, sintáticas, de tipagem, de gestão de memória e o contrato das tabelas externas de arquitetura do compilador LusoCódigo.

---

## 1. Princípios Arquiteturais e Rigor Linguístico

1. **Codificação universal e consola Windows:** todos os ficheiros `.luso` devem estar em **UTF-8**. As ferramentas da linha de comandos ativam automaticamente UTF-8 (página de código `65001`) no Windows através de `ferramentas/terminal_utf8.py` para garantir a apresentação correta de acentos e cedilhas.
2. **100% Português de Portugal e sintaxe 100% em minúsculas:** todas as palavras-chave, tipos base, mnemónicas, diretivas (`.nível`, `.arquitetura`, `.modelo`, `.global`, `origem`, `octetos`, `palavras`), blocos (`montagem`, `nativo`, `montador_início`, `montador_fim`), registos (`acumulador`, `registo_acumulador_64`), funções embutidas (`comprimento_octetos`, `contagem_referências`, `remover_último`) e funções da biblioteca padrão (`padrão/*.luso`) são escritos exclusivamente em **minúsculas** e com a acentuação exata em Português de Portugal Clássico.
   - Exemplos: `função`, `se_não`, `se_não_se`, `não`, `dicionário`, `alocar_memória`, `libertar_memória`, `montador_início`, `montador_fim`, `ponteiro_base`, `índice_origem`, `.nível`, `máximo`, `mínimo`, `contém_chave`, `contagem_referências`, `remover_último`, `comprimento_octetos`.
   - Escritas sem diacríticos, em maiúsculas antigas ou com termos legados em inglês (ex.: `funcao`, `FUNÇÃO`, `MOVER_VALOR`, `ORIGEM`, `BYTES`, `std/`, `.globl`) produzem `ErroLexico` / `ErroCodificacao` com sugestão da grafia correta (corrigível automaticamente com `lusocodigo corrigir`).
3. **Política de comentários e siglas:** o código-fonte do compilador, biblioteca padrão e exemplos prioriza comentários didáticos em Português completo para facilitar a autoaprendizagem por iniciantes; siglas técnicas internacionais são usadas apenas entre parênteses junto do termo completo em Português.
4. **Comentários em `.luso`:**
   - Linha: `; ...`, `# ...` ou `// ...` até ao fim da linha.
5. **Indentação significativa (Níveis 2 e 3):**
   - Blocos são delimitados por `:` seguido de aumento de indentação (`INDENTAR` / `DESINDENTAR`), à semelhança de Python.
   - Quebras de linha dentro de listas de parâmetros ou expressões não são combinadas implicitamente como continuação de linha.
6. **Literais:**
   - Inteiros: decimais (`42`, `-7`) ou hexadecimais (`0x2A`) e binários (`0b101010` no montador).
   - Decimais (vírgula flutuante 64-bit IEEE-754): `3.14`, `0.5`.
   - Caractere: `'a'`, `'\n'`.
   - Texto: `"Olá, mundo!"`.
   - Booleanos: `verdadeiro`, `falso`.

---

## 2. Diretivas e Módulos

### 2.1 Diretivas de Cabeçalho (Nível 0.1–1)

```luso
.nível "1"                 ; Valores válidos: "0.1", "0.2", "0.3", "1", "2", "3"
.arquitetura "x86_64"      ; Identificador de arquitetura em tabelas_arquitetura/
.modelo "x86_64_moderno"   ; Perfil de processador em perfis_processador/
.global simbolo1, simbolo2 ; Exportação de símbolos para ficheiros objeto
```

### 2.2 Importação de Módulos (`nucleo/modulos.py`)

```luso
importar "caminho/modulo.luso"
importar "padrão/matematica.luso" como mat
```

Ordem de resolução:
1. Caminhos absolutos são resolvidos diretamente.
2. Prefixos `padrão/` ou `biblioteca/` são resolvidos contra `<raiz>/biblioteca/` (com recurso alternativo para o diretório do ficheiro atual).
3. Outros caminhos relativos são procurados primeiro no diretório do ficheiro atual e, caso não existam, em `<raiz>/biblioteca/`.
4. Ciclos de importação geram `ErroSintatico`. Quando `como alias` é usado, as declarações `função` e `estrutura` do módulo importado (exceto `principal`) são isoladas sob `alias__nome` e referências `alias.simbolo` são reescritas automaticamente.

---

## 3. Gramática Resumida (EBNF)

### 3.1 Nível 0.1–1 (Montagem)

```ebnf
programa_n1    ::= { diretiva | etiqueta_def | instrucao_n1 | diretiva_dados } ;
etiqueta_def   ::= IDENTIFICADOR ":" ;
instrucao_n1   ::= MNEMONICA [ "(" [ operando { "," operando } ] ")" ] ;
operando       ::= REGISTO
                 | IMEDIATO
                 | IDENTIFICADOR
                 | "[" REGISTO [ ("+" | "-") IMEDIATO ] "]"
                 | "[" REGISTO "+" REGISTO [ "*" (1|2|4|8) ] [ ("+" | "-") IMEDIATO ] "]"
                 | "[" IMEDIATO "]" ;
diretiva_dados ::= "origem" IMEDIATO | "octetos" lista_octetos | "palavras" lista_palavras ;
```

Sub-níveis de montagem:
- **0.1 / 0.2:** montagem estrita por tabela sem síntese portátil.
- **0.3 (Nativo Literal):** exige a diretiva `.modelo`, proíbe registos universais abstratos (exigindo registos nativos como `registo_acumulador_64`), proíbe síntese portátil oculta e rejeita instruções/módulos desativados no perfil de processador ativo.
- **1 (Portátil):** permite registos universais (`acumulador`, `contador`, `dados`, `base`, `ponteiro_pilha`, `ponteiro_base`, etc.) e síntese automática de instruções ausentes via bloco `portatil.sequencia_equivalente` da tabela JSON.

### 3.2 Nível 2 (Estruturado)

```ebnf
programa_n2   ::= { declaracao_fn } ;
declaracao_fn ::= [ "externo" ] "função" IDENT "(" [ params ] ")" [ "->" tipo ] ( ":" bloco_n2 | NEWLINE ) ;
params        ::= tipo IDENT { "," tipo IDENT } ;
instrucao_n2  ::= tipo IDENT "=" expr
                | IDENT "=" expr
                | IDENT "[" expr "]" "=" expr
                | "se" expr ":" bloco_n2 { "se_não_se" expr ":" bloco_n2 } [ "se_não" ":" bloco_n2 ]
                | "enquanto" expr ":" bloco_n2
                | "para_cada" tipo IDENT "em" expr ".." expr ":" bloco_n2
                | "devolver" [ expr ]
                | "quebrar" | "continuar"
                | "libertar_memória" "(" expr ")"
                | "montador_início" [ "(" TEXTO ")" ] ":" bloco_asm "montador_fim"
                | expr ;
```

### 3.3 Nível 3 (Alto Nível)

Estende o Nível 2 com:
- `estrutura Nome:` seguida de campos `tipo nome` ou `fraco tipo nome`.
- Tipos dinâmicos: `texto`, `lista`, `dicionário` e tipos de `estrutura` definidos pelo utilizador.
- Literais compostos: `[e1, e2, ...]`, `{k1: v1, ...}`, `NomeEstrutura(arg1, ...)`.
- `para_cada tipo var em colecao:` além de intervalos `inicio..fim`.
- Acesso e atribuição de campos: `obj.campo`, `obj.campo = valor`.

---

## 4. Sistema de Tipos e Limites Inteiros

| Tipo | Largura / Representação | Intervalo / Semântica |
|------|--------------------------|-----------------------|
| `inteiro_8` | 8 bits com sinal | `-128 .. 127` |
| `inteiro_16` | 16 bits com sinal | `-32768 .. 32767` |
| `inteiro_32` | 32 bits com sinal | `-2147483648 .. 2147483647` |
| `inteiro_64` | 64 bits com sinal | `-9223372036854775808 .. 9223372036854775807` |
| `caractere` | 8 bits sem sinal | `0 .. 255` |
| `booleano` | 8/64 bits | `0` (`falso`) ou `1` (`verdadeiro`) |
| `decimal` | IEEE-754 64-bit | Ponto flutuante de precisão dupla |
| `ponteiro` | 64 bits | Endereço de memória (`0` aceite como nulo) |
| `vazio` | — | Apenas tipo de retorno de função |
| `texto`, `lista`, `dicionário`, `<Estrutura>` | Ponteiro gerido por ARC (N3) | Cabeçalho com contador de referências |

Literais inteiros fora do intervalo do tipo de destino geram `ErroTipo` em tempo de compilação.

---

## 5. Gestão de Memória (Arena N2 + ARC N3)

- **Nível 2:** `alocar_memória(octetos)` e `libertar_memória(ptr)` utilizam um gestor de arena por blocos (*slabs*) de 4080 octetos (`nucleo/nivel2/execucao_n2.py`) com chamadas de sistema nativas por SO (`mmap`/`munmap` em POSIX, `VirtualAlloc`/`VirtualFree` em Windows PE).
- **Nível 3 (ARC):** objetos `texto`, `lista`, `dicionário` e `estrutura` possuem cabeçalho gerido por contagem de referências (`__arc_reter`, `__arc_libertar`, `__arc_libertar_estrutura` em `nucleo/nivel3/execucao_n3.py`).
  - Atribuições e passagens incrementam/decrementam referências automaticamente.
  - Campos marcados com `fraco` numa `estrutura` não incrementam a contagem de referências, evitando ciclos de retenção.
  - A função embutida `contagem_referências(obj)` devolve o contador atual para inspeção e testes.

---

## 6. Contrato das Tabelas JSON e Perfis de Processador

- **Esquema de arquiteturas:** [esquema_tabela.json](file:///c:/Users/JPara/Desktop/Luso_Código/tabelas_arquitetura/esquema_tabela.json)
  - `metadados`: `identificador`, `nome_completo`, `familia`, `largura_palavra_bits`, `largura_endereco_bits`, etc.
  - `ordem_bytes`: `dados` e `instrucoes` (`little_endian` / `big_endian`).
  - `registos`: mapeamento de `universais` (ex.: `acumulador`) e `especificos` (ex.: `registo_acumulador_64` com `codigo_hardware`, `largura_bits`, `classe`).
  - `instrucoes`: variantes com lista de `operandos` e `codificacao` declarativa (`opcode_base`, `modrm`, `rex`, `mascara_bits`, `campos`, `deslocamento`, `relativo_pc`).
  - Blocos opcionais `nativo` (`suportado`, `requer_modulo`) e `portatil` (`sequencia_equivalente`) para síntese no Nível 1.
- **Esquema de perfis de processador:** [esquema_perfil.json](file:///c:/Users/JPara/Desktop/Luso_Código/perfis_processador/esquema_perfil.json)
  - Suporta `herda_de`, `modulos_ativos`, `circuitos_extra` e `circuitos_desativados`.

---

## 7. Biblioteca Padrão (`biblioteca/`)

- `padrão/matematica.luso`: `potência`, `fatorial`, `máximo_divisor_comum`, `mínimo_múltiplo_comum`, `é_par`, `limitar_intervalo`, `média_lista`.
- `padrão/colecoes.luso`: `máximo_lista`, `mínimo_lista`, `contém_inteiro`, `contar_ocorrências`, `índice_de`, `inverter_lista`, `filtrar_maiores_que`.
- `padrão/texto.luso`: `texto_vazio`, `começa_com`, `termina_com`, `contar_caractere`, `repetir_texto`.
- `padrão/formatacao.luso`: `escrever_inteiro`, `escrever_inteiro_linha`, `escrever_decimal_2`, `escrever_decimal_linha`, `escrever_separador`.
- Embutidas no Nível 3 (`FUNCOES_PADRAO_N3` em `nucleo/nivel3/verificador_n3.py`): `comprimento`, `comprimento_octetos`, `adicionar`, `remover_último`, `somar_lista`, `contém_chave`, `caractere_em`, `concatenar`, `textos_iguais`, `contagem_referências`, `máximo`, `mínimo`, `valor_absoluto`, `escrever`, `escrever_linha`, `ler_linha`, `inteiro_para_texto`, `decimal_para_texto`, `para_decimal`, `para_inteiro`.
