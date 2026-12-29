"use strict";

const path = require("path");
const { spawnSync } = require("child_process");
const vscode = require("vscode");
const { LanguageClient, TransportKind } = require("vscode-languageclient/node");

/** @type {LanguageClient | undefined} */
let clienteServidor;

/** @type {vscode.TextEditorDecorationType | undefined} */
let decoracaoPreposicoes;

const REGEX_PREPOSICOES =
  /(?<![A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç0-9_])(?:para|em|de|com|por|a|sobre|no|na|do|da|ao)(?![A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç0-9_])/g;

/**
 * Remove o comentário de linha (`;`) e substitui literais de texto por espaços
 * mantendo exatamente os índices de coluna para decorar apenas código real.
 * @param {string} linha
 * @returns {string}
 */
function mascararComentariosETextos(linha) {
  let resultado = "";
  let delimitador = "";
  for (let i = 0; i < linha.length; i += 1) {
    const ch = linha[i];
    if (delimitador) {
      resultado += " ";
      if (ch === "\\" && i + 1 < linha.length) {
        resultado += " ";
        i += 1;
      } else if (ch === delimitador) {
        delimitador = "";
      }
      continue;
    }
    if (ch === ";") {
      break;
    }
    if (ch === '"' || ch === "'") {
      delimitador = ch;
      resultado += " ";
      continue;
    }
    resultado += ch;
  }
  return resultado;
}

/**
 * Destaca visualmente as preposições ligadoras nos Níveis 0.4 e 1 e em blocos
 * `montador_início ... montador_fim` / `montagem ... fim montagem`.
 * @param {vscode.TextEditor | undefined} editor
 */
function atualizarDecoracaoPreposicoes(editor) {
  if (!editor || !decoracaoPreposicoes || editor.document.languageId !== "lusocodigo") {
    return;
  }
  const configuracao = vscode.workspace.getConfiguration("lusocodigo");
  if (!configuracao.get("destacarPreposicoes", true)) {
    editor.setDecorations(decoracaoPreposicoes, []);
    return;
  }

  const documento = editor.document;
  const textoCompleto = documento.getText();
  const ehMontagem04Ou1 = /^\s*\.n[íi]vel\s+(?:0\.4|1)\b/m.test(textoCompleto);
  const intervaloDecorado = [];
  let dentroBlocoMontador = false;

  for (let numLinha = 0; numLinha < documento.lineCount; numLinha += 1) {
    const linhaBruta = documento.lineAt(numLinha).text;
    const linhaMascarada = mascararComentariosETextos(linhaBruta);
    const recortada = linhaMascarada.trim();
    if (!recortada) {
      continue;
    }

    if (/^(?:montador_in[íi]cio|montagem)\b/.test(recortada)) {
      dentroBlocoMontador = true;
      continue;
    }
    if (/^(?:montador_fim|fim\s+montagem)\b/.test(recortada)) {
      dentroBlocoMontador = false;
      continue;
    }

    if (!ehMontagem04Ou1 && !dentroBlocoMontador) {
      continue;
    }
    if (recortada.startsWith(".") || /^[A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç_][A-Za-zÁÀÂÃÉÊÍÓÔÕÚÇáàâãéêíóôõúç0-9_]*:\s*$/.test(recortada)) {
      continue;
    }

    // Ignora a primeira palavra (mnemónica da instrução) antes de procurar preposições.
    const inicioOperandos = linhaMascarada.search(/\S+/);
    if (inicioOperandos < 0) {
      continue;
    }
    const aposInstrucao = linhaMascarada.slice(inicioOperandos).search(/\s/);
    if (aposInstrucao < 0) {
      continue;
    }
    const deslocamentoMinimo = inicioOperandos + aposInstrucao;

    REGEX_PREPOSICOES.lastIndex = deslocamentoMinimo;
    let correspondencia;
    while ((correspondencia = REGEX_PREPOSICOES.exec(linhaMascarada)) !== null) {
      const ini = new vscode.Position(numLinha, correspondencia.index);
      const fim = new vscode.Position(numLinha, correspondencia.index + correspondencia[0].length);
      intervaloDecorado.push(new vscode.Range(ini, fim));
    }
  }

  editor.setDecorations(decoracaoPreposicoes, intervaloDecorado);
}

/**
 * Verifica se um executável ou comando responde com sucesso.
 * @param {string} comando
 * @param {string[]} argumentos
 * @param {string | undefined} pastaTrabalho
 * @returns {boolean}
 */
function comandoDisponivel(comando, argumentos, pastaTrabalho) {
  const resultado = spawnSync(comando, argumentos, {
    cwd: pastaTrabalho || undefined,
    encoding: "utf8",
    timeout: 4000,
    windowsHide: true,
  });
  return !resultado.error && resultado.status === 0;
}

/**
 * Resolve o comando e os argumentos para iniciar o servidor `lusocodigo-editor`.
 * @param {vscode.WorkspaceConfiguration} configuracao
 * @param {string | undefined} pastaTrabalho
 * @returns {{ command: string, args: string[], options?: { cwd: string } } | null}
 */
function resolverComandoServidor(configuracao, pastaTrabalho) {
  const caminhoConfigurado = (configuracao.get("caminhoServidor") || "").trim();
  const opcoesExecucao = pastaTrabalho ? { cwd: pastaTrabalho } : undefined;

  if (caminhoConfigurado) {
    const nomeBase = path.basename(caminhoConfigurado).toLowerCase();
    const ehInterpretadorPython = /^(py|python|python3)(\d+(\.\d+)?)?(\.exe)?$/.test(nomeBase);
    if (ehInterpretadorPython) {
      return {
        command: caminhoConfigurado,
        args: ["-m", "lusocodigo.ferramentas.servidor_editor"],
        options: opcoesExecucao,
      };
    }
    return {
      command: caminhoConfigurado,
      args: [],
      options: opcoesExecucao,
    };
  }

  const comandoBusca = process.platform === "win32" ? "where" : "which";
  if (comandoDisponivel(comandoBusca, ["lusocodigo-editor"], pastaTrabalho)) {
    return {
      command: "lusocodigo-editor",
      args: [],
      options: opcoesExecucao,
    };
  }

  const candidatosPython = process.platform === "win32"
    ? ["py", "python3", "python"]
    : ["python3", "python"];

  for (const interpretador of candidatosPython) {
    if (comandoDisponivel(interpretador, ["-c", "import lusocodigo.ferramentas.servidor_editor"], pastaTrabalho)) {
      return {
        command: interpretador,
        args: ["-m", "lusocodigo.ferramentas.servidor_editor"],
        options: opcoesExecucao,
      };
    }
  }

  return null;
}

/**
 * Inicia o cliente do protocolo de servidor de linguagem ligado ao `lusocodigo-editor`.
 * @param {vscode.ExtensionContext} contexto
 */
async function iniciarCliente(contexto) {
  const configuracao = vscode.workspace.getConfiguration("lusocodigo");
  const pastaTrabalho = vscode.workspace.workspaceFolders && vscode.workspace.workspaceFolders.length > 0
    ? vscode.workspace.workspaceFolders[0].uri.fsPath
    : undefined;

  const comandoServidor = resolverComandoServidor(configuracao, pastaTrabalho);
  if (!comandoServidor) {
    vscode.window.showErrorMessage(
      "Não foi possível encontrar o servidor `lusocodigo-editor`. Instala o LusoCódigo (`python -m pip install lusocodigo`) ou define `lusocodigo.caminhoServidor` nas definições."
    );
    return;
  }

  const arquiteturaPadrao = configuracao.get("arquiteturaPadrao") || "x86_64";

  const opcoesServidor = {
    run: {
      command: comandoServidor.command,
      args: comandoServidor.args,
      transport: TransportKind.stdio,
      options: comandoServidor.options,
    },
    debug: {
      command: comandoServidor.command,
      args: comandoServidor.args,
      transport: TransportKind.stdio,
      options: comandoServidor.options,
    },
  };

  const opcoesCliente = {
    documentSelector: [
      { scheme: "file", language: "lusocodigo" },
      { scheme: "untitled", language: "lusocodigo" },
    ],
    initializationOptions: {
      arquitetura_alvo: arquiteturaPadrao,
    },
  };

  clienteServidor = new LanguageClient(
    "lusocodigo-editor",
    "Servidor LusoCódigo",
    opcoesServidor,
    opcoesCliente
  );

  await clienteServidor.start();
}

/**
 * Ativa a extensão quando um ficheiro `.luso` é aberto.
 * @param {vscode.ExtensionContext} contexto
 */
async function activate(contexto) {
  decoracaoPreposicoes = vscode.window.createTextEditorDecorationType({
    fontStyle: "italic",
    opacity: "0.85",
    dark: { color: "#E5B94E" },
    light: { color: "#8A5A00" },
  });
  contexto.subscriptions.push(decoracaoPreposicoes);

  contexto.subscriptions.push(
    vscode.window.onDidChangeActiveTextEditor((editor) => {
      atualizarDecoracaoPreposicoes(editor);
    })
  );
  contexto.subscriptions.push(
    vscode.workspace.onDidChangeTextDocument((evento) => {
      const editorAtivo = vscode.window.activeTextEditor;
      if (editorAtivo && editorAtivo.document === evento.document) {
        atualizarDecoracaoPreposicoes(editorAtivo);
      }
    })
  );
  contexto.subscriptions.push(
    vscode.workspace.onDidChangeConfiguration((evento) => {
      if (evento.affectsConfiguration("lusocodigo.destacarPreposicoes")) {
        atualizarDecoracaoPreposicoes(vscode.window.activeTextEditor);
      }
    })
  );

  contexto.subscriptions.push(
    vscode.commands.registerCommand("lusocodigo.reiniciarServidor", async () => {
      if (clienteServidor) {
        await clienteServidor.stop();
        clienteServidor = undefined;
      }
      await iniciarCliente(contexto);
      vscode.window.showInformationMessage("Servidor de linguagem LusoCódigo reiniciado.");
    })
  );

  contexto.subscriptions.push(
    vscode.commands.registerCommand("lusocodigo.corrigirDocumento", async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor || editor.document.languageId !== "lusocodigo") {
        vscode.window.showWarningMessage("Abre um ficheiro `.luso` para corrigir a ortografia e sintaxe.");
        return;
      }
      await vscode.commands.executeCommand("editor.action.formatDocument");
    })
  );

  atualizarDecoracaoPreposicoes(vscode.window.activeTextEditor);
  await iniciarCliente(contexto);
}

/**
 * Encerra o servidor de linguagem ao desativar a extensão.
 */
async function deactivate() {
  if (decoracaoPreposicoes) {
    decoracaoPreposicoes.dispose();
    decoracaoPreposicoes = undefined;
  }
  if (clienteServidor) {
    const atual = clienteServidor;
    clienteServidor = undefined;
    await atual.stop();
  }
}

module.exports = {
  activate,
  deactivate,
};
