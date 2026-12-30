# Extensão LusoCódigo (`.luso`) para VS Code, ambiente de desenvolvimento Antigravity e Compatíveis

Esta extensão integra o servidor de linguagem oficial `lusocodigo-editor` diretamente no **Visual Studio Code** (`>= 1.91`), ambiente de desenvolvimento **Antigravity** (*Antigravity IDE*), **Cursor**, **Windsurf** e **VSCodium**.

## Funcionalidades incluídas

- **Coloração de sintaxe** completa para todos os níveis do LusoCódigo (`0.1` a `3`), incluindo comentários `;`, diretivas `.nível`/`.arquitetura`/`.modelo`, operadores naturais (`devolve`, `igual`, `menor_que`, `resto`, `e_bit`) e blocos de montagem (`montagem`, `montador_início`).
- **Destaque visual das preposições ligadoras** (`para`, `em`, `de`, `com`, `por`, `a`, `sobre`, `no`, `na`, `do`, `da`, `ao`) em itálico suave nos Níveis `0.4` e `1`, separando claramente o papel da instrução, dos operandos e da ligação entre eles.
- **Diagnósticos em tempo real** de ortografia, termos proibidos, sintaxe e tipos.
- **Correção automática ao guardar** (formatação automática ativa por omissão para ficheiros `.luso`) e ações rápidas (`Ctrl+.`).
- **Autocompletar**, documentação ao pairar o cursor e salto para a definição.

## Pré-requisito

O pacote Python **LusoCódigo** deve estar instalado no sistema (`python -m pip install lusocodigo` pelo PyPI — ou `pip install -e .` na raiz do repositório em desenvolvimento —, fornecendo o comando `lusocodigo-editor` ou `py -m lusocodigo.ferramentas.servidor_editor`).

## Empacotar e instalar localmente

```powershell
cd extensao_editor
npm install
npm run empacotar
code --install-extension lusocodigo-editor-0.4.5.vsix --force
```

Para o **Antigravity IDE**, usa o mesmo ficheiro `.vsix` através do menu **Extensões → `...` → Instalar a partir de ficheiro de extensão (`.vsix`)** ou pela linha de comandos:

```powershell
antigravity-ide --install-extension extensao_editor\lusocodigo-editor-0.4.5.vsix --force
```

## Definições disponíveis

- `lusocodigo.caminhoServidor`: caminho opcional para o executável `lusocodigo-editor` ou para o interpretador Python caso não esteja na variável de ambiente de caminho do sistema.
- `lusocodigo.arquiteturaPadrao`: arquitetura por omissão (`x86_64`, `arm64`, `riscv64`, `avr`, `z80` ou `mos6502`) quando o ficheiro `.luso` não declarar `.arquitetura`.
- `lusocodigo.destacarPreposicoes`: ativa (`true`, por omissão) ou desativa o destaque visual em itálico suave das preposições nos Níveis `0.4` e `1`.
