# Guia de Contribuição — LusoCódigo

Obrigado pelo interesse em contribuir para o **LusoCódigo**! Este documento descreve os princípios de engenharia, a organização do repositório e o fluxo para adicionar funcionalidades, instruções ou novas arquiteturas.

---

## 1. Princípios Inegociáveis

1. **Nenhum opcode hardcoded no motor:** toda a codificação binária de instruções deve ser descrita em `tabelas_arquitetura/*.json` e validada contra `tabelas_arquitetura/esquema_tabela.json`. O `MotorBinario` e o `DesmontadorBinario` são genéricos e orientados a dados.
2. **Zero dependências de runtime:** os pacotes `nucleo`, `empacotadores` e `ferramentas` devem usar apenas a biblioteca padrão do Python (>= 3.12). Dependências externas (`pytest`, `jsonschema`, `mypy`) são apenas para desenvolvimento e testes.
3. **Tipagem estrita (`mypy --strict`):** todo o código Python deve passar `mypy nucleo empacotadores ferramentas` sem erros.
4. **Rigor em Português de Portugal Clássico:** palavras-chave, mensagens de diagnóstico, identificadores públicos e módulos da biblioteca padrão seguem a ortografia portuguesa europeia com acentuação rigorosa.

---

## 2. Estrutura do Repositório

```
Luso_Código/
├── biblioteca/              # Biblioteca padrão em .luso (matematica, colecoes, texto, formatacao)
├── docs/                    # Especificação formal (ESPECIFICACAO.md)
├── empacotadores/           # ELF64 (exec/obj), PE, Mach-O, COFF, binário puro, Intel HEX, ABI
├── exemplos/                # Programas de demonstração nos Níveis 1, 2 e 3
├── ferramentas/             # CLI, LSP (lsp_servidor + lsp_protocolo), corretor, Raio-X, validação cruzada
├── nucleo/                  # Motor binário, montador, perfis, síntese N1, simulador, desmontador
│   ├── nivel2/              # Léxico, sintático, AST, verificador, otimizador IR, gerador e runtime N2
│   └── nivel3/              # Léxico, sintático, AST, verificador, tradutor e runtime N3 (ARC)
├── perfis_cpu/              # Perfis de CPU com herança e circuitos ativos/desativados
├── tabelas_arquitetura/     # Tabelas JSON base + extensões modulares por arquitetura
└── testes/                  # Suíte pytest (byte-a-byte, esquema, níveis, ARC, CLI, LSP, validação cruzada)
```

---

## 3. Fluxo para Adicionar Instruções, Extensões ou Arquiteturas

### 3.1 Nova instrução ou extensão modular
1. Adicione ou atualize o ficheiro JSON em `tabelas_arquitetura/<arquitetura>/<extensao>.json` (ou na tabela base se fizer parte do núcleo da arquitetura).
2. Se a instrução tiver equivalente portátil quando o circuito estiver desativado, inclua o bloco `"portatil": {"sequencia_equivalente": [...]}`.
3. Se fizer parte de um perfil de CPU específico, referencie o módulo em `perfis_cpu/<perfil>.json`.
4. Adicione testes de contrato de esquema e testes byte-a-byte em `testes/`.

### 3.2 Nova função na Biblioteca Padrão (`biblioteca/`)
1. Escreva a função em `.luso` puro Nível 3 no módulo adequado de `biblioteca/`.
2. Garanta rigor ortográfico nos nomes e parâmetros (execute `lusocodigo verificar`).
3. Adicione testes de simulação e compilação em `testes/test_stdlib_e_exemplos_reais.py`.

---

## 4. Verificações Obrigatórias Antes de Submeter

```bash
# 1. Verificação estática de tipos
mypy nucleo empacotadores ferramentas

# 2. Suíte completa de testes
pytest -q
```

Todos os testes (incluindo esquema JSON, codificação byte-a-byte, desmontagem, simulador, ARC e CLI) devem passar sem regressões.
