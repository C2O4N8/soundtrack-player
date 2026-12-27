'use strict';

/* ================================================================== */
/* 设置面板：搜索深度/等待时长、音乐源启用、版本更新                   */
/* ================================================================== */
let settingsDraft = null;
let updateStatus = null;
let updatePollTimer = null;
let depsCheckedAt = 0;

async function refreshDeps(force = false) {
  const box = $('#setDeps'); if (!box) return;
  if (!force && depsCheckedAt && Date.now() - depsCheckedAt < 15000) return;
  box.innerHTML = '<div class="dep-row"><span class="dep-ver">正在检查外部依赖…</span></div>';
  try {
    const data = await fetch('/api/deps', { cache: 'no-store' }).then(r => r.json());
    depsCheckedAt = Date.now();
    box.innerHTML = (data.items || []).map(it => {
      const cls = it.found ? 'ok' : (it.optional ? 'opt' : 'missing');
      const state = it.found ? '可用' : (it.optional ? '可选·缺失' : '缺失');
      const info = it.found ? (it.version || it.path) : ('未找到 — 需要：' + (it.required_by || ''));
      return `<div class="dep-row ${cls}" title="${esc(it.required_by || '')}"><span class="dep-dot"></span><span class="dep-name">${esc(it.label)}</span><span class="dep-ver">${esc(info)}</span><span class="dep-state">${state}</span></div>`;
    }).join('');
  } catch { box.innerHTML = '<div class="dep-row missing"><span class="dep-ver">依赖检查失败</span></div>'; }
}

async function loadSettings() {
  const [config, list] = await Promise.allSettled([
    fetch('/api/settings').then(r => r.json()),
    fetch('/api/sources').then(r => r.json()),
  ]);
  if (config.status === 'fulfilled') {
    appSettings = config.value.settings;
    appDefaults = config.value.defaults;
  }
  if (list.status === 'fulfilled' && Array.isArray(list.value)) allSources = list.value;
  renderChips();
  if (!appSettings || !allSources.length) toast('设置或音源加载失败，请刷新页面重试');
}

function renderSourceChecks() {
  if (!settingsDraft) return;
  $('#sourceFind').value = '';
  $('#noSourceMatch').hidden = true;
  const set = new Set(settingsDraft.enabledSources || []);
  const wrap = $('#setSources');
  wrap.innerHTML = allSources.map(src => `<label class="set-src${set.has(src.id) ? ' on' : ''}" title="${esc(src.id)}${src.index_mode ? ' · 索引模式：只取搜索索引，点播/下载时再解析音频' : ' · 原版搜索：搜索时即解析音频直链'}"><input type="checkbox" data-id="${esc(src.id)}"${set.has(src.id) ? ' checked' : ''}><span>${esc(src.label)}${src.index_mode ? '<i class="set-src-mode">索引</i>' : ''}</span></label>`).join('');
  updateSrcCount();
  wrap.scrollTop = 0;
}
$('#sourceFind').oninput = e => {
  const q = e.target.value.trim().toLowerCase();
  const rows = $$('#setSources .set-src');
  rows.forEach((row, i) => {
    const src = allSources[i];
    row.hidden = ![src.label, src.short, src.id].join(' ').toLowerCase().includes(q);
  });
  $('#noSourceMatch').hidden = rows.some(row => !row.hidden);
  $('#setSources').scrollTop = 0;
};
$('#chooseSources').onclick = () => {
  openSettings();
  if (!settingsDraft) return;
  const find = $('#sourceFind');
  find.closest('.set-sec').scrollIntoView({block:'start'});
  if (matchMedia('(pointer:fine)').matches) find.focus({preventScroll:true});
};
function updateSrcCount() {
  const n = settingsDraft ? settingsDraft.enabledSources.length : 0;
  $('#setSrcCount').textContent = `已启用 ${n} / ${allSources.length}`;
}
function setDraftSources(ids) {
  settingsDraft.enabledSources = ids.slice();
  $$('#setSources input[type=checkbox]').forEach(cb => {
    const on = settingsDraft.enabledSources.includes(cb.dataset.id);
    cb.checked = on;
    cb.closest('.set-src').classList.toggle('on', on);
  });
  updateSrcCount();
}

const downloadPath = $('#setDownloadDir');
const folderBridge = document.documentElement.classList.contains('desktop') && window.chrome?.webview;
$('#resetDownloadDir').onclick = () => {
  downloadPath.value = appDefaults?.downloadDir || '';
  downloadPath.focus();
};
if (folderBridge?.postMessage && folderBridge?.addEventListener) {
  $('#pickDownloadDir').hidden = false;
  $('#pickDownloadDir').onclick = () => folderBridge.postMessage('pick-download-dir');
  folderBridge.addEventListener('message', ({data}) => {
    if (!settingsDraft || typeof data !== 'string' || !data.startsWith('download-dir:')) return;
    downloadPath.value = data.slice('download-dir:'.length);
    downloadPath.focus();
  });
}
$('#libChangeDir').onclick = () => {
  openSettings();
  if (settingsDraft) {
    downloadPath.closest('.set-sec').scrollIntoView({block:'center'});
    downloadPath.focus({preventScroll:true});
  }
};

function openSettings() {
  if (!appSettings) { toast('设置尚未加载完成'); return; }
  settingsDraft = JSON.parse(JSON.stringify(appSettings));
  downloadPath.value = settingsDraft.downloadDir || '';
  const sc = settingsDraft.search || {};
  settingsDraft.search = sc;
  $('#setTimeout').value = sc.timeout ?? 50;
  $('#setPerSource').value = sc.perSource ?? 50;
  $('#setTimeoutVal').textContent = sc.timeout ?? 50;
  $('#setPerSourceVal').textContent = sc.perSource ?? 50;
  $('#setIndexMode').checked = settingsDraft.indexMode !== false;
  $('#setAutoUpdate').checked = settingsDraft.autoUpdate !== false;
  $('#setAppAuto').checked = settingsDraft.appAutoUpdate !== false;
  $('#setAppProxy').checked = !!settingsDraft.appProxy;
  checkSoundtrack('status');
  renderSourceChecks();
  refreshDeps();
  refreshCookieSummary();
  if (updateStatus) renderUpdateUi(updateStatus);
  $('#settingsModal').hidden = false;
  refreshUpdateStatus();
}

function closeSettings() { $('#settingsModal').hidden = true; settingsDraft = null; }

$('#searchSettingsBtn').onclick = openSettings;

$('#setTimeout').addEventListener('input', (e) => {
  if (!settingsDraft) return;
  settingsDraft.search.timeout = Number(e.target.value);
  $('#setTimeoutVal').textContent = settingsDraft.search.timeout;
});
$('#setPerSource').addEventListener('input', (e) => {
  if (!settingsDraft) return;
  settingsDraft.search.perSource = Number(e.target.value);
  $('#setPerSourceVal').textContent = settingsDraft.search.perSource;
});
$('#setIndexMode').addEventListener('change', (e) => {
  if (settingsDraft) settingsDraft.indexMode = !!e.target.checked;
});
$('#setAutoUpdate').addEventListener('change', (e) => {
  if (settingsDraft) settingsDraft.autoUpdate = !!e.target.checked;
});

$('#setSources').addEventListener('change', (e) => {
  const cb = e.target.closest('input[type=checkbox]'); if (!cb || !settingsDraft) return;
  const set = new Set(settingsDraft.enabledSources || []);
  if (cb.checked) set.add(cb.dataset.id); else set.delete(cb.dataset.id);
  settingsDraft.enabledSources = allSources.map(s => s.id).filter(id => set.has(id));
  cb.closest('.set-src').classList.toggle('on', cb.checked);
  updateSrcCount();
});
$('#setSrcDefault').onclick = () => { if (settingsDraft) setDraftSources((appDefaults && appDefaults.enabledSources) || []); };
$('#setSrcAll').onclick = () => { if (settingsDraft) setDraftSources(allSources.map(s => s.id)); };
$('#setSrcNone').onclick = () => { if (settingsDraft) setDraftSources([]); };

$('#settingsSaveBtn').onclick = async () => {
  if (!settingsDraft) return;
  if (!settingsDraft.enabledSources || !settingsDraft.enabledSources.length) { toast('至少需要启用一个音乐源'); return; }
  settingsDraft.downloadDir = downloadPath.value.trim();
  settingsDraft.appAutoUpdate = $('#setAppAuto').checked;
  settingsDraft.appProxy = $('#setAppProxy').checked;
  try {
    const res = await fetch('/api/settings', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(settingsDraft),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) { toast(data.error || '保存设置失败'); return; }
    const prevSources = (appSettings && appSettings.enabledSources || []).slice().sort().join(',');
    const nextSources = (data.settings.enabledSources || []).slice().sort().join(',');
    const changedDir = appSettings.downloadDir !== data.settings.downloadDir;
    appSettings = data.settings;
    if (changedDir) {
      $('#libDir').textContent = appSettings.downloadDir;
      $('#libDir').title = appSettings.downloadDir;
    }
    if (prevSources !== nextSources) { try { store.set('activeSources', (data.settings.enabledSources || []).slice()); } catch { /* ignore */ } }
    closeSettings();
    renderChips();
    if (prevSources !== nextSources) applyResultFilter();
    toast(changedDir ? '下载位置已更新，新任务将保存到这里' : '设置已保存', 3000);
    refreshUpdateStatus();
  } catch { toast('保存设置失败'); }
};

/* ---------------- update UI ---------------- */
const UPDATE_POLL_MS = 1200;

function renderUpdateUi(st) {
  updateStatus = st || {};
  const cur = $('#setCurVer'); if (cur) cur.textContent = st.current || '-';
  const lat = $('#setLatestVer'); if (lat) lat.textContent = st.latest || '-';
  const msg = $('#setUpdateMsg'); if (msg) msg.textContent = st.lastResult || '';
  const applyBtn = $('#setApplyUpdateBtn');
  if (applyBtn) {
    applyBtn.hidden = !st.updateAvailable || !!st.applying;
    if (st.latest) applyBtn.textContent = `立即更新到 v${st.latest}`;
  }
  const chk = $('#setCheckUpdateBtn');
  if (chk) chk.disabled = !!st.checking || !!st.applying;
}

async function refreshUpdateStatus() {
  clearTimeout(updatePollTimer);
  try {
    const st = await fetch('/api/update/status', { cache: 'no-store' }).then(r => r.json());
    renderUpdateUi(st);
    if (st.applying) {
      if (st.latest) pollForRestart(st.latest);
      else updatePollTimer = setTimeout(refreshUpdateStatus, UPDATE_POLL_MS);
    }
  } catch { /* server may be restarting; ignore */ }
}

async function manualCheckUpdate(fromModal = false) {
  if (updateStatus && updateStatus.applying) { toast('正在更新中，请稍候…'); return; }
  renderUpdateUi({ ...(updateStatus || {}), checking: true });
  try {
    const st = await fetch('/api/update/check', { cache: 'no-store' }).then(r => r.json());
    renderUpdateUi(st);
    if (st.updateAvailable) {
      toast(`发现新版本 v${st.latest}（当前 v${st.current}）`, 3500);
      if (!fromModal && await confirmUpdate(st.latest)) await applyUpdate();
    } else toast(`已是最新版本 v${st.current}`);
  } catch { toast('检查更新失败，请检查网络连接'); refreshUpdateStatus(); }
}

async function applyUpdate() {
  try {
    const res = await fetch('/api/update/apply', { method: 'POST' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) { toast(data.error || '更新失败'); refreshUpdateStatus(); return; }
    const target = data.target;
    toast(data.message || `正在更新到 v${target}…`, 4500);
    renderUpdateUi({ ...(updateStatus || {}), applying: true, updateAvailable: false, latest: target });
    pollForRestart(target);
  } catch { toast('更新请求失败'); }
}

async function pollForRestart(target) {
  clearTimeout(updatePollTimer);
  const started = Date.now();
  const tick = async () => {
    if (Date.now() - started > 120000) {
      toast('更新耗时较长，请稍后手动刷新页面并在设置中查看版本', 5000);
      return;
    }
    try {
      const st = await fetch('/api/update/status', { cache: 'no-store' }).then(r => r.json());
      renderUpdateUi(st);
      if (st.applying) { updatePollTimer = setTimeout(tick, UPDATE_POLL_MS); return; }
      if (target && st.current === target && st.current !== 'unknown') {
        toast(`已更新到 musicdl v${target}，服务已重启`, 4000);
        setTimeout(() => location.reload(), 1500);
        return;
      }
      updatePollTimer = setTimeout(tick, UPDATE_POLL_MS);
    } catch {
      updatePollTimer = setTimeout(tick, UPDATE_POLL_MS);   // 服务重启期间连接失败属正常
    }
  };
  updatePollTimer = setTimeout(tick, UPDATE_POLL_MS);
}

let appUpdateTimer;
async function checkSoundtrack(kind) {
  clearTimeout(appUpdateTimer);
  const msg = $('#appUpdateMsg'), label = $('#updateLabel');
  const manual = kind !== 'status';
  $('#checkApp').disabled = $('#getApp').disabled = true;
  if (manual) msg.textContent = kind === 'download' ? '正在下载并校验…' : '正在检查声轨版本…';
  try {
    const opts = manual ? {method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({download:kind === 'download',proxy:$('#setAppProxy').checked})} : {cache:'no-store'};
    const res = await fetch('/api/app-update/' + (manual ? 'check' : 'status'), opts);
    const st = await res.json();
    if (!st.current) throw new Error();
    label.textContent = st.available ? '有新版' : 'v' + st.current;
    $('#appVersion').textContent = 'v' + st.current;
    msg.textContent = st.message || '';
    $('#getApp').hidden = !st.available;
    if (st.busy) appUpdateTimer = setTimeout(() => checkSoundtrack('status'), 1600);
  } catch { msg.textContent = '暂时无法获取声轨版本'; }
  finally { $('#checkApp').disabled = $('#getApp').disabled = false; }
}
$('#updateBtn').onclick = () => {
  openSettings();
  $('#checkApp').scrollIntoView({block:'center'});
  checkSoundtrack('check');
};
$('#checkApp').onclick = () => checkSoundtrack('check');
$('#getApp').onclick = () => checkSoundtrack('download');
checkSoundtrack('status');
$('#setCheckUpdateBtn').onclick = () => manualCheckUpdate(true);
function confirmUpdate(version) {
  return askAction({title:'更新 musicdl？', message:`更新到${version ? ' v' + version : '最新版'} 后服务会自动重启，当前播放将中断。`, submit:'立即更新'});
}
$('#setApplyUpdateBtn').onclick = async () => {
  if (await confirmUpdate(updateStatus?.latest)) applyUpdate();
};

/* ---------------- modal close helpers ---------------- */
$$('[data-close]').forEach(b => {
  b.onclick = () => {
    const id = b.dataset.close;
    if (id === 'plPicker') closePicker();
    else if (id === 'settingsModal') closeSettings();
    else $('#' + id).hidden = true;
  };
});
$$('.modal-mask').forEach(mask => {
  mask.addEventListener('mousedown', (e) => {
    if (e.target !== mask) return;
    if (mask.id === 'settingsModal') closeSettings();
    else mask.hidden = true;
  });
});
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || document.querySelector('dialog[open]')) return;
  const cookie = $('#cookieModal');
  if (cookie && !cookie.hidden) { cookie.hidden = true; return; }
  if (!$('#settingsModal').hidden) closeSettings();
});
