'use strict';

/* 独立桌面窗口的无边框标题栏控制（仅 html.desktop 时生效）
   原生宿主（SoundtrackHost.exe，WebView2）通过 window.chrome.webview.postMessage 通信；
   同时保留 pywebview API 回退，方便调试或旧版宿主使用。 */
(function initDesktopChrome() {
  if (!document.documentElement.classList.contains('desktop')) return;

  if (!document.getElementById('appTitlebar')) {
    const holder = document.createElement('div');
    holder.innerHTML = `<div class="app-titlebar" id="appTitlebar">
  <div class="titlebar-drag pywebview-drag-region" id="titlebarDrag" title="拖动窗口；双击最大化 / 还原">
  </div>
  <div class="titlebar-actions">
    <button type="button" class="win-btn" id="winMinBtn" title="最小化" aria-label="最小化"><svg viewBox="0 0 12 12"><path d="M1 6h10" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg></button>
    <button type="button" class="win-btn" id="winMaxBtn" title="最大化 / 还原" aria-label="最大化"><svg viewBox="0 0 12 12"><rect x="1.5" y="1.5" width="9" height="9" rx="1" fill="none" stroke="currentColor" stroke-width="1.2"/></svg></button>
    <button type="button" class="win-btn win-close" id="winCloseBtn" title="关闭" aria-label="关闭"><svg viewBox="0 0 12 12"><path d="M2 2l8 8M10 2l-8 8" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/></svg></button>
  </div>
</div>
<div class="resize-edge e-top" data-edge="top"></div><div class="resize-edge e-bottom" data-edge="bottom"></div>
<div class="resize-edge e-left" data-edge="left"></div><div class="resize-edge e-right" data-edge="right"></div>
<div class="resize-edge e-tl" data-edge="top-left"></div><div class="resize-edge e-tr" data-edge="top-right"></div>
<div class="resize-edge e-bl" data-edge="bottom-left"></div><div class="resize-edge e-br" data-edge="bottom-right"></div>`;
    const frag = holder.content || holder;
    const first = frag.firstElementChild;
    document.body.insertBefore(first, document.body.firstChild);
    ['e-top','e-bottom','e-left','e-right','e-tl','e-tr','e-bl','e-br'].forEach(cls => {
      const el = frag.querySelector ? frag.querySelector('.' + cls) : null; if (el) document.body.appendChild(el);
    });
  }

  const hasNative = !!(window.chrome && window.chrome.webview && window.chrome.webview.postMessage);
  function api() { return (window.pywebview && window.pywebview.api) || null; }

  function sendNative(cmd) {
    try { window.chrome.webview.postMessage(cmd); return true; } catch { return false; }
  }
  function send(cmd, pywebviewName, arg) {
    if (hasNative) { sendNative(arg !== undefined ? cmd + ':' + arg : cmd); return; }
    const a = api(); if (!a) return;
    try {
      if (pywebviewName === 'toggle_maximize') a.toggle_maximize();
      else if (pywebviewName === 'minimize') a.minimize();
      else if (pywebviewName === 'close') a.close();
      else if (pywebviewName === 'set_theme') a.set_theme(arg);
      else if (pywebviewName === 'resize') a.resize(arg);
    } catch { /* ignore */ }
  }

  if (hasNative) {
    const refreshMixer = () => sendNative('audio-started');
    audio.addEventListener('playing', refreshMixer);
    navigator.mediaDevices?.addEventListener('devicechange', () => {
      if (!audio.paused) refreshMixer();
    });
  }

  let controlsBound = false;
  function bindControls() {
    if (controlsBound) return;
    if (!hasNative && !api()) return;
    controlsBound = true;
    const min = $('#winMinBtn'), max = $('#winMaxBtn'), close = $('#winCloseBtn'), drag = $('#titlebarDrag');
    if (min) min.addEventListener('click', (e) => { e.stopPropagation(); send('minimize', 'minimize'); });
    if (max) max.addEventListener('click', (e) => { e.stopPropagation(); send('toggle-maximize', 'toggle_maximize'); });
    if (close) close.addEventListener('click', (e) => { e.stopPropagation(); send('close', 'close'); });
    for (const area of [drag, document.querySelector(".brand")]) {
      if (!area) continue;
      area.addEventListener('mousedown', (e) => {
        if (e.button !== 0 || e.target.closest('button')) return;
        e.preventDefault();
        send('drag');
      });
      if (!hasNative) driverDoubleClick(area);
    }
    document.querySelectorAll('.resize-edge').forEach(el => {
      el.addEventListener('mousedown', (e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        send('resize', 'resize', el.dataset.edge);
      });
    });
  }
  function driverDoubleClick(drag) {
    drag.addEventListener('dblclick', (e) => { if (e.target.closest('button')) return; send('toggle-maximize', 'toggle_maximize'); });
  }

  function syncTheme() {
    send('theme', 'set_theme', document.documentElement.dataset.theme || 'aurora');
  }

  // 原生宿主：绑定不依赖 pywebviewready 事件
  function ensureReady() {
    if (!hasNative && !api()) return false;
    bindControls();
    if (!hasNative) syncTheme();
    return true;
  }
  if (!ensureReady()) {
    window.addEventListener('pywebviewready', ensureReady);
    let tries = 0;
    const timer = setInterval(() => { tries++; if (ensureReady() || tries > 60) clearInterval(timer); }, 350);
  }
})();
