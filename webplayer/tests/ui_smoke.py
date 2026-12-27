"""Offline UI regression suite. Requires Playwright and its Chromium runtime."""
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[1]

def setup(browser, root, legacy=False, width=1240, height=780):
    p = browser.new_page(viewport={'width': width, 'height': height})
    p.set_default_timeout(4000)
    errors = []
    p.on('pageerror', lambda err: errors.append(str(err)))
    sources = [dict(id=str(i), label=n, short=n, enabled=True, index_mode=True) for i, n in enumerate('QQ音乐 酷狗音乐 汽水音乐 网易云音乐 哔哩哔哩 YouTube Apple音乐 喜马拉雅 懒人听书 蜻蜓FM'.split())]
    api = {'sources': sources, 'settings': dict(settings=dict(search={}, enabledSources=[s['id'] for s in sources]), defaults={}), 'library': {'items': [dict(id=str(i), song_name='本地测试 ' + str(i), singers='演示') for i in range(1200)]}, 'playlists': {'playlists': []}, 'cookies': {'sources': []}, 'deps': {}, 'update/status': {'current': '2.4.0'}}

    def route(r):
        url = urlsplit(r.request.url)
        if url.hostname != '127.0.0.1':
            return r.abort()
        if url.path.startswith('/api/local/'):
            import io, wave
            buf = io.BytesIO()
            with wave.open(buf, 'wb') as wav:
                wav.setparams((1, 2, 8000, 0, 'NONE', ''))
                wav.writeframes(bytes(16000 * 12))
            return r.fulfill(body=buf.getvalue(), content_type='audio/wav')
        if url.path.startswith('/api/bili/parts/'):
            return r.fulfill(json={'ok': True, 'total': 5, 'parts': [dict(token='p' + str(i), song_name='分段' + str(i)) for i in range(5)]})
        if url.path.endswith('/lyric'):
            return r.fulfill(json={'lyric': '[00:00]A\n[00:04]B'})
        if url.path.startswith('/api/'):
            return r.fulfill(json=api.get(url.path[5:], {}))
        file = root / (url.path.split('/')[-1] or 'index.html')
        if file.is_file():
            return r.fulfill(path=str(file))
        return r.abort()
    p.route('**/*', route)
    p.add_init_script("window.EventSource=class extends EventTarget{constructor(url){super();this.url=url;if(url.startsWith('/api/search?'))window.fakeSearch=this}close(){}};\n     window.framesRun=0;const raf=window.requestAnimationFrame;window.requestAnimationFrame=cb=>raf(t=>{framesRun++;cb(t)});\n " + ('if(!sessionStorage.r){localStorage.setItem(\'sp.theme\',\'"glass"\');sessionStorage.r=1}' if legacy else ''))
    if legacy:
        p.add_init_script('''window.chrome ??= {};
          chrome.webview = Object.assign(new EventTarget(), {postMessage(msg) {
            if (msg === 'pick-download-dir') this.dispatchEvent(new MessageEvent('message',{data:'download-dir:D:/音频 目录'}));
            if (msg.startsWith('theme:')) window.nativeTheme = msg.slice(6);
          }});''')
    p.goto('http://127.0.0.1:28643/?desktop=1')
    p.wait_for_timeout(350)
    return (p, errors)

def bench(p, n):
    print('init', p.evaluate('()=>({chips:document.querySelectorAll(".chip").length,lib:document.querySelectorAll("#libList li").length,anim:document.getAnimations().length})'))
    frames = p.evaluate('framesRun')
    p.wait_for_timeout(750)
    print('raf in 750ms', p.evaluate('framesRun') - frames)
    p.fill('#searchInput', '测试曲目')
    p.click('#searchBtn')
    print('sync ms', p.evaluate("n=>{\n   const start=performance.now();\n   for(let i=0;i<n;i++)fakeSearch.dispatchEvent(new MessageEvent('result',{data:JSON.stringify({token:'r'+i,source_id:String(i%10),source:'音源'+(i%10),song_name:'模拟曲目 '+i,singers:'测试艺人',album:'测试专辑',duration:'3:15',parts_total:i===0?4:0,resolve_state:'pending'})}));\n   fakeSearch.dispatchEvent(new Event('done'));\n   return performance.now()-start\n }", n))
    p.wait_for_timeout(350)
    print('update ms', p.evaluate("n=>{ const start=performance.now();for(let i=0;i<n;i++)applyTrackUpdate({token:'r'+i,state:'resolved',file_size:'8 MB'});return performance.now()-start}", n))
    p.wait_for_timeout(350)
    print('loaded', p.evaluate("()=>[results.length,visibleTokens.length,document.querySelectorAll('.row').length,document.querySelector('.r-size')?.textContent,document.querySelectorAll('*').length]"))

def check(p):
    for i in range(25):
        p.evaluate("()=>{const w=document.querySelector('.results-wrap');w.scrollTop=w.scrollHeight}")
        p.wait_for_timeout(45)
    print('bottom', p.evaluate("()=>[document.querySelectorAll('.row').length,Array.from(document.querySelectorAll('.row')).at(-1)?.dataset.trackId,document.querySelectorAll('*').length]"))
    cdp = p.context.new_cdp_session(p)
    cdp.send('HeapProfiler.collectGarbage')
    print('JS heap (MiB)', round(cdp.send('Runtime.getHeapUsage')['usedSize'] / 1048576, 2))
if __name__ == '__main__':
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        p, errors = setup(b, ROOT / 'static', True)
        p.set_default_timeout(5000)
        assert p.evaluate("document.documentElement.dataset.theme==='ivory' && document.documentElement.classList.contains('glass-on')")
        p.click('#appearanceBtn')
        assert p.locator('#themeSelect button').count() == 6
        assert p.locator('#titlebarDrag').inner_text().strip() == ''
        assert p.locator('#titlebarDrag').bounding_box()['width'] > 500
        assert p.locator('#brandMark:visible').count() == 1
        assert p.locator('#appTitlebar button').count() == 3
        for glass in [True, False]:
            colors = set()
            for choice in p.locator('#themeSelect button').all():
                choice.click()
                assert p.evaluate("document.documentElement.classList.contains('glass-on')") == glass
                name = choice.get_attribute('data-theme')
                assert p.evaluate('nativeTheme') == name
                path = '/static/soundtrack' + ('' if name == 'aurora' else '-' + name) + '.svg'
                assert p.locator('link[rel="icon"]').get_attribute('href') == path
                assert path in p.locator('#brandMark').evaluate('el => getComputedStyle(el).backgroundImage')
                p.evaluate('async path => {const i=new Image();i.src=path;await i.decode()}', path)
                colors.add(p.evaluate('getComputedStyle(document.body).background'))
            assert len(colors) == 6
            p.click('#glassToggle')
        p.click('#themeSelect [data-theme="noir"]')
        p.keyboard.press('Escape')
        p.reload()
        p.wait_for_selector('.chip')
        assert p.evaluate("document.documentElement.dataset.theme==='noir' && document.documentElement.classList.contains('glass-on')")
        assert p.locator('link[rel="icon"]').get_attribute('href') == '/static/soundtrack-noir.svg'
        assert p.locator('#libList li').count() == 0
        p.click('#openLibrary')
        assert p.evaluate("getComputedStyle(sideDrawer).backdropFilter.includes('blur') && parseFloat(getComputedStyle(sideDrawer).borderRadius)>0")
        p.evaluate('applyGlassEffect(false, false)')
        assert p.evaluate("getComputedStyle(sideDrawer).backdropFilter==='none'")
        p.evaluate('applyGlassEffect(true, false)')
        p.click('#libChangeDir')
        p.click('#pickDownloadDir')
        assert p.input_value('#setDownloadDir') == 'D:/音频 目录'
        p.evaluate("appDefaults.downloadDir='C:/default'")
        p.click('#resetDownloadDir')
        assert p.input_value('#setDownloadDir') == 'C:/default'
        p.keyboard.press('Escape')
        p.click('#drawerClose')
        bench(p, 1200)
        p.click('.parts-toggle')
        p.wait_for_selector('.part-card')
        assert p.locator('.part-card').count() == 5
        p.click('.parts-toggle')
        check(p)
        assert p.locator('.row').last.get_attribute('data-track-id') == 'r1199'
        assert p.locator('.row').count() <= 50
        assert p.evaluate('results.length===1200 && visibleTokens.length===1200')
        for ratio in [0.5, 0.9, 0.1, 0.8, 0]:
            p.evaluate("f=>{const el=document.querySelector('.results-wrap');el.scrollTop=f*(el.scrollHeight-el.clientHeight)}", ratio)
            p.wait_for_timeout(170)
            assert p.evaluate("()=>{const wrap=document.querySelector('.results-wrap').getBoundingClientRect();\n    return !!document.elementFromPoint(wrap.x+140,wrap.y+wrap.height/2).closest('.row')}"), ratio
        p.locator('.chip').first.click()
        assert p.evaluate('visibleTokens.length') == 1080
        p.click('#allSourcesBtn')
        assert p.evaluate('visibleTokens.length') == 1200
        p.click('#openLibrary')
        p.wait_for_selector('#libList li')
        assert p.locator('#libList li').count() < 60
        p.click('#libPlayAllBtn')
        assert p.evaluate('queue.length') == 1200
        p.evaluate("()=>{const el=document.querySelector('[data-pane=library]');el.scrollTop=el.scrollHeight}")
        p.wait_for_timeout(180)
        assert p.locator('#libList li').last.get_attribute('data-track-id') == 'local:1199'
        p.locator('#libList li').last.hover()
        p.locator('#libList li').last.locator('.lib-play').click()
        p.wait_for_function('audio.readyState>=2 && !audio.paused')
        print('queue', p.evaluate('queue.length'), 'hidden rows', p.locator('#queueList li').count())
        assert p.locator('#queueList li').count() == 0
        p.click('#lyricsToggle')
        p.wait_for_selector('.lr')
        p.evaluate('audio.currentTime=6')
        p.wait_for_function("document.querySelector('.lr.active')?.textContent==='B'")
        p.click('#openQueue')
        assert 0 < p.locator('#queueList li').count() < 60
        p.click('#prevBtn')
        p.wait_for_function('audio.currentTime<3')
        p.click('#prevBtn')
        p.wait_for_function("currentId==='local:1198' && !audio.paused")
        p.click('#playBtn')
        p.wait_for_function('audio.paused')
        p.click('#drawerClose')
        p.wait_for_timeout(500)
        fr = p.evaluate('framesRun')
        p.wait_for_timeout(350)
        assert p.evaluate('framesRun') == fr
        for w, h in [(1000, 650), (390, 800), (1440, 840)]:
            p.set_viewport_size(dict(width=w, height=h))
            p.wait_for_timeout(150)
            assert p.evaluate("['.topbar','.results-wrap','.player'].every(s=>{const n=document.querySelector(s);return n.scrollWidth<=n.clientWidth+2})"), w
        p.click('#openPlaylists')
        p.evaluate('()=>{\n    playlists=[{id:"synthetic",name:"演示",items:Array.from({length:1200},(_,i)=>({id:String(i),title:String(i)}))}];\n    currentPlaylistId="synthetic";\n    renderPlaylistsView();\n  }')
        assert 0 < p.locator('.pl-item').count() < 60
        p.click('#drawerClose')
        p.click('#searchSettingsBtn')
        p.wait_for_selector('#settingsModal')
        p.keyboard.press('Escape')
        p.click('#cookieBtn')
        p.wait_for_selector('#cookieModal')
        p.keyboard.press('Escape')
        assert not errors, errors
        print('PASS')
        b.close()
