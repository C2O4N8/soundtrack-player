'use strict';

/* ================================================================== */
/* 解析状态实时更新（SSE /api/events）+ 点播前等待解析完成              */
/* ================================================================== */
let trackEventsES = null;
let resolveWaitSeq = 0;

function describeRowSize(t) {
  const state = t.resolveState || 'resolved';
  if (state === 'pending') return { text: '待解析', cls: 'rs-pending', title: '已取得搜索索引，正在等待后台解析音频' };
  if (state === 'resolving') return { text: '解析中…', cls: 'rs-resolving', title: '后台正在解析音频直链…' };
  if (state === 'error') return { text: '不可用', cls: 'rs-error', title: t.resolveError || '解析音频失败' };
  if ((t.partsTotal || 0) > 1 && !t.file_size) return { text: t.partsTotal + ' P', cls: '', title: '多P视频 · 共 ' + t.partsTotal + ' 个分P（点击标题前箭头展开）' };
  return { text: t.file_size || '—', cls: t.lossless ? 'lossless' : '', title: t.file_size || '' };
}

// Model changes stay synchronous. Batch DOM writes for mounted rows only.
const dirtyTracks = new Set();
let trackFrame = 0;
function flushTrackUpdates() {
  trackFrame = 0;
  for (const row of document.querySelectorAll('#results .row, #results .part-card')) {
    const token = row.dataset.trackId;
    if (!dirtyTracks.has(token)) continue;
    const t = catalog.get(token);
    if (!t) continue;
    const part = row.classList.contains('part-card');
    const d = describeRowSize(t);
    const base = part ? 'part-size' : 'r-size';
    const sz = row.querySelector('.' + base);
    if (sz) {
      if (sz.textContent !== d.text) sz.textContent = d.text;
      if (sz.title !== d.title) sz.title = d.title || '';
      const cls = d.cls ? base + ' ' + d.cls : base;
      if (sz.className !== cls) sz.className = cls;
    }
    const dur = row.querySelector(part ? '.part-dur' : '.r-dur');
    if (dur && t.duration && dur.textContent !== t.duration) dur.textContent = t.duration;
    if (!part && (t.partsTotal > 1 || row.querySelector('.parts-toggle'))) refreshPartsToggle(token, row);
  }
  dirtyTracks.clear();
}

function applyTrackUpdate(p) {
  if (!p || !p.token) return;
  const t = catalog.get(p.token);
  if (t) {
    if (p.state === 'resolved') {
      t.resolveState = 'resolved';
      if (p.ext) t.ext = p.ext;
      if (p.file_size) t.file_size = p.file_size;
      t.lossless = !!p.lossless;
      if (p.duration) t.duration = p.duration;
      if (p.parts_total != null) t.partsTotal = p.parts_total || 0;
      t.resolveError = '';
    } else if (p.state === 'error') {
      t.resolveState = 'error';
      t.resolveError = p.error || '';
    } else if (p.state) {
      t.resolveState = p.state;
    }
  }
  if (!t) return;
  refreshRowResolveUI(p.token);
}

function refreshRowResolveUI(token) {
  dirtyTracks.add(token);
  if (!trackFrame) trackFrame = requestAnimationFrame(flushTrackUpdates);
}

function startTrackEvents() {
  if (trackEventsES) return;
  try {
    trackEventsES = new EventSource('/api/events');
    trackEventsES.addEventListener('track_update', (ev) => {
      try { applyTrackUpdate(JSON.parse(ev.data)); } catch { /* ignore */ }
    });
    // onerror 时 EventSource 会按服务端 retry 自动重连，无需手动处理
  } catch (err) { console.warn('track events unavailable', err); }
}

function cancelResolveWait() { resolveWaitSeq += 1; }

/* 点播索引曲目：先等待解析完成（后台解析完成会立刻返回），再挂到 <audio>。
   不把等待绑在音频元素加载上，因此不会出现解析慢 → 浏览器误报「格式不支持或链接失效」。 */
async function waitForResolve(t) {
  const seq = ++resolveWaitSeq;
  const token = t.token;
  const started = Date.now();
  let first = true;
  const stillCurrent = () => seq === resolveWaitSeq && currentId === t.id;
  const finishError = (msg) => {
    if (!stillCurrent()) return;
    awaitResolve = false;
    applyTrackUpdate({ token, state: 'error', error: msg || '' });
    if (typeof handleResolveFailure === 'function') handleResolveFailure(t.id, msg || '解析失败');
  };
  while (true) {
    if (!stillCurrent()) return;
    let st = null;
    try {
      const retry = first ? '?retry=1' : '';
      first = false;
      st = await fetch(`/api/resolve/${encodeURIComponent(token)}${retry}`, { method: 'POST', cache: 'no-store' }).then(r => r.json());
    } catch (err) {
      if (Date.now() - started > 180000) { finishError('解析请求超时'); return; }
      await new Promise(r => setTimeout(r, 900));
      continue;
    }
    if (!stillCurrent()) return;
    if (st && st.state === 'missing') { finishError(st.error || '曲目已过期，请重新搜索'); return; }
    if (st && st.state === 'resolved') {
      if (!stillCurrent()) return;
      applyTrackUpdate({ ...st, state: 'resolved' });
      const artist = $('#npArtist'); if (artist && t.kind !== 'local') artist.textContent = t.singers;
      if (typeof startAudioFor === 'function') startAudioFor(t);
      return;
    }
    if (st && st.state === 'error') { finishError(st.error || '解析不出可用音频流'); return; }
    applyTrackUpdate({ token, state: (st && st.state) || 'resolving' });
    if (Date.now() - started > 180000) { finishError('解析超时（180 秒）'); return; }
    await new Promise(r => setTimeout(r, 650));
  }
}

// Separate windows never invalidate each other's queue. Only send opaque IDs, no titles.
function touchActiveTracks() {
  const ids = new Set(results);
  for (const id of queue) if (catalog.get(id)?.kind === 'remote') ids.add(id);
  if (catalog.get(currentId)?.kind === 'remote') ids.add(currentId);
  for (const entry of partsCache.values()) {
    for (const part of entry.parts || []) ids.add(part.token);
  }
  const active = Array.from(ids);
  for (let i = 0; i < active.length; i += 10000) {
    fetch('/api/tracks/touch', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(active.slice(i, i + 10000)),
    }).catch(() => {});
  }
}
setInterval(touchActiveTracks, 120000);
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) touchActiveTracks();
});
