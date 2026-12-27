"""
Function:
    A modern web-based music search / download / player powered by musicdl.

    搜索、播放、下载、已下载曲库、自建播放列表、设置与自动更新都在本机完成。
    搜索与曲目注册表拆到 search_engine.py；已下载曲库在 local_library.py；
    播放列表在 playlists.py；设置/更新在 settings_store.py / updater.py。
"""
import os
import re
import time
import uuid
import json
import threading
import tempfile
import webbrowser

import app_update
if __name__ == '__main__' and app_update.apply_pending():
    import sys
    os.execv(sys.executable, [sys.executable, '-X', 'utf8', *sys.argv])

import requests
from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context

import cookie_store
from download_paths import publish, source_dir
import local_library
import settings_store
import updater
import playlists
import bili_index
import source_index
import deps
import resolver
from search_engine import REGISTRY, _track_payload, search_stream
import search_engine
from sources_config import SUPPORTED_SOURCES, SOURCE_ORDER

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(HERE, 'static')
DOWNLOAD_DIR = os.path.join(HERE, 'downloads')
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

RESULT_EXT_TO_MIME = {
    'mp3': 'audio/mpeg', 'flac': 'audio/flac', 'wav': 'audio/wav',
    'm4a': 'audio/mp4', 'aac': 'audio/aac', 'ape': 'audio/x-ape', 'ogg': 'audio/ogg',
}

# 进行中的搜索：sid -> threading.Event（停止搜索时 set）
ACTIVE_SEARCHES = {}

# ---------------------------------------------------------------------------
# downloads: chunked, with live progress, using the musicdl-resolved URL
# ---------------------------------------------------------------------------
DOWNLOADS = {}
DL_LOCK = threading.Lock()


def _safe_name(name):
    name = re.sub(r'[\x00-\x1f\\/:*?"<>|]', '_', name or 'track').strip()
    return name[:120] or 'track'


def run_download(download_id, token, root):
    try:
        entry = REGISTRY.ensure_resolved(token)
    except Exception as err:
        _set_dl(download_id, status='error', message=str(err)); return
    if not entry:
        _set_dl(download_id, status='error', message='曲目已过期，请重新搜索')
        return
    song = entry['song_info']
    url = getattr(song, 'download_url', None)
    if not isinstance(url, str) or not url.startswith('http'):
        _set_dl(download_id, status='error', message='该曲目没有可用的下载地址')
        return

    tmp = None
    try:
        source = SUPPORTED_SOURCES[entry['source']]['short']
        sub = source_dir(root, source)
        ext = str(song.ext or 'mp3').lstrip('.').lower()
        if '.' + ext not in local_library.AUDIO_EXTS:
            raise ValueError('不支持的音频格式')
        fname = f"{_safe_name(str(song.song_name))} - {_safe_name(str(song.singers))}.{ext}"
        path = os.path.join(sub, fname)
        with requests.get(url, headers=entry['headers'], cookies=entry['cookies'],
                          stream=True, timeout=(10, 30), verify=False) as resp:
            resp.raise_for_status()
            total = int(float(resp.headers.get('Content-Length', 0) or 0))
            if total <= 0:
                total = int(getattr(song, 'file_size_bytes', 0) or 0)
            _set_dl(download_id, status='downloading', total=total, downloaded=0,
                    name=fname, path=path)
            done = 0
            last = time.time()
            last_bytes = 0
            with tempfile.NamedTemporaryFile(dir=sub, suffix='.part', delete=False) as fp:
                tmp = fp.name
                for chunk in resp.iter_content(chunk_size=256 * 1024):
                    if not chunk:
                        continue
                    fp.write(chunk)
                    done += len(chunk)
                    now = time.time()
                    if now - last >= 0.25:
                        speed = (done - last_bytes) / (now - last)
                        _set_dl(download_id, downloaded=done, total=total, speed=speed)
                        last, last_bytes = now, done
            if not done:
                raise ValueError('下载内容为空')
            path = publish(tmp, path)
            fname = os.path.basename(path)
            item_id = local_library.remember(path, song)
            _set_dl(download_id, status='done', downloaded=done,
                    total=total or done, speed=0, name=fname, path=path, item_id=item_id)
    except Exception as err:
        _set_dl(download_id, status='error', message=str(err))
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _set_dl(download_id, **fields):
    with DL_LOCK:
        rec = DOWNLOADS.setdefault(download_id, {})
        rec.update(fields)
        rec['updated'] = time.time()


def _get_dl(download_id):
    with DL_LOCK:
        return dict(DOWNLOADS.get(download_id, {}))


# ---------------------------------------------------------------------------
# Flask app + routes
# ---------------------------------------------------------------------------
app = Flask(__name__, static_folder=None)
local_library.register(app, DOWNLOAD_DIR)
settings_store.register(app, os.path.join(HERE, 'settings.json'))
playlists.register(app, os.path.join(HERE, 'playlists.json'))
updater.register(app, settings_store.get)
app_update.register(app, settings_store.get)
deps.register(app)
requests.packages.urllib3.disable_warnings()


@app.before_request
def local_api_only():
    if not request.path.startswith('/api/'):
        return
    origin = request.headers.get('Origin')
    site = request.headers.get('Sec-Fetch-Site')
    if (request.host.split(':', 1)[0] not in ('127.0.0.1', 'localhost')
            or (origin is not None and origin != request.host_url.rstrip('/'))
            or (site and site not in ('same-origin', 'none'))):
        return jsonify({'ok': False, 'error': '仅允许本机同源请求'}), 403


@app.route('/')
def index():
    return send_from_directory(STATIC_DIR, 'index.html')


@app.route('/static/<path:fname>')
def static_files(fname):
    return send_from_directory(STATIC_DIR, fname)


@app.route('/api/sources')
def api_sources():
    enabled = set(settings_store.get().get('enabledSources') or [])
    return jsonify([
        {'id': sid, 'label': SUPPORTED_SOURCES[sid]['label'],
         'short': SUPPORTED_SOURCES[sid]['short'], 'default': SUPPORTED_SOURCES[sid]['default'],
         'enabled': sid in enabled,
         'index_mode': (sid == 'BilibiliMusicClient' and bili_index.INDEX_ENABLED) or source_index.is_index_source(sid)}
        for sid in SOURCE_ORDER
    ])


@app.route('/api/cookies', methods=['GET'])
def api_cookies():
    out = []
    for sid in SOURCE_ORDER:
        meta = SUPPORTED_SOURCES[sid]
        st = cookie_store.status(sid)
        out.append({
            'id': sid, 'label': meta['label'], 'short': meta['short'],
            'index_mode': (sid == 'BilibiliMusicClient' and bili_index.INDEX_ENABLED) or source_index.is_index_source(sid),
            'login_url': cookie_store.login_url(sid, meta['label']),
            'configured': st['configured'], 'count': st['count'], 'names': st['names'],
            'updated_at': st['updated_at'], 'has_media_user_token': st['has_media_user_token'],
        })
    return jsonify({'ok': True, 'sources': out, 'file': 'cookies.json'})


@app.route('/api/cookies/<source>', methods=['POST', 'DELETE'])
def api_cookie_source(source):
    if source not in SUPPORTED_SOURCES:
        return jsonify({'ok': False, 'error': '未知音乐源'}), 404
    if request.method == 'DELETE':
        st = cookie_store.clear(source)
        search_engine.MANAGER.invalidate(source)
        return jsonify({'ok': True, 'status': st})
    data = request.get_json(silent=True) or {}
    try:
        st = cookie_store.set_cookies(source, data.get('cookies', ''))
    except ValueError as err:
        return jsonify({'ok': False, 'error': str(err)}), 400
    search_engine.MANAGER.invalidate(source)
    return jsonify({'ok': True, 'status': st})


@app.route('/api/open-url', methods=['POST'])
def api_open_url():
    data = request.get_json(silent=True) or {}
    url = str(data.get('url') or '')
    allowed = set(cookie_store.LOGIN_URLS.values())
    if not (url in allowed or url.startswith('https://www.bing.com/search?q=')):
        return jsonify({'ok': False, 'error': '不允许打开的链接'}), 400
    try:
        webbrowser.open(url)
    except Exception as err:
        return jsonify({'ok': False, 'error': str(err)}), 500
    return jsonify({'ok': True})


def _query_int(name, default, lo, hi):
    try:
        v = int(float(request.args.get(name, default)))
    except Exception:
        v = default
    return max(lo, min(hi, v))


@app.route('/api/search')
def api_search():
    keyword = (request.args.get('q') or '').strip()
    raw_sources = (request.args.get('sources') or '').strip()
    sources = [s for s in raw_sources.split(',') if s in SUPPORTED_SOURCES]
    cfg = settings_store.get()
    if not sources:
        sources = [s for s in cfg.get('enabledSources', []) if s in SUPPORTED_SOURCES]
    if not keyword:
        return jsonify({'error': '请输入搜索关键词'}), 400
    if not sources:
        return jsonify({'error': '没有启用任何音乐源，请在设置里勾选'}), 400
    scfg = cfg.get('search', {})
    timeout = _query_int('timeout', scfg.get('timeout', 50), 5, 300)
    per_source = _query_int('limit', scfg.get('perSource', 50), 1, 200)
    index_mode = bool(cfg.get('indexMode', True))
    sid = str(request.args.get('sid') or uuid.uuid4().hex[:12])[:64]
    cancel = threading.Event()
    old = ACTIVE_SEARCHES.get(sid)
    if old is not None:
        old.set()
    ACTIVE_SEARCHES[sid] = cancel
    try:
        resolver.clear_pending_background()
    except Exception:
        pass

    def generate():
        try:
            yield 'retry: 10000\n\n'
            for msg in search_stream(keyword, sources, cancel=cancel, timeout=timeout,
                                     per_source=per_source, bili_limit=per_source, index_mode=index_mode):
                yield msg
        finally:
            if ACTIVE_SEARCHES.get(sid) is cancel:
                ACTIVE_SEARCHES.pop(sid, None)

    return Response(generate(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@app.route('/api/search/cancel', methods=['POST'])
def api_search_cancel():
    data = request.get_json(silent=True) or {}
    sid = str(data.get('id') or '')
    ev = ACTIVE_SEARCHES.get(sid)
    if ev is None:
        return jsonify({'ok': False, 'error': '未找到进行中的搜索（可能已经结束）'}), 404
    ev.set()
    return jsonify({'ok': True})


@app.route('/api/events')
def api_events():
    """解析状态推送（SSE）：后台解析完成/失败时实时更新前端的大小、格式与可用状态。"""
    return Response(resolver.update_stream(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@app.post('/api/tracks/touch')
def touch_tracks():
    """Only refresh existing opaque track IDs. No user content or client state is stored."""
    if not request.is_json or not request.content_length or request.content_length > 512 * 1024:
        return '', 400
    tokens = request.get_json(silent=True)
    if not isinstance(tokens, list) or len(tokens) > 20000 or any(
            not isinstance(t, str) or len(t) != 16 for t in tokens):
        return '', 400
    REGISTRY.touch(tokens)
    return '', 204


@app.route('/api/resolve/<token>', methods=['GET', 'POST'])
def api_resolve(token):
    """不阻塞地查询解析状态；pending 时把该曲目提升到后台解析队列最前。"""
    st = resolver.resolve_status(token)
    if st is None:
        return jsonify({'token': token, 'state': 'missing', 'error': '曲目已过期，请重新搜索'}), 404
    if st.get('state') == 'error' and request.args.get('retry') in ('1', 'true'):
        st = resolver.retry_resolution(token) or st
    if st.get('state') == 'pending':
        resolver.submit_resolution(token, priority=1)
        st = resolver.resolve_status(token) or st
    return jsonify(st)


_BILI_PART_TOKENS = {}
_BILI_PART_LOCK = threading.Lock()


@app.route('/api/bili/parts/<token>')
def api_bili_parts(token):
    """查询 B 站视频的分P列表，并为每个分P登记独立的曲目 token（不解析音频）。"""
    entry = REGISTRY.get(token)
    if not entry or entry.get('source') != 'BilibiliMusicClient':
        return jsonify({'ok': False, 'error': '不是 B 站索引曲目'}), 404
    raw = entry.get('index_raw')
    if not isinstance(raw, dict) or not raw.get('bvid'):
        return jsonify({'ok': False, 'error': '缺少 bvid，无法查询分P'}), 400
    if raw.get('_part_cid'):
        raw = raw
    bvid = raw['bvid']
    try:
        client = search_engine.MANAGER.client('BilibiliMusicClient')
        info = bili_index.fetch_bili_pages(client, bvid, raw)
    except Exception as err:
        return jsonify({'ok': False, 'error': str(err)[:240]}), 502
    parts = []
    with _BILI_PART_LOCK:
        for pg in info['pages']:
            cid = pg.get('cid')
            if not cid:
                continue
            key = (bvid, str(cid))
            ptoken = _BILI_PART_TOKENS.get(key)
            if not ptoken or REGISTRY.get(ptoken) is None:
                part_raw = bili_index.build_part_raw(raw, pg, info)
                ptoken = REGISTRY.add_bili_part(part_raw)
                _BILI_PART_TOKENS[key] = ptoken
                if len(_BILI_PART_TOKENS) > 4096:
                    # This is just a reuse index. Active tokens stay valid in REGISTRY.
                    for old_key in list(_BILI_PART_TOKENS)[:512]:
                        del _BILI_PART_TOKENS[old_key]
            e2 = REGISTRY.get(ptoken)
            if not e2:
                continue
            payload = _track_payload(e2['song_info'], ptoken)
            payload.update({'part_no': pg.get('page'), 'part_title': pg.get('part') or '', 'root_title': info['title']})
            if pg.get('duration'):
                payload['duration'] = bili_index._fmt_seconds(pg.get('duration')) or payload.get('duration', '')
            parts.append(payload)
    return jsonify({'ok': True, 'bvid': bvid, 'title': info['title'], 'total': len(parts), 'parts': parts})


@app.route('/api/stream/<token>')
def api_stream(token):
    """Proxy the upstream audio with Range support so <audio> can seek."""
    try:
        entry = REGISTRY.ensure_resolved(token)
    except Exception as err:
        return f'resolve error: {err}', 502
    if not entry:
        return 'expired', 404
    song = entry['song_info']
    url = getattr(song, 'download_url', None)
    if not isinstance(url, str) or not url.startswith('http'):
        return 'no audio url', 404

    upstream_headers = dict(entry['headers'])
    range_header = request.headers.get('Range')
    if range_header:
        upstream_headers['Range'] = range_header

    try:
        up = requests.get(url, headers=upstream_headers, cookies=entry['cookies'],
                          stream=True, timeout=(10, 30), verify=False)
    except Exception as err:
        return f'upstream error: {err}', 502

    ext = (str(song.ext) or 'mp3').lstrip('.').lower()
    resp_headers = {
        'Content-Type': RESULT_EXT_TO_MIME.get(ext, 'application/octet-stream'),
        'Accept-Ranges': 'bytes',
        'Cache-Control': 'no-cache',
    }
    for h in ('Content-Length', 'Content-Range'):
        if h in up.headers:
            resp_headers[h] = up.headers[h]

    def generate():
        try:
            for chunk in up.iter_content(chunk_size=64 * 1024):
                if chunk:
                    yield chunk
        finally:
            up.close()

    return Response(stream_with_context(generate()), status=up.status_code,
                    headers=resp_headers)


@app.route('/api/cover/<token>')
def api_cover(token):
    """Proxy cover art (some hosts block hotlinking / need referer)."""
    entry = REGISTRY.get(token)
    if not entry:
        return '', 404
    url = getattr(entry['song_info'], 'cover_url', None)
    if not isinstance(url, str) or not url.startswith('http'):
        return '', 404
    try:
        up = requests.get(url, headers={'User-Agent': entry['headers'].get('User-Agent', 'Mozilla/5.0')},
                          timeout=(10, 20), verify=False)
        return Response(up.content, status=up.status_code,
                        headers={'Content-Type': up.headers.get('Content-Type', 'image/jpeg'),
                                 'Cache-Control': 'public, max-age=86400'})
    except Exception:
        return '', 502


@app.route('/api/lyric/<token>')
def api_lyric(token):
    entry = REGISTRY.get(token)
    if not entry:
        return jsonify({'lyric': ''})
    return jsonify({'lyric': getattr(entry['song_info'], 'lyric', '') or ''})


@app.route('/api/download', methods=['POST'])
def api_download():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('token'), str):
        return jsonify({'error': '缺少曲目标识'}), 400
    token = data.get('token')
    entry = REGISTRY.get(token)
    if not entry:
        return jsonify({'error': '曲目已过期，请重新搜索'}), 404
    download_id = uuid.uuid4().hex[:16]
    _set_dl(download_id, status='starting', downloaded=0, total=0,
            name=str(entry['song_info'].song_name))
    root = settings_store.get()['downloadDir']
    threading.Thread(target=run_download, args=(download_id, token, root), daemon=True).start()
    return jsonify({'download_id': download_id})


@app.route('/api/download/<download_id>/progress')
def api_download_progress(download_id):
    def generate():
        yield 'retry: 10000\n\n'
        while True:
            rec = _get_dl(download_id)
            if not rec:
                yield 'event: error\ndata: {"message":"unknown download"}\n\n'
                return
            yield f'event: progress\ndata: {json.dumps(rec, ensure_ascii=False)}\n\n'
            if rec.get('status') in ('done', 'error'):
                return
            time.sleep(0.3)

    return Response(generate(), mimetype='text/event-stream',
                    headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@app.route('/api/file/<download_id>')
def api_file(download_id):
    rec = _get_dl(download_id)
    if not rec or rec.get('status') != 'done' or not rec.get('path'):
        return 'not ready', 404
    path = local_library.resolve_item(rec.get('item_id'))
    if not path or path != rec['path']:
        return 'not found', 404
    return send_from_directory(os.path.dirname(path), os.path.basename(path), as_attachment=True)


def _resolve_port():
    """端口优先级：环境变量 PORT > webplayer/port.txt（首次自动选高位空闲端口并写入）。"""
    env = os.environ.get('PORT')
    if env:
        try:
            p = int(env)
            if 1024 <= p <= 65535:
                return p
        except Exception:
            pass
    port_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'port.txt')
    try:
        with open(port_file, 'r', encoding='utf-8') as fp:
            p = int(fp.read().strip())
        if 1024 <= p <= 65535:
            return p
    except Exception:
        pass
    import random
    import socket
    for _ in range(30):
        p = random.randint(20000, 60000)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(('127.0.0.1', p))
            except OSError:
                continue
        try:
            with open(port_file, 'w', encoding='utf-8') as fp:
                fp.write(str(p))
        except Exception:
            pass
        return p
    return 5000


if __name__ == '__main__':
    delay = os.environ.get('MUSICDL_RESTART_DELAY')
    if delay:
        try:
            time.sleep(float(delay))
        except Exception:
            pass
    port = _resolve_port()
    updater.start_auto_check(settings_store.get)
    app_update.auto(settings_store.get())
    print(f'\n  🎵  Music player running at  http://127.0.0.1:{port}\n')
    app.run(host='127.0.0.1', port=port, threaded=True, debug=False)
