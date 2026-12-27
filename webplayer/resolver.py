"""后台解析调度器 + 解析状态事件总线。

搜索阶段先返回索引结果；这里用少量后台线程持续把索引条目解析成真实音频直链，
并通过 SSE（/api/events）把「解析中 / 已完成（格式、大小）/ 失败原因」推给前端。
用户点播时 submit_resolution(token, priority=1) 可插队优先解析。
"""
import json
import os
import queue
import threading

_registry = None
_SUBSCRIBERS = []
_SUB_LOCK = threading.Lock()

_Q = queue.PriorityQueue()
_PRIORITY = {}
_LOCK = threading.Lock()
_SEQ = [0]
_STARTED = [False]
_URGENT = set()
WORKERS = max(1, min(8, int(os.environ.get('MUSICDL_RESOLVE_WORKERS', '3') or '3')))
LOSSLESS = {'flac', 'wav', 'ape', 'alac'}


def attach(registry):
    global _registry
    _registry = registry


def state_payload(token, entry):
    song = entry.get('song_info')
    state = entry.get('resolve_state') or ('resolved' if entry.get('resolved') else 'pending')
    ext = str(getattr(song, 'ext', '') or '').lower().lstrip('.') if (song is not None and state == 'resolved') else ''
    return {
        'token': token, 'state': state, 'ext': ext,
        'file_size': str(getattr(song, 'file_size', '') or '') if state == 'resolved' else '',
        'file_size_bytes': int(getattr(song, 'file_size_bytes', 0) or 0) if state == 'resolved' else 0,
        'duration': str(getattr(song, 'duration', '') or ''),
        'lossless': ext in LOSSLESS,
        'parts_total': int(getattr(song, 'parts_total', 0) or 0) if state == 'resolved' else 0,
        'error': entry.get('resolve_error', '') if state == 'error' else '',
    }


def resolve_status(token):
    entry = _registry.get(token) if _registry is not None else None
    if not entry:
        return None
    if 'index_raw' in entry:
        return state_payload(token, entry)
    song = entry.get('song_info')
    ext = str(getattr(song, 'ext', '') or '').lower().lstrip('.')
    return {
        'token': token, 'state': 'resolved', 'ext': ext,
        'file_size': str(getattr(song, 'file_size', '') or ''),
        'file_size_bytes': int(getattr(song, 'file_size_bytes', 0) or 0),
        'duration': str(getattr(song, 'duration', '') or ''),
        'lossless': ext in LOSSLESS, 'parts_total': int(getattr(song, 'parts_total', 0) or 0), 'error': '',
    }


def broadcast_update(data):
    text = json.dumps(data, ensure_ascii=False)
    with _SUB_LOCK:
        subs = list(_SUBSCRIBERS)
    for q in subs:
        try:
            q.put_nowait(text)
        except Exception:
            pass


def subscribe():
    q = queue.Queue(maxsize=1000)
    with _SUB_LOCK:
        _SUBSCRIBERS.append(q)
    return q


def unsubscribe(q):
    with _SUB_LOCK:
        try:
            _SUBSCRIBERS.remove(q)
        except ValueError:
            pass


def update_stream():
    q = subscribe()
    try:
        yield 'retry: 3000\n\n'
        while True:
            try:
                payload = q.get(timeout=12)
                yield f'event: track_update\ndata: {payload}\n\n'
            except queue.Empty:
                yield ': ping\n\n'
    finally:
        unsubscribe(q)


def _ensure_workers():
    with _LOCK:
        if _STARTED[0]:
            return
        _STARTED[0] = True
    for i in range(WORKERS):
        threading.Thread(target=_worker, name=f'musicdl-resolver-{i + 1}', daemon=True).start()


def _resolve_token(token):
    entry = _registry.get(token) if _registry is not None else None
    if not entry or 'index_raw' not in entry or entry.get('resolved'):
        return
    if entry.get('resolve_state') == 'resolving':
        return
    try:
        _registry.ensure_resolved(token)
    except Exception:
        pass


def _worker():
    while True:
        priority, _seq, token = _Q.get()
        with _LOCK:
            cur = _PRIORITY.get(token)
            if cur is None or cur != priority:
                continue                          # 被更高优先级的请求取代
            del _PRIORITY[token]
        _resolve_token(token)


def _urgent_worker(token):
    try:
        _resolve_token(token)
    finally:
        with _LOCK:
            _URGENT.discard(token)


def submit_resolution(token, priority=5):
    if _registry is None:
        return
    entry = _registry.get(token)
    if not entry or 'index_raw' not in entry:
        return
    if entry.get('resolved') or entry.get('resolve_state') in ('resolved', 'error', 'resolving'):
        return
    _ensure_workers()
    spawn_urgent = False
    with _LOCK:
        cur = _PRIORITY.get(token)
        if cur is not None and cur <= priority:
            return
        _PRIORITY[token] = priority
        _SEQ[0] += 1
        _Q.put((priority, _SEQ[0], token))
        if priority <= 1 and token not in _URGENT:
            _URGENT.add(token)
            spawn_urgent = True
    if spawn_urgent:
        # 用户点播的曲目：即使后台工作线程都在忙，也立刻单独开一个线程优先解析
        threading.Thread(target=_urgent_worker, args=(token,), name='musicdl-resolver-urgent', daemon=True).start()


def stats():
    with _LOCK:
        return {'queued': len(_PRIORITY), 'workers': WORKERS, 'started': bool(_STARTED[0])}


def clear_pending_background():
    """开始新一轮搜索时调用：丢弃旧搜索遗留的后台待解析任务（紧急用户请求保留）。"""
    dropped = 0
    keep, items = {}, []
    with _LOCK:
        while True:
            try:
                p, s, t = _Q.get_nowait()
            except queue.Empty:
                break
            if p <= 1 and _PRIORITY.get(t) == p:
                keep[t] = p
                items.append((p, s, t))
            elif _PRIORITY.get(t) == p:
                _PRIORITY.pop(t, None)
                dropped += 1
        _PRIORITY.clear()
        _PRIORITY.update(keep)
        for it in items:
            _Q.put(it)
    return dropped


def retry_resolution(token):
    """把解析失败的条目重置为 pending 并提升优先级重试一次（用户重新点播时调用）。"""
    if _registry is None:
        return None
    entry = _registry.get(token)
    if not entry or 'index_raw' not in entry:
        return resolve_status(token)
    with entry['resolve_lock']:
        if entry.get('resolve_state') == 'error':
            entry['resolve_state'] = 'pending'
            entry['resolve_error'] = ''
            entry['resolved'] = False
    if entry.get('resolve_state') == 'pending':
        submit_resolution(token, priority=1)
    return resolve_status(token)
