# Integração LusoCódigo para Neovim

Inclui deteção automática de ficheiros `.luso`, coloração de sintaxe com destaque em itálico suave para as preposições (`lusoPreposicao`), ligação automática ao servidor `lusocodigo-editor` e correção automática ao guardar.

## Instalação (lazy.nvim)

Aponta um módulo local no teu `init.lua` para a pasta `integracoes_editores/neovim` do repositório:

```lua
{
  dir = "CAMINHO/PARA/Luso_Código/integracoes_editores/neovim",
  ft = "lusocodigo",
}
```

Ou copia as pastas `ftdetect/`, `ftplugin/` e `syntax/` para o teu diretório de configuração do Neovim (`~/.config/nvim/` no Linux/macOS ou `%LOCALAPPDATA%\nvim\` no Windows).
