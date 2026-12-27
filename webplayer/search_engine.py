"""musicdl 搜索与曲目注册表（从 app.py 拆出，便于维护与取消搜索）。"""
import json
import os
import queue
import threading
import time
import uuid

from musicdl import musicdl

import bili_index
import source_index
import source_generic
import resolver
import cookie_store
from sources_config import SUPPORTED_SOURCES, SOURCE_ORDER

# 旧环境变量仍兼容；网页设置里的滑块会按每次搜索传入覆盖值。
SEARCH_SIZE_PER_SOURCE = int(os.environ.get('MUSICDL_SEARCH_SIZE', '30'))
PER_SOURCE_TIMEOUT = int(os.environ.get('MUSICDL_SOURCE_TIMEOUT', '50'))


class ClientManager:
    """按源懒加载 MusicClient；搜索数量变化时按需重建对应客户端。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._clients = {}
        self._sizes = {}

    def client(self, source, size=None):
        size = max(1, min(200, int(size or SEARCH_SIZE_PER_SOURCE)))
        with self._lock:
            client = self._clients.get(source)
            if client is not None and self._sizes.get(source) == size:
                return client
            cfg = {source: {'search_size_per_source': size, 'disable_print': True}}
            cookies = cookie_store.get_cookies(source)
            if cookies:
                share = dict(cookies)
                cfg[source].update({'default_search_cookies': share, 'default_parse_cookies': dict(share), 'default_download_cookies': dict(share)})
            manager = musicdl.MusicClient(music_sources=[source], init_music_clients_cfg=cfg)
            client = manager.music_clients[source]
            self._clients[source] = client
            self._sizes[source] = size
            return client

    def invalidate(self, source=None):
        """Cookie 更新后让对应客户端（或全部客户端）下次按新配置重建。"""
        with self._lock:
            if source:
                self._clients.pop(source, None)
                self._sizes.pop(source, None)
            else:
                self._clients.clear()
                self._sizes.clear()


MANAGER = ClientManager()


class TrackRegistry:
    """内存中的曲目表：token -> SongInfo（或 B 站索引原始数据 + 懒解析状态）。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._tracks = {}
        self._last_used = {}
        self._next_sweep = 0.0

    def _prune_locked(self, now):
        # Every page refreshes its own visible results and queue every two minutes.
        # Leave a grace period for throttled windows, in-flight searches and downloads.
        if now < self._next_sweep:
            return
        self._next_sweep = now + 60
        cutoff = now - (12 * 60 if len(self._tracks) > 3000 else 45 * 60)
        stale = [key for key, used in self._last_used.items()
                 if used < cutoff and self._tracks[key].get('resolve_state') != 'resolving']
        for key in stale:
            del self._tracks[key]
            del self._last_used[key]

    def touch(self, tokens):
        with self._lock:
            now = time.monotonic()
            for key in tokens:
                if key in self._tracks:
                    self._last_used[key] = now
            self._prune_locked(now)

    def _register(self, token, entry):
        with self._lock:
            now = time.monotonic()
            self._prune_locked(now)
            self._tracks[token] = entry
            self._last_used[token] = now

    def add(self, song_info, source):
        token = uuid.uuid4().hex[:16]
        client = MANAGER.client(source)
        headers = dict(getattr(client, 'default_download_headers', {}) or {})
        headers.update(dict(getattr(song_info, 'default_download_headers', {}) or {}))
        cookies = dict(getattr(client, 'default_download_cookies', {}) or {})
        cookies.update(dict(getattr(song_info, 'default_download_cookies', {}) or {}))
        self._register(token, {'song_info': song_info, 'source': source, 'headers': headers, 'cookies': cookies})
        return token

    def add_snapshot(self, song_info, source, headers=None, cookies=None):
        """用播放列表里保存的快照（直链/字段）重建一个可流式播放的条目。"""
        token = uuid.uuid4().hex[:16]
        self._register(token, {
            'song_info': song_info, 'source': source,
            'headers': dict(headers or {}), 'cookies': dict(cookies or {}),
        })
        return token

    def add_index(self, raw, source):
        """B站索引模式：登记一条仅含搜索元数据的曲目，音频直链等到点播/下载时再解析。"""
        token = uuid.uuid4().hex[:16]
        client = MANAGER.client(source)
        is_part = bool(source == 'BilibiliMusicClient' and isinstance(raw, dict) and raw.get('_part_cid'))
        entry = {
            'song_info': bili_index.metadata_from_part_raw(raw) if is_part else bili_index.metadata_from_raw(raw),
            'source': source,
            'headers': dict(getattr(client, 'default_download_headers', {}) or {}),
            'cookies': dict(getattr(client, 'default_download_cookies', {}) or {}),
            'index_raw': raw, 'resolved': False, 'resolve_lock': threading.Lock(),
            'resolve_state': 'pending', 'resolve_error': '',
        }
        if is_part:
            entry['index_kind'] = 'bili_part'
        self._register(token, entry)
        resolver.submit_resolution(token)
        return token

    def add_bili_part(self, raw):
        """登记一个 B 站分P为独立曲目（按需解析，不自动进入后台队列）。"""
        token = uuid.uuid4().hex[:16]
        client = MANAGER.client('BilibiliMusicClient')
        entry = {
            'song_info': bili_index.metadata_from_part_raw(raw),
            'source': 'BilibiliMusicClient',
            'headers': dict(getattr(client, 'default_download_headers', {}) or {}),
            'cookies': dict(getattr(client, 'default_download_cookies', {}) or {}),
            'index_raw': raw, 'index_kind': 'bili_part', 'resolved': False, 'resolve_lock': threading.Lock(),
            'resolve_state': 'pending', 'resolve_error': '',
        }
        self._register(token, entry)
        return token

    def add_generic_index(self, raw, source, song_info):
        """非 B 站索引模式：保存原始搜索结果 + 元数据桩，点播/下载时再调用原版解析器。"""
        token = uuid.uuid4().hex[:16]
        client = MANAGER.client(source)
        entry = {
            'song_info': song_info,
            'source': source,
            'headers': dict(getattr(client, 'default_download_headers', {}) or {}),
            'cookies': dict(getattr(client, 'default_download_cookies', {}) or {}),
            'index_raw': raw, 'index_kind': 'generic', 'resolved': False, 'resolve_lock': threading.Lock(),
            'resolve_state': 'pending', 'resolve_error': '',
        }
        self._register(token, entry)
        resolver.submit_resolution(token)
        return token

    def ensure_resolved(self, token):
        """索引条目在播放/下载前按需解析一次，之后复用同一个 SongInfo（含直链）。"""
        entry = self.get(token)
        if not entry or 'index_raw' not in entry:
            return entry
        with entry['resolve_lock']:
            if not entry['resolved']:
                entry['resolve_state'] = 'resolving'
                entry['resolve_error'] = ''
                resolver.broadcast_update(resolver.state_payload(token, entry))
                try:
                    if entry['source'] == 'BilibiliMusicClient' and entry.get('index_kind') == 'bili_part':
                        song = bili_index.resolve_bili_part(MANAGER.client(entry['source']), entry['index_raw'])
                    elif entry['source'] == 'BilibiliMusicClient' and entry.get('index_kind') != 'generic':
                        song = bili_index.resolve_bili_song(MANAGER.client(entry['source']), entry['index_raw'])
                    else:
                        song = source_index.resolve_index_song(MANAGER.client(entry['source']), entry['source'], entry['index_raw'])
                except Exception as err:
                    entry['resolve_state'] = 'error'
                    entry['resolve_error'] = str(err)[:300]
                    resolver.broadcast_update(resolver.state_payload(token, entry))
                    raise
                entry['song_info'], entry['resolved'] = song, True
                entry['resolve_state'] = 'resolved'
                resolver.broadcast_update(resolver.state_payload(token, entry))
            return entry

    def get(self, token):
        with self._lock:
            entry = self._tracks.get(token)
            if entry is not None:
                self._last_used[token] = time.monotonic()
            return entry


REGISTRY = TrackRegistry()
resolver.attach(REGISTRY)


class _NullProgress:
    """A no-op stand-in for rich.Progress so we can call musicdl's `_search`."""

    def add_task(self, *a, **k): return 0
    def update(self, *a, **k): pass
    def advance(self, *a, **k): pass
    def __getattr__(self, _): return lambda *a, **k: None


def _track_payload(song_info, token):
    """Serialize a SongInfo into the minimal JSON the frontend needs."""
    def s(v):
        return '' if v is None else str(v)
    ext = s(song_info.ext).lower().lstrip('.')
    entry = REGISTRY.get(token) or {}
    return {
        'token': token,
        'resolve_state': entry.get('resolve_state') or ('pending' if 'index_raw' in entry else 'resolved'),
        'source_id': s(getattr(song_info, 'source', '')),
        'source': SUPPORTED_SOURCES.get(s(song_info.source), {}).get('short', s(song_info.source)),
        'source_label': SUPPORTED_SOURCES.get(s(song_info.source), {}).get('label', s(song_info.source)),
        'song_name': s(song_info.song_name) or '未知曲目',
        'singers': s(song_info.singers) or '未知艺人',
        'album': s(song_info.album),
        'ext': ext,
        'file_size': s(song_info.file_size),
        'duration': s(song_info.duration),
        'parts_total': int(getattr(song_info, 'parts_total', 0) or 0),
        'cover_url': s(song_info.cover_url),
        'has_lyric': bool(getattr(song_info, 'lyric', None)),
        'lossless': ext in {'flac', 'wav', 'ape', 'alac'},
    }


# ---------------------------------------------------------------------------
# streaming search: drive musicdl per result, emit each track as it resolves
# ---------------------------------------------------------------------------
def search_stream(keyword, sources, cancel=None, timeout=None, per_source=None, bili_limit=None, index_mode=True):
    """Generator yielding SSE messages. `cancel` (threading.Event) stops early."""
    out = queue.Queue()
    seen_identifiers = set()
    seen_lock = threading.Lock()
    active = {'n': 0}
    timeout = max(5, min(300, int(timeout or PER_SOURCE_TIMEOUT)))
    per_source = max(1, min(200, int(per_source or SEARCH_SIZE_PER_SOURCE)))
    bili_limit = per_source   # 统一每源条数：B 站不再单独设置

    def emit(event, data):
        out.put(f'event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n')

    def cancelled():
        return cancel is not None and cancel.is_set()

    def run_source(source):
        try:
            if cancelled():
                return
            client = MANAGER.client(source, per_source)
            if index_mode and source == 'BilibiliMusicClient' and bili_index.INDEX_ENABLED:
                bili_index.emit_index(client, source, keyword, emit, REGISTRY, _track_payload,
                                      limit=bili_limit, cancel=cancel)
                return
            if index_mode and source_index.is_index_source(source):
                _run_generic_index_source(source, keyword, emit, cancelled, cancel, timeout, per_source)
                return
            progress = _NullProgress()
            try:
                search_urls = client._constructsearchurls(keyword=keyword, rule={}, request_overrides={})
            except Exception as err:
                emit('source_error', {'source': source, 'message': str(err)})
                return
            buckets = [[] for _ in search_urls]
            threads = []
            errors = []
            for i, url in enumerate(search_urls):
                t = threading.Thread(
                    target=_safe_search,
                    args=(client, keyword, url, buckets[i], progress, errors),
                    daemon=True,
                )
                t.start()
                threads.append(t)

            deadline = time.time() + timeout
            cursors = [0] * len(buckets)
            count = 0
            while True:
                if cancelled():
                    break
                drained = _drain(buckets, cursors, source, seen_identifiers, seen_lock, emit, cancel)
                count += drained
                alive = any(t.is_alive() for t in threads)
                if not alive or time.time() > deadline:
                    break
                time.sleep(0.12)
            if cancelled():
                return
            # final flush of anything that landed at the very end
            count += _drain(buckets, cursors, source, seen_identifiers, seen_lock, emit, cancel)
            timed_out = any(t.is_alive() for t in threads)
            if count == 0 and errors:
                emit('source_error', {'source': source, 'message': errors[0]})
            emit('source_done', {'source': source, 'count': count, 'timed_out': timed_out})
        except Exception as err:
            if not cancelled():
                emit('source_error', {'source': source, 'message': str(err)})
        finally:
            with seen_lock:
                active['n'] -= 1
                if active['n'] == 0:
                    out.put(None)  # sentinel: all sources finished

    valid = [s for s in SOURCE_ORDER if s in sources]
    if not valid:
        yield 'event: done\ndata: {"count": 0}\n\n'
        return

    active['n'] = len(valid)
    for source in valid:
        emit('source_start', {'source': source, 'label': SUPPORTED_SOURCES[source]['label']})
        threading.Thread(target=run_source, args=(source,), daemon=True).start()

    total = 0
    while True:
        if cancelled():
            break
        try:
            msg = out.get(timeout=0.15)
        except queue.Empty:
            if active['n'] <= 0:
                break
            continue
        if msg is None:
            break
        if msg.startswith('event: result'):
            total += 1
        yield msg
    if cancelled():
        yield f'event: done\ndata: {{"count": {total}, "cancelled": true}}\n\n'
    else:
        yield f'event: done\ndata: {{"count": {total}}}\n\n'


def _safe_search(client, keyword, url, bucket, progress, errors=None):
    try:
        # musicdl 2.14.x 的子类 _search 签名不再接受 progress_id（基类 search()
        # 本身也只传 5 个参数）；旧示例多传一个 progress_id 会被装饰器直接拒绝。
        client._search(keyword=keyword, search_url=url, request_overrides={},
                       song_infos=bucket, progress=progress)
    except Exception as err:
        if errors is not None:
            errors.append(f'{type(err).__name__}: {err}')


def _drain_generic(buckets, cursors, source, seen, emit, cancel=None):
    """把索引搜索得到的元数据桩逐条登记并推送（不解析音频）。"""
    emitted = 0
    for i, bucket in enumerate(buckets):
        while cursors[i] < len(bucket):
            if cancel is not None and cancel.is_set():
                return emitted
            song_info = bucket[cursors[i]]
            cursors[i] += 1
            try:
                raw = (getattr(song_info, 'raw_data', None) or {}).get('search')
                if not isinstance(raw, dict):
                    continue
                ident = str(getattr(song_info, 'identifier', '') or '') + '|' + str(getattr(song_info, 'song_name', '')) + '|' + str(getattr(song_info, 'singers', ''))
                with seen[1]:
                    if ident in seen[0]:
                        continue
                    seen[0].add(ident)
                token = REGISTRY.add_generic_index(raw, source, song_info)
                emit('result', _track_payload(song_info, token))
                emitted += 1
            except Exception:
                continue
    return emitted


def _run_generic_index_source(source, keyword, emit, cancelled, cancel, timeout, limit):
    """非 B 站的索引模式：独立客户端 + 解析器桩，只发搜索请求。"""
    try:
        if cancelled():
            return
        client = source_index.make_search_client(source, limit)
        source_index.install_parser_stubs(client, source)
        progress = _NullProgress()
        try:
            search_urls = client._constructsearchurls(keyword=keyword, rule={}, request_overrides={})
        except Exception as err:
            emit('source_error', {'source': source, 'message': str(err)})
            return
        buckets = [[] for _ in search_urls]
        threads, errors = [], []
        for i, url in enumerate(search_urls):
            t = threading.Thread(target=_safe_search, args=(client, keyword, url, buckets[i], progress, errors), daemon=True)
            t.start()
            threads.append(t)
        deadline = time.time() + timeout
        cursors = [0] * len(search_urls)
        seen = (set(), threading.Lock())
        count = 0
        while True:
            if cancelled():
                return
            count += _drain_generic(buckets, cursors, source, seen, emit, cancel=cancel)
            if not any(t.is_alive() for t in threads) or time.time() > deadline:
                break
            time.sleep(0.1)
        if cancelled():
            return
        count += _drain_generic(buckets, cursors, source, seen, emit, cancel=cancel)
        timed_out = any(t.is_alive() for t in threads)
        if count == 0 and errors:
            emit('source_error', {'source': source, 'message': errors[0]})
        emit('source_done', {'source': source, 'count': count, 'timed_out': timed_out, 'index_only': True})
    except Exception as err:
        if not cancelled():
            emit('source_error', {'source': source, 'message': str(err)})


def _drain(buckets, cursors, source, seen, lock, emit, cancel=None):
    """Emit every newly-appeared track across all page buckets; dedup by id."""
    emitted = 0
    for i, bucket in enumerate(buckets):
        while cursors[i] < len(bucket):
            if cancel is not None and cancel.is_set():
                return emitted
            song_info = bucket[cursors[i]]
            cursors[i] += 1
            try:
                ident = str(getattr(song_info, 'identifier', None))
                with lock:
                    if ident in seen:
                        continue
                    seen.add(ident)
                token = REGISTRY.add(song_info, source)
                emit('result', _track_payload(song_info, token))
                emitted += 1
            except Exception:
                continue
    return emitted
