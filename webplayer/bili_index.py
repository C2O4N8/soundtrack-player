"""B 站「只取索引、按需解析」快速搜索。

musicdl 官方的 BilibiliMusicClient._search 会对每一条搜索结果依次请求
view + playurl + 测试音频直链后才返回，所以 30 条要 12 秒。这里改成：
  1) 搜索阶段只调用 search/type 索引接口，拿标题/UP 主/封面/时长/bvid；
  2) 用户真正点播放或下载时，再调用官方的 _parsewithofficialapiv1 解析音频流。
这样搜索只花约 0.1–0.4 秒/页，同时大幅减少对 B 站接口的请求次数。
"""
import copy
import html
import os
import re
import time
from types import SimpleNamespace
from urllib.parse import urlencode

from musicdl.modules.utils import SongInfo

INDEX_ENABLED = os.environ.get('MUSICDL_BILI_INDEX', '1').strip().lower() not in ('0', 'false', 'off', 'no')
INDEX_LIMIT = max(1, min(1000, int(os.environ.get('MUSICDL_BILI_INDEX_LIMIT', '100') or '100')))
INDEX_PAGE_SIZE = max(1, min(50, int(os.environ.get('MUSICDL_BILI_INDEX_PAGE_SIZE', '50') or '50')))
INDEX_PAGE_DELAY = max(0.0, float(os.environ.get('MUSICDL_BILI_INDEX_DELAY', '0.3') or '0.3'))
SEARCH_URL = 'https://api.bilibili.com/x/web-interface/search/type?'


def _clean_title(value):
    text = re.sub(r'<[^>]+>', '', str(value or ''))
    return html.unescape(text).strip()


def fetch_bili_index(client, keyword, limit=None, cancel=None, page_size=None, page_delay=None):
    """只请求 B 站搜索索引，返回原始 search_result 字典列表（不解析音频直链）。"""
    limit = INDEX_LIMIT if limit is None else max(1, min(1000, int(limit)))
    ps = max(1, min(50, int(page_size or INDEX_PAGE_SIZE)))
    delay = INDEX_PAGE_DELAY if page_delay is None else max(0.0, float(page_delay))
    headers = dict(getattr(client, 'default_search_headers', {}) or {})
    headers.setdefault('Referer', 'https://search.bilibili.com/')
    # 关键：带上客户端内置的匿名 buvid 等 Cookie。不带时 B 站会间歇性返回 HTTP 412。
    cookies = dict(getattr(client, 'default_search_cookies', {}) or {})
    items, seen = [], set()
    pages = min(20, (limit + ps - 1) // ps)
    for page in range(1, pages + 1):
        if cancel is not None and cancel.is_set():
            break
        params = {
            '__refresh__': 'true', '_extra': '', 'page': page, 'page_size': ps,
            'platform': 'pc', 'highlight': '1', 'context': '', 'single_column': '0',
            'keyword': keyword, 'category_id': '', 'search_type': 'video',
            'dynamic_offset': '0', 'preload': 'true', 'com2co': 'true',
        }
        try:
            resp = client.session.get(SEARCH_URL + urlencode(params), headers=headers, cookies=cookies,
                                      timeout=(5, 15), verify=False)
        except Exception as err:
            if items:
                break
            raise RuntimeError(f'B站搜索请求失败: {type(err).__name__}: {err}')
        if resp.status_code == 412:
            if items:
                break
            raise RuntimeError('B站返回 HTTP 412（风控拦截），请稍后再试或降低请求频率')
        if resp.status_code != 200:
            if items:
                break
            raise RuntimeError(f'B站搜索接口返回 HTTP {resp.status_code}')
        try:
            data = resp.json()
        except Exception:
            if items:
                break
            raise RuntimeError('B站搜索接口返回的不是 JSON（可能被风控重定向）')
        if data.get('code') != 0:
            if items:
                break
            raise RuntimeError(f"B站搜索接口报错: code={data.get('code')} {data.get('message')}")
        for raw in (data.get('data') or {}).get('result') or []:
            if cancel is not None and cancel.is_set():
                break
            if not isinstance(raw, dict) or raw.get('type') != 'video':
                continue
            bvid = raw.get('bvid')
            if not bvid or bvid in seen:
                continue
            seen.add(bvid)
            items.append(raw)
            if len(items) >= limit:
                break
        if len(items) >= limit or page >= pages:
            break
        if delay > 0:
            end = time.time() + delay
            while time.time() < end:
                if cancel is not None and cancel.is_set():
                    break
                time.sleep(min(0.05, max(0.0, end - time.time())))
    return items


def metadata_from_raw(raw):
    """把一条索引结果包装成与 SongInfo 字段兼容的轻量对象（无 download_url）。"""
    pic = str(raw.get('pic') or '')
    if pic.startswith('//'):
        pic = 'https:' + pic
    return SimpleNamespace(
        source='BilibiliMusicClient',
        song_name=_clean_title(raw.get('title')) or str(raw.get('bvid') or '未知视频'),
        singers=str(raw.get('author') or '未知UP主'),
        album=str(raw.get('typename') or 'B站视频'),
        ext='', file_size='', file_size_bytes=0,
        duration=str(raw.get('duration') or ''),
        cover_url=pic, lyric=None, download_url=None,
        raw_data={'search': raw},
    )


def resolve_bili_song(client, raw):
    """B站视频（父行）解析：查分P列表，取第一P作为可播放流；时长返回全部分P的总时长。"""
    bvid = raw.get('bvid') if isinstance(raw, dict) else None
    if not bvid:
        raise RuntimeError('B站条目缺少 bvid')
    info = fetch_bili_pages(client, bvid, raw)
    pages = info.get('pages') or []
    if not pages:
        raise RuntimeError('该 B 站视频没有可用分P')
    song = resolve_bili_part(client, build_part_raw(raw, pages[0], info))
    total_s = sum(int(p.get('duration') or 0) for p in pages)
    song.song_name = info.get('title') or _clean_title(raw.get('title')) or str(bvid)
    song.singers = info.get('author') or str(raw.get('author') or '未知UP主')
    song.album = str(raw.get('typename') or '')
    song.parts_total = len(pages)
    if len(pages) > 1:
        # 多P父行：时长=全部分P之和；不显示第一P的文件大小（避免误当成整个合集大小）
        song.duration_s = total_s
        song.duration = _fmt_seconds(total_s)
        song.file_size = ''
        song.file_size_bytes = 0
    else:
        song.duration_s = int(pages[0].get('duration') or song.duration_s or 0)
        song.duration = _fmt_seconds(song.duration_s) or song.duration
    return song


def emit_index(client, source, keyword, emit, registry, payload_fn, limit=None, cancel=None):
    """供 app.search_stream 的 run_source 调用：只发搜索索引结果，不解析音频。"""
    try:
        raws = fetch_bili_index(client, keyword, limit=limit, cancel=cancel)
        if cancel is not None and cancel.is_set():
            return
        count = 0
        for raw in raws:
            if cancel is not None and cancel.is_set():
                return
            try:
                token = registry.add_index(raw, source)
                emit('result', payload_fn(registry.get(token)['song_info'], token))
                count += 1
            except Exception:
                continue
        if cancel is not None and cancel.is_set():
            return
        emit('source_done', {'source': source, 'count': count, 'timed_out': False, 'index_only': True})
    except Exception as err:
        if cancel is not None and cancel.is_set():
            return
        emit('source_error', {'source': source, 'message': str(err)})
        emit('source_done', {'source': source, 'count': 0, 'timed_out': False})


# ===========================================================================
# 分P（多 P 视频）支持：每 P 一个独立曲目 token，可单独播放/入队/下载
# ===========================================================================
_PARTS_CACHE = {}


def _fmt_seconds(sec):
    try:
        sec = int(round(float(sec)))
    except Exception:
        return ''
    if sec <= 0:
        return ''
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def _pick_pic(raw):
    pic = str(raw.get('pic') or raw.get('_part_pic') or '')
    if pic.startswith('//'):
        pic = 'https:' + pic
    elif pic.startswith('http://'):
        pic = 'https://' + pic[len('http://'):]
    return pic


def _part_name(raw):
    root = str(raw.get('_part_root') or _clean_title(raw.get('title')) or raw.get('bvid') or '视频').strip()
    part = str(raw.get('_part_title') or '').strip()
    page = int(raw.get('_part_page') or 1)
    if not part:
        part = f'P{page}'
    return (part if part != root else root), root, part, page


def build_part_raw(raw, page, info):
    """把一条 B 站视频索引 + 某个分P信息组合成独立的索引原始数据（可持久化到播放列表）。"""
    out = copy.deepcopy(raw)
    out['_part_cid'] = page.get('cid')
    out['_part_page'] = int(page.get('page') or 1)
    out['_part_title'] = str(page.get('part') or '').strip()
    out['_part_root'] = str(info.get('title') or _clean_title(raw.get('title')) or raw.get('bvid') or '')
    out['_part_author'] = str(info.get('author') or raw.get('author') or '未知UP主')
    out['_part_album'] = str(info.get('typename') or '')
    out['_part_pic'] = str(info.get('pic') or raw.get('pic') or '')
    out['_part_duration_s'] = int(page.get('duration') or 0)
    return out


def metadata_from_part_raw(raw):
    """分P的轻量元数据对象（与 SongInfo 字段兼容，供搜索/队列/播放列表使用）。"""
    name, root, part, page = _part_name(raw)
    dur_s = int(raw.get('_part_duration_s') or 0)
    return SimpleNamespace(
        source='BilibiliMusicClient', song_name=name,
        singers=str(raw.get('_part_author') or raw.get('author') or '未知UP主'),
        album=root or str(raw.get('_part_album') or ''),
        ext='', file_size='', file_size_bytes=0,
        duration=_fmt_seconds(dur_s), duration_s=dur_s,
        cover_url=_pick_pic(raw) or None, lyric=None, download_url=None,
        identifier=str(raw.get('_part_cid') or ''), raw_data={'search': raw},
    )


def fetch_bili_pages(client, bvid, raw=None, force=False):
    """查一个 B 站视频的分P列表（view 接口，不解析任何音频流）。缓存 10 分钟。"""
    now = time.time()
    hit = _PARTS_CACHE.get(bvid)
    if hit and not force and now - hit[0] < 600:
        return hit[1]
    headers = dict(getattr(client, 'default_search_headers', {}) or {})
    headers.setdefault('Referer', 'https://www.bilibili.com/')
    cookies = dict(getattr(client, 'default_search_cookies', {}) or {})
    try:
        resp = client.session.get('https://api.bilibili.com/x/web-interface/view', params={'bvid': bvid},
                                  headers=headers, cookies=cookies, timeout=(5, 15), verify=False)
    except Exception as err:
        raise RuntimeError(f'获取 B 站分P失败：{type(err).__name__}: {err}')
    if resp.status_code == 412:
        raise RuntimeError('B站返回 HTTP 412（风控拦截），请稍后再试')
    if resp.status_code != 200:
        raise RuntimeError(f'B站 view 接口返回 HTTP {resp.status_code}')
    try:
        data = resp.json()
    except Exception:
        raise RuntimeError('B站 view 接口返回的不是 JSON')
    if data.get('code') != 0:
        raise RuntimeError(f"B站 view 接口报错: {data.get('message')}")
    info_raw = data.get('data') or {}
    pages = []
    for i, p in enumerate(info_raw.get('pages') or []):
        if not isinstance(p, dict) or not p.get('cid'):
            continue
        pages.append({'page': int(p.get('page') or i + 1), 'cid': p.get('cid'),
                      'part': str(p.get('part') or '').strip(), 'duration': int(p.get('duration') or 0)})
    root_title = str(info_raw.get('title') or _clean_title((raw or {}).get('title')) or bvid)
    owner = info_raw.get('owner') if isinstance(info_raw.get('owner'), dict) else {}
    author = str(owner.get('name') or (raw or {}).get('author') or '未知UP主')
    pic = str(info_raw.get('pic') or (raw or {}).get('pic') or '')
    if pic.startswith('//'):
        pic = 'https:' + pic
    info = {'bvid': bvid, 'title': root_title, 'author': author, 'typename': str((raw or {}).get('typename') or ''),
            'pic': pic, 'pages': pages}
    _PARTS_CACHE[bvid] = (now, info)
    return info


def _get_path(obj, *keys):
    cur = obj
    for k in keys:
        try:
            cur = cur[k] if isinstance(cur, dict) else cur[int(k)]
        except Exception:
            return None
    return cur


def _as_list(v):
    if isinstance(v, list):
        return v
    if isinstance(v, dict):
        return [v]
    return []


def resolve_bili_part(client, raw):
    """按需解析指定分P：只请求该 cid 的 playurl（不会从 P1 逐个解析到目标 P）。"""
    bvid, cid = raw.get('bvid'), raw.get('_part_cid')
    if not bvid or not cid:
        raise RuntimeError('分P信息不完整（缺少 bvid/cid）')
    client.default_cookies = client.default_search_cookies
    url = f'https://api.bilibili.com/x/player/playurl?fnval=16&bvid={bvid}&cid={cid}'
    try:
        resp = client.get(url)
    except Exception as err:
        raise RuntimeError(f'B站 playurl 请求失败：{type(err).__name__}: {err}')
    try:
        result = resp.json()
    except Exception:
        raise RuntimeError('B站 playurl 返回的不是 JSON')
    if result.get('code') != 0:
        raise RuntimeError(f"B站 playurl 返回错误: {result.get('message')}")
    d = result.get('data') or {}
    audios = []
    for path in (('dash', 'flac', 'audio'), ('dash', 'dolby', 'audio'), ('dash', 'audio')):
        audios = [a for a in _as_list(_get_path(d, *path))
                  if isinstance(a, dict) and (a.get('baseUrl') or a.get('base_url') or a.get('backupUrl') or a.get('backup_url'))]
        if audios:
            break
    audios.sort(key=lambda x: (int(x.get('bandwidth') or 0), int(x.get('filesize') or 0)), reverse=True)
    status_info = None
    for a in audios:
        cands = []
        for k in ('baseUrl', 'base_url'):
            if isinstance(a.get(k), str):
                cands.append(a[k])
        for k in ('backupUrl', 'backup_url'):
            if isinstance(a.get(k), list):
                cands.extend([x for x in a[k] if isinstance(x, str)])
        for cand in cands:
            if not str(cand).startswith('http'):
                continue
            try:
                st = client.audio_link_tester.test(url=cand, request_overrides={}, renew_session=True)
            except Exception:
                continue
            if st.get('ok') and isinstance(st.get('download_url'), str) and st['download_url'].startswith('http'):
                status_info = st
                break
        if status_info:
            break
    if not status_info:
        raise RuntimeError('该分P解析不出可用音频流（可能为充电专属、会员专享、地区限制或已失效）')
    name, root, _part, _page = _part_name(raw)
    dur_s = int(float(_get_path(d, 'dash', 'duration') or raw.get('_part_duration_s') or 0))
    ext = 'm4a' if status_info.get('ext') in {'m4s', 'mp4'} else status_info.get('ext')
    return SongInfo(
        raw_data={'search': raw, 'download': {'data': d}, 'lyric': {}}, source='BilibiliMusicClient',
        song_name=name, singers=str(raw.get('_part_author') or raw.get('author') or '未知UP主'), album=root,
        ext=ext, file_size_bytes=status_info.get('file_size_bytes'), file_size=status_info.get('file_size'),
        identifier=str(cid), duration_s=dur_s, duration=_fmt_seconds(dur_s) or _fmt_seconds(raw.get('_part_duration_s')),
        lyric=None, cover_url=_pick_pic(raw) or None,
        download_url=status_info['download_url'], download_url_status=status_info,
    )
