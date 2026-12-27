'use strict';

/* ================================================================== */
/* 用户播放列表：新建 / 添加搜索结果 / 按索引播放（本地优先）          */
/* ================================================================== */
let playlists = [];
let currentPlaylistId = null;
let plPickerTrack = null;
const playlistDownloads = new Set();

function plItemKey(it) { return String(it.title || '').trim().toLowerCase() + '|' + String(it.artist || '').trim().toLowerCase(); }
function isPlItemDownloaded(it) { return !!it.downloaded || localKeys.has(plItemKey(it)); }
function findPlaylist(pid) { return playlists.find(p => p.id === pid) || null; }

function updatePlaylistCounts() {
  const n = playlists.length;
  const tab = $('#playlistTabCount'); if (tab) tab.textContent = n;
  if (typeof updateBadge === 'function') updateBadge('#playlistBadge', n);
}

async function loadPlaylists() {
  try {
    const data = await fetch('/api/playlists', { cache: 'no-store' }).then(r => r.json());
    playlists = Array.isArray(data.playlists) ? data.playlists : [];
    if (currentPlaylistId && !findPlaylist(currentPlaylistId)) currentPlaylistId = null;
    updatePlaylistCounts();
    renderPlaylistsView();
    if (!$('#plPicker').hidden) renderPickerList();
  } catch (err) { console.warn('loadPlaylists failed', err); }
}

function renderPlaylistsView() {
  updatePlaylistCounts();
  if (!drawer.classList.contains('open') || activeTab !== 'playlists') return;
  const detail = !!currentPlaylistId;
  $('#plListView').hidden = detail;
  $('#plDetailView').hidden = !detail;
  releaseDrawerRows();
  if (detail) { renderPlaylistDetail(); return; }
  const list = $('#plList');
  $('#plEmpty').hidden = playlists.length > 0;
  list.innerHTML = playlists.map(pl => {
    const total = pl.items.length;
    const down = pl.items.filter(isPlItemDownloaded).length;
    return `<li class="pl-row" data-pid="${esc(pl.id)}" title="点击打开播放列表">
      <span class="q-idx">≡</span>
      <span class="q-main"><span class="q-name">${esc(pl.name)}</span><span class="q-sub">${total} 首 · ${down} 首已下载</span></span>
      <span class="lib-act">
        <button type="button" class="lib-btn pl-row-play" title="按顺序播放整个列表">${ICON_PLAY}</button>
      </span>
    </li>`;
  }).join('');
}

function plTrackFromItem(pl, it) {
  const downloaded = isPlItemDownloaded(it);
  return {
    id: `pl:${pl.id}:${it.id}`, kind: 'playlist', token: null, playlistId: pl.id, itemId: it.id,
    song_name: it.title || '未知曲目', singers: it.artist || '未知艺人', album: it.album || pl.name || '',
    ext: (it.ext || '').toLowerCase(), file_size: it.fileSize || '', duration: it.duration || '',
    cover_url: it.coverUrl || '', source: it.source || '', source_label: `${it.source || '列表'} · ${downloaded ? '本地' : '在线解析'}`,
    lossless: !!it.lossless,
    stream: `/api/playlist/stream/${encodeURIComponent(pl.id)}/${encodeURIComponent(it.id)}`,
    cover: '',
    lyricUrl: `/api/playlist/lyric/${encodeURIComponent(pl.id)}/${encodeURIComponent(it.id)}`,
  };
}

function renderPlaylistDetail() {
  const pl = findPlaylist(currentPlaylistId);
  if (!pl) { currentPlaylistId = null; renderPlaylistsView(); return; }
  $('#plDetailName').textContent = pl.name;
  const list = $('#plItemList');
  const items = pl.items || [];
  $('#plItemEmpty').hidden = items.length > 0;
  renderDrawerRows(list, items, (it, i) => {
    const downloaded = isPlItemDownloaded(it);
    const tid = `pl:${pl.id}:${it.id}`;
    const downloading = playlistDownloads.has(tid);
    const downloadLabel = downloading ? '下载中' : '下载这一首';
    const playing = tid === currentId;
    const sub = [it.artist || '未知艺人', it.source || '', it.ext ? it.ext.toUpperCase() : '', it.fileSize || '', it.duration || ''].filter(Boolean).join(' · ');
    return `<li class="q-item pl-item${playing ? ' playing' : ''}" data-track-id="${esc(tid)}" data-iid="${esc(it.id)}" title="${esc(it.title)}">
      <span class="q-idx">${playing ? '♪' : (i + 1)}</span>
      <span class="q-main"><span class="q-name">${esc(it.title || '未知曲目')}</span><span class="q-sub">${esc(sub)}</span></span>
      <span class="pl-flag ${downloaded ? 'down' : 'online'}" title="${downloaded ? '已下载：播放时直接使用本地文件' : '未下载：播放时在线解析音频流'}">${downloaded ? '已下载' : '在线'}</span>
      <span class="lib-act">
        <button type="button" class="lib-btn pl-item-play" title="播放这一首">${ICON_PLAY}</button>
        ${downloaded ? '' : `<button type="button" class="lib-btn pl-item-download" title="${downloadLabel}" aria-label="${downloadLabel}" aria-busy="${downloading}" ${downloading ? 'disabled' : ''}>${ICON_DL}</button>`}
        <button type="button" class="lib-btn pl-item-remove" title="移出播放列表">✕</button>
      </span>
    </li>`;
  });
}

function playlistCatalogIds(pl) {
  const ids = [];
  for (const it of pl.items) {
    const t = plTrackFromItem(pl, it);
    catalog.set(t.id, t);
    ids.push(t.id);
  }
  return ids;
}

function playPlaylist(pid, startItemId = null) {
  const pl = findPlaylist(pid);
  if (!pl) return;
  if (!pl.items.length) { toast('播放列表是空的'); return; }
  const ids = playlistCatalogIds(pl);
  queue = ids.slice();
  history = [];
  renderQueue();
  const start = startItemId ? ids.find(x => x === `pl:${pid}:${startItemId}`) : ids[0];
  play(start || ids[0]);
}

function shufflePlaylist(pid) {
  const pl = findPlaylist(pid);
  if (!pl) return;
  if (!pl.items.length) { toast('播放列表是空的'); return; }
  setMode('shuffle', true);
  const ids = playlistCatalogIds(pl);
  shuffleArray(ids);
  queue = ids;
  history = [];
  renderQueue();
  play(ids[0]);
  toast(`随机播放 ${ids.length} 首`);
}

async function createPlaylist(name) {
  const clean = String(name || '').trim();
  if (!clean) return null;
  try {
    const res = await fetch('/api/playlists', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: clean }) });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) { toast(data.error || '新建播放列表失败'); return null; }
    await loadPlaylists();
    return data.playlist;
  } catch { toast('新建播放列表失败'); return null; }
}

async function addTrackToPlaylist(pid, track) {
  if (!track || !track.token) { toast('曲目已过期，请重新搜索'); return false; }
  try {
    const res = await fetch(`/api/playlists/${encodeURIComponent(pid)}/items`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token: track.token }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) { toast(data.error || '加入播放列表失败'); return false; }
    const i = playlists.findIndex(p => p.id === pid);
    if (i >= 0 && data.playlist) playlists[i] = data.playlist;
    updatePlaylistCounts(); renderPlaylistsView();
    return true;
  } catch { toast('加入播放列表失败'); return false; }
}

/* ---------------- picker modal ---------------- */
function renderPickerList() {
  const list = $('#plPickList');
  if (!playlists.length) {
    list.innerHTML = '<li class="pl-pick-empty">还没有播放列表，点下方「新建播放列表并加入」。</li>';
    return;
  }
  list.innerHTML = playlists.map(pl => {
    const down = pl.items.filter(isPlItemDownloaded).length;
    return `<li class="pl-pick-row" data-pid="${esc(pl.id)}">
      <span class="pl-pick-name">${esc(pl.name)}</span>
      <span class="pl-pick-count">${pl.items.length} 首 · ${down} 首已下载</span>
    </li>`;
  }).join('');
}

function openPlaylistPicker(track) {
  plPickerTrack = track;
  $('#plPickerTrack').textContent = `即将加入：${track.song_name} · ${track.singers}`;
  renderPickerList();
  $('#plPicker').hidden = false;
}

function closePicker() { $('#plPicker').hidden = true; plPickerTrack = null; }

$('#plPickList').addEventListener('click', async (e) => {
  const row = e.target.closest('.pl-pick-row'); if (!row || !plPickerTrack) return;
  const pid = row.dataset.pid, pl = findPlaylist(pid), track = plPickerTrack;
  if (await addTrackToPlaylist(pid, track)) { toast(`已加入播放列表「${pl ? pl.name : ''}」`); closePicker(); }
});

$('#plPickerNewBtn').onclick = async () => {
  if (!plPickerTrack) { closePicker(); return; }
  const name = window.prompt('新建播放列表名称：', '我的歌单');
  if (!name || !name.trim()) return;
  const pl = await createPlaylist(name);
  if (!pl) return;
  const track = plPickerTrack;
  if (await addTrackToPlaylist(pl.id, track)) { toast(`已新建「${pl.name}」并加入`); closePicker(); }
};

/* ---------------- drawer interactions ---------------- */
$('#plList').addEventListener('click', (e) => {
  const row = e.target.closest('.pl-row'); if (!row) return;
  const pid = row.dataset.pid;
  if (e.target.closest('.pl-row-play')) { playPlaylist(pid); return; }
  currentPlaylistId = pid;
  renderPlaylistsView();
});

$('#plItemList').addEventListener('click', async (e) => {
  const row = e.target.closest('.pl-item'); if (!row) return;
  const pid = currentPlaylistId, iid = row.dataset.iid;
  if (!pid) return;
  e.preventDefault();
  if (e.target.closest('.pl-item-download')) {
    await downloadPlaylistItem(pid, iid);
    return;
  }
  if (e.target.closest('.pl-item-remove')) { await removePlaylistItem(pid, iid); return; }
  playPlaylist(pid, iid);
});

async function downloadPlaylistItem(pid, iid) {
  const pl = findPlaylist(pid);
  const item = pl?.items.find(it => it.id === iid);
  if (!item || isPlItemDownloaded(item)) return;
  const track = plTrackFromItem(pl, item);
  if (playlistDownloads.has(track.id)) { toast('已加入下载任务'); return; }
  // Track the logical row. The virtual list can replace any button during a request.
  playlistDownloads.add(track.id);
  renderPlaylistsView();
  try {
    const res = await fetch(`/api/playlists/${encodeURIComponent(pid)}/items/${encodeURIComponent(iid)}/token`, {method: 'POST'});
    const data = await res.json();
    if (!res.ok || !data.token) {
      if (data.downloaded) await loadPlaylists();
      toast(data.error || '无法恢复歌单曲目，请重新搜索后再试');
      return;
    }
    track.token = data.token;
    await startDownload(track);
  } catch {
    toast('暂时无法下载，请稍后再试');
  } finally {
    playlistDownloads.delete(track.id);
    if (currentPlaylistId === pid) renderPlaylistsView();
  }
}

async function removePlaylistItem(pid, iid) {
  try {
    const res = await fetch(`/api/playlists/${encodeURIComponent(pid)}/items/${encodeURIComponent(iid)}`, { method: 'DELETE' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) { toast(data.error || '移出失败'); return; }
    const tid = `pl:${pid}:${iid}`;
    queue = queue.filter(x => x !== tid);
    history = history.filter(x => x !== tid);
    catalog.delete(tid);
    if (currentId === tid) {
      if (queue.length) play(queue[0], { record: false }); else stopPlayback();
    }
    await loadPlaylists();
    toast('已移出播放列表');
  } catch { toast('移出失败'); }
}

$('#plNewBtn').onclick = async () => {
  const name = window.prompt('新建播放列表名称：', '我的歌单');
  if (!name || !name.trim()) return;
  const pl = await createPlaylist(name);
  if (pl) { currentPlaylistId = pl.id; renderPlaylistsView(); toast(`已新建播放列表「${pl.name}」`); }
};

$('#plBackBtn').onclick = () => { currentPlaylistId = null; renderPlaylistsView(); };
$('#plPlayAllBtn').onclick = () => { if (currentPlaylistId) playPlaylist(currentPlaylistId); };
$('#plShuffleBtn').onclick = () => { if (currentPlaylistId) shufflePlaylist(currentPlaylistId); };

$('#plRenameBtn').onclick = async () => {
  const pl = findPlaylist(currentPlaylistId); if (!pl) return;
  const name = window.prompt('重命名播放列表：', pl.name);
  if (!name || !name.trim() || name.trim() === pl.name) return;
  try {
    const res = await fetch(`/api/playlists/${encodeURIComponent(pl.id)}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: name.trim() }) });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) { toast(data.error || '重命名失败'); return; }
    await loadPlaylists(); toast('已重命名');
  } catch { toast('重命名失败'); }
};

$('#plDeleteBtn').onclick = async () => {
  const pl = findPlaylist(currentPlaylistId); if (!pl) return;
  if (!window.confirm(`删除播放列表「${pl.name}」？\n只删除列表，不会删除已下载的本地文件。`)) return;
  try {
    const res = await fetch(`/api/playlists/${encodeURIComponent(pl.id)}`, { method: 'DELETE' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) { toast(data.error || '删除失败'); return; }
    const prefix = `pl:${pl.id}:`;
    const wasCurrent = currentId && currentId.startsWith(prefix);
    queue = queue.filter(x => !x.startsWith(prefix));
    history = history.filter(x => !x.startsWith(prefix));
    for (const k of [...catalog.keys()]) if (k.startsWith(prefix)) catalog.delete(k);
    currentPlaylistId = null;
    if (wasCurrent) { if (queue.length) play(queue[0], { record: false }); else stopPlayback(); }
    await loadPlaylists();
    renderQueue();
    toast('已删除播放列表');
  } catch { toast('删除失败'); }
};

function onPlaylistsTabShown() { renderPlaylistsView(); loadPlaylists(); }
