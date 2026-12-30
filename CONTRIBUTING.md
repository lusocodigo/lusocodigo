# Guia de Contribuição — LusoCódigo

Obrigado pelo interesse em contribuir para o **LusoCódigo**! Este documento descreve os princípios de engenharia, a organização do repositório e o fluxo para adicionar funcionalidades, instruções ou novas arquiteturas.

---

## 1. Princípios Inegociáveis

1. **Nenhum código de operação fixo no motor:** toda a codificação binária de instruções deve ser descrita em `fonte/lusocodigo/tabelas_arquitetura/*.json` e validada contra `fonte/lusocodigo/tabelas_arquitetura/esquema_tabela.json`. O `MotorBinario` e o `DesmontadorBinario` são genéricos e orientados a dados.
2. **Zero dependências externas em tempo de execução:** os pacotes `lusocodigo.nucleo`, `lusocodigo.empacotadores` e `lusocodigo.ferramentas` devem usar apenas a biblioteca padrão do Python (>= 3.12). Dependências externas (`pytest`, `jsonschema`, `mypy`) são apenas para desenvolvimento e testes.
3. **Tipagem estrita (`mypy --strict`):** todo o código Python deve passar `mypy fonte/lusocodigo` sem erros.
4. **Rigor em Português (linguagem 100% Português, 100% minúsculas na sintaxe `.luso` e sem siglas em inglês):** palavras-chave, diretivas (`.nível`, `.global`, `origem`, `octetos`), mnemónicas (`mover_valor`, `cifrar_bloco_128`), registos (`acumulador`, `registo_acumulador_64`), mensagens de diagnóstico, pastas e ficheiros do projeto e módulos da biblioteca padrão seguem exclusivamente minúsculas na linguagem `.luso` e a ortografia rigorosa uniformizada da língua portuguesa.
5. **Comentários e documentação pedagógica em Português (com apoio secundário opcional entre parênteses):** o código-fonte, comentários, documentação e manuais devem usar sempre Português completo como termo principal; termos ou siglas técnicas internacionais importantes podem acompanhar entre parênteses como apoio secundário à aprendizagem de iniciantes (por exemplo, `bifurcação (*fork*)`, `registo público (*Issue*)`), nunca substituindo o termo principal em Português.
6. **Terminal em codificação universal automático no Windows:** qualquer novo ponto de entrada na interface de linha de comandos deve chamar `configurar_terminal_utf8()` (`fonte/lusocodigo/ferramentas/terminal_utf8.py`) logo no arranque.
7. **Fronteiras arquiteturais em sentido único:** o pacote `lusocodigo.empacotadores` pode importar de `lusocodigo.nucleo`, nunca o inverso; `lusocodigo.nucleo.tradutor_classico` pode importar `lusocodigo.nucleo.desmontador`, nunca o inverso; e utilitários partilhados entre empacotadores devem residir em `lusocodigo.empacotadores.comum`.

---

## 2. Estrutura do Repositório

Consulta também o mapa rápido de navegação e fluxo de compilação em [`documentacao/ARQUITETURA.md`](documentacao/ARQUITETURA.md).

```
Luso_Código/
├── .github/                 # Fluxos de trabalho (ci.yml, publicar.yml), modelos de relato/proposta e Dependabot
├── AGENTS.md                # Regras obrigatórias para agentes de Inteligência Artificial
├── CHANGELOG.md             # Registo de alterações por versão
├── CODE_OF_CONDUCT.md       # Código de conduta da comunidade
├── CONTRIBUTING.md          # Guia de contribuição comunitária e arquitetura
├── LICENSE                  # Licença MIT
├── README.md                # Apresentação principal do projeto (linguagem 100% Português)
├── SECURITY.md              # Política de comunicação de vulnerabilidades
├── documentacao/            # ARQUITETURA.md, ESPECIFICACAO.md, MANUAL_INICIANTE.md e VISAO_INSTITUCIONAL.md
├── exemplos/                # Programas de demonstração nos Níveis 0.1, 0.2, 0.3, 0.4, 1, 2 e 3
├── extensao_editor/         # Extensão oficial para VS Code, Antigravity IDE e compatíveis (gramática .luso e cliente do servidor de editor)
├── integracoes_editores/    # Configurações oficiais para Neovim, JetBrains (extensão *LSP4IJ*), Helix, Zed e Sublime Text
├── fonte/
│   └── lusocodigo/          # Pacote principal instalável (`import lusocodigo`)
│       ├── biblioteca/      # Biblioteca padrão em .luso (matematica, colecoes, texto, formatacao)
│       ├── empacotadores/   # executavel_linux.py, executavel_windows.py, executavel_macos.py,
│       │   │                # executavel_web.py, executavel_android.py, objeto_linux.py,
│       │   │                # objeto_windows.py, binario_puro.py, leitor_binarios.py, comum.py
│       │   ├── android/     # criptografia.py, recursos_binarios.py, dex.py, assinatura_v2.py
│       │   └── modelos/     # executor_web.html
│       ├── ferramentas/     # linha_comandos.py, analisador_comandos.py, servidor_editor.py,
│       │                    # protocolo_editor.py, dicionario_ortografico.py, raio_x.py,
│       │                    # terminal_utf8.py, validacao_cruzada.py
│       ├── nucleo/          # motor_binario.py, montador.py, montador_operandos.py, perfis.py,
│       │   │                # sintese_nivel1.py, tradutor_classico.py, simulador.py, desmontador.py,
│       │   │                # lexico.py, modulos.py, tabela.py, representacao_intermedia.py,
│       │   │                # convencao_chamada.py, recursos.py, erros.py
│       │   ├── nivel2/      # lexico_n2.py, sintatico_n2.py, arvore_n2.py, verificador_n2.py,
│       │   │                # otimizador_n2.py, gerador_n2_emissao.py, gerador_n2_expressoes.py,
│       │   │                # gerador_n2.py, gerador_wasm.py, execucao_n2.py
│       │   └── nivel3/      # lexico_n3.py, sintatico_n3.py, arvore_n3.py, verificador_n3.py,
│       │       │            # tradutor_n3_arc.py, tradutor_n3_expressoes.py, tradutor_n3.py, execucao_n3.py
│       │       ├── tempo_execucao/ # arc_e_biblioteca.luso, decimal.luso, io_*.luso
│       │       └── sistema/ # windows/, linux/, macos/, web/ (janela.luso, audio.luso, armazenamento.luso)
│       ├── perfis_processador/  # Perfis de processador com herança e circuitos ativos/desativados + esquema_perfil.json
│       └── tabelas_arquitetura/ # Tabelas base, fragmentos modulares (<arq>/base/*.json) e extensões + esquema_tabela.json
└── testes/                  # Suíte pytest (octetos, esquema, níveis, contagem de referências, linha de comandos, servidor de editor, validação cruzada)
```

---

## 3. Fluxo para Adicionar Instruções, Extensões ou Arquiteturas

### 3.1 Nova instrução ou extensão modular
1. Adiciona ou atualiza o ficheiro de tabela em `fonte/lusocodigo/tabelas_arquitetura/<arquitetura>/<extensao>.json` (ou na tabela base se fizer parte do núcleo da arquitetura), usando nomes de mnemónicas e registos em minúsculas acentuadas (por exemplo, `mover_valor`, `somar`, `acumulador`).
2. Se a instrução tiver equivalente portátil quando o circuito estiver desativado, inclui o bloco `"portatil": {"sequencia_equivalente": [...]}`.
3. Se fizer parte de um perfil de processador específico, referencia o módulo em `fonte/lusocodigo/perfis_processador/<perfil>.json`.
4. Adiciona testes de contrato de esquema e testes octeto-a-octeto em `testes/`.

### 3.2 Nova função na Biblioteca Padrão (`fonte/lusocodigo/biblioteca/`)
1. Escreve a função em `.luso` puro Nível 3 no módulo adequado de `fonte/lusocodigo/biblioteca/` (usando apenas sintaxe em minúsculas, como `função`, `inteiro_64`, `devolver`).
2. Garante rigor ortográfico nos nomes e parâmetros (executa `lusocodigo verificar <ficheiro.luso>`).
3. Adiciona testes de simulação e compilação em `testes/teste_biblioteca_e_exemplos_reais.py`.

### 3.3 Organização e tamanho de módulos
1. Mantém ficheiros Python novos preferencialmente abaixo de **500–600 linhas** e funções abaixo de **100–120 linhas**, dividindo por submódulo ou método privado quando uma responsabilidade crescer.
2. Guarda modelos de navegador (HTML e JavaScript) e blocos `.luso` de suporte em ficheiros próprios carregados por `obter_diretorio_recurso(...)` (em `nucleo/recursos.py`), evitando *strings* extensas dentro de código Python.
3. Organiza catálogos grandes de instruções base em fragmentos modulares referenciados por `modulos_base` em `tabelas_arquitetura/<arquitetura>/base/*.json`.

---

## 4. Verificações Obrigatórias Antes de Submeter

```bash
# 1. Verificação estática de tipos
mypy fonte/lusocodigo

# 2. Suíte completa de testes
pytest -q
```

Todos os testes (incluindo esquema de tabelas, codificação octeto a octeto, desmontagem, simulador, contagem automática de referências, servidor de editor `lusocodigo-editor` e linha de comandos) devem passar sem regressões.

Na integração contínua (`.github/workflows/ci.yml`), a verificação em macOS utiliza explicitamente `macos-15-intel` (`x86_64`) devido a limites de capacidade nos executores `macOS arm64` (`macos-latest` e `macos-15`); esta etiqueta deve ser mantida.

---

## 5. Fluxo de Contribuição Comunitária

1. **Bifurcação e ramo dedicado:** faz uma bifurcação (*fork*) do repositório e cria um ramo descritivo a partir de `main` (por exemplo, `correcao/tabela-arm64` ou `melhoria/exemplo-nivel2`).
2. **Mensagens de registo (*commits*) em Português:** usa mensagens curtas, claras e no infinitivo ou imperativo em Português correto (por exemplo: `Adicionar exemplo de ordenação no Nível 2`).
3. **Relato de erros e propostas de melhoria:** utiliza os modelos oficiais em `.github/ISSUE_TEMPLATE/` ao abrir um novo registo no GitHub.
4. **Pedido de integração:** garante que `mypy fonte/lusocodigo` e `pytest -q` passam na íntegra antes de submeter, e segue as normas do [Código de Conduta](CODE_OF_CONDUCT.md).

---

## 6. Política de Uso de Inteligência Artificial

O uso de ferramentas de Inteligência Artificial como apoio ao desenvolvimento é permitido, desde que cumpra integralmente estas regras:

1. **Transparência obrigatória:** qualquer Pedido de Integração (*Pull Request*) ou proposta assistida por Inteligência Artificial deve declarar explicitamente a ferramenta utilizada e as partes em que interveio no modelo oficial (`.github/PULL_REQUEST_TEMPLATE.md`).
2. **Responsabilidade humana integral:** quem submete a contribuição é totalmente responsável por cada linha enviada. Deve rever manualmente todo o código, executar os testes localmente (`mypy fonte/lusocodigo` e `pytest -q`) e ser capaz de explicar o funcionamento técnico da alteração durante a revisão.
3. **Conformidade com `AGENTS.md`:** qualquer agente de Inteligência Artificial que opere sobre este repositório deve seguir as regras definidas em [`AGENTS.md`](AGENTS.md), mantendo a arquitetura orientada a dados, o rigor em Português e as fronteiras entre módulos.
4. **Proibição de contribuições automatizadas sem revisão:** Pedidos de Integração, comentários ou relatos gerados automaticamente em massa (*spam* ou código sem validação humana) serão encerrados e recusados de imediato.
5. **Licença e propriedade intelectual:** é proibido introduzir código gerado que reproduza material protegido por licenças incompatíveis com a [Licença MIT](LICENSE) ou que exponha dados privados e credenciais.
