"""通用索引模式适配：为剩余的单曲源注册「元数据启发式提取器 + 通用解析器顺序」。

这些源与已显式适配的源结构相同：musicdl 的 `_search` 里先遍历搜索原始结果，再调用
`_parsewithofficialapiv1` / `_parsewiththirdpartapis` 解析音频。source_index 的桩机制
会把解析器替换掉，因此这里只需要：
  1) 从原始搜索结果里尽力抽出标题、歌手、专辑、时长、封面；
  2) 点播时按 `_parsewithofficialapiv1` → `_parsewiththirdpartapis` 的顺序调用原版解析器。
"""
import html
import math
import re

GENERIC_SOURCES = [
    'StreetVoiceMusicClient', 'FiveSingMusicClient', 'QianqianMusicClient', 'MiguMusicClient',
    'KuwoMusicClient', 'BodianMusicClient', 'MOOVMusicClient', 'JooxMusicClient', 'JamendoMusicClient',
    'SoundCloudMusicClient', 'DeezerMusicClient', 'QobuzMusicClient', 'SpotifyMusicClient',
    'FMAMusicClient', 'JioSaavnMusicClient', 'OpenGameArtMusicClient', 'SunoMusicClient',
    'WikimediaCommonsMusicClient', 'AudiusMusicClient', 'CCMixterMusicClient',
]

RESOLVER_ORDER = ['_parsewithofficialapiv1', '_parsewiththirdpartapis']


def _s(v):
    return '' if v is None else str(v)


def _clean(v):
    try:
        return html.unescape(re.sub(r'<[^>]+>', '', _s(v))).strip()
    except Exception:
        return ''


def _dig(obj, *keys):
    cur = obj
    for k in keys:
        try:
            cur = cur[k] if isinstance(cur, dict) else cur[int(k)]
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
        return _clean(v.get('name') or v.get('artistName') or v.get('title') or v.get('nickname'))
    if isinstance(v, (list, tuple)):
        out = []
        for x in v:
            if isinstance(x, str):
                if x.strip():
                    out.append(_clean(x))
            elif isinstance(x, dict):
                n = x.get('name') or x.get('artistName') or x.get('singerName') or x.get('title') or x.get('nickname')
                if n:
                    out.append(_clean(n))
        return ', '.join(out)
    return ''


def _dur_seconds(v, key=''):
    if isinstance(v, str) and ':' in v:
        parts = v.strip().split(':')
        try:
            nums = [float(x) for x in parts]
            if len(nums) == 2:
                return int(nums[0] * 60 + nums[1])
            if len(nums) == 3:
                return int(nums[0] * 3600 + nums[1] * 60 + nums[2])
        except Exception:
            pass
    n = _num(v)
    if n <= 0:
        return 0
    k = key.lower()
    if ('millis' in k) or ('_ms' in k) or k in ('dt', 'timelen'):
        return int(n / 1000.0)
    if n > 20000:          # 以毫秒为单位但键名看不出
        return int(n / 1000.0)
    return int(n)


# ---------------------------------------------------------------------------
# 若干常见源的精确字段映射（比通用启发式更可靠）
# ---------------------------------------------------------------------------
def _extract_migu(raw):
    dur_s = _dur_seconds(raw.get('duration') or raw.get('length') or raw.get('songTime') or 0)
    cover = _dig(raw, 'imgItems', -1, 'img') or next((raw.get(k) for k in ('img3', 'img2', 'img1') if raw.get(k)), '')
    return {'song_name': _clean(raw.get('name') or raw.get('songName')), 'singers': _names(raw.get('singers') or raw.get('singerList')),
            'album': _clean(raw.get('album')) or _names(raw.get('albums')), 'duration_s': dur_s, 'duration': _fmt_dur(dur_s),
            'cover_url': _s(cover), 'identifier': _s(raw.get('contentId') or raw.get('copyrightId') or raw.get('id'))}


def _extract_kuwo(raw):
    dur_s = _dur_seconds(raw.get('DURATION') or raw.get('duration') or 0)
    cover = raw.get('hts_MVPIC') or raw.get('albumpic') or raw.get('pic') or ''
    return {'song_name': _clean(raw.get('SONGNAME') or raw.get('name') or raw.get('songName')),
            'singers': _clean(raw.get('ARTIST') or raw.get('artist')), 'album': _clean(raw.get('ALBUM') or raw.get('album')),
            'duration_s': dur_s, 'duration': _fmt_dur(dur_s), 'cover_url': _s(cover),
            'identifier': _s(raw.get('MUSICRID') or raw.get('rid') or raw.get('DC_TARGETID') or raw.get('id'))}


def _extract_qianqian(raw):
    dur_s = _dur_seconds(raw.get('duration') or raw.get('file_duration') or 0)
    return {'song_name': _clean(raw.get('title')), 'singers': _names(raw.get('artist') or raw.get('author')),
            'album': _clean(raw.get('albumTitle') or raw.get('album_title')), 'duration_s': dur_s, 'duration': _fmt_dur(dur_s),
            'cover_url': _s(raw.get('pic')), 'identifier': _s(raw.get('id') or raw.get('song_id'))}


def _extract_bodian(raw):
    dur_s = _dur_seconds(raw.get('duration') or 0)
    return {'song_name': _clean(raw.get('name')), 'singers': _clean(raw.get('artist')), 'album': _clean(raw.get('album')),
            'duration_s': dur_s, 'duration': _fmt_dur(dur_s), 'cover_url': _s(raw.get('albumPic') or raw.get('pic')),
            'identifier': _s(raw.get('id') or raw.get('songId'))}


def _extract_jamendo(raw):
    dur_s = _dur_seconds(raw.get('duration') or 0)
    cover = raw.get('image') or _dig(raw, 'album', 'image') or _dig(raw, 'artist', 'image') or ''
    return {'song_name': _clean(raw.get('name')), 'singers': _clean(_dig(raw, 'artist', 'name') or raw.get('artist_name')),
            'album': _clean(_dig(raw, 'album', 'name')), 'duration_s': dur_s, 'duration': _fmt_dur(dur_s),
            'cover_url': _s(cover), 'identifier': _s(raw.get('id'))}


def _extract_moov(raw):
    return {'song_name': _clean(raw.get('productTitle') or raw.get('title')),
            'singers': _clean(raw.get('artist')) or _names(raw.get('artists')),
            'album': _clean(raw.get('albumTitle')), 'duration_s': 0, 'duration': '',
            'cover_url': _s(raw.get('image')), 'identifier': _s(raw.get('productId'))}


def _extract_spotify(raw):
    d = _dig(raw, 'item', 'data') or {}
    if not isinstance(d, dict):
        return None
    artists = _dig(d, 'artists', 'items') or []
    names = []
    if isinstance(artists, list):
        for a in artists:
            n = _dig(a, 'profile', 'name') or (a.get('name') if isinstance(a, dict) else '')
            if n:
                names.append(_clean(n))
    dur_s = _num(_dig(d, 'duration', 'totalMilliseconds')) / 1000.0
    art = _dig(d, 'albumOfTrack', 'coverArt', 'sources') or []
    cover = ''
    if isinstance(art, list) and art:
        best = max([x for x in art if isinstance(x, dict)], key=lambda x: int(x.get('width') or 0), default={})
        cover = _s(best.get('url'))
    return {'song_name': _clean(d.get('name')), 'singers': ', '.join(names), 'album': _clean(_dig(d, 'albumOfTrack', 'name')),
            'duration_s': int(dur_s), 'duration': _fmt_dur(dur_s), 'cover_url': cover, 'identifier': _s(d.get('id') or raw.get('id'))}


def _extract_audius(raw):
    dur_s = _dur_seconds(raw.get('duration') or 0)
    cover = raw.get('artwork') or raw.get('cover_art') or ''
    user = raw.get('user') if isinstance(raw.get('user'), dict) else {}
    singers = _clean(user.get('name')) or _names(raw.get('artists'))
    return {'song_name': _clean(raw.get('title')), 'singers': singers, 'album': _clean(raw.get('album_backlink')),
            'duration_s': dur_s, 'duration': _fmt_dur(dur_s), 'cover_url': _s(cover), 'identifier': _s(raw.get('id'))}


# ---------------------------------------------------------------------------
# 通用启发式：从任意嵌套 dict 中找字段
# ---------------------------------------------------------------------------
TITLE_KEYS = ('title', 'name', 'songname', 'song_name', 'songName', 'SongName', 'trackName', 'track_name',
              'songname_original', 'filename', 'FileName', 'musicName', 'Name', 'song_title', 'titleName', 'song')
SINGER_KEYS = ('singers', 'singer', 'singername', 'singerName', 'SingerName', 'artist', 'artistName', 'artist_name',
               'author', 'Author', 'artists', 'ar', 'singerinfo', 'Singers', 'singer_list', 'artist_list', 'nickname', 'anchorName')
ALBUM_KEYS = ('album', 'album_name', 'albumName', 'AlbumName', 'album_title', 'albumTitle', 'albumname', 'al', 'albuminfo', 'albums')
DUR_KEYS = ('duration', 'Duration', 'duration_s', 'interval', 'dt', 'timelen', 'durationInMillis', 'duration_ms',
            'length', 'play_duration', 'songTime', 'time', 'song_duration')
COVER_KEYS = ('cover_url', 'coverUrl', 'cover', 'pic', 'Pic', 'picUrl', 'Picture', 'Image', 'image', 'albumPic',
              'img', 'img1', 'img2', 'img3', 'thumbnail', 'thumbnails', 'artwork', 'album_cover', 'albumCover', 'h_rt', 'm_rt', 'cover_path')
ID_KEYS = ('id', 'identifier', 'contentId', 'songmid', 'songMid', 'song_id', 'songId', 'hash', 'Hash', 'rid', 'MUSICRID',
           'rid_str', 'emid', 'SongId', 'songid', 'dcId', 'FileHash')


def _candidates(raw):
    cands = [raw]
    for path in (('entity', 'track'), ('track',), ('song',), ('data',), ('item',), ('entity',), ('result',), ('music',)):
        v = _dig(raw, *path)
        if isinstance(v, dict):
            cands.append(v)
    return cands


def _pick_text(cands, keys):
    for c in cands:
        for k in keys:
            v = c.get(k) if isinstance(c, dict) else None
            if isinstance(v, (str, int, float)) and str(v).strip():
                if isinstance(v, str):
                    return _clean(v)
                return str(v)
    return ''


def _pick_any(cands, keys):
    for c in cands:
        for k in keys:
            v = c.get(k) if isinstance(c, dict) else None
            if v not in (None, '', [], {}):
                return v, k
    return None, ''


def extract_meta_generic(source, raw):
    if not isinstance(raw, dict):
        return None
    if source == 'MiguMusicClient':
        return _extract_migu(raw)
    if source == 'KuwoMusicClient':
        return _extract_kuwo(raw)
    if source == 'QianqianMusicClient':
        return _extract_qianqian(raw)
    if source == 'BodianMusicClient':
        return _extract_bodian(raw)
    if source == 'JamendoMusicClient':
        return _extract_jamendo(raw)
    if source == 'MOOVMusicClient':
        return _extract_moov(raw)
    if source == 'SpotifyMusicClient':
        return _extract_spotify(raw)
    if source == 'AudiusMusicClient':
        return _extract_audius(raw)
    cands = _candidates(raw)
    title = _pick_text(cands, TITLE_KEYS)
    if not title:
        return None
    singers = ''
    album = ''
    dur_s = 0
    cover = ''
    ident = ''
    for c in cands:
        if not isinstance(c, dict):
            continue
        if not singers:
            v, _ = _pick_any([c], SINGER_KEYS)
            if v is not None:
                singers = _names(v)
        if not album:
            v, k = _pick_any([c], ALBUM_KEYS)
            if v is not None:
                album = _clean(v.get('name') or v.get('title') or v.get('albumName')) if isinstance(v, dict) else _names(v)
        if not dur_s:
            v, k = _pick_any([c], DUR_KEYS)
            if v is not None:
                dur_s = _dur_seconds(v, k)
        if not cover:
            v, _ = _pick_any([c], COVER_KEYS)
            if isinstance(v, dict):
                v = v.get('url') or v.get('src') or v.get('image') or ''
            elif isinstance(v, (list, tuple)):
                v = ''
                for x in v:
                    if isinstance(x, str) and x.startswith('http'):
                        v = x
                        break
                    if isinstance(x, dict) and (x.get('url') or x.get('src')):
                        v = x.get('url') or x.get('src')
                        break
            cover = _s(v)
        if not ident:
            v, _ = _pick_any([c], ID_KEYS)
            if v is not None and isinstance(v, (str, int)):
                ident = str(v)
    if isinstance(cover, str) and cover.startswith('//'):
        cover = 'https:' + cover
    return {'song_name': title, 'singers': singers or '未知歌手', 'album': album, 'duration_s': int(dur_s),
            'duration': _fmt_dur(dur_s), 'cover_url': cover, 'identifier': ident}


# ---------------------------------------------------------------------------
# 注册到 source_index
# ---------------------------------------------------------------------------
def install():
    import source_index
    for src in GENERIC_SOURCES:
        if src not in source_index.INDEX_SOURCES:
            source_index.INDEX_SOURCES.add(src)
        if src not in source_index.EXTRACTORS:
            source_index.EXTRACTORS[src] = (lambda raw, _s=src: extract_meta_generic(_s, raw))
        if src not in source_index.RESOLVER_ORDER:
            source_index.RESOLVER_ORDER[src] = list(RESOLVER_ORDER)


install()
