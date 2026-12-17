# Integração LusoCódigo para Helix

Copia o conteúdo de `languages.toml` para o ficheiro de configuração do Helix:
- **Linux / macOS:** `~/.config/helix/languages.toml`
- **Windows:** `%APPDATA%\helix\languages.toml`

O Helix passa a iniciar automaticamente o servidor `lusocodigo-editor` ao abrir ficheiros `.luso`, com comentários `;`, diagnósticos em tempo real e correção automática ao guardar (`auto-format = true`).
