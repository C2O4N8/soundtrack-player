'use strict';

// A fixed height and gap keep the scrollbar proportional to the complete result set.
// The only variable-height item is an optional expanded parts panel.
const ROW_STRIDE = 62;
const resultList = $('#results'), resultWrap = $('.results-wrap');
const lowMemory = store.get('lowMemory', navigator.deviceMemory <= 2);
let visibleTokens = [], lastFilterKey = null, filterSet = null;
const lookup = new Set();
let renderFrame = 0;
let firstRow = 0, endRow = 0;

function setPlaceholder(title, text) {
  $('#placeholder').hidden = false;
  $('#placeholder').querySelector('h2').textContent = title;
  $('#placeholder').querySelector('p').textContent = text;
}
function cachePayload(keyword, p) {
  if (!keyword) return;
  let bySource = searchCache.get(keyword);
  if (!bySource) { bySource = new Map(); searchCache.set(keyword, bySource); }
  bySource.set(p.source_id || p.source || '', true);
}
function visibleResultIds() { return visibleTokens.slice(); }
function filterKey(set) { return Array.from(set).sort().join('|'); }
function computeVisibleTokens(active) {
  active = active || activeSourceSet();
  const out = [];
  for (let i = 0; i < results.length; i++) { const id = results[i], t = catalog.get(id); if (t && active.has(t.sourceId || '')) out.push(id); }
  return out;
}
function scheduleResultRender() {
  if (!renderFrame) renderFrame = requestAnimationFrame(renderMoreRows);
}
resultWrap.addEventListener('scroll', scheduleResultRender, {passive: true});
new ResizeObserver(scheduleResultRender).observe(resultWrap);

function resetResultWindow() {
  visibleTokens = [];
  lookup.clear();
  lastFilterKey = filterSet = null;
  resetRows();
}
function resetRows() {
  cancelAnimationFrame(renderFrame);
  renderFrame = firstRow = endRow = 0;
  resultList.replaceChildren();
  resultList.style.paddingTop = resultList.style.paddingBottom = '';
  resultWrap.scrollTop = 0;
}

function trimCatalogForNewSearch() {
  const keep = new Set(queue); if (currentId) keep.add(currentId);
  for (const [id, t] of catalog) if (t && t.kind === 'remote' && !keep.has(id)) catalog.delete(id);
}
function emitRows(from, to, before) {
  if (to <= from) return;
  const frag = document.createDocumentFragment();
  for (let i = from; i < to; i++) {
    const t = catalog.get(visibleTokens[i]);
    if (!t) continue;
    const row = createRow(t);
    row.dataset.windowIndex = i;
    if (t.partsTotal > 1) refreshPartsToggle(t.id, row);
    frag.appendChild(row);
  }
  resultList.insertBefore(frag, before ? resultList.firstChild : null);
}

function createRow(t) {
  const li = document.createElement('li');
  li.className = 'row' + (t.id === currentId ? ' playing' : '');
  li.dataset.trackId = t.id;
  li.dataset.sourceId = t.sourceId || '';
  const cover = t.cover
    ? `<img src="${esc(t.cover)}" loading="lazy" decoding="async" onerror="this.style.display='none';this.nextElementSibling.style.display='grid'"><span class="ph" style="display:none">♪</span>`
    : `<span class="ph">♪</span>`;
  const mark = localKeys.has(libKey(t)) ? '<span class="dl-mark">已下载</span>' : '';
  const z = (typeof describeRowSize === 'function') ? describeRowSize(t) : { text: t.file_size || '—', cls: t.lossless ? 'lossless' : '', title: '' };
  li.innerHTML = `
    <div class="r-cover">
      ${cover}
      <span class="eq"><i></i><i></i><i></i></span>
    </div>
    <div class="r-title">
      <div class="name"><span class="t">${esc(t.song_name)}</span><span class="dl-slot">${mark}</span></div>
      <div class="artist">${esc(t.singers)}</div>
    </div>
    <div class="r-album">${esc(t.album) || '—'}</div>
    <div class="r-dur">${esc(t.duration) || '—'}</div>
    <div class="r-size ${z.cls}" title="${esc(z.title || '')}">${esc(z.text)}</div>
    <div class="r-src"><span class="tag">${esc(t.source)}</span></div>
    <div class="r-act">
      <button type="button" class="a-play" title="播放（只把这一首加入队列）">${ICON_PLAY}</button>
      <button type="button" class="a-add" title="加入播放列表">${ICON_ADD}</button>
      <button type="button" class="a-next" title="下一首播放（插入播放队列，不保存到播放列表）">${ICON_PLAY_NEXT}</button>
      <button type="button" class="a-dl" title="下载">${ICON_DL}</button>
      <button type="button" class="compact-only track-more" aria-label="更多操作" aria-haspopup="dialog">${ICON_MORE}</button>
    </div>`;
  return li;
}
function renderMoreRows() {
  renderFrame = 0;
  const total = visibleTokens.length;
  if (!total) return;
  const wrap = resultWrap, list = resultList;
  let offset = Math.max(0, wrap.scrollTop - list.offsetTop);
  const panel = list.querySelector('.parts-row');
  const parent = panel ? Number(panel.previousElementSibling.dataset.windowIndex) : -1;
  const extra = panel ? panel.offsetHeight + 2 : 0;
  if (panel) {
    const edge = (parent + 1) * ROW_STRIDE;
    if (offset > edge) offset = Math.max(edge - 1, offset - extra);
  }
  const top = Math.floor(offset / ROW_STRIDE);
  const screen = Math.ceil(wrap.clientHeight / ROW_STRIDE) + 1;
  const buffer = lowMemory ? 6 : 14;
  const size = screen + buffer * 2;
  const start = clamp(top - buffer, 0, Math.max(0, total - size));
  const end = Math.min(total, start + size);
  if (firstRow !== start || endRow !== end) {
    const oldTop = wrap.scrollTop;
    // Preserve intersecting nodes, focus and loaded covers when scrolling a few rows.
    if (panel && (parent < start || parent >= end)) panel.remove();
    if (start >= endRow || end <= firstRow) {
      list.replaceChildren();
      emitRows(start, end, false);
    } else {
      for (let i = firstRow; i < start; i++) list.firstElementChild.remove();
      for (let i = end; i < endRow; i++) list.lastElementChild.remove();
      emitRows(start, firstRow, true);
      emitRows(endRow, end, false);
    }
    firstRow = start;
    endRow = end;
    list.style.paddingTop = start * ROW_STRIDE + 'px';
    list.style.paddingBottom = (total - end) * ROW_STRIDE + 'px';
    if (panel && parent < start) wrap.scrollTop = oldTop - extra;
  } else {
    list.style.paddingBottom = (total - end) * ROW_STRIDE + 'px';
  }
}

function rebuildResultList() {
  resetRows();
  scheduleResultRender();
}

function addResultToken(p) {
  if (!p || p.token === undefined || p.token === null) return;
  cachePayload(currentKeyword, p);
  if (lookup.has(p.token)) return;
  const t = fromRemote(p);
  catalog.set(t.id, t); results.push(t.id); lookup.add(t.id);
  if (lastFilterKey === null || !filterSet) { filterSet = activeSourceSet(); lastFilterKey = filterKey(filterSet); }
  if (filterSet.has(t.sourceId || '')) visibleTokens.push(t.id);
  scheduleResultRender();
}
function applyResultFilter() {
  if (!currentKeyword) return;
  const active = activeSourceSet(), key = filterKey(active);
  if (key !== lastFilterKey || !filterSet) {
    lastFilterKey = key; filterSet = active;
    visibleTokens = computeVisibleTokens(active);
    rebuildResultList();
    const wrap = document.querySelector('.results-wrap'); if (wrap) wrap.scrollTop = 0;
  }
  const visible = visibleTokens.length, total = results.length;
  if (searchActive) {
    if (total > 0) {
      $('#resultsSummary').textContent = visible > 0 ? `已找到 ${visible} 首…` : `已缓存 ${total} 首（筛选隐藏）…`;
      $('#resultsDot').classList.add('busy');
    }
    return;
  }
  if (total === 0) return;
  if (visible === 0) {
    $('#resultsBar').hidden = true; $('#resultsHead').hidden = true;
    setPlaceholder('当前筛选下没有结果', `已有 ${total} 首缓存结果，但都不在当前点亮的音乐源里。重新选中音源即可显示。`);
  } else {
    $('#resultsBar').hidden = false; $('#resultsHead').hidden = false; $('#placeholder').hidden = true;
  }
  updateResultsSummary(visible, false);
  if (total > visible && visible > 0) $('#resultsSummary').textContent = `显示 ${visible} / 共缓存 ${total} 首`;
  setStatus(false, total > visible ? `显示 ${visible} / ${total} 首（音源筛选）` : `共 ${visible} 首`);
}
function onChipFilterChanged(chip) {
  if (!currentKeyword) return;
  applyResultFilter();
  if (chip && chip.classList.contains('on') && results.length > 0) {
    const hasCached = searchCache.get(currentKeyword) && searchCache.get(currentKeyword).has(chip.dataset.id);
    if (!hasCached) { const label = chip.textContent.trim(); toast(`「${label}」没有参与「${currentKeyword}」的本次搜索，重新搜索可把它加入结果`, 3200); }
  }
}
/* 整个结果列表共用一个委托监听 */
(function bindResultDelegation() {
  const list = $('#results'); if (!list) return;
  list.addEventListener('click', (e) => {
    const btn = e.target.closest('.a-play,.a-add,.a-next,.a-dl,.track-more');
    if (!btn) {
      if (!compactLayout.matches || e.target.closest('button,a')) return;
      const row = e.target.closest('.row[data-track-id]');
      if (row) playSingle(row.dataset.trackId);
      return;
    }
    const row = btn.closest('.row[data-track-id]'); if (!row) return;
    const id = row.dataset.trackId, t = catalog.get(id); if (!t) return;
    e.stopPropagation();
    if (btn.classList.contains('a-play')) playSingle(id);
    else if (btn.classList.contains('a-add')) { if (typeof openPlaylistPicker === 'function') openPlaylistPicker(t); }
    else if (btn.classList.contains('a-next')) playNextInsert(id);
    else if (btn.classList.contains('a-dl')) { if (typeof startDownload === 'function') startDownload(t, btn); }
    else if (btn.classList.contains('track-more')) showMobileMenu(t.song_name, [t.singers,t.source,t.duration,t.file_size].filter(Boolean).join(' · '), [
      {label:'播放', run:() => playSingle(id)},
      {label:'添加到播放队列', run:() => enqueue(id)},
      {label:'下一首播放', run:() => playNextInsert(id)},
      {label:'下载', run:() => startDownload(t, row.querySelector('.a-dl'))},
    ]);
  });
  list.addEventListener('dblclick', (e) => {
    if (compactLayout.matches || e.target.closest('button')) return;
    const row = e.target.closest('.row[data-track-id]'); if (!row) return;
    playSingle(row.dataset.trackId);
  });
})();

