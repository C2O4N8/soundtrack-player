"""非 B 站音源的「索引搜索」模式。

思路：复刻 musicdl 的搜索流程，但临时把客户端上的 `_parse*` 方法全部替换为
「只从原始搜索结果里抽取标题/歌手/专辑/时长/封面」的桩函数，于是 `_search`
只发搜索接口请求、不再逐条解析音频直链；用户真正点播/下载时再调用原版
解析器（`_parsewithofficialapiv1` / `_parsewiththirdpartapis` 等）解析音频。

只有经过验证的普通单曲源启用本模式；专辑/听书类客户端（喜马拉雅、蜻蜓、
懒人听书、荔枝、播客）或依赖整页解析的站点仍走 musicdl 原生搜索。
"""
import html
import inspect
import math
import re

from musicdl import musicdl
from musicdl.modules.utils import SongInfo

# 启用了索引模式的源（B 站由 bili_index.py 单独处理）
INDEX_SOURCES = {
    'QQMusicClient', 'KugouMusicClient', 'SodaMusicClient', 'NeteaseMusicClient',
    'YouTubeMusicClient', 'AppleMusicClient',
    'XimalayaMusicClient', 'QingtingMusicClient',
}

# 音频解析器调用顺序（懒解析时依次尝试，返回第一个带有效下载地址的 SongInfo）
RESOLVER_ORDER = {
    'QQMusicClient': ['_parsewithofficialapiv1', '_parsewiththirdpartapis'],
    'KugouMusicClient': ['_parsewithofficialapiv1', '_parsewiththirdpartapis'],
    'SodaMusicClient': ['_parsewithofficialnonvipapiv1', '_parsewithofficialvipapiv1', '_parsewiththirdpartapis'],
    'NeteaseMusicClient': ['_parsewithofficialapiv1', '_parsewiththirdpartapis'],
    'YouTubeMusicClient': ['_parsewithofficialapiv1', '_parsewiththirdpartapis'],
    'AppleMusicClient': ['_parsewithnonvipofficialapiv1', '_parsewithvipofficialapiv1'],
    'XimalayaMusicClient': ['_parsewithofficialapiv1', '_parsewithofficialapiv2', '_parsewithtelecomapi'],
    'QingtingMusicClient': ['_parsewithofficialapiv1'],
}


def is_index_source(source):
    return source in INDEX_SOURCES


# ---------------------------------------------------------------------------
# metadata helpers
# ---------------------------------------------------------------------------
def _s(v):
    return '' if v is None else str(v)


def _clean(v):
    text = re.sub(r'<[^>]+>', '', _s(v))
    return html.unescape(text).strip()


def _dig(obj, *keys):
    cur = obj
    for k in keys:
        try:
            if isinstance(cur, (list, tuple)):
                cur = cur[int(k)]
            elif isinstance(cur, dict):
                cur = cur[k]
            else:
                return None
        except Exception:
            return None
    return cur


def _num(v):
    try:
        n = float(v)
        return n if math.isfinite(n) else 0.0
    except Exception:
        return 0.0


def _fmt_dur(sec):
    try:
        sec = float(sec)
    except Exception:
        return ''
    if not math.isfinite(sec) or sec <= 0:
        return ''
    sec = int(round(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def _names(v):
    if isinstance(v, str):
        return _clean(v)
    if isinstance(v, dict):
        return _clean(v.get('name') or v.get('artistName') or v.get('title'))
    if isinstance(v, (list, tuple)):
        out = []
        for x in v:
            if isinstance(x, str):
                if x.strip():
                    out.append(_clean(x))
            elif isinstance(x, dict):
                n = x.get('name') or x.get('artistName') or x.get('singerName') or x.get('title')
                if n:
                    out.append(_clean(n))
        return ', '.join(out)
    return ''


# ---------------------------------------------------------------------------
# per-source extractors: raw search_result -> metadata
# ---------------------------------------------------------------------------
def _extract_qq(raw):
    album_obj = raw.get('album') if isinstance(raw.get('album'), dict) else {}
    title = _clean(raw.get('title') or raw.get('songname') or raw.get('name'))
    singers = _names(raw.get('singer')) or _clean(raw.get('singername'))
    album = _clean(album_obj.get('title') or raw.get('albumname') or raw.get('albumName'))
    dur_s = _num(raw.get('interval'))
    album_mid = album_obj.get('mid') or raw.get('albummid') or ''
    cover = f'https://y.gtimg.cn/music/photo_new/T002R800x800M000{album_mid}.jpg' if album_mid else ''
    return {'song_name': title, 'singers': singers, 'album': album, 'duration_s': int(dur_s),
            'duration': _fmt_dur(dur_s), 'cover_url': cover,
            'identifier': _s(raw.get('id') or raw.get('songmid') or raw.get('mid'))}


def _extract_kugou(raw):
    title = _clean(raw.get('songname') or raw.get('SongName') or raw.get('songname_original') or
                   raw.get('OriSongName') or raw.get('filename') or raw.get('FileName') or raw.get('name') or raw.get('Name'))
    singers = _clean(raw.get('singername') or raw.get('SingerName')) or _names(raw.get('singerinfo') or raw.get('Singers'))
    album = _clean(raw.get('album_name') or raw.get('AlbumName') or _dig(raw, 'albuminfo', 'name'))
    if raw.get('duration') or raw.get('Duration'):
        dur_s = _num(raw.get('duration') or raw.get('Duration'))
    else:
        dur_s = _num(raw.get('timelen')) / 1000.0
    cover = _dig(raw, 'trans_param', 'union_cover') or raw.get('cover_url') or raw.get('Image') or ''
    if isinstance(cover, str) and '{size}' in cover:
        cover = cover.replace('{size}', '300')
    return {'song_name': title, 'singers': singers, 'album': album, 'duration_s': int(dur_s),
            'duration': _fmt_dur(dur_s), 'cover_url': _s(cover),
            'identifier': _s(raw.get('hash') or raw.get('FileHash') or raw.get('audio_id') or raw.get('SongMid'))}


def _extract_soda(raw):
    tr = _dig(raw, 'entity', 'track') or {}
    if not isinstance(tr, dict):
        tr = {}
    title = _clean(tr.get('name') or _dig(raw, 'entity', 'track', 'name'))
    singers = _names(tr.get('artists') or _dig(raw, 'entity', 'track', 'artists'))
    album = _clean(_dig(tr, 'album', 'name'))
    dur_raw = tr.get('duration')
    dur_s = _num(dur_raw)
    if dur_s > 100000:  # 毫秒
        dur_s /= 1000.0
    album_obj = tr.get('album') if isinstance(tr.get('album'), dict) else {}
    cover = ''
    url_obj = album_obj.get('url_cover') if isinstance(album_obj, dict) else None
    if isinstance(url_obj, dict):
        u0 = _dig(url_obj, 'urls', 0)
        if isinstance(u0, list):
            u0 = u0[0] if u0 else ''
        cover = _s(u0) + _s(url_obj.get('uri')) + '~c5_500x500.jpg'
    if not cover:
        cover = _s(tr.get('cover') or tr.get('url_cover') or '')
    return {'song_name': title, 'singers': singers, 'album': album, 'duration_s': int(dur_s),
            'duration': _fmt_dur(dur_s), 'cover_url': cover,
            'identifier': _s(tr.get('id') or raw.get('id'))}


def _extract_netease(raw):
    dur_s = _num(raw.get('dt')) / 1000.0
    if not dur_s:
        dur_s = _num(raw.get('duration')) / 1000.0 if raw.get('duration') else 0.0
    return {'song_name': _clean(raw.get('name')), 'singers': _names(raw.get('ar') or raw.get('artists')),
            'album': _clean(_dig(raw, 'al', 'name') or raw.get('album')), 'duration_s': int(dur_s),
            'duration': _fmt_dur(dur_s), 'cover_url': _s(_dig(raw, 'al', 'picUrl') or raw.get('picUrl')),
            'identifier': _s(raw.get('id'))}


def _extract_youtube(raw):
    title = _clean(raw.get('title'))
    singers = _clean(raw.get('author')) or _names(raw.get('artists'))
    album = _clean(_dig(raw, 'album', 'name') or raw.get('album') if isinstance(raw.get('album'), (str, dict)) else '')
    dur_s = _num(raw.get('duration_seconds') or raw.get('lengthSeconds'))
    dur_txt = _s(raw.get('duration') or raw.get('length') or '')
    if dur_s <= 0 and dur_txt:
        parts = dur_txt.split(':')
        try:
            if len(parts) == 2:
                dur_s = int(parts[0]) * 60 + int(parts[1])
            elif len(parts) == 3:
                dur_s = int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        except Exception:
            dur_s = 0
    if dur_txt and ':' in dur_txt and not dur_txt.startswith('0:00'):
        duration = dur_txt
    else:
        duration = _fmt_dur(dur_s)
    cover = raw.get('thumbnail') or _dig(raw, 'thumbnails', -1, 'url') or _dig(raw, 'thumbnails', 0, 'url') or ''
    if isinstance(cover, list):
        cover = cover[-1].get('url', '') if cover and isinstance(cover[-1], dict) else ''
    return {'song_name': title, 'singers': singers, 'album': album, 'duration_s': int(dur_s),
            'duration': duration, 'cover_url': _s(cover),
            'identifier': _s(raw.get('videoId') or raw.get('video_id') or raw.get('id'))}


def _extract_apple(raw):
    a = raw.get('attributes') if isinstance(raw.get('attributes'), dict) else {}
    dur_s = _num(a.get('durationInMillis')) / 1000.0
    art = _s(_dig(a, 'artwork', 'url'))
    if art:
        try:
            art = art.format(w=600, h=600, f='jpg')
        except Exception:
            pass
    return {'song_name': _clean(a.get('name')), 'singers': _clean(a.get('artistName')),
            'album': _clean(a.get('albumName')), 'duration_s': int(dur_s), 'duration': _fmt_dur(dur_s),
            'cover_url': art, 'identifier': _s(raw.get('id'))}


def _extract_ximalaya(raw):
    dur_s = _num(raw.get('duration'))
    cover = raw.get('cover_path') or raw.get('coverMiddle') or raw.get('coverLarge') or raw.get('coverSmall') or raw.get('trackCoverPath') or ''
    if isinstance(cover, str) and cover.startswith('//'):
        cover = 'https:' + cover
    return {'song_name': _clean(raw.get('title') or raw.get('trackName')),
            'singers': _clean(raw.get('nickname') or raw.get('anchorName') or raw.get('anchor_name')),
            'album': _clean(raw.get('album_title') or raw.get('albumTitle') or raw.get('albumName')),
            'duration_s': int(dur_s), 'duration': _fmt_dur(dur_s), 'cover_url': _s(cover),
            'identifier': _s(raw.get('id') or raw.get('trackId'))}


def _extract_qingting(raw):
    podcasters = _dig(raw, 'channel_info', 'data', 'podcasters') or []
    names = []
    if isinstance(podcasters, list):
        for p in podcasters:
            if isinstance(p, dict):
                n = p.get('nick_name') or p.get('name')
                if n:
                    names.append(_clean(n))
            elif isinstance(p, str):
                names.append(_clean(p))
    dur_s = _num(raw.get('duration'))
    album = _clean(_dig(raw, 'channel_info', 'data', 'title') or raw.get('desc') or raw.get('channel_title'))
    return {'song_name': _clean(raw.get('title')), 'singers': ', '.join(names) or _clean(raw.get('anchor_name')),
            'album': album, 'duration_s': int(dur_s), 'duration': _fmt_dur(dur_s),
            'cover_url': _s(raw.get('cover') or raw.get('channel_cover')), 'identifier': _s(raw.get('id'))}


EXTRACTORS = {
    'QQMusicClient': _extract_qq,
    'KugouMusicClient': _extract_kugou,
    'SodaMusicClient': _extract_soda,
    'NeteaseMusicClient': _extract_netease,
    'YouTubeMusicClient': _extract_youtube,
    'AppleMusicClient': _extract_apple,
    'XimalayaMusicClient': _extract_ximalaya,
    'QingtingMusicClient': _extract_qingting,
}


def extract_meta(source, raw):
    if not isinstance(raw, dict):
        return None
    fn = EXTRACTORS.get(source)
    try:
        meta = fn(raw) if fn else None
    except Exception:
        meta = None
    if not meta:
        return None
    title = _clean(meta.get('song_name'))
    if not title:
        return None
    meta['song_name'] = title
    meta['singers'] = _clean(meta.get('singers')) or '未知歌手'
    meta['album'] = _clean(meta.get('album')) or ''
    return meta


# ---------------------------------------------------------------------------
# stub SongInfo for the search phase
# ---------------------------------------------------------------------------
_INDEX_PLACEHOLDER_URL = 'http://index.invalid/pending'


def _build_stub_song(source, raw, meta):
    song = SongInfo(source=source, raw_data={'search': raw, 'download': {}, 'lyric': {}})
    song.song_name = meta['song_name']
    song.singers = meta.get('singers') or '未知歌手'
    song.album = meta.get('album') or ''
    song.duration = meta.get('duration') or ''
    song.duration_s = meta.get('duration_s') or 0
    song.cover_url = meta.get('cover_url') or None
    song.identifier = meta.get('identifier') or ''
    song.ext = 'mp3' if source == 'AudiusMusicClient' else ''
    song.file_size = ''
    song.file_size_bytes = 0
    song.lyric = None
    # 让 musicdl 原始 _search 认为这是一条有效结果并追加进结果列表；该地址永远不会被真正请求
    song.download_url = _INDEX_PLACEHOLDER_URL
    song.download_url_status = {'ok': True}
    return song


def _find_raw(args, kwargs):
    raw = kwargs.get('search_result')
    if isinstance(raw, dict):
        return raw
    for key in ('track_info', 'song_info', 'item'):
        if isinstance(kwargs.get(key), dict):
            return kwargs[key]
    for a in args:
        if isinstance(a, dict):
            return a
    return None


def install_parser_stubs(client, source):
    """把实例上的所有 _parse* 方法替换为只提取元数据的桩；返回被替换的原方法名列表。"""
    if source == 'XimalayaMusicClient':
        def xi_by_track(search_results, song_infos=[], request_overrides=None, progress=None, main_page_no=1):
            docs = search_results.get('docs', []) if isinstance(search_results, dict) else []
            for doc in docs or []:
                meta = extract_meta(source, doc)
                if meta:
                    song_infos.append(_build_stub_song(source, doc, meta))
            return song_infos

        def xi_skip(*args, **kwargs):
            return args[2] if len(args) > 2 and isinstance(args[2], list) else kwargs.get('song_infos', [])

        try:
            client._parsebytrack = xi_by_track
            client._parsebyalbum = xi_skip
            return ['_parsebytrack', '_parsebyalbum']
        except Exception:
            pass
    if source == 'QingtingMusicClient':
        def qt_by_track(search_results, song_infos=[], request_overrides=None, progress=None, main_page_no=1):
            items = _dig(search_results, 'data', 'data')
            if not isinstance(items, list):
                return song_infos
            for it in items:
                if not isinstance(it, dict) or it.get('type') not in (None, 'program'):
                    continue
                meta = extract_meta(source, it)
                if meta:
                    song_infos.append(_build_stub_song(source, it, meta))
            return song_infos

        def qt_skip(*args, **kwargs):
            return args[2] if len(args) > 2 and isinstance(args[2], list) else kwargs.get('song_infos', [])

        try:
            client._parsebytrack = qt_by_track
            client._parsebyalbum = qt_skip
            return ['_parsebytrack', '_parsebyalbum']
        except Exception:
            pass
    names = []
    for name in dir(type(client)):
        if not name.startswith('_parse'):
            continue
        try:
            orig = getattr(client, name)
        except Exception:
            continue
        if not callable(orig):
            continue

        def stub(*args, _source=source, **kwargs):
            raw = _find_raw(args, kwargs)
            if raw is None:
                return SongInfo(source=_source)
            meta = extract_meta(_source, raw)
            if not meta:
                return SongInfo(source=_source)
            return _build_stub_song(_source, raw, meta)

        try:
            setattr(client, name, stub)
            names.append(name)
        except Exception:
            continue
    return names


def make_search_client(source, limit):
    """为索引搜索创建一个独立客户端（解析方法会被替换，不与懒解析共享实例）。"""
    limit = max(1, min(200, int(limit)))
    item_cfg = {'search_size_per_source': limit, 'disable_print': True}
    if source in ('XimalayaMusicClient', 'QingtingMusicClient'):
        item_cfg['allowed_search_types'] = ['track']   # 只索引单曲/节目，专辑类结果交给原版模式
    cfg = {source: item_cfg}
    manager = musicdl.MusicClient(music_sources=[source], init_music_clients_cfg=cfg)
    return manager.music_clients[source]


def build_stub_from_raw(source, raw):
    """播放列表重新登记非 B 站索引条目时用：从保存的原始搜索结果重建元数据桩。"""
    meta = extract_meta(source, raw)
    if not meta:
        raise RuntimeError(f'无法从保存的数据恢复 {source} 的曲目信息')
    return _build_stub_song(source, raw, meta)


# ---------------------------------------------------------------------------
# lazy resolution (called only when the user plays/downloads an index item)
# ---------------------------------------------------------------------------
def _valid_songs(result):
    """把解析器的返回值（SongInfo / list / None）展开成带有效直链的 SongInfo 列表。"""
    if result is None:
        return []
    items = result if isinstance(result, (list, tuple)) else [result]
    out = []
    for item in items:
        if isinstance(item, SongInfo):
            try:
                if item.with_valid_download_url:
                    out.append(item)
            except Exception:
                continue
    return out


def _call_parser(client, name, raw, request_overrides=None):
    fn = getattr(client, name, None)
    if not callable(fn):
        return None
    try:
        sig = inspect.signature(fn)
        params = sig.parameters
    except Exception:
        params = {}
    kwargs = {}
    if 'search_result' in params:
        kwargs['search_result'] = raw
    elif 'track_info' in params:
        kwargs['track_info'] = raw
    else:
        # 只有明确接受 search_result 的解析器才尝试，避免误调用专辑类方法
        return None
    if 'request_overrides' in params:
        kwargs['request_overrides'] = dict(request_overrides or {})
    if 'lossless_quality_is_sufficient' in params:
        kwargs['lossless_quality_is_sufficient'] = False
    if 'song_info_flac' in params:
        kwargs['song_info_flac'] = None
    try:
        return fn(**kwargs)
    except Exception:
        return None


def resolve_index_song(client, source, raw):
    """按来源调用 musicdl 原始解析器，返回第一个带有效音频地址的 SongInfo。"""
    # 某些解析器内部用 self.get()，依赖 default_cookies 已指向搜索 Cookie。
    try:
        if getattr(client, 'default_search_cookies', None) is not None:
            client.default_cookies = client.default_search_cookies
    except Exception:
        pass
    errors = []
    order = RESOLVER_ORDER.get(source) or ['_parsewithofficialapiv1', '_parsewiththirdpartapis']
    if source == 'AppleMusicClient':
        try:
            ck = getattr(client, 'default_parse_cookies', None) or getattr(client, 'default_cookies', None) or {}
            if isinstance(ck, dict) and 'media-user-token' in ck:
                # 配置了 Apple Music 会员 Cookie 时优先走完整加密曲目解析（否则只有 preview 试听）
                order = ['_parsewithvipofficialapiv1', '_parsewithnonvipofficialapiv1']
        except Exception:
            pass
    for name in order:
        if not hasattr(client, name):
            continue
        result = _call_parser(client, name, raw)
        valid = _valid_songs(result)
        if valid:
            # 选文件最大的一个（若有 file_size_bytes）
            valid.sort(key=lambda s: int(getattr(s, 'file_size_bytes', 0) or 0), reverse=True)
            return valid[0]
        errors.append(name)
    if source == 'AppleMusicClient':
        raise RuntimeError('Apple Music 解析失败：未配置会员 Cookie 时只有部分曲目提供试听 preview；完整歌曲均为加密会员曲目，需要 Apple Music 会员 cookies（media-user-token）+ FFmpeg/N_m3u8DL-RE/mp4decrypt')
    raise RuntimeError(f'{source} 解析不出可用音频流（可能需要登录 Cookie、曲目受限或上游 API 已变更）')


def audio_codec_ext(song):
    return _s(getattr(song, 'ext', '') or '').lower().lstrip('.')
