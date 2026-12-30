# Registo de Alterações (`CHANGELOG.md`)

Este ficheiro documenta as alterações relevantes do **LusoCódigo**.

> **Nota:** o projeto está em desenvolvimento (`0.x`) até à versão `1.0.0`, podendo a sintaxe e a organização interna evoluir entre versões.

## [0.4.5] — 2026-12-30

### Corrigido
- **Endereçamento Mach-O PIE no macOS:** alinhado o marcador `__DATA` em `__macos_tabela_global` (`5500394119966573312` / `0x4C55534F4D414300`) e substituída a referência por `lea rax, [rip + disp32]` compatível com ASLR/PIE, corrigindo falhas de segmentação ao executar binários gráficos e de armazenamento persistente no macOS.

## [0.4.4] — 2026-12-30

### Alterado e Corrigido
- **Armazenamento persistente multiplataforma (`sistema_guardar_valor` e `sistema_ler_valor`):** implementação nativa em `.luso` para Windows (`%LOCALAPPDATA%\LusoCodigo\<programa>.estado`), Linux (`$HOME/.local/share/lusocodigo/<programa>.estado`) e macOS (`$HOME/Library/Application Support/LusoCodigo/<programa>.estado`), além do isolamento de chaves por título na Web e no Android.
- **Fecho limpo de executáveis gráficos Windows PE:** invocação explícita de `ExitProcess` no encerramento do arranque quando o módulo gráfico/áudio está ativo, evitando bloqueios intermitentes ao fechar a janela.
- **Reorganização modular do compilador e recursos:** divisão de módulos longos em submódulos focados, separação das rotinas `.luso` por plataforma (`tempo_execucao/` e `sistema/`) e fragmentação modular das tabelas de arquitetura base.
- **Integração contínua e publicação:** uso explícito de `macos-15-intel` (`x86_64`) nos fluxos de trabalho do GitHub Actions e cancelamento automático de execuções em fila por ramo.

## [0.4.3] — 2026-12-27

### Alterado e Adicionado
- **Empacotador nativo Android (`formato executavel_android` / `.apk`):** geração direta de pacotes `.apk` em biblioteca padrão do Python (manifesto binário *AXML* `AndroidManifest.xml`, `classes.dex`, `resources.arsc`, ícone adaptativo e assinatura criptográfica de curva elítica nas versões 1 e 2 — *APK v1 + v2 ECDSA P-256*), sem kit de desenvolvimento Android (*Android SDK*) nem Java.
- **Armazenamento local multiplataforma (`sistema_guardar_valor` e `sistema_ler_valor`):** persistência de progresso em `fonte/lusocodigo/nucleo/nivel3/sistema/{windows,linux,macos,web}/armazenamento.py`.
- **Empacotador Web (`executavel_web`) e auto-atualização:** ajuste automático de resolução ao ecrã, modo paisagem em ecrã inteiro, controlos táteis móveis, atualização remota via `versao.json` (`.wasm` e `.css`) e suporte a aplicação Web progressiva (*PWA*) sem ligação à rede.
- **Áudio multi-timbre e efeitos unificados:** 9 timbres musicais e efeitos sonoros com varrimento/ruído unificados em Windows (síntese musical padrão *General MIDI* e canal de percussão), Linux/macOS (gerador de áudio por modulação de impulsos codificados de 8 dígitos binários — *PCM*) e Web/Android (interface de áudio do navegador — *WebAudio*).

## [0.4.2] — 2026-12-25

### Alterado e Corrigido
- **Relógio em tempo real em Windows, Linux e macOS:** sincronização de `sistema_esperar_milissegundos` ao relógio real em todas as plataformas (`timeBeginPeriod(1)` + `timeGetTime()` no Windows, `clock_gettime` monotónico no Linux e `gettimeofday` no macOS), eliminando a lentidão nos temporizadores dos jogos 2D.
- **Encerramento limpo do áudio em Windows e Linux:** expiração automática por nota (`expira_ms`), silenciamento imediato ao fechar a janela ou sair por `Esc` e encerramento dos canais `WINMM.dll` antes da libertação da arena em `__inicio_lusocodigo`; no Linux, fecho automático do canal `paplay`/`aplay` e mapeamento completo das teclas `S`, `M`, `1`, `2`, `,`, `.` e `Enter`.

## [0.4.1] — 2026-12-25

### Alterado e Corrigido
- **Publicação oficial no PyPI (`0.4.1`):** remoção automática da extensão `.vsix` antes do envio para o PyPI no fluxo de lançamento (`publicar.yml`), desbloqueando a instalação universal via `python -m pip install lusocodigo`.
- **Alinhamento de versão e documentação:** atualização das versões, instruções de instalação direta sem Python e documentação técnica.

## [0.4.0] — 2026-12-25

### Alterado e Adicionado
- **Compiladores autónomos sem Python:** distribuição oficial de binários autónomos (`lusocodigo-windows.exe`, `lusocodigo-linux`, `lusocodigo-macos`) nos lançamentos do GitHub com suporte a `sys._MEIPASS` em `recursos.py`.
- **Chamadas ao sistema operativo (`sistema_*`) modulares:** organização por plataforma (`fonte/lusocodigo/nucleo/nivel3/sistema/{windows,linux,macos,web}/{janela,audio}.py`) com `sistema_criar_janela`, `sistema_janela_ativa`, `sistema_limpar_janela`, `sistema_desenhar_retângulo`, `sistema_mostrar_janela`, `sistema_tecla_premida`, `sistema_esperar_milissegundos` e `sistema_tocar_som`.
- **Gráficos 2D acelerados e áudio polifónico multiplataforma:** preenchimento de retângulos a 64 dígitos binários em Windows (formato executável portátil *PE32+*, subsistema gráfico sem consola), Linux (formato executável e ligável *ELF64* / *X11*) e macOS (formato de objeto Mach *Mach-O*, *AppKit*/*CoreGraphics*), áudio por interface digital de instrumentos musicais (*MIDI*, `WINMM.dll`) no Windows, fluxo contínuo no Linux, `NSSound` no macOS e módulo binário para navegador (*WebAssembly*, `executavel_web` / `modulo_web`) com controlos táteis móveis.

## [0.3.0] — 2026-12-18

### Alterado, Corrigido e Adicionado
- **Gestão automática de memória (*ARC*) segura para referências `fraco`:** contagem fraca dedicada nos 32 dígitos binários superiores de `obj[1]`, libertação do bloco apenas quando referências fortes e fracas chegam a zero, leitura segura (`__arc_ler_fraco`) que devolve `0` após expiração e proteção contra escrita em alvo nulo (`AtribuicaoCampo`).
- **Listas genéricas tipadas (`lista[Tipo]`):** suporte completo a `lista[texto]`, `lista[Estrutura]` e listas aninhadas (`lista[lista[Tipo]]`), com retenção/libertação automáticas dos elementos (`__lista_arc_*`), especialização contextual de literais vazios `[]`, suporte em `contagem_referências()` e iteração segura com `para_cada` (incluindo `continuar`, `quebrar` e `devolver`).
- **Segurança e robustez:** bloqueio de travessia de diretórios (`..`) e caminhos absolutos na diretiva `importar` (`modulos.py`), ativação automática de consola universal em `servidor_editor.py`, correção de etiquetas relativas negativas no `DesmontadorBinario` e prevenção de fuga de referência em falhas de alocação de `__lista_arc_adicionar`.
- **Qualidade, modularização e testes multi-arquitetura:** separação do analisador de comandos (`analisador_comandos.py`), validação cruzada multi-arquitetura (`arm64`, `riscv64`, `avr`, incluindo suporte a `llvm-objdump`), execução nativa de binários em formato de objeto Mach (*Mach-O*) no macOS, suíte de auditoria profunda à contagem automática de referências (*ARC*), testes de robustez (*fuzzing*) nas seis arquiteturas e execução simulada validada nas seis arquiteturas (`x86_64`, `arm64`, `riscv64`, `avr`, `z80`, `mos6502`).

## [0.2.0] — 2026-12-16

### Alterado e Adicionado
- Reorganização do pacote Python sob `fonte/lusocodigo/`, isolando o espaço de nomes `lusocodigo.*` e unificando a resolução de recursos (`tabelas_arquitetura/`, `perfis_processador/`, `biblioteca/`).
- Sintaxe natural uniforme em Português em todos os níveis (`0.1` a `3`), com marcador único de comentário (`;`), consola em português controlado sem opções `--` e operadores por extenso nos Níveis 2 e 3 (`devolve`, `igual`, `diferente`, `menor_que`, `maior_que`, `resto`, `e_bit`, entre outros).
- Extensão oficial de editor em `extensao_editor/` (`.vsix`) para **Visual Studio Code** e **Antigravity IDE** com coloração de sintaxe `.luso`, diagnósticos em tempo real e correção automática ao guardar.
- Migração do repositório para a organização comunitária `lusocodigo/lusocodigo` e publicação automatizada dos pacotes Python (`.whl`, `.tar.gz`) e da extensão (`.vsix`).
- Compatibilidade alargada para **Python >= 3.12** (validada continuamente em Python `3.12` e `3.15`).
