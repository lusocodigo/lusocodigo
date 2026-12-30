# Especificação Formal — LusoCódigo (`.luso`)

Versão de referência: **0.4.4**

Este documento define as regras léxicas, sintáticas, de tipagem, de gestão de memória e o contrato das tabelas externas de arquitetura do compilador LusoCódigo.

---

## 1. Princípios Arquiteturais e Rigor Linguístico

1. **Codificação universal e consola Windows:** todos os ficheiros `.luso` devem estar em codificação universal de texto de oito dígitos binários. As ferramentas da linha de comandos ativam automaticamente esta codificação (página de código `65001`) no Windows através de `fonte/lusocodigo/ferramentas/terminal_utf8.py` para garantir a apresentação correta de acentos e cedilhas.
2. **Linguagem 100% Português e sintaxe 100% em minúsculas:** todas as palavras-chave, tipos base, mnemónicas, diretivas (`.nível`, `.arquitetura`, `.modelo`, `.global`, `origem`, `octetos`, `palavras`), blocos (`montagem`, `montador_início`, `montador_fim`), registos (`acumulador`, `registo_acumulador_64`), funções embutidas (`comprimento_octetos`, `contagem_referências`, `remover_último`) e funções da biblioteca padrão (`padrão/*.luso`) são escritos exclusivamente em **minúsculas** com léxico uniformizado e acentuação rigorosa em Português para falantes nativos de Português.
   - Exemplos: `função`, `se_não`, `se_não_se`, `não`, `dicionário`, `alocar_memória`, `libertar_memória`, `montador_início`, `montador_fim`, `ponteiro_base`, `índice_origem`, `.nível`, `máximo`, `mínimo`, `contém_chave`, `contagem_referências`, `remover_último`, `comprimento_octetos`.
   - Escritas sem diacríticos, em maiúsculas antigas ou com termos legados em inglês (por exemplo, `funcao`, `FUNÇÃO`, `MOVER_VALOR`, `ORIGEM`, `BYTES`, `std/`, `.globl`) produzem `ErroLexico` ou `ErroCodificacao` com sugestão da grafia correta (corrigível automaticamente com `lusocodigo corrigir`).
3. **Política de comentários e apoio pedagógico:** o código-fonte do compilador, documentação, biblioteca padrão e exemplos usam Português completo e claro como termo principal; termos ou siglas técnicas internacionais importantes podem aparecer entre parênteses apenas como apoio secundário à aprendizagem de iniciantes (por exemplo, `código de operação (*opcode*)`), nunca substituindo o termo em Português.
4. **Comentários em `.luso`:**
   - Linha: `; ...` até ao fim da linha (marcador único em todos os níveis).
5. **Indentação significativa (Níveis 2 e 3):**
   - Blocos são delimitados por `:` seguido de aumento de indentação (`INDENTAR` / `DESINDENTAR`), à semelhança de Python.
   - Quebras de linha dentro de listas de parâmetros ou expressões não são combinadas implicitamente como continuação de linha.
6. **Literais:**
   - Inteiros: decimais (`42`, `-7`) ou hexadecimais (`0x2A`) e binários (`0b101010` no montador).
   - Decimais (vírgula flutuante de 64 dígitos binários de precisão dupla): `3.14`, `0.5`.
   - Caractere: `'a'`, `'\n'`.
   - Texto: `"Olá, mundo!"`.
   - Booleanos: `verdadeiro`, `falso`.

---

## 2. Diretivas e Módulos

### 2.1 Diretivas de Cabeçalho (Nível 0.1–1)

```luso
.nível 1                   ; Valores válidos: 0.1, 0.2, 0.3, 0.4, 1, 2, 3
.arquitetura x86_64        ; Identificador de arquitetura em fonte/lusocodigo/tabelas_arquitetura/
.modelo x86_64_moderno     ; Perfil de processador em fonte/lusocodigo/perfis_processador/
.global simbolo1, simbolo2 ; Exportação de símbolos para ficheiros objeto
```

### 2.2 Importação de Módulos (`fonte/lusocodigo/nucleo/modulos.py`)

```luso
importar "caminho/modulo.luso"
importar "padrão/matematica.luso" como mat
```

Ordem de resolução e segurança:
1. Caminhos absolutos (ou com unidade de disco) e travessias relativas (`..`) que escapem ao diretório do projeto ou à biblioteca padrão são rejeitados com `ErroSintatico`.
2. Prefixos `padrão/` ou `biblioteca/` são resolvidos contra `fonte/lusocodigo/biblioteca/` (com recurso alternativo apenas dentro da raiz do projeto).
3. Outros caminhos relativos são procurados primeiro dentro da raiz do projeto e, caso não existam, em `fonte/lusocodigo/biblioteca/`.
4. Ciclos de importação geram `ErroSintatico`. Quando `como pseudonimo` é usado, as declarações `função` e `estrutura` do módulo importado (exceto `principal`) são isoladas sob `pseudonimo__nome` e referências `pseudonimo.simbolo` são reescritas automaticamente.

---

## 3. Gramática Resumida (Notação Formal)

### 3.1 Nível 0.1–1 (Montagem e Representações de Baixo Nível)

```text
programa_n1    ::= { diretiva | etiqueta_def | instrucao_n1 | diretiva_dados } ;
etiqueta_def   ::= IDENTIFICADOR ":" ;
instrucao_n1   ::= MNEMONICA [ operando { separador operando } ] ;
separador      ::= ","                      (* Nível 0.3: apenas vírgula *)
                 | "," | PREPOSICAO ;       (* Níveis 0.4 e 1: vírgula ou preposição oficial em minúsculas *)
operando       ::= REGISTO
                 | IMEDIATO
                 | IDENTIFICADOR
                 | "[" REGISTO [ ("+" | "-") IMEDIATO ] "]"
                 | "[" REGISTO "+" REGISTO [ "*" (1|2|4|8) ] [ ("+" | "-") IMEDIATO ] "]"
                 | "[" IMEDIATO "]" ;
diretiva_dados ::= "origem" IMEDIATO | "octetos" lista_octetos | "palavras" lista_palavras ;
```

Sub-níveis de baixo nível (conversão direta pedagógica bidirecional `1 ↔ 0.4 ↔ 0.3 ↔ 0.2 ↔ 0.1`, tradução bidirecional com inglês clássico e descendente a partir de `3` e `2`):
- **1 (Linguagem de Montagem Multi-Arquitetura / Portátil):** permite registos universais (`acumulador`, `contador`, `dados`, `base`, `ponteiro_pilha`, `ponteiro_base`, entre outros), usa ordem uniforme com o destino no fim (`origem → destino`) sem parênteses, aceita preposições oficiais em minúsculas ou vírgulas (`,`) e realiza síntese automática de instruções ausentes via bloco `portatil.sequencia_equivalente` da tabela da arquitetura, permitindo compilar o mesmo código para várias arquiteturas.
- **0.4 (Linguagem de Montagem Luso — Ordem Uniforme):** exige `.arquitetura` e `.modelo`, mantém tradução estrita 1-para-1 sem registos universais nem síntese oculta, impõe uma ordem fixa uniforme com o destino sempre no fim (`origem → destino` em 2 operandos e `esquerda, direita → destino` em 3 operandos) sem parênteses e aceita livremente preposições oficiais (`para`, `em`, `de`, `com`, `por`, `a`, `sobre`, `no`, `na`, `do`, `da`, `ao`) ou vírgulas (`,`).
- **0.3 (Linguagem de Montagem Direta de Processador / Clássico):** exige a diretiva `.modelo` (além de `.arquitetura`), aceita exclusivamente vírgulas (`,`) como separador sem parênteses, segue estritamente a ordem nativa da arquitetura (incluindo `origem, destino` em `guardar_memória` nas arquiteturas `arm64` e `riscv64`), proíbe registos universais abstratos, proíbe síntese portátil oculta e rejeita instruções ou módulos desativados no perfil do processador ativo. Cada instrução corresponde 1-para-1 à lógica e aos códigos de operação reais desse modelo de processador.
- **0.2 (Hexadecimal Direto):** tradução direta, octeto a octeto, do Nível 0.3 para dígitos hexadecimais literais (`0-9`, `A-F`, quantidade par de dígitos; comentários `;` permitidos). Funciona tanto como vista pedagógica gerada pelo tradutor como como entrada direta que pode ser verificada contra o Nível 0.3/0.4 (`lusocodigo verificar <f> contra <f03>`) ou convertida para `0.1`, `0.3`, `0.4`, `1` ou `ingles`.
- **0.1 (Binário Direto e Visual):** conversão direta do Nível 0.2 ou 0.3 para dígitos binários literais (`0` e `1`, quantidade total múltipla de oito dígitos binários; comentários `;` permitidos). Funciona tanto como vista pedagógica (incluindo representação visual gráfica em texto com `█` para `1` e `░` para `0` via `com visual`) como como entrada direta verificável contra o Nível 0.3/0.4 e convertível para `0.2`, `0.3`, `0.4`, `1` ou `ingles`.

> **Regra de preservação de ficheiros e tradução clássica:** o comando `lusocodigo traduzir` nunca altera o ficheiro original — sem `saida` mostra o resultado no terminal; com `saida <ficheiro>` gera um novo ficheiro no caminho indicado, respeitando a arquitetura (`arquitetura`) e o modelo de processador (`modelo`) escolhidos. Suporta ainda importação de linguagem de montagem clássica em inglês (`de ingles`) e exportação (`para ingles`), bem como desmontagem de executáveis Linux, Windows, macOS e binários puros via `lusocodigo desmontar <ficheiro> para {raiox | nivel 0.2 | nivel 0.3 | nivel 0.4 | nivel 1 | ingles}`.

### 3.2 Nível 2 (Estruturado)

```text
programa_n2       ::= { declaracao_funcao } ;
declaracao_funcao ::= [ "externo" ] "função" IDENT [ "(" parametros ")" ] [ "devolve" tipo ] ( ":" bloco_n2 | QUEBRA_LINHA ) ;
parametros        ::= tipo IDENT { "," tipo IDENT } ;
instrucao_n2      ::= tipo IDENT "=" expressao
                    | IDENT "=" expressao
                    | IDENT "[" expressao "]" "=" expressao
                    | "se" expressao ":" bloco_n2 { "se_não_se" expressao ":" bloco_n2 } [ "se_não" ":" bloco_n2 ]
                    | "enquanto" expressao ":" bloco_n2
                    | "para_cada" tipo IDENT "de" expressao "até" expressao ":" bloco_n2
                    | "devolver" [ expressao ]
                    | "quebrar" | "continuar"
                    | "libertar_memória" "(" expressao ")"
                    | "montador_início" [ IDENT ] ":" bloco_montagem "montador_fim"
                    | expressao ;
```

Operadores dos Níveis 2 e 3:
- Aritméticos: `+`, `-`, `*`, `/`, `resto`
- Comparação: `igual`, `diferente`, `menor_que`, `menor_ou_igual`, `maior_que`, `maior_ou_igual`
- Lógicos: `e`, `ou`, `não`
- Bit a bit: `e_bit`, `ou_bit`, `ou_exclusivo_bit`, `inverter_bits`, `deslocar_esquerda`, `deslocar_direita`

### 3.3 Nível 3 (Alto Nível)

Estende o Nível 2 com:
- `estrutura Nome:` seguida de campos `tipo nome` ou `fraco tipo nome`.
- Tipos dinâmicos: `texto`, `lista`, `lista[Tipo]` (incluindo listas aninhadas `lista[lista[Tipo]]`), `dicionário` e tipos de `estrutura` definidos pelo utilizador.
- Literais compostos: `[e1, e2, ...]`, `{k1: v1, ...}`, `NomeEstrutura(arg1, ...)`.
- `para_cada tipo var em colecao:` além de intervalos `de inicio até fim`.
- Acesso e atribuição de campos: `obj.campo`, `obj.campo = valor`.

---

## 4. Sistema de Tipos e Limites Inteiros

| Tipo | Largura / Representação | Intervalo / Semântica |
|------|--------------------------|-----------------------|
| `inteiro_8` | 8 dígitos binários com sinal | `-128 .. 127` |
| `inteiro_16` | 16 dígitos binários com sinal | `-32768 .. 32767` |
| `inteiro_32` | 32 dígitos binários com sinal | `-2147483648 .. 2147483647` |
| `inteiro_64` | 64 dígitos binários com sinal | `-9223372036854775808 .. 9223372036854775807` |
| `caractere` | 8 dígitos binários sem sinal | `0 .. 255` |
| `booleano` | 8 ou 64 dígitos binários | `0` (`falso`) ou `1` (`verdadeiro`) |
| `decimal` | Vírgula flutuante de 64 dígitos binários | Ponto flutuante de precisão dupla |
| `ponteiro` | 64 dígitos binários | Endereço de memória (`0` aceite como nulo) |
| `vazio` | — | Apenas tipo de retorno de função |
| `texto`, `lista`, `lista[Tipo]`, `dicionário`, `<Estrutura>` | Ponteiro gerido por contagem automática de referências | Cabeçalho com contador de referências |

Literais inteiros fora do intervalo do tipo de destino geram `ErroTipo` em tempo de compilação.

---

## 5. Gestão de Memória (Blocos no Nível 2 e Contagem Automática no Nível 3)

- **Nível 2:** `alocar_memória(octetos)` e `libertar_memória(ptr)` utilizam um gestor de arena por blocos fixos de 4080 octetos (`fonte/lusocodigo/nucleo/nivel2/execucao_n2.py`) com chamadas de sistema nativas por sistema operativo (`mmap` e `munmap` em Linux e macOS, `VirtualAlloc` e `VirtualFree` em Windows).
- **Nível 3 (Contagem Automática de Referências):** objetos `texto`, `lista`, `lista[Tipo]`, `dicionário` e `estrutura` possuem cabeçalho gerido por contagem de referências (`__arc_reter` em `fonte/lusocodigo/nucleo/nivel3/tempo_execucao/arc_e_biblioteca.luso`, carregado por `execucao_n3.py`, com `__arc_libertar`, `__lista_arc_*` e destrutores específicos por estrutura gerados por `tradutor_n3_arc.py` e `tradutor_n3.py`).
  - Atribuições, listas genéricas tipadas (`lista[Tipo]`) e iterações `para_cada` incrementam e decrementam referências automaticamente.
  - Campos marcados com `fraco` numa `estrutura` utilizam uma contagem fraca dedicada nos 32 dígitos binários superiores de `obj[1]`: não mantêm o conteúdo vivo em ciclos, mantêm o cabeçalho reservado até todas as referências fracas desaparecerem e devolvem `0` com segurança em leitura (`__arc_ler_fraco`) após a destruição do alvo.
  - A função embutida `contagem_referências(obj)` devolve o contador forte atual para inspeção e testes.

---

## 6. Contrato das Tabelas de Arquitetura e Perfis de Processador

- **Esquema de arquiteturas:** [esquema_tabela.json](../fonte/lusocodigo/tabelas_arquitetura/esquema_tabela.json)
  - `metadados`: `identificador`, `nome_completo`, `familia`, `largura_palavra_bits`, `largura_endereco_bits`, entre outros.
  - `ordem_bytes`: `dados` e `instrucoes` (`little_endian` ou `big_endian`).
  - `registos`: mapeamento de `universais` (por exemplo, `acumulador`) e `especificos` (por exemplo, `registo_acumulador_64` com `codigo_hardware`, `largura_bits`, `classe`).
  - `modulos_base` (opcional): lista ordenada de fragmentos em `<arquitetura>/base/*.json` que compõem o núcleo base de instruções da arquitetura.
  - `instrucoes`: variantes com lista de `operandos` e `segmentos` declarativos (`constante_bytes`, `byte_composto`, `palavra_bits`, `inteiro`), compostos por `campos_bits` e `transformacao`.
  - Blocos opcionais `nativo` (`suportado`, `requer_modulo`) e `portatil` (`sequencia_equivalente`) para síntese no Nível 1.
- **Esquema de perfis de processador:** [esquema_perfil.json](../fonte/lusocodigo/perfis_processador/esquema_perfil.json)
  - Suporta `herda_de`, `modulos_ativos`, `circuitos_extra` e `circuitos_desativados`.

---

## 7. Biblioteca Padrão (`fonte/lusocodigo/biblioteca/`)

- `padrão/matematica.luso`: `potência`, `fatorial`, `máximo_divisor_comum`, `mínimo_múltiplo_comum`, `é_par`, `limitar_intervalo`, `média_lista`.
- `padrão/colecoes.luso`: `máximo_lista`, `mínimo_lista`, `contém_inteiro`, `contar_ocorrências`, `índice_de`, `inverter_lista`, `filtrar_maiores_que`.
- `padrão/texto.luso`: `texto_vazio`, `começa_com`, `termina_com`, `contar_caractere`, `repetir_texto`.
- `padrão/formatacao.luso`: `escrever_inteiro`, `escrever_inteiro_linha`, `escrever_decimal_2`, `escrever_decimal_linha`, `escrever_separador`.
- Embutidas no Nível 3 (`FUNCOES_PADRAO_N3` em `fonte/lusocodigo/nucleo/nivel3/verificador_n3.py`): `comprimento`, `comprimento_octetos`, `adicionar`, `remover_último`, `somar_lista`, `contém_chave`, `caractere_em`, `concatenar`, `textos_iguais`, `contagem_referências`, `máximo`, `mínimo`, `valor_absoluto`, `escrever`, `escrever_linha`, `ler_linha`, `inteiro_para_texto`, `decimal_para_texto`, `para_decimal`, `para_inteiro`.
- **Chamadas ao sistema operativo (`sistema_*`)** em módulos `.luso` por plataforma (`fonte/lusocodigo/nucleo/nivel3/sistema/{windows,linux,macos,web}/{janela,audio,armazenamento}.luso`): `sistema_criar_janela`, `sistema_janela_ativa`, `sistema_limpar_janela`, `sistema_desenhar_retângulo`, `sistema_mostrar_janela`, `sistema_tecla_premida`, `sistema_esperar_milissegundos`, `sistema_tocar_som`, `sistema_guardar_valor`, `sistema_ler_valor`.
- **Formatos binários para navegador (*WebAssembly* — `executavel_web` e `modulo_web`):** geram diretamente módulos `.wasm` ou documentos `.html` autónomos para o navegador a partir do mesmo código `.luso` (usando o modelo em `fonte/lusocodigo/empacotadores/modelos/executor_web.html`).
- **Formato Android (`executavel_android`):** gera pacotes `.apk` assinados criptograficamente por curva elítica nas versões 1 e 2 (*v1* e *v2*, *ECDSA P-256*) com `AndroidManifest.xml` binário, `classes.dex`, recursos e ícone adaptativo em Python puro (módulos em `fonte/lusocodigo/empacotadores/android/`).

---

## 8. Limitações Conhecidas (Pré-lançamento `0.4.4`)

O **LusoCódigo** encontra-se em fase experimental (`0.x`). As seguintes limitações aplicam-se à versão `0.4.4` e estão planeadas para evolução antes da versão `1.0.0`:

- **Dicionários ainda não genéricos nos valores:** o tipo `dicionário` aceita chaves inteiras ou `texto`, mas os valores armazenados continuam limitados a inteiros de 64 dígitos binários (`inteiro_64`). O suporte a `dicionário[Chave, Valor]` com objetos geridos por contagem automática de referências encontra-se em desenvolvimento.
- **Cobertura desigual por arquitetura entre níveis:** as seis arquiteturas (`x86_64`, `arm64`, `riscv64`, `avr`, `z80`, `mos6502`) são suportadas nos níveis de montagem (`0.1` a `1`), enquanto o código de execução dos Níveis 2 e 3 visa as arquiteturas de 64 dígitos binários (`x86_64`, `arm64`, `riscv64`).
- **Evolução antes da versão 1.0.0:** a sintaxe, os nomes internos de módulos e os formatos auxiliares podem mudar entre versões `0.x`.
- **Validação cruzada externa opcional:** os testes de desmontagem com `objdump` ou `llvm-objdump` para `arm64`, `riscv64` e `avr` dependem da disponibilidade das ferramentas externas no sistema anfitrião.
