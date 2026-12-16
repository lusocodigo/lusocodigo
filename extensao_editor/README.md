# Extensão LusoCódigo (`.luso`) para VS Code e Antigravity IDE

Esta extensão integra o servidor de linguagem oficial `lusocodigo-editor` diretamente no **Visual Studio Code** e no **Antigravity IDE**.

## Funcionalidades incluídas

- **Coloração de sintaxe** completa para todos os níveis do LusoCódigo (`0.1` a `3`), incluindo comentários `;`, diretivas `.nível`/`.arquitetura`/`.modelo`, operadores naturais (`devolve`, `igual`, `menor_que`, `resto`, `e_bit`) e blocos de montagem (`montagem`, `montador_início`).
- **Diagnósticos em tempo real** de ortografia, termos proibidos, sintaxe e tipos.
- **Correção automática ao guardar** (formatação automática ativa por omissão para ficheiros `.luso`) e ações rápidas (`Ctrl+.`).
- **Autocompletar**, documentação ao pairar o cursor e salto para a definição.

## Pré-requisito

O pacote Python **LusoCódigo** deve estar instalado no sistema (`pip install -e .` na raiz do repositório, fornecendo o comando `lusocodigo-editor` ou `py -m lusocodigo.ferramentas.servidor_editor`).

## Empacotar e instalar localmente

```powershell
cd extensao_editor
npm install
npm run empacotar
code --install-extension lusocodigo-editor-0.2.0.vsix --force
```

Para o **Antigravity IDE**, usa o mesmo ficheiro `.vsix` através do menu **Extensões → `...` → Instalar a partir de ficheiro de extensão (`.vsix`)** ou pela linha de comandos:

```powershell
antigravity-ide --install-extension extensao_editor\lusocodigo-editor-0.2.0.vsix --force
```

## Definições disponíveis

- `lusocodigo.caminhoServidor`: caminho opcional para o executável `lusocodigo-editor` ou para o interpretador Python caso não esteja na variável de ambiente de caminho do sistema.
- `lusocodigo.arquiteturaPadrao`: arquitetura por omissão (`x86_64`, `arm64`, `riscv64`, `avr`, `z80` ou `mos6502`) quando o ficheiro `.luso` não declarar `.arquitetura`.
