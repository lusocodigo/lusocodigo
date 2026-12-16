"use strict";

const path = require("path");
const { spawnSync } = require("child_process");
const vscode = require("vscode");
const { LanguageClient, TransportKind } = require("vscode-languageclient/node");

/** @type {LanguageClient | undefined} */
let clienteServidor;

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
      "Não foi possível encontrar o servidor `lusocodigo-editor`. Instale o LusoCódigo (`pip install -e .`) ou defina `lusocodigo.caminhoServidor` nas definições."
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
        vscode.window.showWarningMessage("Abra um ficheiro `.luso` para corrigir a ortografia e sintaxe.");
        return;
      }
      await vscode.commands.executeCommand("editor.action.formatDocument");
    })
  );

  await iniciarCliente(contexto);
}

/**
 * Encerra o servidor de linguagem ao desativar a extensão.
 */
async function deactivate() {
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
