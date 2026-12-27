'use strict';

/* ================================================================== */
/* 用户播放列表：新建 / 添加搜索结果 / 按索引播放（本地优先）          */
/* ================================================================== */
let playlists = [];
let currentPlaylistId = null;
let plPickerTrack = null;
let pickerBusy = false;
let playlistVersion = 0;
const playlistDownloads = new Set();

function plItemKey(it) { return String(it.title || '').trim().toLowerCase() + '|' + String(it.artist || '').trim().toLowerCase(); }
function isPlItemDownloaded(it) {
  return it.localOnly ? !!it.downloaded : !!it.downloaded || localKeys.has(plItemKey(it));
}
function missingFile(it) { return it.localOnly && !it.downloaded; }
function containsTrack(pl, track) {
  return pl.items.some(it => it.localOnly && track.localId
    ? it.localId === track.localId : plItemKey(it) === libKey(track));
}
function findPlaylist(pid) { return playlists.find(p => p.id === pid) || null; }

function updatePlaylistCounts() {
  const n = playlists.length;
  const tab = $('#playlistTabCount'); if (tab) tab.textContent = n;
  if (typeof updateBadge === 'function') updateBadge('#playlistBadge', n);
}

async function loadPlaylists() {
  const seq = ++playlistVersion;
  try {
    const res = await fetch('/api/playlists', { cache: 'no-store' });
    const data = await res.json();
    if (seq !== playlistVersion) return;
    if (!res.ok || !Array.isArray(data.playlists)) throw new Error('读取播放列表失败');
    playlists = data.playlists;
    if (currentPlaylistId && !findPlaylist(currentPlaylistId)) currentPlaylistId = null;
    updatePlaylistCounts();
    renderPlaylistsView();
    if (plPickerTrack) renderPickerList();
  } catch (err) {
    if (seq === playlistVersion && plPickerTrack) pickerError('读取播放列表失败，请稍后重试');
    console.warn('loadPlaylists failed', err);
  }
}

function storePlaylist(pl) {
  ++playlistVersion; // Ignore a slower GET started before this successful write.
  const i = playlists.findIndex(p => p.id === pl.id);
  if (i < 0) playlists.push(pl);
  else playlists[i] = pl;
  renderPlaylistsView();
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
      <button type="button" class="pl-grip" aria-label="调整「${esc(pl.name)}」的位置" title="拖动排序，或点击选择位置（↑ ↓）" ${playlists.length < 2 ? 'disabled' : ''}>
        <svg width="18" height="18" viewBox="0 0 20 20" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" fill="none" aria-hidden="true"><path d="M3 5h14M3 10h14M3 15h14"/></svg>
      </button>
      <span class="q-main"><span class="q-name">${esc(pl.name)}</span><span class="q-sub">${total} 首 · ${down} 首已下载</span></span>
      <span class="lib-act">
        <button type="button" class="lib-btn pl-row-play" title="按顺序播放整个列表" ${pl.items.some(it => !missingFile(it)) ? '' : 'disabled'}>${ICON_PLAY}</button>
      </span>
    </li>`;
  }).join('');
}

function plTrackFromItem(pl, it) {
  const downloaded = isPlItemDownloaded(it);
  return {
    id: `pl:${pl.id}:${it.id}`, kind: 'playlist', token: null, playlistId: pl.id, itemId: it.id,
    localId: it.localOnly ? it.localId : null,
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
  $('#plPlayAllBtn').disabled = $('#plShuffleBtn').disabled = !items.some(it => !missingFile(it));
  $('#plItemEmpty').hidden = items.length > 0;
  renderDrawerRows(list, items, (it, i) => {
    const downloaded = isPlItemDownloaded(it);
    const missing = missingFile(it);
    const tid = `pl:${pl.id}:${it.id}`;
    const downloading = playlistDownloads.has(tid);
    const downloadLabel = downloading ? '下载中' : '下载这一首';
    const playing = tid === currentId;
    const sub = [it.artist || '未知艺人', it.source || '', it.ext ? it.ext.toUpperCase() : '', it.fileSize || '', it.duration || ''].filter(Boolean).join(' · ');
    return `<li class="q-item pl-item${playing ? ' playing' : ''}${missing ? ' missing' : ''}" data-track-id="${esc(tid)}" data-iid="${esc(it.id)}" title="${esc(it.title)}">
      <span class="q-idx">${playing ? '♪' : (i + 1)}</span>
      <span class="q-main"><span class="q-name">${esc(it.title || '未知曲目')}</span><span class="q-sub">${esc(sub)}</span></span>
      <span class="pl-flag ${missing ? 'missing' : downloaded ? 'down' : 'online'}" title="${missing ? '请恢复原文件或移出播放列表' : downloaded ? '播放时直接使用本地文件' : '播放时在线解析音频流'}">${missing ? '文件缺失' : downloaded ? '已下载' : '在线'}</span>
      <span class="lib-act">
        <button type="button" class="lib-btn pl-item-play" title="播放这一首" ${missing ? 'disabled' : ''}>${ICON_PLAY}</button>
        ${downloaded || missing ? '' : `<button type="button" class="lib-btn pl-item-download" title="${downloadLabel}" aria-label="${downloadLabel}" aria-busy="${downloading}" ${downloading ? 'disabled' : ''}>${ICON_DL}</button>`}
        <button type="button" class="lib-btn pl-item-remove" title="移出播放列表">✕</button>
      </span>
    </li>`;
  });
}

function playlistCatalogIds(pl) {
  const ids = [];
  for (const it of pl.items) {
    if (missingFile(it)) continue;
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
  if (!ids.length || (startItemId && !ids.includes(`pl:${pid}:${startItemId}`))) { toast('本地文件已移除'); return; }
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
  const ids = playlistCatalogIds(pl);
  if (!ids.length) { toast('本地文件已移除'); return; }
  setMode('shuffle', true);
  shuffleArray(ids);
  queue = ids;
  history = [];
  renderQueue();
  play(ids[0]);
  toast(`随机播放 ${ids.length} 首`);
}

function trackRef(track) {
  return track.localId ? {localId: track.localId} : {token: track.token};
}

async function writePlaylist(path, body, method = 'POST') {
  const res = await fetch('/api/playlists' + path, {
    signal: AbortSignal.timeout(30000),
    method, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
  }).catch(() => null);
  if (!res) throw new Error('连接失败，请稍后重试');
  const data = await res.json().catch(() => ({}));
  if (!res.ok || !data.ok || !data.playlist) {
    if (data.duplicate || res.status === 404) loadPlaylists();
    throw new Error(data.error || '保存播放列表失败，请重试');
  }
  storePlaylist(data.playlist);
  return data.playlist;
}

function createPlaylist(name, track) {
  return writePlaylist('', {name: name.trim(), ...(track ? trackRef(track) : {})});
}

/* ---------------- picker modal ---------------- */
function pickerError(message = '') {
  $('#plPickError').textContent = message;
  $('#plPickError').hidden = !message;
}

function renderPickerList() {
  if (!plPickerTrack) return;
  const list = $('#plPickList');
  if (!playlists.length) {
    list.innerHTML = '<li class="pl-pick-empty">还没有播放列表，点下方按钮新建。</li>';
    return;
  }
  const focusId = list.contains(document.activeElement) ? document.activeElement.dataset.pid : null;
  list.innerHTML = playlists.map(pl => {
    const added = containsTrack(pl, plPickerTrack);
    const down = pl.items.filter(isPlItemDownloaded).length;
    return `<li><button type="button" class="pl-pick-row${added ? ' added' : ''}" data-pid="${esc(pl.id)}" ${added || pickerBusy ? 'disabled' : ''}>
      <span class="pl-pick-name" title="${esc(pl.name)}">${esc(pl.name)}</span>
      <span class="pl-pick-count">${added ? '✓ 已加入' : pl.items.length + ' 首 · ' + down + ' 首已下载'}</span>
    </button></li>`;
  }).join('');
  if (focusId) list.querySelector(`[data-pid="${CSS.escape(focusId)}"]`)?.focus({preventScroll:true});
}

function openPlaylistPicker(track) {
  if (plPickerTrack) return;
  if (!track?.localId && !track?.token) { toast('曲目已失效，请刷新后重试'); return; }
  plPickerTrack = track;
  pickerError();
  $('#plPickerTrack').textContent = `${track.song_name} · ${track.singers}`;
  renderPickerList();
  $('#plPicker').showModal();
  ($('#plPickList button:enabled') || $('#plPickerNewBtn')).focus();
  $('#plPickList').scrollTop = 0;
  loadPlaylists();
}

function closePicker() {
  if (pickerBusy) return;
  $('#plPicker').close();
  plPickerTrack = null;
}

bindDialogCancel($('#plPicker'), closePicker);

function setPickerBusy(busy) {
  pickerBusy = busy;
  $('#plPickList').setAttribute('aria-busy', String(busy));
  for (const btn of $$('#plPicker button')) btn.disabled = busy || btn.classList.contains('added');
}

$('#plPickList').addEventListener('click', async (e) => {
  const row = e.target.closest('.pl-pick-row');
  if (!row || row.disabled || pickerBusy || !plPickerTrack) return;
  const pl = findPlaylist(row.dataset.pid);
  if (!pl || containsTrack(pl, plPickerTrack)) return;
  pickerError();
  setPickerBusy(true);
  try {
    const saved = await writePlaylist(`/${encodeURIComponent(pl.id)}/items`, trackRef(plPickerTrack));
    toast(`已加入播放列表「${saved.name}」`);
  } catch (err) {
    pickerError(err.message);
    return;
  } finally {
    setPickerBusy(false);
  }
  closePicker();
});

function newPlaylistDialog(track = null) {
  const names = new Set(playlists.map(p => p.name));
  let name = '我的歌单';
  for (let i = 2; names.has(name); i++) name = '我的歌单 ' + i;
  return askAction({
    title: '新建播放列表', edit: true, value: name,
    message: track ? `将加入「${track.song_name}」` : '',
    submit: track ? '新建并加入' : '新建',
    save: value => createPlaylist(value, track),
  });
}

$('#plPickerNewBtn').onclick = async () => {
  if (!plPickerTrack || pickerBusy) return;
  pickerError();
  const pl = await newPlaylistDialog(plPickerTrack);
  if (pl) { closePicker(); toast(`已新建「${pl.name}」并加入`); }
};

/* ---------------- drawer interactions ---------------- */
const playlistOrder = (() => {
  const list = $('#plList'), pane = list.closest('.side-pane');
  let busy = false, drag = null, ignoreClick = false;
  const index = id => playlists.findIndex(p => p.id === id);

  async function move(id, to, focus = true) {
    const from = index(id);
    if (busy || from < 0 || to < 0 || to >= playlists.length || from === to) return;
    const expected = playlists.map(pl => pl.id), order = expected.slice();
    order.splice(to, 0, order.splice(from, 1)[0]);
    busy = true;
    list.setAttribute('aria-busy', 'true');
    try {
      const res = await fetch('/api/playlists/reorder', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({expected, order}), signal:AbortSignal.timeout(10000),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.error || '保存顺序失败');
      if (playlists.length !== order.length || order.some(pid => !findPlaylist(pid))) {
        await loadPlaylists();
        return;
      }
      ++playlistVersion;
      playlists = order.map(findPlaylist);
      renderPlaylistsView();
      if (plPickerTrack) renderPickerList();
      const handle = list.querySelector(`[data-pid="${CSS.escape(id)}"] .pl-grip`);
      if (focus && handle && !currentPlaylistId && activeTab === 'playlists') {
        handle.focus({preventScroll:true});
        handle.scrollIntoView({block:'nearest'});
      }
    } catch (err) {
      toast(err instanceof TypeError || err.name === 'TimeoutError' ? '未能保存顺序，正在重新加载' : err.message);
      await loadPlaylists();
    } finally {
      busy = false;
      list.removeAttribute('aria-busy');
    }
  }

  function menu(pid) {
    if (ignoreClick || busy || playlists.length < 2) return;
    const i = index(pid), last = playlists.length - 1;
    if (i < 0) return;
    const actions = [];
    if (i > 0) actions.push({label:'上移', run:() => move(pid,i-1)});
    if (i < last) actions.push({label:'下移', run:() => move(pid,i+1)});
    if (i > 1) actions.push({label:'移到最上方', run:() => move(pid,0)});
    if (i < last-1) actions.push({label:'移到最下方', run:() => move(pid,last)});
    showMobileMenu(playlists[i].name, `第 ${i+1} 个，共 ${last+1} 个播放列表`, actions);
  }

  list.addEventListener('keydown', e => {
    const handle = e.target.closest('.pl-grip');
    if (!handle || drag || !['ArrowUp','ArrowDown','Home','End'].includes(e.key)) return;
    e.preventDefault();
    e.stopPropagation();
    const id = handle.closest('.pl-row').dataset.pid;
    move(id, {ArrowUp:index(id)-1, ArrowDown:index(id)+1, Home:0, End:playlists.length-1}[e.key]);
  });
  list.addEventListener('pointerdown', e => {
    const handle = e.target.closest('.pl-grip:enabled');
    if (!handle || e.button !== 0 || !e.isPrimary || drag || busy) return;
    const row = handle.closest('.pl-row'), rows = Array.from(list.children);
    const i = rows.indexOf(row);
    const pitch = rows[1].offsetTop - rows[0].offsetTop;
    drag = {handle, row, rows, pitch, i, target:i, pointer:e.pointerId, y:e.clientY,
      start:e.clientY, top:pane.scrollTop, frame:0, moving:false};
    handle.setPointerCapture(e.pointerId);
  });
  function frame() {
    const d = drag;
    if (!d || !d.moving) return;
    if (!d.row.isConnected || pane.hidden || !drawer.classList.contains('open')) { finish(false); return; }
    const rect = pane.getBoundingClientRect();
    const edge = d.y < rect.top+38 ? d.y-rect.top-38 : Math.max(0,d.y-rect.bottom+38);
    if (edge) pane.scrollTop += clamp(edge / 3, -14, 14);
    const offset = clamp(d.y - d.start + pane.scrollTop - d.top, -d.i*d.pitch, (d.rows.length-1-d.i)*d.pitch);
    d.row.style.transform = `translateY(${offset}px)`;
    const target = d.i + Math.round(offset / d.pitch);
    if (target !== d.target) {
      d.target = target;
      d.rows.forEach((r, i) => {
        if (i !== d.i) r.style.transform = i > d.i && i <= target ? `translateY(-${d.pitch}px)`
          : i < d.i && i >= target ? `translateY(${d.pitch}px)` : '';
      });
    }
    d.frame = requestAnimationFrame(frame);
  }
  list.addEventListener('pointermove', e => {
    if (!drag || drag.pointer !== e.pointerId) return;
    drag.y = e.clientY;
    if (!drag.moving && Math.abs(drag.y-drag.start) >= 4) {
      drag.moving = true;
      drag.row.classList.add('moving');
      list.classList.add('sorting');
      frame();
    }
  });
  function finish(save, e) {
    const d = drag;
    if (!d || (e && e.pointerId !== d.pointer)) return;
    if (save && d.moving) {
      cancelAnimationFrame(d.frame);
      d.y = e.clientY;
      frame();
      if (!drag) return;
    }
    drag = null;
    cancelAnimationFrame(d.frame);
    if (d.handle.hasPointerCapture(d.pointer)) d.handle.releasePointerCapture(d.pointer);
    if (!d.moving) return;
    ignoreClick = true;
    setTimeout(() => { ignoreClick = false; }, 0);
    d.rows.forEach(r => { r.style.transform = ''; });
    d.row.classList.remove('moving');
    list.classList.remove('sorting');
    if (save) move(d.row.dataset.pid, d.target, false);
  }
  list.addEventListener('pointerup', e => finish(true,e));
  for (const name of ['pointercancel', 'lostpointercapture']) list.addEventListener(name, e => finish(false,e));
  window.addEventListener('blur', () => finish(false));
  window.addEventListener('keydown', e => {
    if (drag && e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); finish(false); }
  }, true);
  return {menu};
})();

$('#plList').addEventListener('click', (e) => {
  const row = e.target.closest('.pl-row'); if (!row) return;
  const pid = row.dataset.pid;
    if (e.target.closest('.pl-grip')) { playlistOrder.menu(pid); return; }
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
  if (!item || item.localOnly || isPlItemDownloaded(item)) return;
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
    storePlaylist(data.playlist);
    renderQueue();
    toast('已移出播放列表');
  } catch { toast('移出失败'); }
}

$('#plNewBtn').onclick = async () => {
  const pl = await newPlaylistDialog();
  if (pl) {
    currentPlaylistId = pl.id;
    renderPlaylistsView();
    toast(`已新建播放列表「${pl.name}」`);
  }
};

$('#plBackBtn').onclick = () => { currentPlaylistId = null; renderPlaylistsView(); };
$('#plPlayAllBtn').onclick = () => { if (currentPlaylistId) playPlaylist(currentPlaylistId); };
$('#plShuffleBtn').onclick = () => { if (currentPlaylistId) shufflePlaylist(currentPlaylistId); };

$('#plRenameBtn').onclick = async () => {
  const pl = findPlaylist(currentPlaylistId); if (!pl) return;
  const result = await askAction({
    title: '重命名播放列表', submit: '保存', edit: true, value: pl.name, original: pl.name,
    save: name => writePlaylist('/' + encodeURIComponent(pl.id), {name}, 'PATCH'),
  });
  if (result) toast(`已重命名为「${result.name}」`);
};

$('#plDeleteBtn').onclick = async () => {
  const pl = findPlaylist(currentPlaylistId); if (!pl) return;
  const removed = await askAction({
    title: '删除播放列表？', message: `将删除「${pl.name}」及其中的 ${pl.items.length} 条记录，已下载的文件会保留。`,
    submit: '删除列表', danger: true,
    async save() {
      const res = await fetch('/api/playlists/' + encodeURIComponent(pl.id), {method:'DELETE', signal:AbortSignal.timeout(30000)}).catch(() => null);
      if (!res) throw new Error('连接失败，请重试');
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) throw new Error(data.error || '删除失败，请重试');
      return true;
    },
  });
  if (!removed) return;
  ++playlistVersion;
  playlists = playlists.filter(p => p.id !== pl.id);
  const prefix = `pl:${pl.id}:`;
  const wasCurrent = currentId && currentId.startsWith(prefix);
  queue = queue.filter(x => !x.startsWith(prefix));
  history = history.filter(x => !x.startsWith(prefix));
  for (const k of [...catalog.keys()]) if (k.startsWith(prefix)) catalog.delete(k);
  currentPlaylistId = null;
  if (wasCurrent) { if (queue.length) play(queue[0], { record: false }); else stopPlayback(); }
  renderPlaylistsView();
  renderQueue();
  toast('已删除播放列表');
};

function onPlaylistsTabShown() { renderPlaylistsView(); loadPlaylists(); }
