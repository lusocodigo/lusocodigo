# Arquitetura e Mapa de Navegação — LusoCódigo

Guia rápido da organização interna do compilador **LusoCódigo (linguagem 100% Português)** para facilitar a localização de ficheiros por contribuidores e agentes de Inteligência Artificial.

---

## 1. Fluxo de Compilação

```
Código .luso (Nível 3)
  │  lexico_n3 → sintatico_n3 → verificador_n3 → tradutor_n3 (+ tempo_execucao/*.luso + sistema/*/*.luso)
  ▼
Código .luso (Nível 2)
  │  lexico_n2 → sintatico_n2 → verificador_n2 → otimizador_n2
  ├───────────────────────────────────────────┐
  ▼ (destino nativo)                          ▼ (destino Web / Android)
gerador_n2 (representação intermédia)      gerador_wasm.py (.wasm)
  │                                           ├──► executavel_web.py (+ modelos/executor_web.html) → .html
  ▼                                           └──► executavel_android.py (empacotadores/android/) → .apk
Código .luso (Níveis 0.1–1)
  │  montador + montador_operandos + sintese_nivel1
  ▼
MotorBinario (tabelas_arquitetura/ + perfis_processador/)
  │
  ▼
empacotadores/ → ELF64, PE64, Mach-O, COFF, objeto ELF, binário puro, Intel HEX
```

---

## 2. Camadas e Fronteiras de Dependência

- **`lusocodigo.nucleo`**: compilador, montador, tabelas, perfis, motor binário, desmontador e simulador. Não importa de `empacotadores` nem de `ferramentas`.
- **`lusocodigo.empacotadores`**: geração de formatos executáveis, objetos e pacotes finais. Pode importar de `nucleo`; código comum reside em `empacotadores/comum.py`.
- **`lusocodigo.ferramentas`**: linha de comandos, servidor de editor, dicionário ortográfico, raio-x e validação cruzada.
- **Recursos de dados do pacote** (resolvidos por `nucleo/recursos.py:obter_diretorio_recurso`):
  - `tabelas_arquitetura/` — tabelas base, fragmentos `modulos_base` em `<arq>/base/*.json` e extensões em `<arq>/*.json`.
  - `perfis_processador/` — modelos de processador com herança e circuitos ativos/desativados.
  - `biblioteca/` — módulos da biblioteca padrão em `.luso`.
  - `nucleo/nivel3/tempo_execucao/` e `nucleo/nivel3/sistema/` — rotinas de execução e plataforma em `.luso`.
  - `empacotadores/modelos/` — modelos em linguagem de marcação de hipertexto (HTML5) para saída WebAssembly.

---

## 3. Onde Alterar Cada Área

| O que queres alterar | Ficheiros principais | Testes de referência |
|---|---|---|
| Instrução base de arquitetura | `tabelas_arquitetura/<arq>/base/*.json` ou `<arq>.json` | `pytest testes/teste_esquema_tabela.py testes/teste_motor_binario_x86_64.py testes/teste_arm64_octeto_a_octeto.py` |
| Extensão opcional ou perfil de processador | `tabelas_arquitetura/<arq>/<ext>.json`, `perfis_processador/<perfil>.json`, `nucleo/perfis.py` | `pytest testes/teste_perfis_processador.py testes/teste_tabelas_modulares_e_enderecamento.py` |
| Montador e operandos (Níveis 0.x/1) | `nucleo/montador.py`, `nucleo/montador_operandos.py`, `nucleo/lexico.py` | `pytest testes/teste_montador_luso.py testes/teste_nivel03_e_nivel1.py` |
| Codificação ou desmontagem binária | `nucleo/motor_binario.py`, `nucleo/desmontador.py`, `nucleo/tabela.py` | `pytest testes/teste_desmontador_raiox_simulador.py` |
| Simulador passo a passo | `nucleo/simulador.py` | `pytest testes/teste_execucao_seis_arquiteturas.py` |
| Compilador Nível 2 | `nucleo/nivel2/{lexico_n2,sintatico_n2,verificador_n2,otimizador_n2,gerador_n2_emissao,gerador_n2_expressoes,gerador_n2,gerador_wasm}.py` | `pytest testes/teste_nivel2.py` |
| Tradutor Nível 3, contagem automática de referências e sistema | `nucleo/nivel3/{lexico_n3,sintatico_n3,verificador_n3,tradutor_n3_arc,tradutor_n3_expressoes,tradutor_n3,execucao_n3}.py`, `tempo_execucao/*.luso`, `sistema/*/*.luso` | `pytest testes/teste_nivel3.py testes/teste_auditoria_arc_profunda.py` |
| Empacotadores nativos, Web e Android | `empacotadores/{executavel_linux,executavel_windows,executavel_macos,executavel_web,executavel_android}.py`, `empacotadores/modelos/executor_web.html`, `empacotadores/android/*.py` | `pytest testes/teste_empacotadores.py testes/teste_executavel_web.py testes/teste_executavel_android.py` |
| Linha de comandos e servidor de editor | `ferramentas/{linha_comandos,analisador_comandos,servidor_editor,dicionario_ortografico,raio_x}.py` | `pytest testes/teste_linha_comandos.py testes/teste_servidor_editor.py` |

---

## 4. Verificação Obrigatória

Antes de abrir um Pedido de Integração (*Pull Request*), executa na raiz do projeto:

```bash
mypy fonte/lusocodigo
pytest -q
```
