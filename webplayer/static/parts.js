'use strict';

/* ================================================================== */
/* B 站分P：下拉展开面板（横排滚动 / 网格 / 竖排 可切换并记住）         */
/* 每个分P拥有独立 token，可独立播放、加播放列表、下一首播放、下载       */
/* ================================================================== */
const partsCache = new Map();   // 视频 token -> { title, total, parts } | { error }
const PARTS_CHUNK = 24;         // 分P面板每次只渲染 24 张卡片
const PARTS_CACHE_MAX = 6;      // 最多缓存 6 个视频的分P列表
let partsLayout = store.get('partsLayout', 'h');
if (!['h', 'grid', 'v'].includes(partsLayout)) partsLayout = 'h';
const PARTS_LAYOUT_NAMES = { h: '横向滑动', grid: '网格', v: '纵向列表' };

function partsPanelEl(videoToken) {
  return document.querySelector(`#results .parts-row[data-parent-token="${videoToken}"]`);
}

const partsRequests = new Map();
function clearPartsCache() {
  for (const controller of partsRequests.values()) controller.abort();
  partsRequests.clear();
  partsCache.clear();
}
function trimPartsCache(keepToken) {
  while (partsCache.size > PARTS_CACHE_MAX) {
    const oldest = partsCache.keys().next().value;
    if (oldest === keepToken) break;
    partsCache.delete(oldest);
  }
}

function setPartsLayout(layout) {
  if (!['h', 'grid', 'v'].includes(layout)) return;
  partsLayout = layout;
  store.set('partsLayout', partsLayout);
  for (const token of partsCache.keys()) {
    const panel = partsPanelEl(token);
    if (panel && !panel.hidden) renderPartsPanel(token);
  }
}

/* 只有确认是多P视频（解析/查询后 parts_total > 1）才在标题前显示下拉箭头 */
function refreshPartsToggle(token, mountedRow) {
  const t = catalog.get(token); if (!t) return;
  const row = mountedRow || document.querySelector(`#results .row[data-track-id="${token}"]`); if (!row) return;
  const nameEl = row.querySelector('.r-title .name'); if (!nameEl) return;
  const titleEl = nameEl.querySelector('.t');
  let btn = nameEl.querySelector('.parts-toggle');
  const multi = (t.partsTotal || 0) > 1;
  if (multi && !btn) {
    btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'parts-toggle';
    btn.title = `展开 / 收起分P列表（共 ${t.partsTotal} P）`;
    btn.innerHTML = '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>';
    btn.onclick = (e) => { e.stopPropagation(); toggleParts(t, row); };
    btn.ondblclick = (e) => { e.stopPropagation(); e.preventDefault(); };
    nameEl.insertBefore(btn, titleEl);
  } else if (btn && multi) {
    btn.title = `展开 / 收起分P列表（共 ${t.partsTotal} P）`;
  } else if (btn && !multi) {
    const panel = partsPanelEl(token);
    if (panel) panel.remove();
    btn.remove();
    row.classList.remove('parts-open');
  }
}

async function loadPartsFor(videoToken) {
  if (partsRequests.has(videoToken)) return;
  const controller = new AbortController();
  partsRequests.set(videoToken, controller);
  const panel = partsPanelEl(videoToken);
  if (panel) panel.innerHTML = '<div class="parts-panel"><div class="parts-head"><span class="parts-title">分P列表</span></div><div class="parts-status">正在查询分P列表…</div></div>';
  try {
    const res = await fetch(`/api/bili/parts/${encodeURIComponent(videoToken)}`, { cache: 'no-store', signal: controller.signal });
    const data = await res.json().catch(() => ({}));
    if (controller.signal.aborted) return;
    if (!res.ok || !data.ok) throw new Error(data.error || ('HTTP ' + res.status));
    partsCache.delete(videoToken);
    partsCache.set(videoToken, { title: data.title, total: data.total, parts: data.parts || [], shown: PARTS_CHUNK });
  } catch (err) {
    if (controller.signal.aborted) return;
    partsCache.delete(videoToken);
    partsCache.set(videoToken, { error: (err && err.message) ? String(err.message).slice(0, 160) : '查询分P失败' });
  } finally {
    if (partsRequests.get(videoToken) === controller) partsRequests.delete(videoToken);
  }
  trimPartsCache(videoToken);
  renderPartsPanel(videoToken);
}

function toggleParts(t, row) {
  const videoToken = t.id;
  let panel = partsPanelEl(videoToken);
  if (panel) {
    // 收起：直接移除面板 DOM（释放卡片节点），数据留在有上限的轻量缓存里
    panel.remove();
    row.classList.remove('parts-open');
    const old = partsCache.get(videoToken);
    if (old && !old.error) old.shown = PARTS_CHUNK;
    return;
  }
  // 只保留一个展开面板，避免多个大列表同时占用 DOM
  document.querySelectorAll('#results .parts-row').forEach(el => el.remove());
  document.querySelectorAll('#results .row.parts-open').forEach(el => el.classList.remove('parts-open'));
  panel = document.createElement('li');
  panel.className = 'parts-row';
  panel.dataset.parentToken = videoToken;
  panel.innerHTML = '<div class="parts-panel"><div class="parts-head"><span class="parts-title">分P列表</span></div><div class="parts-status">正在查询分P列表…</div></div>';
  row.insertAdjacentElement('afterend', panel);
  row.classList.add('parts-open');
  const cached = partsCache.get(videoToken);
  if (!cached || cached.error) loadPartsFor(videoToken);
  else { cached.shown = PARTS_CHUNK; renderPartsPanel(videoToken); }
}

function renderPartsPanel(videoToken) {
  const panel = partsPanelEl(videoToken);
  if (!panel || panel.hidden) return;
  const cache = partsCache.get(videoToken);
  if (!cache) return;
  if (cache.error) {
    panel.innerHTML = `<div class="parts-panel"><div class="parts-head"><span class="parts-title">分P列表</span><button type="button" class="parts-mini parts-retry">重试</button></div><div class="parts-status error">查询分P失败：${esc(cache.error)}</div></div>`;
    const rb = panel.querySelector('.parts-retry');
    if (rb) rb.onclick = () => { partsCache.delete(videoToken); loadPartsFor(videoToken); };
    return;
  }
  if (!cache.total || cache.total <= 1) {
    panel.innerHTML = `<div class="parts-panel"><div class="parts-head"><span class="parts-title">分P列表</span><span class="parts-title">共 ${cache.total || 1} P · 单P视频，可直接播放</span></div></div>`;
    return;
  }
  const parts = cache.parts || [];
  const shown = Math.min(parts.length, cache.shown || PARTS_CHUNK);
  cache.shown = shown;
  const layoutBtns = ['h', 'grid', 'v'].map(k => `<button type="button" class="parts-layout-btn${partsLayout === k ? ' active' : ''}" data-layout="${k}" title="${PARTS_LAYOUT_NAMES[k]}">${k === 'h' ? '⇆ 横排' : (k === 'grid' ? '▦ 网格' : '☰ 竖排')}</button>`).join('');
  const cards = parts.slice(0, shown).map((p, idx) => {
    let track = catalog.get(p.token);
    if (!track) {
      track = fromRemote(p);
      track.partNo = p.part_no || (idx + 1);
      track.partTitle = p.part_title || '';
      track.rootTitle = p.root_title || cache.title || '';
      catalog.set(track.id, track);
    }
    const z = describeRowSize(track);
    const partNo = p.part_no || track.partNo || (idx + 1);
    return `<div class="part-card${track.id === currentId ? ' playing' : ''}" data-track-id="${esc(track.id)}" data-part-index="${idx}" title="${esc(track.song_name)}">
      <div class="part-top"><span class="part-no">P${esc(partNo)}</span><span class="part-size ${z.cls}" title="${esc(z.title || '')}">${esc(z.text)}</span><span class="part-dur">${esc(track.duration || p.duration || '')}</span></div>
      <div class="part-title">${esc(track.song_name)}</div>
      <div class="part-act">
        <button type="button" class="p-btn p-play" title="播放这个分P（加入队列并播放）">${ICON_PLAY}</button>
        <button type="button" class="p-btn p-add" title="把这个分P加入播放列表">${ICON_ADD}</button>
        <button type="button" class="p-btn p-next" title="下一首播放（插入播放队列）">${ICON_PLAY_NEXT}</button>
        <button type="button" class="p-btn p-dl" title="下载这个分P">${ICON_DL}</button>
      </div>
    </div>`;
  }).join('');
  const more = shown < parts.length
    ? `<button type="button" class="part-more">加载更多分P（已显示 ${shown} / ${parts.length}，剩余 ${parts.length - shown}）</button>` : '';
  panel.innerHTML = `<div class="parts-panel">
    <div class="parts-head"><span class="parts-title">分P列表 · 共 ${cache.total} P · 布局：${PARTS_LAYOUT_NAMES[partsLayout]}</span><span class="parts-layout">${layoutBtns}</span></div>
    <div class="parts-items layout-${partsLayout}">${cards}${more}</div>
  </div>`;
  panel.querySelectorAll('.parts-layout-btn').forEach(b => { b.onclick = () => setPartsLayout(b.dataset.layout); });
  const items = panel.querySelector('.parts-items');
  if (items) items.onclick = (e) => {
    if (e.target.closest('.part-more')) {
      cache.shown = Math.min(parts.length, shown + PARTS_CHUNK);
      renderPartsPanel(videoToken);
      return;
    }
    const card = e.target.closest('.part-card'); if (!card) return;
    const ptoken = card.dataset.trackId;
    const track = catalog.get(ptoken); if (!track) return;
    const btn = e.target.closest('.p-btn');
    if (btn) {
      e.stopPropagation();
      if (btn.classList.contains('p-play')) playSingle(ptoken);
      else if (btn.classList.contains('p-add')) { if (typeof openPlaylistPicker === 'function') openPlaylistPicker(track); }
      else if (btn.classList.contains('p-next')) playNextInsert(ptoken);
      else if (btn.classList.contains('p-dl')) startDownload(track, btn);
      return;
    }
    playSingle(ptoken);
  };
  if (items && partsLayout === 'h') {
    // 横向滑动：滚轮直接横滚（触控板原生横向手势照常）；空白处可按住拖动
    items.addEventListener('wheel', (e) => {
      if (items.scrollWidth <= items.clientWidth) return;
      if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { e.preventDefault(); items.scrollLeft += e.deltaY; }
    }, { passive: false });
    let down = false, dragged = false, startX = 0, startLeft = 0;
    items.addEventListener('pointerdown', (e) => {
      if (e.pointerType !== 'mouse' || e.button !== 0 || e.target.closest('button')) return;
      down = true; dragged = false; startX = e.clientX; startLeft = items.scrollLeft;
      try { items.setPointerCapture(e.pointerId); } catch { /* ignore */ }
    });
    items.addEventListener('pointermove', (e) => {
      if (!down) return;
      const dx = e.clientX - startX;
      if (Math.abs(dx) > 6) { dragged = true; items.classList.add('dragging'); items.scrollLeft = startLeft - dx; }
    });
    const endDrag = () => { down = false; items.classList.remove('dragging'); setTimeout(() => { dragged = false; }, 0); };
    items.addEventListener('pointerup', endDrag);
    items.addEventListener('pointercancel', endDrag);
    items.addEventListener('click', (e) => { if (dragged) { e.stopPropagation(); e.preventDefault(); } }, true);
  }
}

function playPartsVideo(videoToken, startToken) {
  const cache = partsCache.get(videoToken);
  if (!cache || !cache.parts || !cache.parts.length) { toast('分P列表尚未加载'); return; }
  const ids = [];
  for (const p of cache.parts) {
    let tr = catalog.get(p.token);
    if (!tr) {
      tr = fromRemote(p);
      tr.partNo = p.part_no || 0; tr.partTitle = p.part_title || ''; tr.rootTitle = p.root_title || cache.title || '';
      catalog.set(tr.id, tr);
    }
    ids.push(p.token);
  }
  queue = ids.slice();
  history = [];
  renderQueue();
  play(ids.includes(startToken) ? startToken : ids[0]);
}
