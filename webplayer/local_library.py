"""已下载曲库：把 downloads/ 目录里的音频文件变成可浏览、可播放、可删除的本地音乐库。

提供：
  GET    /api/library                  列出已下载音频（歌名/歌手/时长/大小/来源）
  GET    /api/local/<id>               流式播放（send_file conditional=True，支持 Range/206 拖动）
  GET    /api/local/<id>?download=1    作为附件另存到浏览器下载目录
  GET    /api/library/<id>/lyric       读取下载时保存的歌词
  DELETE /api/library/<id>             删除本地文件
  POST   /api/library/reveal           在资源管理器里打开下载目录

默认目录沿用相对路径 ID。其他目录只公开本应用有登记且文件身份未变的下载。
"""
import base64
import json
import mimetypes
import os
import subprocess
import sys
import threading
import uuid

import settings_store
from download_paths import checked_dir, local_path

from flask import Blueprint, jsonify, request, send_file

AUDIO_EXTS = {
    '.mp3', '.flac', '.m4a', '.aac', '.wav', '.ogg', '.opus', '.ape',
    '.alac', '.wma', '.mp4', '.webm', '.dsf', '.wv', '.aiff', '.ape',
}
LOSSLESS = {'flac', 'wav', 'ape', 'alac', 'dsf', 'wv', 'aiff'}

_root = None
_meta_file = None
_cache = {}
_cache_lock = threading.Lock()
_meta_lock = threading.Lock()


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _enc(rel):
    return base64.urlsafe_b64encode(rel.encode('utf-8')).decode('ascii').rstrip('=')


def _identity(st):
    return [st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size]


def _registered(info):
    if not isinstance(info, dict):
        return None
    try:
        path = local_path(info.get('path'))
        if (os.path.splitext(path)[1].lower() in AUDIO_EXTS
                and os.path.normcase(os.path.realpath(path)) == os.path.normcase(path)
                and os.path.isfile(path) and _identity(os.stat(path)) == info.get('identity')):
            return path
    except (OSError, ValueError):
        pass
    return None


def resolve_item(token):
    if not token or len(token) > 2048:
        return None
    if token.startswith('x.'):
        with _meta_lock:
            return _registered(_load_meta().get(token))
    try:
        rel = base64.urlsafe_b64decode(token + '=' * (-len(token) % 4)).decode('utf-8')
    except Exception:
        return None
    parts = rel.replace('\\', '/').split('/')
    if not rel or _enc(rel) != token or ':' in rel or '\0' in rel or any(p in ('', '.', '..') for p in parts):
        return None
    root_real = os.path.realpath(_root)
    full = os.path.join(root_real, *parts)
    if os.path.normcase(os.path.realpath(full)) != os.path.normcase(full):
        return None
    try:
        if os.path.commonpath([root_real, full]) != root_real:
            return None
    except ValueError:
        return None
    return full


def _fmt_size(n):
    if n >= 1048576:
        return f'{n / 1048576:.1f} MB'
    if n >= 1024:
        return f'{n / 1024:.0f} KB'
    return f'{n} B'


def _fmt_dur(sec):
    try:
        sec = float(sec)
    except Exception:
        return ''
    if sec <= 0:
        return ''
    sec = int(round(sec))
    return f'{sec // 60}:{sec % 60:02d}'


def _ffprobe_duration(path):
    """部分从 DASH 流直接保存的 m4a 没有容器时长，mutagen 读不到时退回 ffprobe。"""
    try:
        import shutil
        exe = shutil.which('ffprobe')
        if not exe:
            return ''
        flags = 0x08000000 if os.name == 'nt' else 0  # CREATE_NO_WINDOW
        cp = subprocess.run(
            [exe, '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=nw=1:nk=1', path],
            capture_output=True, text=True, timeout=6, creationflags=flags)
        if cp.returncode == 0 and cp.stdout.strip():
            return _fmt_dur(float(cp.stdout.strip().splitlines()[0]))
    except Exception:
        pass
    return ''


def _load_meta():
    try:
        with open(_meta_file, 'r', encoding='utf-8') as fp:
            data = json.load(fp)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_meta(data):
    tmp = _meta_file + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fp:
        json.dump(data, fp, ensure_ascii=False, indent=1)
    os.replace(tmp, _meta_file)


def _meta_key(path, item_id):
    if item_id.startswith('x.'):
        return item_id
    return os.path.relpath(path, _root).replace('\\', '/')


def remember(path, song):
    """Register completed files without granting access to siblings in a custom directory."""
    info = {
        'title': str(getattr(song, 'song_name', '') or ''),
        'artist': str(getattr(song, 'singers', '') or ''),
        'album': str(getattr(song, 'album', '') or ''),
        'lyric': str(getattr(song, 'lyric', '') or '')[:200000],
    }
    try:
        default = os.path.normcase(os.path.commonpath([path, _root])) == os.path.normcase(_root)
    except ValueError:  # Another drive.
        default = False
    if default:
        key = os.path.relpath(path, _root).replace('\\', '/')
        item_id = _enc(key)
    else:
        key = item_id = 'x.' + uuid.uuid4().hex
        info.update(path=path, identity=_identity(os.stat(path)))
    with _meta_lock:
        data = _load_meta()
        data[key] = info
        _save_meta(data)
    return item_id


def _meta(path, rel, st, item_id, sidecar):
    key = (item_id, st.st_mtime_ns, st.st_size)
    with _cache_lock:
        hit = _cache.get(path)
        if hit and hit[0] == key:
            return hit[1]

    ext = os.path.splitext(path)[1].lower().lstrip('.')
    stem = os.path.splitext(os.path.basename(path))[0]
    song_name, singers = stem, ''
    if ' - ' in stem:
        song_name, singers = stem.rsplit(' - ', 1)

    duration = ''
    album_tag = ''
    title_tag = artist_tag = ''
    try:
        from mutagen import File as _MutagenFile
        mf = _MutagenFile(path, easy=True)
        if mf is not None:
            info = getattr(mf, 'info', None)
            length = getattr(info, 'length', None) if info is not None else None
            if length:
                duration = _fmt_dur(length)
            tags = mf.tags or {}

            def _tag(k):
                try:
                    v = tags.get(k)
                except Exception:
                    return ''
                if isinstance(v, (list, tuple)):
                    v = v[0] if v else ''
                return str(v).strip() if v else ''

            title_tag, artist_tag, album_tag = _tag('title'), _tag('artist'), _tag('album')
    except Exception:
        pass

    if not duration:
        duration = _ffprobe_duration(path)

    if sidecar.get('title'):
        song_name = sidecar['title']
    elif title_tag:
        song_name = title_tag
    if sidecar.get('artist'):
        singers = sidecar['artist']
    elif artist_tag:
        singers = artist_tag
    if sidecar.get('album'):
        album_tag = sidecar['album']

    folder = os.path.dirname(rel).replace('\\', '/').split('/')[0] if os.path.dirname(rel) else ''
    item = {
        'id': item_id,
        'file_name': os.path.basename(path),
        'song_name': str(song_name).strip() or stem,
        'singers': str(singers).strip() or '本地文件',
        'album': album_tag or folder or '本地',
        'ext': ext,
        'size': st.st_size,
        'file_size': _fmt_size(st.st_size),
        'duration': duration,
        'source': folder or '本地',
        'source_label': folder or '本地',
        'lossless': ext in LOSSLESS,
        'has_lyric': bool(sidecar.get('lyric')),
        'mtime': int(st.st_mtime),
    }
    with _cache_lock:
        _cache[path] = (key, item)
    return item


def list_items():
    items = []
    with _meta_lock:
        records = _load_meta()
    for key, info in records.items():
        if not key.startswith('x.'):
            continue
        full = _registered(info)
        if full:
            try:
                rel = os.path.join(os.path.basename(os.path.dirname(full)), os.path.basename(full))
                items.append(_meta(full, rel, os.stat(full), key, info))
            except OSError:
                continue
    for dirpath, dirnames, filenames in os.walk(_root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith('.')
                            and not os.path.islink(os.path.join(dirpath, d))
                            and not getattr(os.path, 'isjunction', lambda p: False)(os.path.join(dirpath, d)))
        for fn in sorted(filenames):
            if fn.startswith('.') or fn.lower().endswith(('.part', '.tmp', '.crdownload')):
                continue
            if os.path.splitext(fn)[1].lower() not in AUDIO_EXTS:
                continue
            full = os.path.join(dirpath, fn)
            if os.path.islink(full):
                continue
            try:
                st = os.stat(full)
            except OSError:
                continue
            if st.st_size <= 0:
                continue
            rel = os.path.relpath(full, _root).replace('\\', '/')
            try:
                items.append(_meta(full, rel, st, _enc(rel), records.get(rel) or {}))
            except Exception:
                continue
    items.sort(key=lambda x: x['mtime'], reverse=True)
    return items


# ---------------------------------------------------------------------------
# routes
# ---------------------------------------------------------------------------
def register(app, download_dir):
    global _root, _meta_file
    _root = os.path.abspath(download_dir)
    os.makedirs(_root, exist_ok=True)
    _meta_file = os.path.join(os.path.dirname(_root), 'library_meta.json')
    bp = Blueprint('local_library', __name__, url_prefix='/api')

    @bp.route('/library', methods=['GET'])
    def api_library():
        return jsonify({'dir': settings_store.get()['downloadDir'], 'items': list_items()})

    @bp.route('/library/reveal', methods=['POST'])
    def api_library_reveal():
        try:
            folder = checked_dir(settings_store.get()['downloadDir'])
            if sys.platform.startswith('win'):
                os.startfile(folder)  # noqa: S606 - 仅打开本地下载目录
            elif sys.platform == 'darwin':
                subprocess.Popen(['open', folder])
            else:
                subprocess.Popen(['xdg-open', folder])
            return jsonify({'ok': True})
        except Exception as err:
            return jsonify({'ok': False, 'error': str(err)}), 500

    @bp.route('/local/<item_id>')
    def api_local(item_id):
        path = resolve_item(item_id)
        if not path or not os.path.isfile(path):
            return jsonify({'error': '文件不存在'}), 404
        if os.path.splitext(path)[1].lower() not in AUDIO_EXTS:
            return jsonify({'error': '不支持的文件类型'}), 403
        mime = mimetypes.guess_type(path)[0] or 'application/octet-stream'
        if mime == 'audio/x-m4a':
            mime = 'audio/mp4'
        as_dl = request.args.get('download') in ('1', 'true')
        # conditional=True：Werkzeug 自动处理 Range 请求（206 Partial Content），<audio> 可以拖动进度。
        return send_file(path, mimetype=mime, as_attachment=as_dl,
                         download_name=os.path.basename(path), conditional=True, max_age=0)

    @bp.route('/library/<item_id>/lyric', methods=['GET'])
    def api_local_lyric(item_id):
        path = resolve_item(item_id)
        if not path:
            return jsonify({'lyric': ''})
        rel = _meta_key(path, item_id)
        with _meta_lock:
            data = _load_meta()
        info = data.get(rel) or {}
        return jsonify({'lyric': info.get('lyric') or ''})

    @bp.route('/library/<item_id>', methods=['DELETE'])
    def api_library_delete(item_id):
        path = resolve_item(item_id)
        if not path or not os.path.isfile(path):
            return jsonify({'ok': False, 'error': '文件不存在或已删除'}), 404
        if os.path.splitext(path)[1].lower() not in AUDIO_EXTS:
            return jsonify({'ok': False, 'error': '不支持的文件类型'}), 403
        rel = _meta_key(path, item_id)
        try:
            os.remove(path)
        except Exception as err:
            return jsonify({'ok': False, 'error': str(err)}), 500
        with _cache_lock:
            _cache.pop(path, None)
        with _meta_lock:
            data = _load_meta()
            if rel in data:
                data.pop(rel, None)
                _save_meta(data)
        if item_id.startswith('x.'):
            return jsonify({'ok': True})
        parent = os.path.dirname(path)
        try:
            if os.path.abspath(parent) != os.path.abspath(_root) and not os.listdir(parent):
                os.rmdir(parent)
        except OSError:
            pass
        return jsonify({'ok': True})

    app.register_blueprint(bp)
