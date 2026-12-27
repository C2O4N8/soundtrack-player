'use strict';

const THEME_NAMES = {
  aurora: '星夜紫', noir: '经典黑', ivory: '经典白',
  ocean: '深海蓝', forest: '森野绿', sunset: '落日橙',
};

function syncWindowTheme() {
  try {
    const wapi = window.pywebview && window.pywebview.api;
    if (wapi && typeof wapi.set_theme === 'function') wapi.set_theme(document.documentElement.dataset.theme || 'aurora');
  } catch { /* ignore */ }
  try {
    if (window.chrome && window.chrome.webview && window.chrome.webview.postMessage) {
      window.chrome.webview.postMessage('theme:' + (document.documentElement.dataset.theme || 'aurora'));
    }
  } catch { /* ignore */ }
}

function applyGlassEffect(on, persist = true) {
  document.documentElement.classList.toggle('glass-on', on);
  $('#glassToggle').setAttribute('aria-checked', String(on));
  if (persist) store.set('glassEffect', on);
}

function applyTheme(name, persist = true) {
  if (!Object.hasOwn(THEME_NAMES, name)) name = 'aurora';
  const root = document.documentElement;
  root.dataset.theme = name;
  setThemeIcon(name);
  if (persist) store.set('theme', name);
  for (const choice of $('#themeSelect').children) {
    choice.setAttribute('aria-pressed', String(choice.dataset.theme === name));
  }
  $('meta[name="theme-color"]').content = getComputedStyle(root).getPropertyValue('--ink').trim();
  syncWindowTheme();
}

(() => {
  const trigger = $('#appearanceBtn'), panel = $('#appearancePanel');
  const glass = $('#glassToggle');
  for (const [id, label] of Object.entries(THEME_NAMES)) {
    const choice = document.createElement('button');
    choice.type = 'button';
    choice.dataset.theme = id;
    choice.textContent = label;
    choice.onclick = () => applyTheme(id);
    $('#themeSelect').appendChild(choice);
  }
  applyGlassEffect(document.documentElement.classList.contains('glass-on'), false);
  applyTheme(document.documentElement.dataset.theme, false);
  glass.onclick = () => applyGlassEffect(glass.getAttribute('aria-checked') !== 'true');
  function toggle(open) {
    panel.hidden = !open;
    trigger.setAttribute('aria-expanded', String(open));
  }
  trigger.onclick = () => toggle(panel.hidden);
  const host = trigger.parentElement;
  function outside(e) {
    if (!panel.hidden && !host.contains(e.target)) toggle(false);
  }
  document.addEventListener('pointerdown', outside);
  document.addEventListener('focusin', outside);
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || panel.hidden) return;
    e.stopImmediatePropagation();
    toggle(false);
    trigger.focus();
  }, true);
})();
