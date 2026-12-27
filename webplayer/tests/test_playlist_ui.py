"""Playlist download interaction with mocked network, using ui_smoke's browser setup."""
from ui_smoke import ROOT, setup, sync_playwright


def check_local(browser):
    p, errors = setup(browser, ROOT / 'static')
    lists = [dict(id='p', name='通勤', items=[]), dict(id='q', name='演示', items=[])]
    p.route('**/api/playlists', lambda r: r.fulfill(json={'playlists': lists}))
    payloads = []

    def add(r):
        payloads.append(r.request.post_data_json)
        if r.request.url.endswith('q/items'):
            return r.fulfill(status=404, json={'error':'文件不存在'})
        lists[0]['items'].append(dict(id='i', title='本地测试 0', artist='演示',
                                      localId='0', localOnly=True, downloaded=True))
        r.fulfill(json={'ok': True, 'playlist':lists[0]})

    p.route('**/api/playlists/*/items', add)
    p.click('#openLibrary')
    p.locator('#sideDrawer').evaluate('el => Promise.all(el.getAnimations().map(a => a.finished))')
    first = p.locator('.lib-item').first
    for width in (1240, 390, 320):
        p.set_viewport_size(dict(width=width, height=780))
        assert first.evaluate('(el) => el.scrollWidth <= el.clientWidth && el.offsetHeight === 66'), width
        assert first.locator('.lib-btn').count() == 4
    p.evaluate("queue = ['local:9']; history = ['local:8']; renderQueue()")
    first.locator('.lib-add').click()
    p.wait_for_selector('.pl-pick-row[data-pid=p]')
    p.evaluate("() => { const b=document.querySelector('.pl-pick-row'); b.click(); b.click(); }")
    p.wait_for_selector('#plPicker', state='hidden')
    assert payloads == [{'localId': '0'}]
    assert p.evaluate("!currentId && queue.join() === 'local:9' && history.join() === 'local:8' && activeTab === 'library'")
    first.locator('.lib-add').click()
    p.wait_for_selector('.pl-pick-row.added:disabled')
    p.click('.pl-pick-row[data-pid=q]')
    p.wait_for_selector('#plPickError')
    assert p.locator('#plPickError').inner_text() == '文件不存在'
    p.keyboard.press('Escape')
    p.click('[data-tab=playlists]')
    p.click('.pl-row[data-pid=p]')
    p.wait_for_selector('.pl-item .pl-flag.down')
    assert not p.locator('.pl-item .pl-item-download').count()
    lists[0]['items'][0]['downloaded'] = False
    p.evaluate('loadPlaylists()')
    p.wait_for_selector('.pl-item.missing .pl-item-play:disabled')
    assert not p.locator('.pl-item .pl-item-download').count()
    assert p.locator('#plPlayAllBtn').is_disabled()
    p.click('.pl-item .q-main')
    assert p.evaluate("!currentId && queue.join() === 'local:9'")
    assert not errors, errors
    p.close()


def check(browser):
    p, errors = setup(browser, ROOT / 'static')
    items = [dict(id=str(i), title='演示曲目 ' + str(i), artist='示例', downloaded=i == 1)
             for i in range(1200)]
    p.route('**/api/playlists', lambda r: r.fulfill(json=dict(playlists=[dict(id='demo', name='列表', items=items)])))
    posts = []

    def post(r):
        posts.append((r.request.method, r.request.url.split('/api/')[-1]))
        if r.request.url.endswith('/token'):
            r.fulfill(json={'token': 'synthetic'})
        else:
            assert r.request.post_data_json == {'token': 'synthetic'}
            r.fulfill(json={'download_id': 'demo'})

    p.route('**/api/playlists/demo/items/*/token', post)
    p.route('**/api/download', post)
    p.click('#openPlaylists')
    p.click('.pl-row')
    first = p.locator('.pl-item-download').first
    assert p.locator('[data-iid="1"] .pl-item-download').count() == 0
    assert p.locator('.pl-item').count() < 60
    for width in [1240, 390, 320]:
        p.set_viewport_size(dict(width=width, height=780))
        assert p.locator('.pl-item').first.evaluate('(el) => el.scrollWidth <= el.clientWidth && el.offsetHeight === 66')
    first.click()
    p.wait_for_function("taskStreams.has('demo')")
    assert p.evaluate("activeTab === 'playlists' && !queue.length && !currentId")
    assert first.is_disabled()
    p.evaluate("downloadPlaylistItem('demo','0')")
    assert posts == [('POST', 'playlists/demo/items/0/token'), ('POST', 'download')]
    pane = p.locator('[data-pane="playlists"]')
    pane.evaluate('el => el.scrollTop = el.scrollHeight')
    p.wait_for_selector('[data-iid="1199"]', state='attached')
    pane.evaluate('el => el.scrollTop = 0')
    p.wait_for_selector('[data-iid="0"] .pl-item-download:disabled')
    p.evaluate("""status => taskStreams.get('demo').dispatchEvent(
        new MessageEvent('progress',{data:JSON.stringify({status})}))""", 'error')
    assert first.is_enabled()
    p.route('**/api/library', lambda r: r.fulfill(json={'items': [dict(id='new', song_name=items[0]['title'], singers='示例')]}))
    first.click()
    p.wait_for_function("taskStreams.has('demo')")
    p.evaluate("""status => taskStreams.get('demo').dispatchEvent(
        new MessageEvent('progress',{data:JSON.stringify({status})}))""", 'done')
    p.wait_for_selector('[data-iid="0"] .pl-flag.down')
    assert p.locator('[data-iid="0"] .pl-item-download').count() == 0
    assert p.evaluate('!playlistDownloads.size && !taskStreams.size')
    assert not errors, errors
    p.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        check(browser)
        check_local(browser)
        browser.close()
        print('Playlist download and local picker UI PASS')
