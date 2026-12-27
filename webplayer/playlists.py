"""用户自建播放列表（持久化到 webplayer/playlists.json）。

播放列表按加入顺序（索引）播放：
  - 曲目已下载：自动改用本地文件播放（/api/local/<id>）；
  - 未下载：B 站索引条目按原始搜索数据重新懒解析；其他源按保存的直链快照重建；
  - 支持新建、重命名、删除列表，增删曲目；每次列出时实时标注是否已下载。
"""
import copy
import json
import os
import threading
import time
import uuid
from types import SimpleNamespace

from flask import Blueprint, jsonify, redirect, request

import local_library
import search_engine
import source_index
from sources_config import SUPPORTED_SOURCES

_lock = threading.RLock()
_file = None
_data = None

LOSSLESS_EXTS = {'flac', 'wav', 'ape', 'alac', 'dsf'}


def init(path):
    global _file, _data
    _file = path
    _data = {'version': 1, 'playlists': []}
    try:
        with open(path, 'r', encoding='utf-8') as fp:
            raw = json.load(fp)
        if isinstance(raw, dict) and isinstance(raw.get('playlists'), list):
            _data = raw
    except Exception:
        pass


def _save():
    tmp = _file + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fp:
        json.dump(_data, fp, ensure_ascii=False, indent=1)
    os.replace(tmp, _file)


def _now():
    return int(time.time() * 1000)


def _key(title, artist):
    return str(title or '').strip().lower() + '|' + str(artist or '').strip().lower()


def _find(pid):
    for pl in _data['playlists']:
        if pl.get('id') == pid:
            return pl
    return None


def _locate_local(item, local_by_id, local_by_key):
    lid = item.get('localId')
    if lid and lid in local_by_id:
        return local_by_id[lid]
    return local_by_key.get(_key(item.get('title'), item.get('artist')))


def _public_playlist(pl, local_by_id=None, local_by_key=None):
    if local_by_id is None or local_by_key is None:
        local_by_id, local_by_key = _local_maps()
    items = []
    for it in pl.get('items', []):
        pub = {k: v for k, v in it.items() if k not in ('biliRaw', 'indexRaw', 'remote', 'localId')}
        loc = _locate_local(it, local_by_id, local_by_key)
        pub['downloaded'] = bool(loc)
        items.append(pub)
    return {'id': pl.get('id'), 'name': pl.get('name'), 'createdAt': pl.get('createdAt'),
            'updatedAt': pl.get('updatedAt'), 'items': items}


def _local_maps():
    by_id, by_key = {}, {}
    try:
        for it in local_library.list_items():
            by_id[it['id']] = it
            by_key[_key(it.get('song_name'), it.get('singers'))] = it
    except Exception:
        pass
    return by_id, by_key


def _descriptor_from_token(token):
    """把 REGISTRY 里的搜索曲目转成可持久化的播放列表条目（不含易失 token）。"""
    entry = search_engine.REGISTRY.get(token)
    if not entry:
        return None, '曲目已过期，请重新搜索后再加入'
    song = entry.get('song_info')
    source_key = entry.get('source', '')
    meta = SUPPORTED_SOURCES.get(source_key, {})
    ext = str(getattr(song, 'ext', '') or '').lower().lstrip('.')
    item = {
        'id': uuid.uuid4().hex[:12],
        'title': str(getattr(song, 'song_name', '') or '未知曲目'),
        'artist': str(getattr(song, 'singers', '') or ''),
        'album': str(getattr(song, 'album', '') or ''),
        'source': meta.get('short', source_key),
        'sourceKey': source_key,
        'ext': ext,
        'duration': str(getattr(song, 'duration', '') or ''),
        'fileSize': str(getattr(song, 'file_size', '') or ''),
        'lossless': ext in LOSSLESS_EXTS,
        'coverUrl': str(getattr(song, 'cover_url', '') or ''),
        'addedAt': _now(),
    }
    raw = entry.get('index_raw')
    if raw and source_key == 'BilibiliMusicClient':
        item['biliRaw'] = raw
    elif raw:
        item['indexRaw'] = raw
    else:
        url = getattr(song, 'download_url', None)
        if isinstance(url, str) and url.startswith('http'):
            item['remote'] = {
                'url': url,
                'headers': entry.get('headers') or {},
                'fileSizeBytes': int(getattr(song, 'file_size_bytes', 0) or 0),
            }
    return item, None


def register(app, playlists_path):
    init(playlists_path)
    bp = Blueprint('playlists_api', __name__, url_prefix='/api')

    @bp.route('/playlists', methods=['GET'])
    def api_list():
        with _lock:
            local_by_id, local_by_key = _local_maps()
            out = [_public_playlist(pl, local_by_id, local_by_key) for pl in _data['playlists']]
        return jsonify({'playlists': out})

    @bp.route('/playlists', methods=['POST'])
    def api_create():
        body = request.get_json(silent=True) or {}
        name = str(body.get('name') or '').strip()[:60]
        if not name:
            return jsonify({'ok': False, 'error': '播放列表名称不能为空'}), 400
        with _lock:
            if any(pl.get('name') == name for pl in _data['playlists']):
                return jsonify({'ok': False, 'error': '已有同名播放列表'}), 409
            pl = {'id': uuid.uuid4().hex[:12], 'name': name, 'createdAt': _now(), 'updatedAt': _now(), 'items': []}
            _data['playlists'].append(pl)
            _save()
            pub = _public_playlist(pl, {}, {})
        return jsonify({'ok': True, 'playlist': pub})

    @bp.route('/playlists/<pid>', methods=['PATCH'])
    def api_rename(pid):
        body = request.get_json(silent=True) or {}
        name = str(body.get('name') or '').strip()[:60]
        if not name:
            return jsonify({'ok': False, 'error': '名称不能为空'}), 400
        with _lock:
            pl = _find(pid)
            if not pl:
                return jsonify({'ok': False, 'error': '播放列表不存在'}), 404
            if any(x.get('name') == name and x.get('id') != pid for x in _data['playlists']):
                return jsonify({'ok': False, 'error': '已有同名播放列表'}), 409
            pl['name'] = name
            pl['updatedAt'] = _now()
            _save()
            pub = _public_playlist(pl)
        return jsonify({'ok': True, 'playlist': pub})

    @bp.route('/playlists/<pid>', methods=['DELETE'])
    def api_delete(pid):
        with _lock:
            pl = _find(pid)
            if not pl:
                return jsonify({'ok': False, 'error': '播放列表不存在'}), 404
            _data['playlists'] = [x for x in _data['playlists'] if x.get('id') != pid]
            _save()
        return jsonify({'ok': True})

    @bp.route('/playlists/<pid>/items', methods=['POST'])
    def api_add_item(pid):
        body = request.get_json(silent=True) or {}
        token = body.get('token')
        if not token:
            return jsonify({'ok': False, 'error': '缺少曲目标识'}), 400
        with _lock:
            pl = _find(pid)
            if not pl:
                return jsonify({'ok': False, 'error': '播放列表不存在'}), 404
            item, err = _descriptor_from_token(token)
            if err:
                return jsonify({'ok': False, 'error': err}), 404
            k = _key(item['title'], item['artist'])
            if any(_key(x.get('title'), x.get('artist')) == k for x in pl['items']):
                return jsonify({'ok': False, 'error': '这首歌已经在播放列表里了', 'duplicate': True}), 409
            # 若已经下载过，记录本地文件引用（实际播放时仍会按标题/歌手动态匹配）
            local_by_id, local_by_key = _local_maps()
            loc = local_by_key.get(k)
            if loc:
                item['localId'] = loc['id']
            pl['items'].append(item)
            pl['updatedAt'] = _now()
            _save()
            pub = _public_playlist(pl, local_by_id, local_by_key)
        return jsonify({'ok': True, 'playlist': pub})

    @bp.route('/playlists/<pid>/items/<iid>', methods=['DELETE'])
    def api_remove_item(pid, iid):
        with _lock:
            pl = _find(pid)
            if not pl:
                return jsonify({'ok': False, 'error': '播放列表不存在'}), 404
            before = len(pl['items'])
            pl['items'] = [x for x in pl['items'] if x.get('id') != iid]
            if len(pl['items']) == before:
                return jsonify({'ok': False, 'error': '曲目不存在'}), 404
            pl['updatedAt'] = _now()
            _save()
            pub = _public_playlist(pl)
        return jsonify({'ok': True, 'playlist': pub})

    @bp.route('/playlists/<pid>/items/<iid>/move', methods=['POST'])
    def api_move_item(pid, iid):
        body = request.get_json(silent=True) or {}
        direction = -1 if body.get('dir') == 'up' else 1
        with _lock:
            pl = _find(pid)
            if not pl:
                return jsonify({'ok': False, 'error': '播放列表不存在'}), 404
            items = pl['items']
            idx = next((i for i, x in enumerate(items) if x.get('id') == iid), -1)
            if idx < 0:
                return jsonify({'ok': False, 'error': '曲目不存在'}), 404
            j = idx + direction
            if 0 <= j < len(items):
                items[idx], items[j] = items[j], items[idx]
                pl['updatedAt'] = _now()
                _save()
            pub = _public_playlist(pl)
        return jsonify({'ok': True, 'playlist': pub})

    @bp.route('/playlist/stream/<pid>/<iid>')
    @bp.route('/playlists/<pid>/items/<iid>/token', methods=['POST'])
    def api_stream_item(pid, iid):
        """GET follows the playback URL, POST returns a fresh token for the download queue."""
        for_download = request.method == 'POST'

        def registered(token):
            if for_download:
                return jsonify({'token': token})
            return redirect('/api/stream/' + token, code=302)

        with _lock:
            pl = _find(pid)
            item = None
            if pl:
                item = next((x for x in pl.get('items', []) if x.get('id') == iid), None)
            item = copy.deepcopy(item) if item else None
        if not item:
            return jsonify({'error': '歌单曲目不存在，请刷新歌单'}), 404
        # 1) 已下载（或后来才下载完）→ 本地文件
        local_by_id, local_by_key = _local_maps()
        loc = _locate_local(item, local_by_id, local_by_key)
        if loc:
            if for_download:
                return jsonify({'downloaded': True, 'error': '这首歌已在本地曲库中'}), 409
            return redirect('/api/local/' + loc['id'], code=302)
        # 2) B 站索引条目：用保存的原始搜索结果重新懒解析
        raw = item.get('biliRaw')
        if isinstance(raw, dict) and raw.get('bvid'):
            try:
                token = search_engine.REGISTRY.add_index(raw, 'BilibiliMusicClient')
                return registered(token)
            except Exception:
                return jsonify({'error': '无法恢复歌单曲目，请重新搜索后再试'}), 502
        # 2.5) 其他源的索引条目：用保存的原始搜索结果重建元数据桩，点播时再懒解析
        raw_generic = item.get('indexRaw')
        source_key = item.get('sourceKey', '')
        if isinstance(raw_generic, dict) and source_index.is_index_source(source_key):
            try:
                stub = source_index.build_stub_from_raw(source_key, raw_generic)
                token = search_engine.REGISTRY.add_generic_index(raw_generic, source_key, stub)
                return registered(token)
            except Exception:
                return jsonify({'error': '无法恢复歌单曲目，请重新搜索后再试'}), 502
        # 3) 其他源的直链快照
        remote = item.get('remote')
        if isinstance(remote, dict) and str(remote.get('url', '')).startswith('http'):
            song = SimpleNamespace(
                source=item.get('sourceKey', ''), song_name=item.get('title', '未知曲目'),
                singers=item.get('artist', ''), album=item.get('album', ''),
                ext=item.get('ext') or 'mp3', file_size=item.get('fileSize', ''),
                file_size_bytes=int(remote.get('fileSizeBytes') or 0),
                duration=item.get('duration', ''), cover_url=item.get('coverUrl', ''),
                lyric='', download_url=remote['url'],
            )
            token = search_engine.REGISTRY.add_snapshot(song, item.get('sourceKey', ''), headers=remote.get('headers') or {})
            return registered(token)
        return jsonify({'error': '歌单曲目没有可用音源，请重新搜索后再加入'}), 404

    @bp.route('/playlist/lyric/<pid>/<iid>')
    def api_item_lyric(pid, iid):
        with _lock:
            pl = _find(pid)
            item = next((x for x in pl.get('items', []) if x.get('id') == iid), None) if pl else None
            item = copy.deepcopy(item) if item else None
        if not item:
            return jsonify({'lyric': ''})
        local_by_id, local_by_key = _local_maps()
        loc = _locate_local(item, local_by_id, local_by_key)
        if loc:
            try:
                _, rel_list = None, None
                # 读取本地旁路索引中的歌词
                import json as _json
                meta_path = os.path.join(os.path.dirname(_file), 'library_meta.json')
                with open(meta_path, 'r', encoding='utf-8') as fp:
                    data = _json.load(fp)
                for k, v in data.items():
                    if isinstance(v, dict) and v.get('title') == loc.get('song_name') and v.get('artist') == loc.get('singers'):
                        return jsonify({'lyric': v.get('lyric') or ''})
            except Exception:
                pass
        return jsonify({'lyric': ''})

    app.register_blueprint(bp)
