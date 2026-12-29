# Integração LusoCódigo para JetBrains (PyCharm, IntelliJ IDEA, CLion)

Os ambientes JetBrains suportam nativamente gramáticas TextMate (podendo reutilizar diretamente a pasta `extensao_editor/` deste repositório) e suportam o servidor de linguagem `lusocodigo-editor` através da extensão gratuita de protocolo de servidor de linguagem (**LSP4IJ**).

## 1. Coloração de Sintaxe `.luso` (TextMate integrado)

1. Abre **Settings / Definições → Editor → TextMate Bundles**.
2. Clica em **`+`** e seleciona a pasta **`extensao_editor`** do repositório.
3. Confirma com **OK** — todos os ficheiros `.luso` passam imediatamente a ter coloração de sintaxe completa.

## 2. Diagnósticos, Autocompletar e Correção Automática (LSP4IJ)

1. Instala o módulo **LSP4IJ** na loja de extensões (*Marketplace*) interna da JetBrains (**Plugins → LSP4IJ**).
2. Vai a **Settings / Definições → Languages & Frameworks → Language Servers → `+`**.
3. Configura com os valores de referência em `lsp4ij_lusocodigo.json`:
   - **Name:** `LusoCódigo (lusocodigo-editor)`
   - **Command:** `lusocodigo-editor` (ou `py -m lusocodigo.ferramentas.servidor_editor`)
   - **Mappings → File name patterns:** `*.luso` (Language ID: `lusocodigo`)
4. Ativa **Format on Save** em **Tools → Actions on Save → Reformat code** para corrigir automaticamente a ortografia ao guardar.
