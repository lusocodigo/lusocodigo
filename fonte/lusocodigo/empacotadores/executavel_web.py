"""Empacotador WebAssembly para navegador (`.wasm` e `.html` autónomo) do LusoCódigo."""

from __future__ import annotations

import base64
import hashlib
import html
from pathlib import Path

from lusocodigo.nucleo.erros import ErroEmpacotamento

_MODELO_HTML_WEB = """<!DOCTYPE html>
<html lang="pt">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover" />
  <title>__TITULO_HTML__</title>
  <style id="estilo-principal">
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      background: #0f172a;
      color: #e2e8f0;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 12px;
      padding: 12px;
      touch-action: manipulation;
      overflow-x: hidden;
    }
    header {
      display: flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
      justify-content: center;
    }
    h1 {
      margin: 0;
      font-size: 0.95rem;
      color: #38bdf8;
    }
    button {
      background: #0d9488;
      color: #ffffff;
      border: none;
      border-radius: 6px;
      padding: 7px 14px;
      font-weight: 600;
      cursor: pointer;
    }
    button:hover { background: #14b8a6; }
    a.link-topo { color: #94a3b8; text-decoration: none; font-size: 0.82rem; font-weight: 500; padding: 5px 10px; border: 1px solid #334155; border-radius: 6px; }
    a.link-topo:hover { color: #e2e8f0; border-color: #64748b; }
    #tela {
      display: none;
      border: 2px solid #334155;
      border-radius: 8px;
      background: #000000;
      image-rendering: pixelated;
      image-rendering: crisp-edges;
      box-shadow: 0 18px 40px rgba(0, 0, 0, 0.45);
      max-width: 100%;
      height: auto;
      touch-action: none;
      user-select: none;
      -webkit-user-select: none;
      -webkit-touch-callout: none;
    }
    .controlos-moveis {
      display: none;
      width: min(960px, 100%);
      justify-content: space-between;
      align-items: flex-end;
      gap: 10px;
      padding: 6px 4px;
      touch-action: none;
      user-select: none;
      -webkit-user-select: none;
      -webkit-touch-callout: none;
    }
    .controlos-moveis.visivel {
      display: flex;
    }
    .dpad-cruz {
      display: grid;
      grid-template-columns: repeat(3, 54px);
      grid-template-rows: repeat(3, 52px);
      gap: 5px;
      align-items: center;
      justify-items: center;
    }
    .dpad-centro {
      width: 18px;
      height: 18px;
      border-radius: 50%;
      background: rgba(51, 65, 85, 0.7);
      border: 1px solid #475569;
    }
    .bloco-acoes {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 8px;
    }
    .btn-tactil {
      position: relative;
      background: rgba(30, 41, 59, 0.94);
      color: #f8fafc;
      border: 2px solid #475569;
      border-radius: 14px;
      min-width: 54px;
      height: 52px;
      padding: 0 12px;
      font-size: 1.18rem;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      touch-action: none;
      user-select: none;
      -webkit-user-select: none;
    }
    .btn-tactil::after {
      content: "";
      position: absolute;
      inset: -5px;
    }
    .dpad-cruz .btn-tactil::after {
      inset: -4px;
    }
    .btn-tactil.primario::after,
    .btn-tactil.secundario::after,
    .btn-tactil.fogo::after {
      inset: -8px;
    }
    .btn-tactil.ativo,
    .btn-tactil:active {
      background: #0d9488;
      border-color: #2dd4bf;
      transform: scale(0.95);
    }
    .btn-tactil.toggle-ativo {
      background: #d97706;
      border-color: #fbbf24;
      color: #0f172a;
    }
    .btn-tactil.primario {
      background: rgba(13, 148, 136, 0.92);
      border-color: #2dd4bf;
      min-width: 96px;
      height: 58px;
      font-size: 1.02rem;
    }
    .btn-tactil.fogo {
      background: rgba(194, 65, 12, 0.9);
      border-color: #fb923c;
      min-width: 72px;
      height: 46px;
      font-size: 0.86rem;
    }
    .btn-tactil.secundario {
      background: rgba(15, 23, 42, 0.22);
      border-color: rgba(148, 163, 184, 0.45);
      min-width: 72px;
      height: 46px;
      font-size: 0.82rem;
    }
    .btn-tactil.secundario.toggle-ativo {
      background: rgba(217, 119, 6, 0.92);
      border-color: #fbbf24;
      color: #0f172a;
    }
    .btn-tactil.musica {
      min-width: 42px;
      height: 42px;
      font-size: 0.95rem;
      border-radius: 999px;
      align-self: center;
    }
    .centro-util {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 6px;
    }
    .btn-tactil.mapa {
      min-width: 52px;
      height: 32px;
      font-size: 0.72rem;
      border-radius: 10px;
    }
    @media (max-width: 900px), (pointer: coarse) {
      body {
        min-height: 100dvh;
        justify-content: center;
        padding: 12px 14px;
        gap: 14px;
      }
      header {
        gap: 6px;
      }
      h1 {
        font-size: 0.85rem;
      }
      .controlos-moveis {
        padding: 8px 14px;
      }
      .controlos-moveis.jogo-2d {
        display: flex;
      }
      .ajuda {
        display: none;
      }
    }
    html.modo-app body,
    html.modo-app-android body {
      padding: 6px;
      gap: 6px;
    }
    html.modo-app .ajuda,
    html.modo-app-android .ajuda {
      display: none;
    }
    html.modo-app header h1,
    html.modo-app-android header h1 {
      display: none;
    }
    html.modo-app header a.link-topo,
    html.modo-app-android header a.link-topo,
    html.modo-app #btn-instalar-pwa,
    html.modo-app-android #btn-instalar-pwa {
      display: none !important;
    }
    body.paisagem-cheia {
      padding: 0;
      gap: 0;
      height: 100dvh;
      min-height: 100dvh;
      justify-content: center;
      overflow: hidden;
    }
    body.paisagem-cheia header {
      position: fixed;
      top: 10px;
      right: max(14px, env(safe-area-inset-right));
      z-index: 30;
      background: rgba(15, 23, 42, 0.58);
      backdrop-filter: blur(4px);
      padding: 4px 6px;
      border-radius: 10px;
      gap: 6px;
    }
    body.paisagem-cheia header h1,
    body.paisagem-cheia header a.link-topo,
    body.paisagem-cheia #btn-controlos,
    body.paisagem-cheia .ajuda {
      display: none !important;
    }
    body.paisagem-cheia header button,
    body.paisagem-cheia header a.link-topo {
      padding: 4px 8px;
      font-size: 0.78rem;
    }
    body.paisagem-cheia #tela {
      border-radius: 0;
      border-width: 1px;
    }
    body.paisagem-cheia .controlos-moveis.jogo-2d {
      position: fixed;
      left: 0;
      right: 0;
      bottom: 0;
      width: 100%;
      z-index: 25;
      pointer-events: none;
      padding: 8px max(18px, env(safe-area-inset-right)) max(8px, env(safe-area-inset-bottom)) max(12px, env(safe-area-inset-left));
    }
    body.paisagem-cheia .centro-util {
      position: fixed;
      top: 10px;
      left: max(14px, env(safe-area-inset-left));
      flex-direction: column;
      align-items: flex-start;
      gap: 6px;
      z-index: 26;
      pointer-events: auto;
    }
    body.paisagem-cheia .dpad-cruz {
      grid-template-columns: repeat(2, 68px);
      grid-template-rows: repeat(3, 60px);
      gap: 7px;
    }
    body.paisagem-cheia .dpad-cruz > span {
      display: none;
    }
    body.paisagem-cheia .dpad-cruz [data-tecla="38"] {
      grid-column: 1;
      grid-row: 1;
    }
    body.paisagem-cheia .dpad-cruz [data-tecla="37"] {
      grid-column: 1;
      grid-row: 2;
    }
    body.paisagem-cheia .dpad-cruz [data-tecla="39"] {
      grid-column: 2;
      grid-row: 2;
    }
    body.paisagem-cheia .dpad-cruz [data-tecla="40"] {
      grid-column: 1;
      grid-row: 3;
    }
    body.paisagem-cheia .controlos-moveis .dpad-cruz .btn-tactil {
      min-width: 68px;
      height: 60px;
      font-size: 1.45rem;
      border-radius: 18px;
      background: rgba(15, 23, 42, 0.24);
      border-color: rgba(148, 163, 184, 0.36);
      color: rgba(248, 250, 252, 0.78);
      backdrop-filter: blur(2px);
    }
    body.paisagem-cheia .controlos-moveis .dpad-cruz .btn-tactil.ativo,
    body.paisagem-cheia .controlos-moveis .dpad-cruz .btn-tactil:active {
      background: rgba(13, 148, 136, 0.62);
      border-color: rgba(45, 212, 191, 0.85);
      color: #ffffff;
    }
    body.paisagem-cheia .btn-tactil.musica {
      min-width: 40px;
      width: 40px;
      height: 40px;
      font-size: 0.9rem;
    }
    body.paisagem-cheia .btn-tactil.mapa {
      min-width: 50px;
      height: 32px;
      padding: 0 8px;
      font-size: 0.72rem;
    }
    body.paisagem-cheia .controlos-moveis .btn-tactil {
      pointer-events: auto;
      background: rgba(15, 23, 42, 0.56);
      border-color: rgba(148, 163, 184, 0.55);
      backdrop-filter: blur(4px);
    }
    body.paisagem-cheia .controlos-moveis .btn-tactil.secundario {
      background: rgba(15, 23, 42, 0.20);
      border-color: rgba(148, 163, 184, 0.45);
      min-width: 64px;
      height: 42px;
      padding: 0 10px;
      font-size: 0.78rem;
      border-radius: 12px;
    }
    body.paisagem-cheia .controlos-moveis .btn-tactil.secundario.toggle-ativo {
      background: rgba(217, 119, 6, 0.92);
      border-color: #fbbf24;
      color: #0f172a;
    }
    body.paisagem-cheia .controlos-moveis .btn-tactil.fogo {
      background: rgba(194, 65, 12, 0.68);
      min-width: 64px;
      height: 42px;
      padding: 0 10px;
      font-size: 0.78rem;
      border-radius: 12px;
    }
    body.paisagem-cheia .controlos-moveis .btn-tactil.primario {
      background: rgba(13, 148, 136, 0.68);
      border-color: rgba(45, 212, 191, 0.8);
      min-width: 86px;
      height: 54px;
      padding: 0 14px;
      font-size: 0.92rem;
      border-radius: 14px;
    }
    @media (max-width: 440px) {
      .dpad-cruz {
        grid-template-columns: repeat(3, 50px);
        grid-template-rows: repeat(3, 48px);
        gap: 4px;
      }
      .btn-tactil {
        min-width: 50px;
        height: 48px;
        padding: 0 8px;
        font-size: 1.1rem;
      }
      .btn-tactil.primario {
        min-width: 94px;
        height: 58px;
        font-size: 0.96rem;
      }
      .btn-tactil.fogo,
      .btn-tactil.secundario {
        min-width: 70px;
        height: 46px;
        font-size: 0.80rem;
      }
    }
    #consola {
      display: none;
      width: min(760px, 100%);
      min-height: 180px;
      max-height: 55vh;
      overflow-y: auto;
      background: #020617;
      border: 1px solid #334155;
      border-radius: 8px;
      padding: 14px;
      margin: 0;
      font-family: Consolas, ui-monospace, monospace;
      font-size: 0.95rem;
      white-space: pre-wrap;
      color: #a7f3d0;
    }
    .ajuda {
      font-size: 0.85rem;
      color: #94a3b8;
      text-align: center;
    }
    .aviso-atualizacao {
      display: none;
      position: fixed;
      bottom: 16px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 60;
      background: rgba(15, 23, 42, 0.94);
      color: #e2e8f0;
      border: 1px solid #38bdf8;
      border-radius: 999px;
      padding: 6px 14px;
      font-size: 0.82rem;
      font-weight: 600;
      pointer-events: none;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
    }
    .aviso-atualizacao.visivel {
      display: block;
    }
  </style>
</head>
<body>
  <header>
    <h1>__TITULO_HTML__</h1>
    <button id="btn-reiniciar" type="button">Reiniciar</button>
    <button id="btn-controlos" type="button" style="display:none;background:#334155;">Controlos</button>
    <button id="btn-rodar-ecra" type="button" style="display:none;background:#1e293b;border:1px solid #475569;" title="Rodar ecrã">&#x27F3;</button>
    <button id="btn-atualizar" type="button" style="display:none;background:#0284c7;">Atualizar</button>
  </header>
  <canvas id="tela" width="320" height="192" tabindex="0"></canvas>
  <div id="controlos-moveis" class="controlos-moveis" aria-label="Controlos tácteis">
    <div class="dpad-cruz" aria-label="Direções">
      <span></span>
      <button type="button" class="btn-tactil" data-tecla="38" aria-label="Cima">&#9650;</button>
      <span></span>
      <button type="button" class="btn-tactil" data-tecla="37" aria-label="Esquerda">&#9664;</button>
      <span class="dpad-centro" aria-hidden="true"></span>
      <button type="button" class="btn-tactil" data-tecla="39" aria-label="Direita">&#9654;</button>
      <span></span>
      <button type="button" class="btn-tactil" data-tecla="40" aria-label="Baixo / Túnel">&#9660;</button>
      <span></span>
    </div>
    <div class="centro-util">
      <button type="button" class="btn-tactil musica" data-tecla="77" aria-label="Música">&#9834;</button>
      <button type="button" class="btn-tactil mapa" data-tecla="27" aria-label="Mapa de Níveis">MAPA</button>
    </div>
    <div class="bloco-acoes">
      <button type="button" class="btn-tactil secundario" data-tecla="49" data-alternar="1" aria-label="Correr / Segurar Casco">CORRER</button>
      <button type="button" class="btn-tactil fogo" data-tecla="50" aria-label="Disparar Fogo">FOGO</button>
      <button type="button" class="btn-tactil primario" data-tecla="32" aria-label="Saltar">SALTAR</button>
    </div>
  </div>
  <pre id="consola"></pre>
  <div id="ajuda" class="ajuda">Compilado diretamente de LusoCódigo (.luso) para WebAssembly.</div>
  <div id="aviso-atualizacao" class="aviso-atualizacao" role="status" aria-live="polite"></div>

  <script>
    (function () {
      const wasmBase64 = "__WASM_BASE64__";
      const urlAtualizacao = "__URL_ATUALIZACAO__";
      const versaoEmbutida = "__VERSAO_WASM__";

      function decodificarBase64(b64) {
        const binStr = atob(b64);
        const bytes = new Uint8Array(binStr.length);
        for (let i = 0; i < binStr.length; i++) {
          bytes[i] = binStr.charCodeAt(i);
        }
        return bytes;
      }

      function codificarBase64(bytes) {
        let bin = "";
        const passo = 8192;
        for (let i = 0; i < bytes.length; i += passo) {
          bin += String.fromCharCode.apply(null, bytes.subarray(i, i + passo));
        }
        return btoa(bin);
      }

      let versaoAtiva = versaoEmbutida;
      let wasmBytes = decodificarBase64(wasmBase64);
      const estiloPrincipal = document.getElementById("estilo-principal");
      try {
        const baseGuardada = window.localStorage.getItem("lusocodigo_wasm_base");
        const verGuardada = window.localStorage.getItem("lusocodigo_wasm_versao");
        const b64Guardado = window.localStorage.getItem("lusocodigo_wasm_b64");
        const cssGuardado = window.localStorage.getItem("lusocodigo_css_atualizado");
        if (baseGuardada === versaoEmbutida && verGuardada) {
          if (cssGuardado && estiloPrincipal) {
            estiloPrincipal.textContent = cssGuardado;
          }
          if (b64Guardado) {
            const candidatos = decodificarBase64(b64Guardado);
            if (typeof WebAssembly !== "undefined" && WebAssembly.validate(candidatos)) {
              wasmBytes = candidatos;
              versaoAtiva = verGuardada;
            }
          } else if (cssGuardado) {
            versaoAtiva = verGuardada;
          }
        }
      } catch (_) {}

      const canvas = document.getElementById("tela");
      const ctx = canvas.getContext("2d");
      const consola = document.getElementById("consola");
      const ajuda = document.getElementById("ajuda");
      const btnReiniciar = document.getElementById("btn-reiniciar");
      const btnControlos = document.getElementById("btn-controlos");
      const btnRodarEcra = document.getElementById("btn-rodar-ecra");
      const controlosMoveis = document.getElementById("controlos-moveis");
      const decodificador = new TextDecoder("utf-8");

      if (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) {
        document.documentElement.classList.add("modo-app");
      }

      let memoria = null;
      let teclas = new Uint8Array(256);
      const ponteirosTeclas = new Map();
      let janelaAberta = false;
      let escalaBase = 1;
      let esperaMs = 33;
      let temporizador = null;
      let imageData = null;
      let audioCtx = null;
      let canalMusica = null;
      let canalEfeitos = null;

      function obterDimensoesEcra() {
        const vv = window.visualViewport;
        return {
          vw: Math.max(240, Math.floor(vv ? vv.width : window.innerWidth)),
          vh: Math.max(200, Math.floor(vv ? vv.height : window.innerHeight)),
        };
      }

      function ajustarEscalaCanvas() {
        if (!janelaAberta || !canvas.width || !canvas.height) return;
        const dim = obterDimensoesEcra();
        const emMobile = dim.vw <= 900 || window.matchMedia("(pointer: coarse)").matches;
        const emPaisagem = dim.vw > dim.vh;
        const paisagemCheia = emPaisagem && (emMobile || dim.vh <= 560);
        document.body.classList.toggle("paisagem-cheia", paisagemCheia);

        const maxW = paisagemCheia ? dim.vw : Math.max(200, dim.vw - (emMobile ? 8 : 24));
        let reservaVert = 96;
        if (paisagemCheia) {
          reservaVert = 4;
        } else if (emMobile) {
          reservaVert = 210;
        } else if (document.documentElement.classList.contains("modo-app") || document.documentElement.classList.contains("modo-app-android")) {
          reservaVert = 64;
        }
        const maxH = Math.max(150, dim.vh - reservaVert);
        const fator = Math.min(maxW / canvas.width, maxH / canvas.height);
        canvas.style.width = Math.floor(canvas.width * fator) + "px";
        canvas.style.height = Math.floor(canvas.height * fator) + "px";
      }

      function garantirAudio() {
        if (!audioCtx && (window.AudioContext || window.webkitAudioContext)) {
          const Ctx = window.AudioContext || window.webkitAudioContext;
          audioCtx = new Ctx();
          const compressor = audioCtx.createDynamicsCompressor();
          compressor.threshold.setValueAtTime(-16, audioCtx.currentTime);
          compressor.ratio.setValueAtTime(4, audioCtx.currentTime);
          compressor.connect(audioCtx.destination);

          const filtroMusica = audioCtx.createBiquadFilter();
          filtroMusica.type = "lowpass";
          filtroMusica.frequency.setValueAtTime(3400, audioCtx.currentTime);
          filtroMusica.Q.setValueAtTime(0.7, audioCtx.currentTime);
          canalMusica = audioCtx.createGain();
          canalMusica.gain.setValueAtTime(0.65, audioCtx.currentTime);
          canalMusica.connect(filtroMusica);
          filtroMusica.connect(compressor);

          canalEfeitos = audioCtx.createGain();
          canalEfeitos.gain.setValueAtTime(0.55, audioCtx.currentTime);
          canalEfeitos.connect(compressor);
        }
        if (audioCtx && audioCtx.state === "suspended") {
          audioCtx.resume().catch(function () {});
        }
      }

      let bufferRuido = null;
      function obterBufferRuido() {
        if (!bufferRuido && audioCtx) {
          const tam = Math.floor(audioCtx.sampleRate * 0.25);
          bufferRuido = audioCtx.createBuffer(1, tam, audioCtx.sampleRate);
          const dados = bufferRuido.getChannelData(0);
          for (let i = 0; i < tam; i++) {
            dados[i] = Math.random() * 2 - 1;
          }
        }
        return bufferRuido;
      }

      function tocarRuidoWeb(freqIni, freqFim, durSec, pico, destino) {
        const buf = obterBufferRuido();
        if (!buf) return;
        const src = audioCtx.createBufferSource();
        src.buffer = buf;
        const flt = audioCtx.createBiquadFilter();
        flt.type = "lowpass";
        const agora = audioCtx.currentTime;
        flt.frequency.setValueAtTime(freqIni, agora);
        flt.frequency.exponentialRampToValueAtTime(Math.max(80, freqFim), agora + durSec);
        const g = audioCtx.createGain();
        g.gain.setValueAtTime(pico, agora);
        g.gain.exponentialRampToValueAtTime(0.0008, agora + durSec);
        src.connect(flt);
        flt.connect(g);
        g.connect(destino);
        src.start(agora);
        src.stop(agora + durSec + 0.01);
      }

      function tocarTomWeb(freqHz, durMs) {
        if (!audioCtx || audioCtx.state !== "running" || freqHz <= 0 || durMs <= 0) return;
        const agora = audioCtx.currentTime;
        const durSec = durMs / 1000;
        const ehMusica = durMs >= 110;
        const timbre = ehMusica ? (durMs % 10) : 0;
        const destino = ehMusica ? (canalMusica || audioCtx.destination) : (canalEfeitos || audioCtx.destination);
        if (!ehMusica && durMs >= 91 && durMs <= 99) {
          if (durMs === 93 || durMs === 98) {
            const dR = durMs === 93 ? 0.11 : 0.14;
            tocarRuidoWeb(durMs === 93 ? 1000 : 1500, durMs === 93 ? 260 : 220, dR, durMs === 93 ? 0.095 : 0.075, destino);
            if (durMs === 93) {
              const oG = audioCtx.createOscillator();
              const gG = audioCtx.createGain();
              oG.type = "triangle";
              oG.frequency.setValueAtTime(130, agora);
              oG.frequency.exponentialRampToValueAtTime(55, agora + 0.09);
              gG.gain.setValueAtTime(0.11, agora);
              gG.gain.exponentialRampToValueAtTime(0.0008, agora + 0.09);
              oG.connect(gG);
              gG.connect(destino);
              oG.start(agora);
              oG.stop(agora + 0.1);
            }
            return;
          }
          const oscE = audioCtx.createOscillator();
          const gE = audioCtx.createGain();
          let dE = durSec;
          if (durMs === 91 || durMs === 92) {
            dE = durMs === 91 ? 0.11 : 0.13;
            oscE.type = "square";
            oscE.frequency.setValueAtTime(freqHz, agora);
            oscE.frequency.exponentialRampToValueAtTime(freqHz * (durMs === 91 ? 2.6 : 2.8), agora + dE);
            gE.gain.setValueAtTime(0.0001, agora);
            gE.gain.linearRampToValueAtTime(0.055, agora + 0.005);
            gE.gain.exponentialRampToValueAtTime(0.0008, agora + dE);
          } else if (durMs === 94) {
            dE = 0.075;
            oscE.type = "triangle";
            oscE.frequency.setValueAtTime(freqHz, agora);
            oscE.frequency.exponentialRampToValueAtTime(60, agora + dE);
            gE.gain.setValueAtTime(0.12, agora);
            gE.gain.exponentialRampToValueAtTime(0.0008, agora + dE);
          } else if (durMs === 95) {
            dE = 0.075;
            oscE.type = "square";
            oscE.frequency.setValueAtTime(freqHz, agora);
            oscE.frequency.exponentialRampToValueAtTime(Math.max(80, freqHz * 0.42), agora + 0.03);
            oscE.frequency.exponentialRampToValueAtTime(freqHz * 1.45, agora + dE);
            gE.gain.setValueAtTime(0.06, agora);
            gE.gain.exponentialRampToValueAtTime(0.0008, agora + dE);
          } else if (durMs === 96) {
            dE = 0.065;
            oscE.type = "square";
            oscE.frequency.setValueAtTime(freqHz, agora);
            oscE.frequency.exponentialRampToValueAtTime(Math.max(120, freqHz * 0.38), agora + 0.028);
            oscE.frequency.exponentialRampToValueAtTime(freqHz * 0.85, agora + dE);
            gE.gain.setValueAtTime(0.055, agora);
            gE.gain.exponentialRampToValueAtTime(0.0008, agora + dE);
          } else {
            dE = 0.05;
            oscE.type = "square";
            oscE.frequency.setValueAtTime(freqHz, agora);
            oscE.frequency.exponentialRampToValueAtTime(Math.max(120, freqHz * 0.88), agora + dE);
            gE.gain.setValueAtTime(0.045, agora);
            gE.gain.exponentialRampToValueAtTime(0.0008, agora + dE);
          }
          oscE.connect(gE);
          gE.connect(destino);
          oscE.start(agora);
          oscE.stop(agora + dE + 0.015);
          return;
        }
        const ehBaixo = freqHz < 360;
        const osc = audioCtx.createOscillator();
        const ganho = audioCtx.createGain();
        let pico = ehMusica
          ? (ehBaixo ? 0.075 : 0.044)
          : (ehBaixo ? 0.11 : 0.065);
        let tipo = ehBaixo ? "triangle" : "square";
        let freqSec = 0;
        let tipoSec = "";
        let ganhoSec = 0;
        let detuneSec = 0;
        let vibratoHz = 0;

        if (ehMusica && !ehBaixo) {
          if (timbre === 2) {
            tipo = "triangle";
            pico = 0.068;
            freqSec = freqHz * 2;
            tipoSec = "sine";
            ganhoSec = 0.022;
          } else if (timbre === 3) {
            tipo = "square";
            pico = 0.036;
            freqSec = freqHz * 0.5;
            tipoSec = "triangle";
            ganhoSec = 0.032;
          } else if (timbre === 4) {
            tipo = "sine";
            pico = 0.065;
            freqSec = freqHz * 2;
            tipoSec = "triangle";
            ganhoSec = 0.016;
          } else if (timbre === 5) {
            tipo = "sawtooth";
            pico = 0.036;
          } else if (timbre === 6) {
            tipo = "triangle";
            pico = 0.058;
            freqSec = freqHz * 3;
            tipoSec = "sine";
            ganhoSec = 0.014;
          } else if (timbre === 7) {
            tipo = "sawtooth";
            pico = 0.032;
            freqSec = freqHz;
            tipoSec = "sawtooth";
            ganhoSec = 0.026;
            detuneSec = 6;
          } else if (timbre === 8) {
            tipo = "sawtooth";
            pico = 0.038;
            vibratoHz = 6;
          } else if (timbre === 9) {
            tipo = "square";
            pico = 0.036;
            freqSec = freqHz;
            tipoSec = "sawtooth";
            ganhoSec = 0.024;
            detuneSec = 5;
          }
        } else if (ehMusica && ehBaixo) {
          if (timbre === 5 || timbre === 7 || timbre === 9) {
            tipo = "sawtooth";
            pico = 0.044;
          } else if (timbre === 4 || timbre === 6) {
            tipo = "sine";
            pico = 0.085;
          }
        }

        osc.type = tipo;
        osc.frequency.setValueAtTime(freqHz, agora);
        if (vibratoHz > 0) {
          const lfo = audioCtx.createOscillator();
          const lfoG = audioCtx.createGain();
          lfo.frequency.setValueAtTime(vibratoHz, agora);
          lfoG.gain.setValueAtTime(4.5, agora);
          lfo.connect(lfoG);
          lfoG.connect(osc.frequency);
          lfo.start(agora);
          lfo.stop(agora + durSec + 0.02);
        }

        ganho.gain.setValueAtTime(0.0001, agora);
        ganho.gain.linearRampToValueAtTime(pico, agora + 0.006);
        if (ehMusica) {
          const sust = Math.max(0.015, durSec * (timbre === 4 || timbre === 6 ? 0.5 : 0.35));
          ganho.gain.setValueAtTime(pico * 0.9, agora + sust);
        }
        ganho.gain.exponentialRampToValueAtTime(0.0008, agora + durSec);
        osc.connect(ganho);
        ganho.connect(destino);
        osc.start(agora);
        osc.stop(agora + durSec + 0.02);

        if (freqSec > 0 && ganhoSec > 0) {
          const osc2 = audioCtx.createOscillator();
          const g2 = audioCtx.createGain();
          osc2.type = tipoSec;
          osc2.frequency.setValueAtTime(freqSec, agora);
          if (detuneSec !== 0) {
            osc2.detune.setValueAtTime(detuneSec, agora);
          }
          g2.gain.setValueAtTime(0.0001, agora);
          g2.gain.linearRampToValueAtTime(ganhoSec, agora + 0.006);
          g2.gain.exponentialRampToValueAtTime(0.0005, agora + durSec);
          osc2.connect(g2);
          g2.connect(destino);
          osc2.start(agora);
          osc2.stop(agora + durSec + 0.02);
        }
      }

      function mapearCodigoTecla(ev) {
        const k = ev.key;
        if (k === "ArrowLeft" || ev.keyCode === 37) return 37;
        if (k === "ArrowUp" || ev.keyCode === 38) return 38;
        if (k === "ArrowRight" || ev.keyCode === 39) return 39;
        if (k === "ArrowDown" || ev.keyCode === 40) return 40;
        if (k === " " || ev.keyCode === 32) return 32;
        if (k === "Enter" || ev.keyCode === 13) return 13;
        if (k === "Escape" || ev.keyCode === 27) return 27;
        if (k === "Shift" || ev.keyCode === 16) return 16;
        if (k === "Control" || ev.keyCode === 17) return 17;
        if (k === "1" || ev.code === "Digit1" || ev.keyCode === 49) return 49;
        if (k === "2" || ev.code === "Digit2" || ev.keyCode === 50) return 50;
        if (k === "," || ev.code === "Comma" || ev.keyCode === 188) return 188;
        if (k === "." || ev.code === "Period" || ev.keyCode === 190) return 190;
        if (k === "a" || k === "A" || ev.keyCode === 65) return 65;
        if (k === "d" || k === "D" || ev.keyCode === 68) return 68;
        if (k === "f" || k === "F" || ev.keyCode === 70) return 70;
        if (k === "m" || k === "M" || ev.keyCode === 77) return 77;
        if (k === "r" || k === "R" || ev.keyCode === 82) return 82;
        if (k === "s" || k === "S" || ev.keyCode === 83) return 83;
        if (k === "w" || k === "W" || ev.keyCode === 87) return 87;
        if (k === "x" || k === "X" || ev.keyCode === 88) return 88;
        if (k === "z" || k === "Z" || ev.keyCode === 90) return 90;
        return ev.keyCode & 255;
      }

      window.addEventListener("keydown", function (ev) {
        garantirAudio();
        const c = mapearCodigoTecla(ev);
        if ([37, 38, 39, 40, 32].includes(c)) {
          ev.preventDefault();
        }
        teclas[c] = 1;
      });

      window.addEventListener("keyup", function (ev) {
        const c = mapearCodigoTecla(ev);
        teclas[c] = 0;
      });

      function lerTexto(ptrBig, tamBig) {
        if (!memoria) return "";
        const ptr = Number(ptrBig);
        const tam = Number(tamBig);
        const fatia = new Uint8Array(memoria.buffer, ptr, tam);
        return decodificador.decode(fatia);
      }

      const importacoes = {
        env: {
          __web_escrever: function (ptrBig, tamBig) {
            consola.style.display = "block";
            consola.textContent += lerTexto(ptrBig, tamBig);
          },
          __web_janela_criar: function (tituloPtr, tituloTam, largBig, altBig, escBig) {
            const larg = Number(largBig);
            const alt = Number(altBig);
            const esc = Number(escBig);
            const titulo = lerTexto(tituloPtr, tituloTam);
            if (titulo) {
              document.title = titulo;
              document.querySelector("h1").textContent = titulo;
            }
            canvas.width = larg;
            canvas.height = alt;
            escalaBase = Math.max(1, esc);
            canvas.style.display = "block";
            btnControlos.style.display = "inline-block";
            controlosMoveis.classList.add("jogo-2d");
            ajuda.textContent = "←/→ ou A/D: Mover | ↑/W: Olhar cima | ↓/S: Agachar/Baixo/Túnel | Espaço: Saltar | 1 ou ,: Correr/Casco | 2 ou .: Disparar | M: Música | R: Reiniciar | Esc: Mapa";
            imageData = ctx.createImageData(larg, alt);
            janelaAberta = true;
            ajustarEscalaCanvas();
            return 1n;
          },
          __web_janela_ativa: function () {
            return janelaAberta ? 1n : 0n;
          },
          __web_janela_apresentar: function (pixelsPtr, largBig, altBig) {
            if (!memoria || !imageData) return;
            const ptr = Number(pixelsPtr);
            const total = Number(largBig) * Number(altBig) * 4;
            const origem = new Uint8ClampedArray(memoria.buffer, ptr, total);
            imageData.data.set(origem);
            ctx.putImageData(imageData, 0, 0);
          },
          __web_tecla_premida: function (codBig) {
            const c = Number(codBig);
            if (c < 0 || c >= 256) return 0n;
            return teclas[c] ? 1n : 0n;
          },
          __web_definir_espera: function (msBig) {
            const ms = Number(msBig);
            if (ms > 0) esperaMs = ms;
          },
          __web_som_tocar: function (freqBig, durBig) {
            tocarTomWeb(Number(freqBig), Number(durBig));
          },
          __web_armazenamento_guardar: function (chaveBig, valorBig) {
            try {
              window.localStorage.setItem("lusocodigo_v1_" + chaveBig.toString(), valorBig.toString());
            } catch (_) {}
          },
          __web_armazenamento_ler: function (chaveBig, padraoBig) {
            try {
              const v = window.localStorage.getItem("lusocodigo_v1_" + chaveBig.toString());
              if (v !== null && /^-?\\d+$/.test(v)) {
                return BigInt(v);
              }
            } catch (_) {}
            return padraoBig;
          }
        }
      };

      async function arrancar() {
        if (temporizador !== null) {
          clearInterval(temporizador);
          temporizador = null;
        }
        consola.textContent = "";
        consola.style.display = "none";
        teclas.fill(0);
        document.querySelectorAll(".btn-tactil.ativo, .btn-tactil.toggle-ativo").forEach(function (b) {
          b.classList.remove("ativo");
          b.classList.remove("toggle-ativo");
        });
        janelaAberta = false;
        esperaMs = 33;

        const res = await WebAssembly.instantiate(wasmBytes, importacoes);
        const exp = res.instance.exports;
        memoria = exp.memoria;

        if (typeof exp.iniciar === "function" && typeof exp.passo === "function") {
          const ok = exp.iniciar();
          if (ok !== 0n) {
            temporizador = setInterval(function () {
              const cont = exp.passo();
              if (cont === 0n) {
                clearInterval(temporizador);
                temporizador = null;
                janelaAberta = false;
              }
            }, esperaMs);
          }
        } else if (typeof exp.principal === "function") {
          const codigoSaida = exp.principal();
          consola.style.display = "block";
          consola.textContent += "\\n[Terminado com código " + codigoSaida.toString() + "]";
        }
      }

      function atualizarTeclaTactil(cod, premida, botao) {
        teclas[cod] = premida ? 1 : 0;
        if (botao) {
          botao.classList.toggle("ativo", premida);
        }
      }

      document.querySelectorAll(".btn-tactil[data-tecla]").forEach(function (btn) {
        const cod = Number(btn.getAttribute("data-tecla"));
        const alternavel = btn.getAttribute("data-alternar") === "1";
        btn.addEventListener("pointerdown", function (ev) {
          ev.preventDefault();
          garantirAudio();
          if (alternavel) {
            const novoEstado = !teclas[cod];
            teclas[cod] = novoEstado ? 1 : 0;
            btn.classList.toggle("toggle-ativo", novoEstado);
            return;
          }
          if (btn.setPointerCapture) {
            try { btn.setPointerCapture(ev.pointerId); } catch (_) {}
          }
          ponteirosTeclas.set(ev.pointerId, { cod: cod, btn: btn });
          atualizarTeclaTactil(cod, true, btn);
        });
        function libertar(ev) {
          if (alternavel) return;
          const info = ponteirosTeclas.get(ev.pointerId);
          if (info) {
            ponteirosTeclas.delete(ev.pointerId);
            atualizarTeclaTactil(info.cod, false, info.btn);
          } else {
            atualizarTeclaTactil(cod, false, btn);
          }
        }
        btn.addEventListener("pointerup", libertar);
        btn.addEventListener("pointercancel", libertar);
        btn.addEventListener("lostpointercapture", libertar);
        btn.addEventListener("contextmenu", function (ev) { ev.preventDefault(); });
      });

      window.addEventListener("resize", ajustarEscalaCanvas);
      window.addEventListener("orientationchange", function () {
        ajustarEscalaCanvas();
        setTimeout(ajustarEscalaCanvas, 120);
      });
      if (window.screen && window.screen.orientation && window.screen.orientation.addEventListener) {
        window.screen.orientation.addEventListener("change", function () {
          ajustarEscalaCanvas();
          setTimeout(ajustarEscalaCanvas, 120);
        });
      }
      if (window.visualViewport) {
        window.visualViewport.addEventListener("resize", ajustarEscalaCanvas);
      }
      document.addEventListener("fullscreenchange", ajustarEscalaCanvas);
      window.addEventListener("blur", function () {
        teclas.fill(0);
        ponteirosTeclas.clear();
        document.querySelectorAll(".btn-tactil.ativo, .btn-tactil.toggle-ativo").forEach(function (b) {
          b.classList.remove("ativo");
          b.classList.remove("toggle-ativo");
        });
      });
      document.addEventListener("visibilitychange", function () {
        if (document.hidden) {
          teclas.fill(0);
          ponteirosTeclas.clear();
          document.querySelectorAll(".btn-tactil.ativo, .btn-tactil.toggle-ativo").forEach(function (b) {
            b.classList.remove("ativo");
            b.classList.remove("toggle-ativo");
          });
        }
      });

      btnControlos.addEventListener("click", function () {
        controlosMoveis.classList.toggle("visivel");
      });

      if (btnRodarEcra && window.screen && window.screen.orientation && typeof window.screen.orientation.lock === "function") {
        if (window.innerWidth <= 900 || window.matchMedia("(pointer: coarse)").matches) {
          btnRodarEcra.style.display = "inline-block";
        }
        btnRodarEcra.addEventListener("click", async function () {
          const dim = obterDimensoesEcra();
          const alvo = dim.vw > dim.vh ? "portrait" : "landscape";
          try {
            if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
              await document.documentElement.requestFullscreen();
            }
            await window.screen.orientation.lock(alvo);
          } catch (_) {}
          setTimeout(ajustarEscalaCanvas, 120);
        });
      }

      btnReiniciar.addEventListener("click", function () {
        garantirAudio();
        arrancar();
        canvas.focus();
      });

      canvas.addEventListener("pointerdown", function () {
        garantirAudio();
        canvas.focus();
      });

      arrancar();

      const btnAtualizar = document.getElementById("btn-atualizar");
      const avisoAtualizacao = document.getElementById("aviso-atualizacao");
      let temporizadorAviso = null;

      function mostrarAviso(texto) {
        if (!avisoAtualizacao) return;
        avisoAtualizacao.textContent = texto;
        avisoAtualizacao.classList.add("visivel");
        if (temporizadorAviso) clearTimeout(temporizadorAviso);
        temporizadorAviso = setTimeout(function () {
          avisoAtualizacao.classList.remove("visivel");
        }, 2800);
      }

      async function verificarAtualizacao(manual) {
        if (!urlAtualizacao) return;
        try {
          if (manual && "serviceWorker" in navigator && !document.documentElement.classList.contains("modo-app-android")) {
            try {
              const regs = await navigator.serviceWorker.getRegistrations();
              for (const reg of regs) {
                try { await reg.update(); } catch (_) {}
              }
            } catch (_) {}
          }
          const resp = await fetch(urlAtualizacao + "versao.json?t=" + Date.now());
          if (!resp.ok) {
            if (manual) mostrarAviso("Sem ligação");
            return;
          }
          const dados = await resp.json();
          if (!dados || !dados.versao || (!dados.wasm && !dados.css)) return;
          if (dados.versao === versaoAtiva) {
            if (manual) mostrarAviso("Já está atualizado");
            return;
          }
          if (manual) mostrarAviso("A atualizar...");
          let novoCss = null;
          if (dados.css) {
            const respCss = await fetch(
              urlAtualizacao + dados.css + "?v=" + encodeURIComponent(dados.versao)
            );
            if (respCss.ok) {
              novoCss = await respCss.text();
            }
          }
          let novosBytes = null;
          if (dados.wasm) {
            const respWasm = await fetch(
              urlAtualizacao + dados.wasm + "?v=" + encodeURIComponent(dados.versao)
            );
            if (!respWasm.ok) {
              if (manual) mostrarAviso("Falha ao atualizar");
              return;
            }
            const buf = await respWasm.arrayBuffer();
            const cand = new Uint8Array(buf);
            if (typeof WebAssembly !== "undefined" && !WebAssembly.validate(cand)) {
              return;
            }
            novosBytes = cand;
          }
          try {
            window.localStorage.setItem("lusocodigo_wasm_base", versaoEmbutida);
            window.localStorage.setItem("lusocodigo_wasm_versao", String(dados.versao));
            if (novosBytes) {
              window.localStorage.setItem("lusocodigo_wasm_b64", codificarBase64(novosBytes));
            }
            if (novoCss !== null) {
              window.localStorage.setItem("lusocodigo_css_atualizado", novoCss);
            }
          } catch (_) {}
          if (novoCss !== null && estiloPrincipal) {
            estiloPrincipal.textContent = novoCss;
          }
          if (novosBytes) {
            wasmBytes = novosBytes;
            await arrancar();
          }
          versaoAtiva = String(dados.versao);
          ajustarEscalaCanvas();
          mostrarAviso("Jogo atualizado!");
        } catch (err) {
          if (manual) {
            if (typeof navigator !== "undefined" && navigator.onLine === false) {
              mostrarAviso("Sem internet");
            } else {
              const msg = err && err.message ? String(err.message) : String(err || "falha de rede");
              mostrarAviso("Erro: " + msg.slice(0, 36));
            }
          }
        }
      }

      if (urlAtualizacao) {
        if (btnAtualizar) {
          btnAtualizar.style.display = "inline-block";
          btnAtualizar.addEventListener("click", function () {
            verificarAtualizacao(true);
          });
        }
        setTimeout(function () {
          verificarAtualizacao(false);
        }, 1500);
      }
    })();
  </script>
</body>
</html>
"""


def empacotar_html_web(
    wasm_bytes: bytes,
    titulo: str = "LusoCódigo Web",
    url_atualizacao: str = "",
    versao_wasm: str = "",
) -> str:
    """Empacota um módulo WebAssembly num documento HTML5 autónomo pronto a abrir no navegador."""
    if not wasm_bytes.startswith(b"\x00asm"):
        raise ErroEmpacotamento("Os octetos fornecidos não formam um módulo WebAssembly válido.")
    wasm_b64 = base64.b64encode(wasm_bytes).decode("ascii")
    titulo_seguro = html.escape(titulo)
    url_norm = url_atualizacao.strip()
    if url_norm and not url_norm.endswith("/"):
        url_norm += "/"
    versao_final = versao_wasm or hashlib.sha256(wasm_bytes + _MODELO_HTML_WEB.encode("utf-8")).hexdigest()[:16]
    return (
        _MODELO_HTML_WEB.replace("__TITULO_HTML__", titulo_seguro)
        .replace("__WASM_BASE64__", wasm_b64)
        .replace("__URL_ATUALIZACAO__", html.escape(url_norm))
        .replace("__VERSAO_WASM__", html.escape(versao_final))
    )


def gravar_executavel_web(
    wasm_bytes: bytes,
    caminho_saida: Path,
    titulo: str = "LusoCódigo Web",
    url_atualizacao: str = "",
    versao_wasm: str = "",
) -> Path:
    """Grava o executável Web autónomo (``.html`` com WebAssembly embutido) em disco."""
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_text(
        empacotar_html_web(
            wasm_bytes,
            titulo=titulo,
            url_atualizacao=url_atualizacao,
            versao_wasm=versao_wasm,
        ),
        encoding="utf-8",
    )
    return caminho_saida


def gravar_modulo_web(wasm_bytes: bytes, caminho_saida: Path) -> Path:
    """Grava o módulo binário WebAssembly puro (``.wasm``) em disco."""
    if not wasm_bytes.startswith(b"\x00asm"):
        raise ErroEmpacotamento("Os octetos fornecidos não formam um módulo WebAssembly válido.")
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    caminho_saida.write_bytes(wasm_bytes)
    return caminho_saida
