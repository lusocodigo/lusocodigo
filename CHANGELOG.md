# Registo de Alterações (`CHANGELOG.md`)

Este ficheiro documenta as alterações relevantes do **LusoCódigo**.

> **Nota de pré-lançamento:** o projeto encontra-se em fase experimental (`0.x`) até atingir estabilidade plena na versão `1.0.0`. Até lá, a sintaxe e a organização interna podem evoluir sem compromisso de retrocompatibilidade.

## [0.3.0] — 2026-12-18

### Alterado, Corrigido e Adicionado
- **Gestão automática de memória (*ARC*) segura para referências `fraco`:** contagem fraca dedicada nos 32 dígitos binários superiores de `obj[1]`, libertação do bloco apenas quando referências fortes e fracas chegam a zero, leitura segura (`__arc_ler_fraco`) que devolve `0` após expiração e proteção contra escrita em alvo nulo (`AtribuicaoCampo`).
- **Listas genéricas tipadas (`lista[Tipo]`):** suporte completo a `lista[texto]`, `lista[Estrutura]` e listas aninhadas (`lista[lista[Tipo]]`), com retenção/libertação automáticas dos elementos (`__lista_arc_*`), especialização contextual de literais vazios `[]`, suporte em `contagem_referências()` e iteração segura com `para_cada` (incluindo `continuar`, `quebrar` e `devolver`).
- **Segurança e robustez:** bloqueio de travessia de diretórios (`..`) e caminhos absolutos na diretiva `importar` (`modulos.py`), ativação automática de consola universal em `servidor_editor.py`, correção de etiquetas relativas negativas no `DesmontadorBinario` e prevenção de fuga de referência em falhas de alocação de `__lista_arc_adicionar`.
- **Qualidade, modularização e testes multi-arquitetura:** separação do analisador de comandos (`analisador_comandos.py`), validação cruzada multi-arquitetura (`arm64`, `riscv64`, `avr`, incluindo suporte a `llvm-objdump`), execução nativa de binários Mach-O no macOS, suíte de auditoria profunda à contagem automática de referências (*ARC*), testes de robustez (*fuzzing*) nas seis arquiteturas e execução simulada validada nas seis arquiteturas (`x86_64`, `arm64`, `riscv64`, `avr`, `z80`, `mos6502`).

## [0.2.0] — 2026-12-16

### Alterado e Adicionado
- Reorganização do pacote Python sob `fonte/lusocodigo/`, isolando o espaço de nomes `lusocodigo.*` e unificando a resolução de recursos (`tabelas_arquitetura/`, `perfis_processador/`, `biblioteca/`).
- Sintaxe natural uniforme em Português Clássico em todos os níveis (`0.1` a `3`), com marcador único de comentário (`;`), consola em português controlado sem opções `--` e operadores por extenso nos Níveis 2 e 3 (`devolve`, `igual`, `diferente`, `menor_que`, `maior_que`, `resto`, `e_bit`, entre outros).
- Extensão oficial de editor em `extensao_editor/` (`.vsix`) para **Visual Studio Code** e **Antigravity IDE** com coloração de sintaxe `.luso`, diagnósticos em tempo real e correção automática ao guardar.
- Migração do repositório para a organização comunitária `lusocodigo/lusocodigo` e publicação automatizada dos pacotes Python (`.whl`, `.tar.gz`) e da extensão (`.vsix`).
- Compatibilidade alargada para **Python >= 3.12** (validada continuamente em Python `3.12` e `3.15`).
