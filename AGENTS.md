# Regras para Agentes de Inteligência Artificial (`AGENTS.md`)

Este documento define o comportamento obrigatório de qualquer agente, modelo ou assistente de Inteligência Artificial que analise, edite código ou prepare contribuições para o projeto **LusoCódigo**.

---

## 1. Propósito e Autoridade

- O LusoCódigo é um compilador multinível pedagógico em **Português Clássico**. A clareza didática e a consistência arquitetural têm prioridade sobre a velocidade de entrega.
- A decisão técnica, editorial e de integração pertence exclusivamente aos mantenedores humanos definidos em [`.github/CODEOWNERS`](.github/CODEOWNERS).
- Nenhuma ferramenta de Inteligência Artificial tem autorização para aprovar, fundir ou impor alterações sem revisão humana explícita.

---

## 2. Princípios Arquiteturais Inegociáveis

Antes de propor ou alterar código, consulta [`CONTRIBUTING.md`](CONTRIBUTING.md) e respeita rigorosamente:

1. **Zero códigos de operação (*opcodes*) ou registos fixos no motor:** toda a codificação binária reside em `fonte/lusocodigo/tabelas_arquitetura/*.json` (validada por `esquema_tabela.json`) e em `fonte/lusocodigo/perfis_processador/*.json`. O `MotorBinario` e o `DesmontadorBinario` devem permanecer genéricos e orientados a dados.
2. **Zero dependências externas em tempo de execução:** os pacotes `lusocodigo.nucleo`, `lusocodigo.empacotadores` e `lusocodigo.ferramentas` devem usar exclusivamente a biblioteca padrão do Python (`>= 3.12`). Dependências externas são permitidas apenas em desenvolvimento e testes.
3. **Tipagem estrita (`mypy --strict`):** todo o código Python em `fonte/lusocodigo/` deve passar `mypy fonte/lusocodigo` sem erros nem supressões injustificadas.
4. **Fronteiras arquiteturais unidirecionais:**
   - `lusocodigo.empacotadores` pode importar de `lusocodigo.nucleo`, nunca o inverso.
   - `lusocodigo.nucleo.tradutor_classico` pode importar `lusocodigo.nucleo.desmontador`, nunca o inverso.
   - Utilitários partilhados entre empacotadores residem em `lusocodigo.empacotadores.comum`.
5. **Consola universal no Windows:** qualquer novo ponto de entrada da interface de linha de comandos deve chamar `configurar_terminal_utf8()` (`fonte/lusocodigo/ferramentas/terminal_utf8.py`) logo no arranque.

---

## 3. Rigor Linguístico e Superfície Única

- **100% Português Clássico:** código do projeto, comentários, docstrings, documentação, mensagens de diagnóstico, ficheiros e exemplos devem ser escritos em Português Clássico correto e rigoroso.
- **Termos técnicos internacionais:** siglas ou termos em inglês só podem aparecer entre parênteses como apoio pedagógico secundário à aprendizagem em comentários ou documentação — por exemplo, `bifurcação (*fork*)` ou `código de operação (*opcode*)` —, nunca substituindo o termo principal em Português.
- **100% minúsculas na linguagem `.luso`:** diretivas (`.nível`, `.arquitetura`, `.modelo`, `.global`), palavras-chave, instruções, registos e identificadores da biblioteca padrão usam exclusivamente minúsculas.
- **Superfície única da consola e da sintaxe:**
  - A linha de comandos aceita apenas palavras-chave completas em Português controlado; nunca reintroduzir opções com `--` ou `-`.
  - Nos níveis `0.3`, `0.4` e `1`, nunca reintroduzir a sintaxe legada com parênteses em instruções (`instrucao(...)`).

---

## 4. Comportamento Obrigatório Durante o Trabalho

- **Ler antes de editar:** inspeciona sempre os ficheiros afetados antes de propor alterações; nunca adivinhar interfaces, nomes de símbolos ou esquemas.
- **Âmbito cirúrgico:** faz alterações pequenas, coesas e focadas num único objetivo. Evita refatorações amplas, renomeações em massa ou mudanças cosméticas não solicitadas.
- **Ficheiros protegidos:** nunca modifiques `LICENSE`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `AGENTS.md`, `.github/CODEOWNERS` ou `.github/workflows/` sem instrução explícita do mantenedor.
- **Integração contínua macOS (`.github/workflows/ci.yml`):** o trabalho `verificar_macos` usa explicitamente `macos-15-intel` (`x86_64`) devido a limites de capacidade e aprovisionamento dos executores `macOS arm64` no GitHub Actions. Nunca substituir `macos-15-intel` por `macos-latest` ou `macos-15`.
- **Verificação obrigatória e honesta:**
  - Executa sempre `mypy fonte/lusocodigo` e `pytest -q` após as alterações.
  - Reporta apenas resultados diretamente observados. Nunca ocultes falhas, nunca inventes aprovações e nunca relaxes asserções ou desatives testes para forçar passagem.
- **Licença e segurança:** respeita integralmente a [Licença MIT](LICENSE); nunca copies código de terceiros com licença incompatível e nunca incluas credenciais, chaves ou dados privados.

---

## 5. Regras para Pedidos de Integração (*Pull Requests*)

Ao preparar ou submeter um Pedido de Integração (*Pull Request*):

1. Preenche integralmente o modelo oficial em [`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md), em Português Clássico claro e objetivo.
2. Declara de forma transparente se houve uso de Inteligência Artificial, indicando a ferramenta utilizada e as partes do código ou documentação em que interveio.
3. Explica **o quê** mudou, **porquê** mudou e quais os comandos de verificação executados (com o respetivo resultado).
4. **Proibição de submissões automatizadas em massa:** é estritamente proibido abrir múltiplos Pedidos de Integração ou relatos automáticos (*spam* ou código gerado sem revisão humana). Submissões automatizadas não revistas pelo autor humano serão encerradas de imediato.
