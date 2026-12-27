'use strict';

/* ================================================================== */
/* 账号登录 / Cookie 管理（全部 52 个源）                              */
/* 默认所有源走 musicdl 公开 API；只有用户主动保存 Cookie 后才带上。    */
/* 这里只读取 Cookie 的名称/数量和更新时间，绝不回显完整值。           */
/* ================================================================== */
let cookieSources = [];
let cookieLoaded = false;

(function ensureCookieModal() {
  if (document.getElementById('cookieModal')) return;
  const holder = document.createElement('div');
  holder.innerHTML = `<div class="modal-mask" id="cookieModal" hidden>
  <div class="modal-card cookie-card">
    <div class="modal-head"><span>账号与 Cookie 管理</span><button type="button" class="modal-x" data-close="cookieModal" aria-label="关闭">✕</button></div>
    <div class="cookie-scroll">
      <div class="cookie-warn">
        <b>⚠️ Cookie 使用风险说明：</b>Cookie 等同于账号登录凭证，泄露可能导致账号被他人登录、资料被查看或账号被平台风控/限制。<b>请只在本机使用、不要分享截图或 cookies.json、不要提交到 GitHub</b>（本项目 .gitignore 已排除 cookies.json）。建议使用专门的小号或低权限账号；公共电脑用完请点「清除」。本项目不会读取、上传或记录你的 Cookie 内容，只保存到本机 <code>webplayer/cookies.json</code> 供 musicdl 请求对应源使用；由此产生的一切账号与平台风险由使用者自行承担。完整说明见 SECURITY.md。
      </div>
      <div class="cookie-toolbar">
        <input id="cookieSearchInput" type="search" placeholder="搜索源名称 / 源 ID，例如 酷狗、网易云、Bilibili、Apple…" spellcheck="false">
        <span class="cookie-stats" id="cookieStats"></span>
      </div>
      <div class="cookie-list" id="cookieList"><div class="cookie-empty">打开后读取各源状态…</div></div>
    </div>
  </div>
</div>`;
  document.body.appendChild(holder.firstElementChild);
})();

function cookieSummaryText() {
  const n = cookieSources.filter(s => s.configured).length;
  return n ? `已配置 ${n} / ${cookieSources.length} 个源` : `未配置（默认使用公开 API）· 共 ${cookieSources.length} 个源`;
}

async function refreshCookieSummary() {
  try {
    const data = await fetch('/api/cookies', { cache: 'no-store' }).then(r => r.json());
    cookieSources = data.sources || [];
    cookieLoaded = true;
    const el = $('#cookieSummary'); if (el) el.textContent = cookieSummaryText();
  } catch { /* ignore */ }
}

function cookieRowHtml(s) {
  const badge = s.index_mode ? '<span class="cookie-badge">索引</span>' : '<span class="cookie-badge legacy">原版</span>';
  const state = s.configured
    ? `已保存 ${s.count} 个 Cookie · 更新于 ${esc(s.updated_at || '—')}`
    : '未配置 · 使用 musicdl 作者提供的公开 API';
  return `<div class="cookie-row${s.configured ? ' configured' : ''}" data-id="${esc(s.id)}">
    <div class="cookie-main">
      <div class="cookie-name">${esc(s.label)}${badge}<span class="cookie-id">${esc(s.id)}</span></div>
      <div class="cookie-state">${state}</div>
    </div>
    <div class="cookie-actions">
      <button type="button" class="mini-btn ck-login" data-url="${esc(s.login_url)}" title="在浏览器打开展示该源官网，登录后复制 Cookie">去登录 ↗</button>
      <button type="button" class="mini-btn accent ck-edit">${s.configured ? '更新 Cookie' : '填写 / 保存 Cookie'}</button>
      ${s.configured ? '<button type="button" class="mini-btn ck-clear">清除</button>' : ''}
    </div>
    <div class="cookie-editor" hidden>
      <textarea spellcheck="false" placeholder="在这里粘贴 Cookie（示例：SESSDATA=xxxx; bili_jct=yyyy; DedeUserID=12345），也支持 JSON 对象：{&quot;SESSDATA&quot;:&quot;xxxx&quot;}"></textarea>
      <div class="cookie-editor-hint">登录后按 <b>F12 → 网络(Network) → 任一请求 → 请求标头(Request Headers) → 复制 Cookie 整行</b>，粘贴到上面保存即可。保存后不回显原文（只显示名称与数量），下一次搜索/解析生效。请仅使用本人合法账号，并遵守对应平台的服务条款。</div>
      <div class="cookie-editor-actions">
        <button type="button" class="mini-btn accent ck-save">保存 Cookie</button>
        <button type="button" class="mini-btn ck-cancel">取消</button>
        <span class="cookie-editor-msg"></span>
      </div>
    </div>
  </div>`;
}

function renderCookieList() {
  const box = $('#cookieList'); if (!box) return;
  const q = ($('#cookieSearchInput')?.value || '').trim().toLowerCase();
  const list = cookieSources.filter(s => !q || s.label.toLowerCase().includes(q) || s.short.toLowerCase().includes(q) || s.id.toLowerCase().includes(q));
  box.innerHTML = list.length ? list.map(cookieRowHtml).join('') : '<div class="cookie-empty">没有匹配的源</div>';
  const stats = $('#cookieStats'); if (stats) stats.textContent = cookieSummaryText();
  const el = $('#cookieSummary'); if (el) el.textContent = cookieSummaryText();
}

async function loadCookiePage(force = false) {
  const box = $('#cookieList'); if (!box) return;
  if (cookieLoaded && !force) { renderCookieList(); return; }
  box.innerHTML = '<div class="cookie-empty">正在读取各源 Cookie 状态…</div>';
  try {
    const data = await fetch('/api/cookies', { cache: 'no-store' }).then(r => r.json());
    cookieSources = data.sources || [];
    cookieLoaded = true;
    renderCookieList();
  } catch (err) {
    box.innerHTML = '<div class="cookie-empty">读取失败，请确认本地服务正在运行</div>';
  }
}

function openCookiePage() {
  const modal = $('#cookieModal'); if (!modal) return;
  modal.hidden = false;
  loadCookiePage(true);
}

async function saveCookieFor(sourceId, row, text) {
  const msg = row.querySelector('.cookie-editor-msg'); if (msg) msg.textContent = '';
  const saveBtn = row.querySelector('.ck-save'); if (saveBtn) saveBtn.disabled = true;
  try {
    const res = await fetch(`/api/cookies/${encodeURIComponent(sourceId)}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ cookies: text }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok) { if (msg) msg.textContent = data.error || ('保存失败 HTTP ' + res.status); return; }
    const st = data.status || {};
    const s = cookieSources.find(x => x.id === sourceId);
    if (s) Object.assign(s, { configured: st.configured, count: st.count, names: st.names || [], updated_at: st.updated_at || '', has_media_user_token: !!st.has_media_user_token });
    renderCookieList();
    const srcLabel = (s && s.label) || sourceId;
    toast(`已保存「${srcLabel}」Cookie（${st.count || 0} 个），下一次搜索/解析生效`);
  } catch (err) {
    if (msg) msg.textContent = '保存失败：' + String(err.message || err).slice(0, 80);
  } finally {
    if (saveBtn) saveBtn.disabled = false;
  }
}

async function clearCookieFor(sourceId) {
  const s = cookieSources.find(x => x.id === sourceId);
  const label = (s && s.label) || sourceId;
  if (!window.confirm(`确定清除「${label}」已保存的 Cookie 吗？\n清除后该源恢复使用 musicdl 公开 API（可能需要重新登录才能解析受限曲目）。`)) return;
  try {
    const res = await fetch(`/api/cookies/${encodeURIComponent(sourceId)}`, { method: 'DELETE' }).then(r => r.json());
    if (!res.ok) { toast('清除失败'); return; }
    if (s) Object.assign(s, { configured: false, count: 0, names: [], updated_at: '', has_media_user_token: false });
    renderCookieList();
    toast(`已清除「${label}」的 Cookie`);
  } catch { toast('清除失败'); }
}

document.addEventListener('DOMContentLoaded', () => {
  const search = $('#cookieSearchInput');
  if (search) search.addEventListener('input', renderCookieList);
  const list = $('#cookieList');
  if (list) {
    list.addEventListener('click', (e) => {
      const row = e.target.closest('.cookie-row'); if (!row) return;
      const sid = row.dataset.id;
      if (e.target.closest('.ck-login')) {
        const url = e.target.closest('.ck-login').dataset.url;
        if (url) fetch('/api/open-url', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url }) }).catch(() => window.open(url, '_blank', 'noopener'));
        return;
      }
      if (e.target.closest('.ck-edit')) {
        const ed = row.querySelector('.cookie-editor');
        const s = cookieSources.find(x => x.id === sid);
        ed.hidden = false;
        const ta = ed.querySelector('textarea');
        ta.value = '';
        ta.placeholder = s && s.configured
          ? `已保存 ${s.count} 个 Cookie（出于安全不回显）。重新粘贴完整 Cookie 可覆盖更新：SESSDATA=xxxx; bili_jct=yyyy`
          : '在这里粘贴 Cookie（示例：SESSDATA=xxxx; bili_jct=yyyy; DedeUserID=12345），也支持 JSON 对象：{"SESSDATA":"xxxx"}';
        ta.focus();
        return;
      }
      if (e.target.closest('.ck-cancel')) { row.querySelector('.cookie-editor').hidden = true; return; }
      if (e.target.closest('.ck-save')) {
        const ta = row.querySelector('.cookie-editor textarea');
        const text = (ta.value || '').trim();
        if (!text) { row.querySelector('.cookie-editor-msg').textContent = '请先粘贴 Cookie 内容'; return; }
        saveCookieFor(sid, row, text);
        return;
      }
      if (e.target.closest('.ck-clear')) clearCookieFor(sid);
    });
  }
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    const m = $('#cookieModal'); if (m && !m.hidden) m.hidden = true;
  });
});

(function bindCookieEntry() {
  const a = $('#cookieBtn'); if (a) a.addEventListener('click', openCookiePage);
  const b = $('#openCookiePage2'); if (b) b.addEventListener('click', openCookiePage);
})();
