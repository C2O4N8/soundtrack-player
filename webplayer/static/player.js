'use strict';

/* ================================================================== */
/* queue                                                               */
/* ================================================================== */
function shuffleArray(a) {
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}

function playFromList(listName, id) {
  const srcIds = listName === 'results' ? visibleResultIds() : folderItems();
  const ids = srcIds.filter(x => catalog.has(x));
  if (!ids.length) { toast('列表为空'); return; }
  if (id && !ids.includes(id)) id = null;
  queue = ids.slice();
  history = [];
  play(id || queue[0]);
}

/* 点单首：只把这一首加入临时播放队列（已存在不重复），然后播放；不再把整页搜索结果塞进队列 */
function playSingle(id) {
  const t = catalog.get(id);
  if (!t) { toast('曲目已不存在'); return; }
  if (!queue.includes(id)) queue.push(id);
  play(id);
}

function playShuffled(listName) {
  const srcIds = listName === 'results' ? visibleResultIds() : folderItems();
  const ids = srcIds.filter(x => catalog.has(x));
  if (!ids.length) { toast('列表为空'); return; }
  setMode('shuffle', true);
  shuffleArray(ids);
  queue = ids;
  history = [];
  play(queue[0]);
  toast(`随机播放 ${ids.length} 首`);
}

function renderQueue() {
  if (queue.some(id => !catalog.has(id))) queue = queue.filter(id => catalog.has(id));
  $('#queueCount').textContent = queue.length;
  updateBadge('#queueBadge', queue.length);
  $('#queueEmpty').hidden = queue.length > 0;
  if (activeTab !== 'queue' || !drawer.classList.contains('open')) return;
  renderDrawerRows($('#queueList'), queue, (id, i) => {
    const t = catalog.get(id);
    const kind = t.kind === 'local' ? '本地文件' : (t.source_label || t.source || '在线');
    return `<li class="q-item${id === currentId ? ' playing' : ''}" data-track-id="${esc(id)}" title="${esc(t.song_name)}">
      <span class="q-idx">${id === currentId ? '♪' : (i + 1)}</span>
      <span class="q-main"><span class="q-name">${esc(t.song_name)}</span><span class="q-sub">${esc(t.singers)} · ${esc(kind)}</span></span>
      <button type="button" class="q-remove" title="移出队列">✕</button>
    </li>`;
  });
}

function removeFromQueue(id) {
  const idx = queue.indexOf(id);
  if (idx < 0) return;
  queue.splice(idx, 1);
  history = history.filter(x => x !== id);
  if (id === currentId) {
    if (queue.length) play(queue[Math.min(idx, queue.length - 1)], { record: false });
    else stopPlayback();
  } else {
    renderQueue();
    syncPlayingRows();
  }
}

$('#queueList').addEventListener('click', (e) => {
  const li = e.target.closest('.q-item'); if (!li) return;
  const id = li.dataset.trackId;
  if (e.target.closest('.q-remove')) { removeFromQueue(id); return; }
  if (catalog.has(id)) play(id);
});
$('#queueShuffleBtn').onclick = () => {
  if (queue.length < 2) { toast('队列不足两首'); return; }
  shuffleArray(queue);
  renderQueue(); syncPlayingRows();
  toast('队列已随机打乱');
};
$('#queueClearBtn').onclick = () => {
  if (!queue.length) return;
  queue = currentId && catalog.has(currentId) && queue.includes(currentId) ? [currentId] : [];
  renderQueue(); syncPlayingRows();
  toast(queue.length ? '已清空队列，仅保留正在播放的曲目' : '队列已清空');
};
$('#playAllBtn').onclick = () => playFromList('results', null);
$('#shuffleAllBtn').onclick = () => playShuffled('results');

/* 下一首播放：只插入临时播放队列（紧跟当前播放曲目之后），不写入任何播放列表 */
function enqueue(id) {
  if (!catalog.has(id)) return;
  if (queue.includes(id)) { toast('已在播放队列中'); return; }
  queue.push(id);
  renderQueue();
  toast('已添加到播放队列');
}

function playNextInsert(id) {
  const t = catalog.get(id);
  if (!t) { toast('曲目已不存在'); return; }
  if (id === currentId) { toast('这首歌正在播放，已经是当前曲目了'); return; }
  const existed = queue.includes(id);
  if (existed) queue = queue.filter(x => x !== id);
  let pos = 0;
  if (currentId) {
    const cur = queue.indexOf(currentId);
    pos = cur >= 0 ? cur + 1 : 0;
  }
  queue.splice(pos, 0, id);
  if (mode === 'one' || mode === 'shuffle') setMode('list', true);
  renderQueue();
  syncPlayingRows();
  toast(existed ? `已把「${t.song_name}」移到下一首` : `已加入下一首播放：「${t.song_name}」`, 3000);
}

/* ================================================================== */
/* playback engine                                                     */
/* ================================================================== */
const MODE_HINT = {
  list: '列表循环：播完最后一首回到第一首',
  one: '单曲循环：当前曲目反复播放',
  shuffle: '随机播放：每次随机选下一首',
  order: '顺序播放：播完最后一首停止',
};
let awaitResolve = false;
function updateModeButton() {
  const btn = $('#modeBtn'), meta = MODE_META[mode];
  btn.innerHTML = meta.icon;
  btn.title = `播放模式：${meta.label}（点击切换，快捷键 L）`;
  btn.setAttribute('aria-label', `播放模式：${meta.label}`);
  btn.classList.toggle('on', mode !== 'list');
}
function setMode(next, quiet = false) {
  if (!MODE_META[next]) return;
  mode = next;
  store.set('mode', mode);
  updateModeButton();
  if (!quiet) toast(`播放模式：${MODE_META[mode].label} — ${MODE_HINT[mode]}`);
}
function cycleMode() { setMode(MODE_CYCLE[(MODE_CYCLE.indexOf(mode) + 1) % MODE_CYCLE.length]); }
$('#modeBtn').onclick = cycleMode;

function setLoading(on) { $('#player').classList.toggle('loading', !!on); }

function ensureAudioGraph() {
  if (audioCtx) return;
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    audioCtx = new AC();
    srcNode = audioCtx.createMediaElementSource(audio);
    analyser = audioCtx.createAnalyser();
    analyser.fftSize = 128;
    analyser.smoothingTimeConstant = 0.8;
    srcNode.connect(analyser);
    analyser.connect(audioCtx.destination);
    vizData = new Uint8Array(analyser.frequencyBinCount);
    drawViz();
  } catch (err) { console.warn('audio graph unavailable', err); }
}

function updateNowPlaying(t) {
  $('#player').dataset.empty = 'false';
  $('#npTitle').textContent = t.song_name;
  $('#npTitle').title = t.song_name;
  $('#npArtist').textContent = t.singers + (t.kind === 'local' ? ' · 本地' : '');
  const cv = $('#npCover');
  cv.innerHTML = '<div class="np-cover-fallback">♪</div>';
  if (t.cover) {
    const img = new Image();
    img.onload = () => { if (currentId === t.id) { cv.innerHTML = ''; cv.appendChild(img); } };
    img.src = t.cover;
  }
}

function play(id, opts = {}) {
  const t = catalog.get(id);
  if (!t) { toast('曲目已不存在'); return; }
  if (opts.record !== false && currentId && currentId !== id) {
    history.push(currentId);
    if (history.length > 300) history.shift();
  }
  clearTimeout(failureTimer); failureTimer = null;
  currentId = id;
  ensureAudioGraph();
  if (audioCtx && audioCtx.state === 'suspended') { try { audioCtx.resume(); } catch { /* ignore */ } }

  if (typeof cancelResolveWait === 'function') cancelResolveWait();
  updateNowPlaying(t);
  syncPlayingRows();
  renderQueue();
  loadLyrics(t);
  updateMediaSession(t);
  refreshTitle(true);
  if (t.kind === 'remote' && t.resolveState && t.resolveState !== 'resolved' && typeof waitForResolve === 'function') {
    // 索引曲目：先停掉旧音频并清除旧事件源，再等解析完成；避免旧曲目的 pause/error/ended 误伤新曲目
    awaitResolve = true;
    try { audio.pause(); } catch { /* ignore */ }
    audio.removeAttribute('src');
    try { audio.load(); } catch { /* ignore */ }
    $('#curTime').textContent = '0:00';
    $('#durTime').textContent = t.duration || '0:00';
    $('#seekFill').style.width = '0%'; $('#seekKnob').style.left = '0%';
    t.resolveState = 'resolving';
    syncPlayIcon(false);
    setLoading(true);
    const artist = $('#npArtist'); if (artist) artist.textContent = t.singers + ' · 正在解析音频…';
    if (typeof refreshRowResolveUI === 'function') refreshRowResolveUI(t.id);
    waitForResolve(t);
    return;
  }
  startAudioFor(t);
}

function startAudioFor(t) {
  awaitResolve = false;
  setLoading(true);
  audio.src = t.stream;
  const p = audio.play();
  if (p && p.catch) p.catch((err) => {
    if (!err || err.name === 'AbortError') return;
    if (err.name === 'NotAllowedError') toast('浏览器阻止了自动播放，请点一下播放键');
  });
}

function stopPlayback() {
  clearTimeout(failureTimer); failureTimer = null;
  awaitResolve = false;
  if (typeof cancelResolveWait === 'function') cancelResolveWait();
  currentId = null;
  try { audio.pause(); } catch { /* ignore */ }
  audio.removeAttribute('src');
  try { audio.load(); } catch { /* ignore */ }
  $('#player').dataset.empty = 'true';
  setLoading(false);
  $('#npTitle').textContent = '未在播放';
  $('#npArtist').textContent = '选择一首歌开始';
  $('#npCover').innerHTML = '<div class="np-cover-fallback">♪</div>';
  lyricRequest?.abort();
  lyricRequest = lyricTrack = null;
  lyricLines = []; lyricActive = -1;
  $('#lyricsScroll').innerHTML = '<div class="empty">暂无歌词</div>';
  $('#curTime').textContent = '0:00'; $('#durTime').textContent = '0:00';
  $('#seekFill').style.width = '0%'; $('#seekKnob').style.left = '0%';
  syncPlayIcon(false);
  syncPlayingRows();
  renderQueue();
  refreshTitle(false);
  if ('mediaSession' in navigator) { try { navigator.mediaSession.metadata = null; navigator.mediaSession.playbackState = 'none'; } catch { /* ignore */ } }
}

function randomOther() {
  if (!queue.length) return null;
  if (queue.length === 1) return queue[0];
  let id;
  do { id = queue[Math.floor(Math.random() * queue.length)]; } while (id === currentId);
  return id;
}

function pickNext() {
  if (!queue.length) return null;
  if (mode === 'shuffle') return randomOther();
  const pos = queue.indexOf(currentId);
  if (pos === -1) return queue[0];
  if (pos + 1 < queue.length) return queue[pos + 1];
  if (mode === 'list' || mode === 'one') return queue[0];
  return null; // order：顺序播放到底就停
}

function nextTrack(auto = false) {
  if (!currentId) { if (queue.length) play(queue[0]); return; }
  if (!queue.length) { if (!auto) toast('播放队列为空'); return; }
  if (auto && mode === 'one') {
    audio.currentTime = 0;
    const p = audio.play(); if (p && p.catch) p.catch(() => {});
    return;
  }
  const next = pickNext();
  if (next) { play(next); return; }
  if (!auto) toast('已经是最后一首');
  syncPlayIcon(false);
}

function prevTrack() {
  if (!currentId) return;
  if (isFinite(audio.duration) && audio.duration > 0 && audio.currentTime > 3) { audio.currentTime = 0; return; }
  if (mode === 'shuffle') {
    let target = null;
    while (history.length) {
      const h = history.pop();
      if (queue.includes(h) && catalog.has(h)) { target = h; break; }
    }
    if (!target) target = randomOther();
    if (target) play(target, { record: false });
    return;
  }
  const pos = queue.indexOf(currentId);
  if (pos > 0) { play(queue[pos - 1], { record: false }); return; }
  if ((mode === 'list' || mode === 'one') && queue.length > 1) { play(queue[queue.length - 1], { record: false }); return; }
  audio.currentTime = 0;
}

$('#playBtn').onclick = () => {
  if (awaitResolve) { toast('正在解析音频，请稍候…'); return; }
  if (!currentId) {
    if (queue.length) play(queue[0]);
    else toast('队列为空：先搜索歌曲，再点 ▶ 或「播放全部」');
    return;
  }
  if (audio.paused) {
    if (audioCtx && audioCtx.state === 'suspended') { try { audioCtx.resume(); } catch { /* ignore */ } }
    const p = audio.play(); if (p && p.catch) p.catch(() => {});
  } else {
    audio.pause();
  }
};
$('#prevBtn').onclick = prevTrack;
$('#nextBtn').onclick = () => nextTrack(false);

audio.addEventListener('ended', () => { if (awaitResolve) return; nextTrack(true); });
audio.addEventListener('play', () => { if (awaitResolve) return; syncPlayIcon(true); refreshTitle(!audio.paused); markMediaState('playing'); });
audio.addEventListener('pause', () => { if (awaitResolve) return; syncPlayIcon(false); refreshTitle(false); setLoading(false); markMediaState('paused'); });
audio.addEventListener('playing', () => { if (awaitResolve) return; failCount = 0; setLoading(false); });
audio.addEventListener('waiting', () => { if (awaitResolve) return; if (currentId) setLoading(true); });
audio.addEventListener('canplay', () => { if (awaitResolve) return; setLoading(false); });
audio.addEventListener('error', onAudioError);

let failCount = 0;
let failureTimer = null;
function onAudioError() {
  if (awaitResolve) return;
  if (!currentId || !audio.error) return;
  const id = currentId, t = catalog.get(id), code = audio.error.code;
  const why = code === 1 ? '加载被中止' : code === 2 ? '网络中断' : code === 3 ? '解码失败' : code === 4 ? '格式不支持或链接失效' : '加载失败';
  setLoading(false);
  failCount += 1;
  const willSkip = queue.length > 1 && failCount <= Math.min(3, queue.length - 1);
  toast(`播放失败：${t ? t.song_name : ''}（${why}）${willSkip ? '，自动切下一首' : ''}`);
  if (!willSkip) { failCount = 0; syncPlayIcon(false); return; }
  scheduleFailureSkip(id);
}

function handleResolveFailure(id, msg) {
  if (currentId !== id) return;
  awaitResolve = false;
  const t = catalog.get(id);
  setLoading(false);
  failCount += 1;
  const willSkip = queue.length > 1 && failCount <= Math.min(3, queue.length - 1);
  toast(`解析失败：${t ? t.song_name : ''}${msg ? '（' + String(msg).slice(0, 60) + '）' : ''}${willSkip ? '，自动切下一首' : ''}`, 3600);
  if (!willSkip) { failCount = 0; syncPlayIcon(false); return; }
  scheduleFailureSkip(id);
}

function scheduleFailureSkip(id) {
  clearTimeout(failureTimer);
  failureTimer = setTimeout(() => {
    failureTimer = null;
    if (currentId !== id) return;
    let next = null;
    if (mode === 'shuffle') next = randomOther();
    else {
      const pos = queue.indexOf(id);
      next = pos >= 0 && pos + 1 < queue.length ? queue[pos + 1] : null;
      if (!next && (mode === 'list' || mode === 'one')) next = queue.find(x => x !== id) || null;
    }
    if (next && next !== id) play(next); else { syncPlayIcon(false); }
  }, 700);
}

function syncPlayIcon(playing) {
  const ip = $('.ic-play'), ipause = $('.ic-pause');
  if (ip) ip.style.display = playing ? 'none' : 'block';
  if (ipause) ipause.style.display = playing ? 'block' : 'none';
  document.documentElement.classList.toggle('audio-playing', playing);
}
function refreshTitle(playing) {
  const t = currentId ? catalog.get(currentId) : null;
  document.title = t ? `${playing ? '▶ ' : ''}${t.song_name} · 声轨` : '声轨 · Soundtrack';
}

/* time + seek */
let lastPosUpdate = -1;
function fmt(s) { if (!isFinite(s) || s < 0) return '0:00'; s = Math.floor(s); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; }
audio.addEventListener('loadedmetadata', () => { $('#durTime').textContent = fmt(audio.duration); updatePositionState(); });
audio.addEventListener('durationchange', () => { $('#durTime').textContent = fmt(audio.duration); updatePositionState(); });
audio.addEventListener('timeupdate', () => {
  const d = audio.duration || 0, c = audio.currentTime || 0;
  const label = $('#curTime'), next = fmt(c);
  if (label.textContent !== next) label.textContent = next;
  const p = d ? (c / d) * 100 : 0;
  $('#seekFill').style.width = (d ? p : 0) + '%';
  $('#seekKnob').style.left = (d ? p : 0) + '%';
  syncLyric(c);
  if (Math.abs(c - lastPosUpdate) >= 1) { lastPosUpdate = c; updatePositionState(); }
});
function seekBy(sec) {
  if (!currentId || !isFinite(audio.duration) || audio.duration <= 0) return;
  audio.currentTime = clamp(audio.currentTime + sec, 0, audio.duration);
  toast(sec > 0 ? `快进 ${sec} 秒` : `后退 ${-sec} 秒`);
}
dragControl($('#seekTrack'), (ratio) => { if (audio.duration && isFinite(audio.duration)) audio.currentTime = ratio * audio.duration; });

/* volume */
let volume = clamp(Number(store.get('volume', 0.75)), 0, 1);
if (!isFinite(volume)) volume = 0.75;
let muted = !!store.get('muted', false);
function applyVolume() {
  audio.volume = volume; audio.muted = muted;
  $('#volFill').style.width = (muted ? 0 : volume * 100) + '%';
  const btn = $('#volBtn');
  if (!btn.firstChild || btn.classList.contains('muted') !== (muted || volume === 0)) {
    btn.innerHTML = (muted || volume === 0) ? ICON_MUTED : ICON_VOL;
  }
  btn.classList.toggle('muted', muted || volume === 0);
  btn.title = (muted ? '已静音' : `音量 ${Math.round(volume * 100)}%`) + '（点击静音，M；滚轮调节）';
}
let volumeTimer = 0;
function persistVolume() {
  clearTimeout(volumeTimer);
  volumeTimer = 0;
  store.set('volume', volume);
  store.set('muted', muted);
}
window.addEventListener('pagehide', () => { if (volumeTimer) persistVolume(); });
function setVolume(v, persist = true) {
  volume = clamp(v, 0, 1);
  if (volume > 0) muted = false;
  applyVolume();
  if (persist) { clearTimeout(volumeTimer); volumeTimer = setTimeout(persistVolume, 180); }
}
function toggleMute() {
  muted = !muted;
  applyVolume();
  store.set('muted', muted);
  toast(muted ? '已静音' : `音量 ${Math.round(volume * 100)}%`);
}
$('#volBtn').onclick = toggleMute;
dragControl($('#volTrack'), (ratio) => setVolume(ratio));
$('#volBox').addEventListener('wheel', (e) => { e.preventDefault(); setVolume(volume + (e.deltaY < 0 ? 0.05 : -0.05)); }, { passive: false });

function dragControl(track, onSet) {
  let rect, frame = 0, ratio = 0;
  track.style.touchAction = 'none';
  function apply() { frame = 0; onSet(ratio); }
  function move(e) {
    if (!track.hasPointerCapture(e.pointerId)) return;
    ratio = clamp((e.clientX - rect.left) / rect.width, 0, 1);
    if (!frame) frame = requestAnimationFrame(apply);
  }
  track.onpointerdown = e => {
    if (!e.isPrimary || e.button !== 0) return;
    rect = track.getBoundingClientRect();
    track.setPointerCapture(e.pointerId);
    move(e);
  };
  track.onpointermove = track.onpointerup = move;
}

/* visualizer */
let audioCtx = null, analyser = null, srcNode = null, vizData = null, vizRAF = null;
const vizCanvas = $('#viz');
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
const smallScreen = matchMedia('(max-width:1100px)');
let lastDraw = 0, vizGradient, vizTheme;
function drawViz() {
  if (vizRAF) cancelAnimationFrame(vizRAF);
  vizRAF = null;
  if (!analyser || audio.paused || audio.ended || document.hidden ||
      smallScreen.matches || reduceMotion.matches) {
    if (vizGradient) vizCanvas.getContext('2d').clearRect(0, 0, vizCanvas.width, vizCanvas.height);
    return;
  }
  vizRAF = requestAnimationFrame(paintViz);
}
function paintViz(now) {
  vizRAF = null;
  if (audio.paused || document.hidden || audio.ended) return;
  vizRAF = requestAnimationFrame(paintViz);
  if (now - lastDraw < 1000 / 30 - 1) return;
  lastDraw = now;
  const ctx = vizCanvas.getContext('2d');
  const scale = Math.min(devicePixelRatio || 1, 2);
  const w = Math.round(220 * scale), h = Math.round(44 * scale);
  const theme = document.documentElement.dataset.theme;
  if (!vizGradient || vizTheme !== theme || vizCanvas.width !== w) {
    vizCanvas.width = w;
    vizCanvas.height = h;
    vizTheme = theme;
    const style = getComputedStyle(document.documentElement);
    vizGradient = ctx.createLinearGradient(0, 0, w, 0);
    vizGradient.addColorStop(0, style.getPropertyValue('--amber').trim());
    vizGradient.addColorStop(1, style.getPropertyValue('--coral').trim());
  }
  analyser.getByteFrequencyData(vizData);
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = vizGradient;
  const bars = 40, step = w / bars;
  ctx.beginPath();
  for (let i = 0; i < bars; i++) {
    const v = vizData[Math.floor(i * vizData.length / bars)] / 255;
    const bh = Math.max(2 * scale, v * h);
    ctx.roundRect(i * step, (h - bh) / 2, step - 2 * scale, bh, scale);
  }
  ctx.fill();
}
for (const ev of ['playing','pause','ended','emptied']) audio.addEventListener(ev, drawViz);
document.addEventListener('visibilitychange', drawViz);
reduceMotion.addEventListener('change', drawViz);
smallScreen.addEventListener('change', drawViz);
