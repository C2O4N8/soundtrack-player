'use strict';

/* ================================================================== */
/* lyrics                                                              */
/* ================================================================== */
let lyricLines = [];
let lyricActive = -1;
let lyricRequest = null;
let lyricTrack = null;
$('#lyricsScroll').onclick = e => {
  const row = e.target.closest('.lr');
  if (row && Number.isFinite(audio.duration)) audio.currentTime = lyricLines[row.dataset.i].t;
};

async function loadLyrics(t) {
  if (lyricRequest) lyricRequest.abort();
  lyricRequest = null;
  lyricTrack = null;
  lyricLines = []; lyricActive = -1;
  if (!$('#lyricsPanel').classList.contains('open')) {
    $('#lyricsScroll').replaceChildren();
    return;
  }
  lyricTrack = t;
  const request = lyricRequest = new AbortController();
  const scroll = $('#lyricsScroll');
  if (!t.lyricUrl) { lyricRequest = null; scroll.innerHTML = '<div class="empty">暂无歌词</div>'; return; }
  scroll.innerHTML = '<div class="empty">加载歌词…</div>';
  try {
    const { lyric } = await fetch(t.lyricUrl, {signal:request.signal}).then(r => r.json());
    if (request.signal.aborted || currentId !== t.id) return;
    lyricLines = parseLRC(lyric);
    if (!lyricLines.length) { scroll.innerHTML = '<div class="empty">暂无歌词</div>'; return; }
    const rows = document.createDocumentFragment();
    lyricLines.forEach((l, i) => {
      const d = document.createElement('div');
      d.className = 'lr'; d.dataset.i = i; d.textContent = l.text;
      rows.appendChild(d);
    });
    scroll.replaceChildren(rows);
    if (currentId === t.id && audio.currentTime) syncLyric(audio.currentTime);
  } catch {
    if (!request.signal.aborted && currentId === t.id) scroll.innerHTML = '<div class="empty">暂无歌词</div>';
  } finally {
    if (lyricRequest === request) lyricRequest = null;
  }
}
function parseLRC(text) {
  if (!text) return [];
  const out = [];
  for (const line of String(text).split('\n')) {
    const times = [...line.matchAll(/\[(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?\]/g)];
    const content = line.replace(/\[[^\]]*\]/g, '').trim();
    if (!content) continue;
    for (const m of times) {
      const t = (+m[1]) * 60 + (+m[2]) + (m[3] ? +('0.' + m[3]) : 0);
      out.push({ t, text: content });
    }
  }
  return out.sort((a, b) => a.t - b.t);
}
function syncLyric(c) {
  if (!lyricLines.length || !$('#lyricsPanel').classList.contains('open')) return;
  let lo = 0, hi = lyricLines.length;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (lyricLines[mid].t <= c + .2) lo = mid + 1;
    else hi = mid;
  }
  const idx = lo - 1;
  if (idx === lyricActive) return;
  const scroll = $('#lyricsScroll');
  scroll.children[lyricActive]?.classList.remove('active');
  lyricActive = idx;
  const el = scroll.children[idx];
  if (el) {
    el.classList.add('active');
    const top = el.offsetTop - scroll.clientHeight / 2 + el.clientHeight / 2;
    scroll.scrollTo({ top, behavior: reduceMotion.matches ? 'instant' : 'smooth' });
  }
}
$('#lyricsToggle').onclick = () => {
  const p = $('#lyricsPanel');
  p.classList.toggle('open');
  const on = p.classList.contains('open');
  $('#lyricsToggle').classList.toggle('on', on);
  if (on) {
    closeDrawer();
    const track = catalog.get(currentId);
    if (track && (lyricTrack !== track || (!lyricLines.length && !lyricRequest))) loadLyrics(track);
    else if (track) syncLyric(audio.currentTime);
    else $('#lyricsScroll').textContent = '播放后查看歌词';
  }
};
$('#lyricsClose').onclick = () => { $('#lyricsPanel').classList.remove('open'); $('#lyricsToggle').classList.remove('on'); };

/* ================================================================== */
/* side drawer: queue / downloaded library / tasks                     */
/* ================================================================== */
let activeTab = 'queue';
const drawer = $('#sideDrawer');

function updateBadge(sel, n) {
  const el = $(sel); if (!el) return;
  el.textContent = n > 99 ? '99+' : String(n);
  el.classList.toggle('show', n > 0);
}
function syncToolButtons() {
  const open = drawer.classList.contains('open');
  $('#homeBtn').classList.toggle('active', !open);
  drawer.inert = !open;
  $$('.tool-btn').forEach(b => b.classList.toggle('active', drawer.classList.contains('open') && b.dataset.open === activeTab));
}
// Large drawer lists share a fixed-height window. Keep the full model for playback.
const drawerWindows = new Map();
function paintDrawerWindow(list, force = false) {
  const view = drawerWindows.get(list);
  if (!view || !drawer.classList.contains('open') || view.tab !== activeTab) return;
  const {pane, items, markup} = view;
  const stride = 68; // 66px row + 2px gap
  const first = Math.max(0, Math.floor((pane.scrollTop - list.offsetTop) / stride));
  const count = Math.ceil(pane.clientHeight / stride) + 20;
  const start = Math.max(0, Math.min(first - 10, items.length - count));
  const end = Math.min(start + count, items.length);
  if (!force && view.end === items.length && view.start === 0 && count >= items.length) return;
  if (!force && first >= view.start + 4 && first + count - 16 <= view.end) return;
  if (!force && view.start === start && view.end === end) return;
  view.start = start;
  view.end = end;
  list.style.paddingTop = start * stride + 'px';
  list.style.paddingBottom = (items.length - end) * stride + 'px';
  let html = '';
  for (let i = start; i < end; i++) html += markup(items[i], i);
  list.innerHTML = html;
}
function renderDrawerRows(list, items, markup) {
  const pane = list.closest('.side-pane');
  drawerWindows.set(list, {pane, items, markup, tab: activeTab});
  paintDrawerWindow(list, true);
}
function releaseDrawerRows() {
  for (const [list, view] of drawerWindows) {
    if (drawer.classList.contains('open') && activeTab === view.tab && !list.closest('[hidden]')) continue;
    drawerWindows.delete(list);
    list.replaceChildren();
    list.style.paddingTop = list.style.paddingBottom = '';
  }
}
let drawerFrame = 0;
function scheduleDrawerPaint() {
  if (!drawerWindows.size || drawerFrame) return;
  drawerFrame = requestAnimationFrame(() => {
    drawerFrame = 0;
    for (const list of drawerWindows.keys()) paintDrawerWindow(list);
  });
}
drawer.addEventListener('scroll', scheduleDrawerPaint, {capture:true, passive:true});
window.addEventListener('resize', scheduleDrawerPaint);
drawer.addEventListener('transitionend', e => {
  if (e.target === drawer) releaseDrawerRows();
});

function applyTab() {
  $$('.side-tab').forEach(b => b.classList.toggle('active', b.dataset.tab === activeTab));
  $$('.side-pane').forEach(p => { p.hidden = p.dataset.pane !== activeTab; });
  releaseDrawerRows();
  if (activeTab === 'library') { renderLibList(); loadLibrary(); }
  if (activeTab === 'queue') renderQueue();
  if (activeTab === 'tasks') renderTasks();
  if (activeTab === 'playlists' && typeof onPlaylistsTabShown === 'function') onPlaylistsTabShown();
  syncToolButtons();
}
function openDrawer(tab) {
  if (tab) activeTab = tab;
  drawer.classList.add('open');
  $('#lyricsPanel').classList.remove('open');
  $('#lyricsToggle').classList.remove('on');
  applyTab();
}
function closeDrawer() {
  drawer.classList.remove('open');
  syncToolButtons();
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) releaseDrawerRows();
}
function toggleDrawer(tab) {
  if (drawer.classList.contains('open') && activeTab === tab) closeDrawer();
  else openDrawer(tab);
}
$$('.side-tab').forEach(b => { b.onclick = () => { activeTab = b.dataset.tab; applyTab(); }; });
$('#drawerClose').onclick = closeDrawer;
syncToolButtons();
$('#homeBtn').onclick = () => {
  closeDrawer();
  $('#lyricsClose').click();
  $('#searchInput').focus();
};
$('#searchInput').addEventListener('focus', () => {
  if (drawer.classList.contains('open')) closeDrawer();
});
document.addEventListener('pointerdown', e => {
  if (!e.target.closest('.results-wrap,.sourcebar')) return;
  if (drawer.classList.contains('open')) closeDrawer();
});
$$('.tool-btn').forEach(b => { b.onclick = () => toggleDrawer(b.dataset.open); });

/* ================================================================== */
/* downloaded library (server-side, persisted on disk)                 */
/* ================================================================== */
let libraryVersion = 0;
async function loadLibrary() {
  const seq = ++libraryVersion;
  try {
    const res = await fetch('/api/library', { cache: 'no-store' });
    const data = await res.json();
    if (seq !== libraryVersion) return;
    if (!res.ok || !Array.isArray(data.items)) throw new Error('读取曲库失败');
    $('#libDir').title = $('#libDir').textContent = data.dir || '';
    const oldLocal = new Set(localItems);
    const newIds = [];
    localKeys = new Map();
    for (const it of (data.items || [])) {
      const t = fromLocal(it);
      catalog.set(t.id, t);
      newIds.push(t.id);
      oldLocal.delete(t.id);
      localKeys.set(libKey(t), t.id);
    }
    if (oldLocal.size) {
      // Queued playlist rows have their own ids, even when they point at
      // the same local file. Don't keep a dead entry in the queue.
      for (const [id, track] of catalog) {
        if (track.kind === 'playlist' && track.localId && oldLocal.has('local:' + track.localId)) oldLocal.add(id);
      }
      for (const id of oldLocal) catalog.delete(id);
      queue = queue.filter(id => !oldLocal.has(id));
      history = history.filter(id => !oldLocal.has(id));
      if (oldLocal.has(currentId)) stopPlayback();
      else renderQueue();
    }
    localItems = newIds;
    $('#libPlayAllBtn').disabled = $('#libShuffleBtn').disabled = !newIds.length;
    $('#libCount').textContent = localItems.length;
    updateBadge('#libBadge', localItems.length);
    renderLibList();
    refreshLibMarks();
    if (activeTab === 'playlists' && drawer.classList.contains('open')) renderPlaylistsView();
    if (oldLocal.size) await loadPlaylists();
    return true;
  } catch (err) {
    console.warn('loadLibrary failed', err);
  }
}

function renderLibList() {
  if (!drawer.classList.contains('open') || activeTab !== 'library') return;
  const list = $('#libList');
  const ids = folderItems();
  $('#libEmpty').hidden = ids.length > 0;
  $('#libEmpty').textContent = localItems.length ? '这个文件夹里还没有歌曲。用曲目旁的文件夹按钮整理。' : '还没有下载的歌曲。';
  $('#libPlayAllBtn').disabled = $('#libShuffleBtn').disabled = !ids.length;
  renderDrawerRows(list, ids, id => {
    const t = catalog.get(id); if (!t) return '';
    const meta = [t.ext && t.ext.toUpperCase(), t.file_size, t.duration].filter(Boolean).join(' · ');
    return `<li class="q-item lib-item${id === currentId ? ' playing' : ''}" data-track-id="${esc(id)}" title="${esc(t.song_name)}">
      <span class="q-idx">♪</span>
      <span class="q-main">
        <span class="q-row1">
          <span class="q-name">${esc(t.song_name)}</span>
          <span class="lib-act">
            <button type="button" class="lib-btn lib-play" title="播放" aria-label="播放">${ICON_PLAY}</button>
            <button type="button" class="lib-btn lib-add" title="添加至播放列表" aria-label="添加至播放列表" aria-haspopup="dialog">${ICON_ADD}</button>
            <button type="button" class="lib-btn lib-queue" title="添加到播放队列" aria-label="添加到播放队列">${SVG('<path d="M3 5h17M3 11h9M3 17h7M18 11v10M13 16h10"/>')}</button>
            <button type="button" class="lib-btn lib-next" title="下一首播放" aria-label="下一首播放">${ICON_PLAY_NEXT}</button>
            <button type="button" class="lib-btn lib-folder" title="移到虚拟文件夹" aria-label="移到虚拟文件夹">${SVG('<path d="M3 6h7l2 2h9v12H3z"/>')}</button>
            <a class="lib-btn lib-save" href="${t.stream}?download=1" title="另存到浏览器下载目录" aria-label="另存为" download>${ICON_DL}</a>
            <button type="button" class="lib-btn lib-del" title="删除本地文件" aria-label="删除本地文件">${ICON_TRASH}</button>
            <button type="button" class="compact-only track-more" aria-label="更多操作" aria-haspopup="dialog">${ICON_MORE}</button>
          </span>
        </span>
        <span class="q-sub">${esc(t.singers)} · ${esc(t.source_label)}${meta ? ' · ' + esc(meta) : ''}</span>
      </span>
    </li>`;
  });
}

function playLocalFromLibrary(id) {
  playSingle(id);
}

$('#libList').addEventListener('click', async (e) => {
  const li = e.target.closest('.lib-item'); if (!li) return;
  const id = li.dataset.trackId;
  if (e.target.closest('.lib-save')) { e.stopPropagation(); return; }  // let the anchor download
  e.preventDefault();
  if (e.target.closest('.lib-add')) { openPlaylistPicker(catalog.get(id)); return; }
  if (e.target.closest('.lib-queue')) { enqueue(id); return; }
  if (e.target.closest('.lib-next')) { playNextInsert(id); return; }
  if (e.target.closest('.lib-folder')) { moveToFolder(id); return; }
  if (e.target.closest('.track-more')) {
    const t = catalog.get(id);
    if (t) showMobileMenu(t.song_name, [t.singers, t.ext.toUpperCase(), t.file_size, t.duration].filter(Boolean).join(' · '), [
      {label:'播放', run:() => playLocalFromLibrary(id)},
      {label:'添加到播放队列', run:() => enqueue(id)},
      {label:'下一首播放', run:() => playNextInsert(id)},
      {label:'移到文件夹', run:() => moveToFolder(id)},
      {label:'另存为', href:t.stream + '?download=1'},
      {label:'删除本地文件', danger:true, run:() => deleteLocal(id)},
    ]);
    return;
  }
  if (e.target.closest('.lib-del')) { await deleteLocal(id); return; }
  if (!catalog.has(id)) return;
  playLocalFromLibrary(id);
});

async function deleteLocal(id) {
  const t = catalog.get(id); if (!t) return;
  if (!await askAction({title:'删除本地文件？', message:`「${t.song_name}」将从磁盘永久删除。引用该文件的播放列表会显示文件缺失。`, submit:'删除文件', danger:true})) return;
  try {
    const res = await fetch(`/api/library/${encodeURIComponent(t.localId)}`, { method: 'DELETE' }).then(r => r.json());
    if (!res.ok) { toast('删除失败：' + (res.error || '未知错误')); return; }
  } catch { toast('删除失败：请求未完成'); return; }
  const wasCurrent = currentId === id;
  queue = queue.filter(x => x !== id);
  history = history.filter(x => x !== id);
  catalog.delete(id);
  if (wasCurrent) stopPlayback();
  await loadLibrary();
  toast('已删除本地文件');
}

$('#libPlayAllBtn').onclick = () => playFromList('library', null);
$('#libMoreBtn').onclick = () => showMobileMenu('下载位置', $('#libDir').textContent, [
  {label:'刷新已下载', run:() => $('#libRefreshBtn').click()},
  {label:'打开文件夹', run:() => $('#libRevealBtn').click()},
  {label:'更改位置', run:() => $('#libChangeDir').click()},
]);
$('#plMoreBtn').onclick = () => showMobileMenu($('#plDetailName').textContent, '', [
  {label:'重命名', run:() => $('#plRenameBtn').click()},
  {label:'删除播放列表', danger:true, run:() => $('#plDeleteBtn').click()},
]);
$('#libShuffleBtn').onclick = () => playShuffled('library');
$('#libRefreshBtn').onclick = async () => { toast(await loadLibrary() ? '已刷新已下载列表' : '刷新失败，请重试'); };
$('#libRevealBtn').onclick = async () => {
  try { const r = await fetch('/api/library/reveal', { method: 'POST' }).then(x => x.json()); if (!r.ok) toast('打开失败：' + (r.error || '')); }
  catch { toast('打开失败'); }
};

/* ================================================================== */
/* media session (hardware keys / lock-screen metadata)                */
/* ================================================================== */
function markMediaState(state) {
  if (!('mediaSession' in navigator)) return;
  try { navigator.mediaSession.playbackState = state; } catch { /* ignore */ }
}
function updatePositionState() {
  if (!('mediaSession' in navigator) || !navigator.mediaSession.setPositionState) return;
  if (!currentId || !isFinite(audio.duration) || audio.duration <= 0) return;
  try {
    navigator.mediaSession.setPositionState({ duration: audio.duration, playbackRate: audio.playbackRate || 1, position: Math.min(audio.currentTime || 0, audio.duration) });
  } catch { /* ignore */ }
}
function updateMediaSession(t) {
  if (!('mediaSession' in navigator)) return;
  const art = t.cover ? [{ src: location.origin + t.cover, sizes: '512x512' }] : [];
  try {
    navigator.mediaSession.metadata = new window.MediaMetadata({ title: t.song_name, artist: t.singers, album: t.album || '', artwork: art });
  } catch { /* ignore */ }
}
function setupMediaSession() {
  if (!('mediaSession' in navigator)) return;
  const ms = navigator.mediaSession;
  const set = (k, fn) => { try { ms.setActionHandler(k, fn); } catch { /* ignore */ } };
  set('play', () => { if (currentId) { const p = audio.play(); if (p && p.catch) p.catch(() => {}); } else if (queue.length) play(queue[0]); });
  set('pause', () => audio.pause());
  set('previoustrack', () => prevTrack());
  set('nexttrack', () => nextTrack(false));
  set('seekto', (d) => { if (d && d.seekTime != null && isFinite(d.seekTime)) audio.currentTime = d.seekTime; });
  set('seekbackward', (d) => { audio.currentTime = Math.max(0, audio.currentTime - ((d && d.seekOffset) || 10)); });
  set('seekforward', (d) => { audio.currentTime = Math.min(audio.duration || 1e9, audio.currentTime + ((d && d.seekOffset) || 10)); });
}

/* ================================================================== */
/* keyboard shortcuts                                                  */
/* ================================================================== */
document.addEventListener('keydown', (e) => {
  if (document.querySelector('dialog[open], .modal-mask:not([hidden])')) return;
  const el = e.target;
  const tag = el && el.tagName;
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (el && el.isContentEditable)) return;
  if (e.altKey) {
    if (e.code === 'ArrowRight') { e.preventDefault(); nextTrack(false); }
    else if (e.code === 'ArrowLeft') { e.preventDefault(); prevTrack(); }
    return;
  }
  if (e.ctrlKey || e.metaKey) return;
  switch (e.code) {
    case 'Slash': e.preventDefault(); $('#homeBtn').click(); break;
    case 'Space':
      if (tag === 'BUTTON' || tag === 'A') return;
      e.preventDefault(); $('#playBtn').click(); break;
    case 'ArrowRight': e.preventDefault(); seekBy(5); break;
    case 'ArrowLeft': e.preventDefault(); seekBy(-5); break;
    case 'ArrowUp': e.preventDefault(); setVolume(volume + 0.05); break;
    case 'ArrowDown': e.preventDefault(); setVolume(volume - 0.05); break;
    case 'KeyM': toggleMute(); break;
    case 'KeyL': cycleMode(); break;
    case 'Escape':
      closeDrawer();
      $('#lyricsPanel').classList.remove('open');
      $('#lyricsToggle').classList.remove('on');
      break;
  }
});
