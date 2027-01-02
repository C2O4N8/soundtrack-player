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

// Keep the original in-page glass until the native window confirms desktop blur.
const desktopGlass = (() => {
  const root = document.documentElement;
  const bridge = root.classList.contains('desktop') && window.chrome?.webview;
  const native = !!(bridge?.postMessage && bridge?.addEventListener);
  const reduced = matchMedia('(prefers-reduced-transparency: reduce), (forced-colors: active), (prefers-contrast: more)');
  const messages = {
    energy: 'Windows 节能模式已开启，暂用主题背景。关闭节能后自动恢复。',
    transparency: '请在 Windows 设置 → 辅助功能 → 视觉效果中开启透明效果。',
    contrast: '系统要求增强对比度或减少透明，暂用主题背景。',
    remote: '远程桌面会话中暂用主题背景。',
    unavailable: '桌面模糊暂不可用，已使用主题背景。',
    ready: '桌面磨砂已开启，能透出窗口后方的画面。',
  };
  const defaults = { transparency: 68, ink: 'auto', tint: 36, brightness: 38,
    saturation: 160, highlight: 70, shadow: 70, blur: 0 };
  const saved = store.get('glassSettings', null);
  const prefs = { ...defaults };
  if (['auto', 'light', 'dark'].includes(saved?.ink)) prefs.ink = saved.ink;
  const ranges = [
    ['tint', '着色深度', 100], ['brightness', '亮度层', 100],
    ['saturation', '面板饱和度', 200], ['highlight', '高光边强度', 100],
    ['shadow', '阴影强度', 100], ['blur', '加强模糊', 24],
  ];
  const controls = [];
  const persist = () => store.set('glassSettings', prefs);
  function bind(key, input, output, reset) {
    const value = saved?.[key];
    if (Number.isInteger(value)) prefs[key] = clamp(value, +input.min, +input.max);
    controls.push({ key, input, output, reset });
    input.oninput = () => {
      prefs[key] = input.valueAsNumber;
      paint();
    };
    input.onchange = persist;
  }
  bind('transparency', $('#glassTransparency'), $('#glassPercent'));
  for (const [key, label, max] of ranges) {
    const row = document.createElement('div');
    const title = document.createElement('label');
    title.textContent = label;
    row.className = 'glass-range';
    const input = document.createElement('input');
    input.type = 'range';
    input.min = 0;
    input.max = max;
    input.id = 'glass-' + key;
    title.htmlFor = input.id;
    const output = document.createElement('output');
    output.htmlFor.add(input.id);
    const reset = document.createElement('button');
    reset.type = 'button';
    reset.className = 'glass-default';
    reset.textContent = '↺';
    reset.title = '重置' + label;
    reset.setAttribute('aria-label', reset.title);
    reset.onclick = () => {
      prefs[key] = defaults[key];
      paint();
      persist();
    };
    row.append(title, input, output, reset);
    $('#glassRanges').append(row);
    bind(key, input, output, reset);
  }

  let enabled = false, state = '';
  function paint() {
    for (const { key, input, output, reset } of controls) {
      const value = prefs[key];
      if (reset) reset.disabled = value === defaults[key];
      if (input.valueAsNumber !== value) input.value = value;
      output.value = key === 'transparency' ? value + '%' :
        key === 'blur' ? value + ' px' : (value / 100).toFixed(2);
      input.setAttribute('aria-valuetext', output.value);
    }
    for (const button of $('#glassInk').children)
      button.setAttribute('aria-pressed', String(prefs.ink === button.dataset.ink));
    const live = enabled && state === 'ready' && !reduced.matches;
    root.classList.toggle('desktop-glass', live);
    if (live) root.dataset.glassInk = prefs.ink;
    else delete root.dataset.glassInk;
    const set = (name, value) => root.style.setProperty('--glass-' + name, value);
    set('wash', (100 - prefs.transparency) + '%');
    set('tint', prefs.tint + '%');
    set('brightness', prefs.brightness + '%');
    set('saturation', prefs.saturation + '%');
    set('highlight', prefs.highlight / 100);
    set('shadow', prefs.shadow / 100);
    set('blur', prefs.blur + 'px');
  }

  for (const button of $('#glassInk').children) button.onclick = () => {
    prefs.ink = button.dataset.ink;
    paint();
    persist();
  };
  $('#glassReset').onclick = () => {
    Object.assign(prefs, defaults);
    paint();
    persist();
  };

  function report(status) {
    state = status;
    $('#glassStatus').textContent = messages[status] || '';
    $('#glassControls').hidden = status !== 'ready';
    $('#glassSettings').hidden = !enabled || !native;
    paint();
  }
  if (native) bridge.addEventListener('message', ({data}) => {
    if (typeof data !== 'string' || !data.startsWith('glass:') || !enabled || reduced.matches) return;
    const status = data.slice(6);
    if (Object.hasOwn(messages, status)) report(status);
  });
  function request(on) {
    enabled = on;
    report(!on ? 'off' : reduced.matches ? 'contrast' : 'unavailable');
    if (native) {
      try { bridge.postMessage(on && !reduced.matches ? 'glass:on' : 'glass:off'); }
      catch { report('unavailable'); }
    }
  }
  reduced.addEventListener('change', () => request(enabled));
  return request;
})();

function applyGlassEffect(on, persist = true) {
  document.documentElement.classList.toggle('glass-on', on);
  $('#glassToggle').setAttribute('aria-checked', String(on));
  desktopGlass(on);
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
