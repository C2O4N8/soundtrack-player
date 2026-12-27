'use strict';

/* ================================================================== */
/* downloads (live progress, in-memory tasks)                          */
/* ================================================================== */
const tasks = [];
const taskStreams = new Map();
function mb(b) { return (b / 1048576).toFixed(1) + 'MB'; }
function activeTaskCount() { return tasks.filter(t => t.status === 'starting' || t.status === 'downloading').length; }

function renderTasks() {
  const list = $('#dlList');
  $('#tasksEmpty').hidden = tasks.length > 0;
  $('#taskCount').textContent = tasks.length;
  updateBadge('#taskBadge', activeTaskCount());
  if (activeTab !== 'tasks' || !drawer.classList.contains('open')) return;
  list.innerHTML = tasks.map(t => {
    const total = t.total || 0, done = t.downloaded || 0;
    let pct = total ? Math.min(100, done / total * 100) : 8;
    if (t.status === 'done' || t.status === 'error') pct = 100;
    let stat = '';
    if (t.status === 'error') stat = `<span class="prog">失败</span><span class="s">${esc((t.message || '下载失败').slice(0, 60))}</span>`;
    else if (t.status === 'done') stat = `<span class="prog">${mb(t.total || done)}</span><span class="s">完成</span>`;
    else stat = `<span class="prog">${done ? mb(done) + (total ? ' / ' + mb(total) : '') : '准备中…'}</span><span class="s">${t.status === 'downloading' && t.speed ? esc(mb(t.speed)) + '/s' : ''}</span>`;
    const statusClass = t.status === 'done' ? ' done' : t.status === 'error' ? ' error' : '';
    return `<li class="dl-item${statusClass}" data-task="${esc(t.id)}">
      <div class="dl-name">${esc(t.title)}${t.artist ? ' · ' + esc(t.artist) : ''}</div>
      <div class="dl-bar"><i style="width:${pct}%"></i></div>
      <div class="dl-stat">${stat}</div>
      ${t.status === 'done' ? `<a class="dl-save" href="/api/file/${encodeURIComponent(t.id)}" download>↓ 另存到浏览器下载目录</a>` : ''}
    </li>`;
  }).join('');
}

async function startDownload(t, btn) {
  if (!t || !t.token) return;
  if (btn) btn.classList.add('busy');
  try {
    const res = await fetch('/api/download', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token: t.token }),
    }).then(r => r.json());
    if (res.error || !res.download_id) { toast(res.error || '下载启动失败'); return; }
    tasks.unshift({ id: res.download_id, title: t.song_name, artist: t.singers, status: 'starting', total: 0, downloaded: 0, speed: 0 });
    renderTasks();
    if (t.kind !== 'playlist') openDrawer('tasks');
    toast('开始下载：' + t.song_name);
    await new Promise(resolve => trackTask(res.download_id, resolve));
  } catch {
    toast('下载启动失败');
  } finally {
    if (btn) btn.classList.remove('busy');
  }
}

function trackTask(id, finish) {
  const es = new EventSource(`/api/download/${encodeURIComponent(id)}/progress`);
  taskStreams.set(id, es);
  function close(pending) {
    es.close();
    taskStreams.delete(id);
    finish(pending);
  }
  es.addEventListener('progress', (ev) => {
    const d = JSON.parse(ev.data);
    const t = tasks.find(x => x.id === id); if (!t) { close(); return; }
    t.status = d.status; t.total = d.total || t.total; t.downloaded = d.downloaded || 0; t.speed = d.speed || 0; t.message = d.message || '';
    renderTasks();
    if (d.status === 'done' || d.status === 'error') {
      if (d.status === 'done') {
        toast('下载完成：' + (d.name || t.title));
        close(loadLibrary());
        return;
      }
      toast('下载失败：' + (d.message || t.title));
      close();
    }
  });
  es.onerror = () => {
    const t = tasks.find(x => x.id === id);
    if (t) {
      t.status = 'error';
      t.message = '进度连接中断，请先检查已下载列表';
      renderTasks();
      toast(t.message);
    }
    close();
  };
}
$('#tasksClearBtn').onclick = () => {
  for (let i = tasks.length - 1; i >= 0; i--) if (tasks[i].status === 'done' || tasks[i].status === 'error') tasks.splice(i, 1);
  renderTasks();
};

/* ================================================================== */
/* init                                                                */
/* ================================================================== */
async function init() {
  updateModeButton();
  applyVolume();
  renderQueue();
  renderTasks();
  renderLibList();
  setupMediaSession();
  if (typeof startTrackEvents === 'function') startTrackEvents();
  drawViz();
  loadSettings().catch(() => toast('读取音乐源列表失败'));
  loadLibrary();
  loadPlaylists();
  refreshUpdateStatus();
}
init();
