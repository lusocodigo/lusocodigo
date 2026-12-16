# Registo de Alterações (`CHANGELOG.md`)

Este ficheiro documenta as alterações relevantes do **LusoCódigo**.

> **Nota de pré-lançamento:** o projeto encontra-se em fase experimental (`0.x`) até atingir estabilidade plena na versão `1.0.0`. Até lá, a sintaxe e a organização interna podem evoluir sem compromisso de retrocompatibilidade.

## [0.2.0] — 2026-12-16

### Alterado e Adicionado
- Reorganização do pacote Python sob `fonte/lusocodigo/`, isolando o espaço de nomes `lusocodigo.*` e unificando a resolução de recursos (`tabelas_arquitetura/`, `perfis_processador/`, `biblioteca/`).
- Sintaxe natural uniforme em Português Clássico em todos os níveis (`0.1` a `3`), com marcador único de comentário (`;`), consola em português controlado sem opções `--` e operadores por extenso nos Níveis 2 e 3 (`devolve`, `igual`, `diferente`, `menor_que`, `maior_que`, `resto`, `e_bit`, entre outros).
- Extensão oficial de editor em `extensao_editor/` (`.vsix`) para **Visual Studio Code** e **Antigravity IDE** com coloração de sintaxe `.luso`, diagnósticos em tempo real e correção automática ao guardar.
- Migração do repositório para a organização comunitária `lusocodigo/lusocodigo` e publicação automatizada dos pacotes Python (`.whl`, `.tar.gz`) e da extensão (`.vsix`).
- Compatibilidade alargada para **Python >= 3.12** (validada continuamente em Python `3.12` e `3.15`).
