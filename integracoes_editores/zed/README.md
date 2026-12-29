# Integração LusoCódigo para Zed

Esta pasta contém a definição de extensão para o editor **Zed** (`extension.toml` e `languages/lusocodigo/config.toml`) configurada para o comando `lusocodigo-editor` e formatação automática ao guardar.

## Como instalar localmente no Zed

1. Abre a paleta de comandos do Zed e escolhe **zed: install dev extension**.
2. Seleciona a pasta `integracoes_editores/zed` deste repositório.
3. Garante que `lusocodigo-editor` está acessível na variável de caminho do sistema (`python -m pip install lusocodigo` ou `pip install -e .`).
