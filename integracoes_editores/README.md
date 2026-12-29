# Integrações Oficiais para Editores e Ambientes de Desenvolvimento

Além da extensão oficial em [extensao_editor/](../extensao_editor/README.md) (para **Visual Studio Code**, **Antigravity IDE**, **Cursor**, **Windsurf** e **VSCodium**), esta pasta reúne configurações prontas para os editores mais utilizados, todas ligadas ao mesmo servidor de linguagem oficial **`lusocodigo-editor`**.

| Editor / Ambiente | Pasta | Coloração de Sintaxe | Servidor de Linguagem e Correção Automática |
|---|---|---|---|
| **VS Code / Antigravity / Cursor / Windsurf / VSCodium** | [extensao_editor/](../extensao_editor/README.md) | Gramática TextMate + destaque em itálico suave das preposições (`0.4` e `1`) | Automática via cliente integrado do protocolo de servidor de linguagem (*LSP*) |
| **Neovim (`>= 0.10`)** | [neovim/](neovim/README.md) | Realce completo (`syntax/lusocodigo.vim`) com grupo próprio para preposições | Arranque automático via `ftplugin/lusocodigo.lua` e formatação ao guardar |
| **JetBrains (PyCharm, IntelliJ IDEA, CLion)** | [jetbrains/](jetbrains/README.md) | Importação direta da gramática TextMate de `extensao_editor/` | Ligação ao `lusocodigo-editor` via extensão de protocolo de servidor de linguagem (*LSP4IJ*) |
| **Helix** | [helix/](helix/README.md) | Regras de realce configuráveis | Suporte nativo em `languages.toml` com formatação automática |
| **Zed** | [zed/](zed/README.md) | Extensão base (`extension.toml` + `config.toml`) | Ligação ao `lusocodigo-editor` via protocolo de editor |
| **Sublime Text** | [sublime/](sublime/README.md) | Definições de tabulação e comentários `;` | Ligação ao `lusocodigo-editor` via pacote de protocolo de servidor de linguagem (*LSP*) |

## Pré-requisito Comum

Garante que o pacote **LusoCódigo** está instalado no teu ambiente Python:

```bash
python -m pip install lusocodigo
```

Confirma que `lusocodigo-editor` (ou `py -m lusocodigo.ferramentas.servidor_editor`) está acessível no terminal.
