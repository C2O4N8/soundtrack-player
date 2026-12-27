"""musicdl 网页版可用音乐源配置（对应 musicdl 2.14.2）。

default=True 的芯片在页面打开时默认点亮；其余在界面顶部一键切换。
未列入的 5 个客户端在未配置账号/凭证时连构造都会 assert 失败，会让整个
MusicClient 无法创建，故不放进此列表：
  - TIDALMusicClient：需要 TIDAL 账号 cookies；
  - FiveSongMusicClient / HeishanMusicClient / KKWSMusicClient /
    XiagebaMusicClient：需要夸克网盘 quark_parser_config.cookies。
"""

SUPPORTED_SOURCES = {
    # --- Platforms in Greater China ---
    'QQMusicClient':        {'label': 'QQ音乐',      'short': 'QQ',          'default': False},
    'KugouMusicClient':     {'label': '酷狗音乐',    'short': 'Kugou',       'default': False},
    'StreetVoiceMusicClient': {'label': '街声',      'short': 'StreetVoice', 'default': False},
    'SodaMusicClient':      {'label': '汽水音乐',    'short': 'Soda',        'default': False},
    'FiveSingMusicClient':  {'label': '5SING音乐',   'short': 'FiveSing',    'default': False},
    'NeteaseMusicClient':   {'label': '网易云音乐',  'short': 'Netease',     'default': False},
    'QianqianMusicClient':  {'label': '千千音乐',    'short': 'Qianqian',    'default': False},
    'MiguMusicClient':      {'label': '咪咕音乐',    'short': 'Migu',        'default': False},
    'KuwoMusicClient':      {'label': '酷我音乐',    'short': 'Kuwo',        'default': False},
    'BilibiliMusicClient':  {'label': 'B站音频',     'short': 'Bilibili',    'default': True},
    'BodianMusicClient':    {'label': '波点音乐',    'short': 'Bodian',      'default': False},
    'MOOVMusicClient':      {'label': '摩音符',      'short': 'MOOV',        'default': False},
    # --- Global Streaming / Indie ---
    'YouTubeMusicClient':   {'label': 'YouTube音乐', 'short': 'YouTubeMusic', 'default': False},
    'JooxMusicClient':      {'label': 'JOOX音乐',    'short': 'Joox',        'default': False},
    'AppleMusicClient':     {'label': '苹果音乐',    'short': 'AppleMusic',  'default': False},
    'JamendoMusicClient':   {'label': 'Jamendo简音乐', 'short': 'Jamendo',   'default': False},
    'SoundCloudMusicClient': {'label': 'SoundCloud声云', 'short': 'SoundCloud', 'default': False},
    'DeezerMusicClient':    {'label': 'Deezer音乐',  'short': 'Deezer',      'default': False},
    'QobuzMusicClient':     {'label': 'Qobuz音乐',   'short': 'Qobuz',       'default': False},
    'SpotifyMusicClient':   {'label': 'Spotify音乐', 'short': 'Spotify',     'default': False},
    'FMAMusicClient':       {'label': 'FMA自由音乐网', 'short': 'FMA',       'default': False},
    'JioSaavnMusicClient':  {'label': 'JioSaavn音乐', 'short': 'JioSaavn',  'default': False},
    'OpenGameArtMusicClient': {'label': 'OpenGameArt素材网', 'short': 'OpenGameArt', 'default': False},
    'SunoMusicClient':      {'label': 'Suno AI音乐', 'short': 'Suno',        'default': False},
    'WikimediaCommonsMusicClient': {'label': '维基共享音频', 'short': 'Wikimedia', 'default': False},
    'AudiusMusicClient':    {'label': 'Audius音乐',  'short': 'Audius',      'default': False},
    'CCMixterMusicClient':  {'label': 'ccMixter混音', 'short': 'CCMixter',   'default': False},
    # --- Audio / Radio ---
    'XimalayaMusicClient':  {'label': '喜马拉雅',    'short': 'Ximalaya',    'default': False},
    'LizhiMusicClient':     {'label': '荔枝FM',      'short': 'Lizhi',       'default': False},
    'QingtingMusicClient':  {'label': '蜻蜓FM',      'short': 'Qingting',    'default': False},
    'LRTSMusicClient':      {'label': '懒人听书',    'short': 'LRTS',        'default': False},
    'ITunesMusicClient':    {'label': '苹果播客',    'short': 'ITunes',      'default': False},
    # --- Aggregators / Multi-Source Gateways ---
    'MP3JuiceMusicClient':  {'label': 'MP3Juice',    'short': 'MP3Juice',    'default': False},
    'TuneHubMusicClient':   {'label': 'TuneHub音乐', 'short': 'TuneHub',     'default': False},
    'GDStudioMusicClient':  {'label': 'GD音乐台',    'short': 'GDStudio',    'default': False},
    'MyFreeMP3MusicClient': {'label': 'MyFreeMP3',   'short': 'MyFreeMP3',   'default': False},
    'JBSouMusicClient':     {'label': '煎饼搜',      'short': 'JBSou',       'default': False},
    'XiaoBaiMusicClient':   {'label': '小白音乐',    'short': 'XiaoBai',     'default': False},
    # --- Unofficial Download Sites / Scrapers ---
    'MituMusicClient':      {'label': '米兔音乐',    'short': 'Mitu',        'default': False},
    'BuguyyMusicClient':    {'label': '布谷音乐',    'short': 'Buguyy',      'default': False},
    'GequbaoMusicClient':   {'label': '歌曲宝',      'short': 'Gequbao',     'default': False},
    'YinyuedaoMusicClient': {'label': '音乐岛',      'short': 'Yinyuedao',   'default': False},
    'FangpiMusicClient':    {'label': '放屁音乐',    'short': 'Fangpi',      'default': False},
    'GequhaiMusicClient':   {'label': '歌曲海',      'short': 'Gequhai',     'default': False},
    'HTQYYMusicClient':     {'label': '好听轻音乐网', 'short': 'HTQYY',      'default': False},
    'TwoT58MusicClient':    {'label': '爱听音乐网',  'short': 'TwoT58',      'default': False},
    'YinyuekuMusicClient':  {'label': '音乐库',      'short': 'Yinyueku',    'default': False},
    'GequkeMusicClient':    {'label': '歌曲客',      'short': 'Gequke',      'default': False},
    'MGMP3MusicClient':     {'label': '木瓜音乐',    'short': 'MGMP3',       'default': False},
    'LeedodoMusicClient':   {'label': '乐多多轻音乐', 'short': 'Leedodo',    'default': False},
    'SgogoMusicClient':     {'label': '搜歌网',      'short': 'Sgogo',       'default': False},
    'XMFWAVMusicClient':    {'label': '小蜜蜂音乐网', 'short': 'XMFWAV',      'default': False},
}

SOURCE_ORDER = list(SUPPORTED_SOURCES.keys())
