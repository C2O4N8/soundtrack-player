'use strict';

/* ================================================================== */
/* refs + small utils                                                  */
/* ================================================================== */
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const audio = $('#audio');
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

const store = {
  get(k, d) { try { const v = localStorage.getItem('sp.' + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('sp.' + k, JSON.stringify(v)); } catch { /* ignore */ } },
};

let toastTimer = null;
function toast(msg, ms = 2600) {
  const el = $('#toast'); el.textContent = msg; el.classList.add('show');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove('show'), ms);
}

/* ================================================================== */
/* icons + playback modes                                              */
/* ================================================================== */
const SVG = (inner, w = 16) => `<svg viewBox="0 0 24 24" width="${w}" height="${w}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${inner}</svg>`;
const ICON_PLAY = `<svg viewBox="0 0 24 24" width="16" height="16"><path d="M8 5v14l11-7z" fill="currentColor"/></svg>`;
const ICON_DL = SVG('<path d="M12 3v10m0 0l-4-4m4 4l4-4M5 19h14"/>');
const ICON_ADD = SVG('<path d="M12 5v14M5 12h14"/>');
const ICON_MORE = SVG('<path d="M5 12h.1M12 12h.1M19 12h.1" stroke-width="3.5"/>', 20);
const compactLayout = matchMedia('(max-width:670px)');
const ICON_PLAY_NEXT = SVG('<path d="M3 6h11M3 12h7M3 18h7"/><path d="M17 8v8l5-4z" fill="currentColor" stroke="none"/><path d="M22 7v10"/>');
const ICON_TRASH = SVG('<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>');
const ICON_VOL = SVG('<path d="M11 5L6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18.5 5.5a9 9 0 0 1 0 13"/>', 18);
const ICON_MUTED = SVG('<path d="M11 5L6 9H2v6h4l5 4V5z"/><path d="M22 9l-6 6M16 9l6 6"/>', 18);

const REPEAT_PATH = '<path d="M17 2l4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="M7 22l-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/>';
const MODE_META = {
  order: { label: '顺序播放', icon: SVG('<path d="M4 7h16"/><path d="M4 12h11"/><path d="M4 17h8"/><path d="M17 13l4 4-4 4"/>', 18) },
  list: { label: '列表循环', icon: SVG(REPEAT_PATH, 18) },
  one: { label: '单曲循环', icon: SVG(REPEAT_PATH + '<text x="12" y="15.6" text-anchor="middle" font-size="8.5" font-weight="700" fill="currentColor" stroke="none" font-family="Inter,sans-serif">1</text>', 18) },
  shuffle: { label: '随机播放', icon: SVG('<path d="M16 3h5v5"/><path d="M4 20L21 3"/><path d="M21 16v5h-5"/><path d="M15 15l6 6"/><path d="M4 4l5 5"/>', 18) },
};
const MODE_CYCLE = ['list', 'one', 'shuffle', 'order'];

/* ================================================================== */
/* global state                                                        */
/* ================================================================== */
const catalog = new Map();   // id -> track object (remote token / local:<id> / pl:<pid>:<iid>)
let results = [];            // ids shown in the current search result list
let queue = [];              // ids in playback order
let currentId = null;
let history = [];            // previous ids, used by shuffle "previous"
let mode = store.get('mode', 'list');
if (!MODE_META[mode]) mode = 'list';
let localItems = [];         // ids of downloaded local files (newest first)
let localKeys = new Map();   // "title|artist" -> local id, for downloaded badges / matching
let sources = [];
let allSources = [];         // all 52 source descriptors from /api/sources
let appSettings = null;      // {enabledSources, search:{timeout,perSource,biliLimit}, autoUpdate}
let appDefaults = null;
let searchES = null;
let currentSearchId = null;
let searchActive = false;
let currentKeyword = '';
const searchCache = new Map(); // keyword -> Map(sourceId -> true)

function libKey(t) { return (t.song_name || '').trim().toLowerCase() + '|' + (t.singers || '').trim().toLowerCase(); }

/* ================================================================== */
/* sources / chips (only enabled sources are rendered)                 */
/* ================================================================== */
function renderChips() {
  const wrap = $('#chips'); wrap.innerHTML = '';
  const enabled = appSettings && Array.isArray(appSettings.enabledSources) ? appSettings.enabledSources : null;
  if (enabled && enabled.length) {
    sources = enabled.map(id => allSources.find(s => s.id === id)).filter(Boolean);
  } else {
    sources = (allSources || []).filter(s => s.enabled);
  }
  const savedFilter = store.get('activeSources', null);
  const savedSet = Array.isArray(savedFilter) ? new Set(savedFilter) : null;
  let anyOn = false;
  sources.forEach(src => {
    const chip = document.createElement('button');
    chip.type = 'button';
    const on = savedSet ? savedSet.has(src.id) : true;
    chip.className = 'chip' + (on ? ' on' : '');
    if (on) anyOn = true;
    chip.dataset.id = src.id;
    chip.title = src.id + (src.index_mode ? ' · 索引模式（只搜元数据，点播时才解析音频）' : ' · 原版搜索（搜索时即解析音频）') + '；点击可立即筛选已有结果（不重新搜索），并影响下一次搜索；永久启用/停用在设置里';
    chip.innerHTML = `<span class="dot"></span>${esc(src.label)}`;
    chip.onclick = () => {
      chip.classList.toggle('on');
      if (!document.querySelector('.chip.on')) {
        chip.classList.add('on');
        toast('至少保留一个音源');
        return;
      }
      syncSourceButtons();
      saveSourceFilter();
      onChipFilterChanged(chip);
    };
    wrap.appendChild(chip);
  });
  if (sources.length && !anyOn) {
    wrap.querySelectorAll('.chip').forEach(c => c.classList.add('on'));
    saveSourceFilter();
  }
  syncSourceButtons();
}

function syncSourceButtons() {
  const all = $$('.chip');
  $('#allSourcesBtn').hidden = all.length < 2;
  for (const chip of all) chip.setAttribute('aria-pressed', String(chip.classList.contains('on')));
  $('#allSourcesBtn').setAttribute('aria-pressed', String(all.length > 0 && all.every(c => c.classList.contains('on'))));
}
$('#allSourcesBtn').onclick = () => {
  for (const chip of $$('.chip')) chip.classList.add('on');
  syncSourceButtons();
  saveSourceFilter();
  onChipFilterChanged();
};
function activeSources() { return $$('.chip.on').map(c => c.dataset.id); }
function saveSourceFilter() { try { store.set('activeSources', activeSources()); } catch { /* ignore */ } }

/* ================================================================== */
/* search (real-time SSE stream, cancellable)                          */
/* ================================================================== */
$('#searchForm').addEventListener('submit', (e) => { e.preventDefault(); runSearch(); });

function updateResultsSummary(n, busy) {
  $('#resultsSummary').textContent = busy ? `已找到 ${n} 首…` : `共 ${n} 首`;
  $('#resultsDot').classList.toggle('busy', !!busy);
}

function activeSourceSet() { return new Set($$('.chip.on').map(c => c.dataset.id)); }

function cancelCurrentSearch() {
  const es = searchES; searchES = null;
  if (es) { try { es.close(); } catch { /* ignore */ } }
  const sid = currentSearchId; currentSearchId = null;
  if (sid) {
    fetch('/api/search/cancel', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: sid }),
    }).catch(() => {});
  }
}

function stopSearch() {
  if (!searchES) return;
  cancelCurrentSearch();
  searchActive = false;
  $('#searchBtn').disabled = false;
  $('#stopSearchBtn').hidden = true;
  applyResultFilter();
  const count = visibleTokens.length, total = results.length;
  if (count === 0 && total === 0) {
    $('#resultsBar').hidden = true;
    $('#resultsHead').hidden = true;
    setPlaceholder('已停止搜索', '没有保留的结果。可以换个关键词，或在右上角的设置里调整音乐源和等待时长。');
    updateResultsSummary(0, false);
    $('#resultsSummary').textContent = '已停止 · 0 首';
    setStatus(false, '已停止');
  } else {
    $('#resultsSummary').textContent = `已停止 · ${total > count ? `显示 ${count} / ` : ''}${count} 首`;
    setStatus(false, `已停止 · ${count} 首${total > count ? `（共缓存 ${total} 首）` : ''}`);
  }
  toast(`已停止搜索${count ? '，保留已找到的 ' + count + ' 首' : ''}`);
}
$('#stopSearchBtn').onclick = stopSearch;

function runSearch() {
  const q = $('#searchInput').value.trim();
  if (!q) { $('#searchInput').focus(); return; }
  if (!activeSources().length) { toast('音源尚未加载，请稍后再试'); return; }
  cancelCurrentSearch();
  trimCatalogForNewSearch();
  if (typeof clearPartsCache === 'function') clearPartsCache();
  searchCache.clear();
  resetResultWindow();
  currentKeyword = q;
  searchCache.set(q, new Map());
  results = [];
  $('#placeholder').hidden = true;
  $('#resultsBar').hidden = false;
  $('#resultsHead').hidden = false;
  $('#resultsKeyword').textContent = `“${q}”`;
  $('#searchBtn').disabled = true;
  $('#stopSearchBtn').hidden = false;
  searchActive = true;
  updateResultsSummary(0, true);
  setStatus(true, '搜索中…');

  const srcs = activeSources();
  const sid = 's' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
  currentSearchId = sid;
  const sc = (appSettings && appSettings.search) || {};
  const params = new URLSearchParams({ q, sources: srcs.join(','), sid });
  params.set('timeout', sc.timeout ?? 50);
  params.set('limit', sc.perSource ?? 50);
  const es = new EventSource('/api/search?' + params.toString());
  searchES = es;

  let finished = false, progressFrame = 0;
  es.addEventListener('result', (ev) => {
    if (searchES !== es) return;
    const p = JSON.parse(ev.data);
    addResultToken(p);
    if (progressFrame) return;
    progressFrame = requestAnimationFrame(() => {
      progressFrame = 0;
      if (searchES !== es) return;
      const visible = visibleTokens.length, total = results.length;
      $('#resultsSummary').textContent = total > visible ? `已找到 ${visible} / 共 ${total} 首…` : `已找到 ${visible} 首…`;
    });
  });
  es.addEventListener('source_done', () => {});
  es.addEventListener('source_error', () => {});
  es.addEventListener('done', () => {
    if (searchES !== es) return;
    finished = true;
    searchES = null; searchActive = false; currentSearchId = null;
    es.close();
    $('#searchBtn').disabled = false;
    $('#stopSearchBtn').hidden = true;
    const visible = visibleTokens.length;
    applyResultFilter();
    if (results.length === 0) {
      $('#resultsBar').hidden = true;
      $('#resultsHead').hidden = true;
      setPlaceholder('没有找到结果', '换个关键词，或在设置里启用更多音源、延长等待时间。');
      updateResultsSummary(0, false);
      setStatus(false, '');
    } else if (visible === 0) {
      updateResultsSummary(0, false);
      $('#resultsSummary').textContent = `已缓存 ${results.length} 首（已被筛选隐藏）`;
    }
  });
  es.onerror = () => {
    if (finished || searchES !== es) return;
    es.close(); searchES = null; searchActive = false; currentSearchId = null;
    $('#searchBtn').disabled = false;
    $('#stopSearchBtn').hidden = true;
    applyResultFilter();
    const visible = visibleTokens.length;
    updateResultsSummary(visible, false);
    setStatus(false, visible ? `共 ${visible} 首` : '');
    if (results.length === 0) toast('搜索连接中断，请重试');
  };
}

function setStatus(busy, text) {
  const el = $('#searchStatus');
  el.innerHTML = (busy ? '<span class="spin"></span>' : '') + esc(text || '');
}

/* ================================================================== */
/* track model                                                         */
/* ================================================================== */
function fromRemote(p) {
  return {
    id: p.token, token: p.token, kind: 'remote',
    resolveState: p.resolve_state || 'resolved', resolveError: '',
    partNo: p.part_no || 0, partTitle: p.part_title || '', rootTitle: p.root_title || '',
    partsTotal: p.parts_total || 0,
    sourceId: p.source_id || (allSources.find(s => s.short === p.source) || {}).id || p.source || '',
    song_name: p.song_name || '未知曲目', singers: p.singers || '未知艺人',
    album: p.album || '', ext: (p.ext || '').toLowerCase(), file_size: p.file_size || '', duration: p.duration || '',
    cover_url: p.cover_url || '', source: p.source || '', source_label: p.source_label || p.source || '',
    lossless: !!p.lossless,
    stream: `/api/stream/${encodeURIComponent(p.token)}`,
    cover: p.cover_url ? `/api/cover/${encodeURIComponent(p.token)}` : '',
    lyricUrl: `/api/lyric/${encodeURIComponent(p.token)}`,
  };
}
function fromLocal(it) {
  return {
    id: 'local:' + it.id, localId: it.id, token: null, kind: 'local',
    song_name: it.song_name || it.file_name || '未知曲目', singers: it.singers || '本地文件',
    album: it.album || '', ext: (it.ext || '').toLowerCase(), file_size: it.file_size || '', duration: it.duration || '',
    cover_url: '', source: it.source || '本地', source_label: it.source_label || '本地', lossless: !!it.lossless,
    stream: `/api/local/${encodeURIComponent(it.id)}`, cover: '',
    lyricUrl: `/api/library/${encodeURIComponent(it.id)}/lyric`,
  };
}

/* ================================================================== */
/* search result rows                                                  */
/* ================================================================== */
function refreshLibMarks() {
  $$('#results .row').forEach(row => {
    const t = catalog.get(row.dataset.trackId); if (!t) return;
    const slot = row.querySelector('.dl-slot'); if (!slot) return;
    const downloaded = localKeys.has(libKey(t));
    if (!!slot.firstElementChild === downloaded) return;
    slot.innerHTML = downloaded ? '<span class="dl-mark">已下载</span>' : '';
  });
}

function syncPlayingRows() {
  for (const el of $$('[data-track-id].playing')) {
    if (el.dataset.trackId !== currentId) el.classList.remove('playing');
  }
  if (currentId) {
    for (const el of document.querySelectorAll('[data-track-id="' + CSS.escape(currentId) + '"]')) el.classList.add('playing');
  }
}
