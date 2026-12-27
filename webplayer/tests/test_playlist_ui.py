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
        # The virtual list replaces rows on resize. Measure the current row
        # and its container in the same animation frame.
        p.wait_for_function("""() => {
            const el = document.querySelector('.lib-item');
            return el && el.scrollWidth <= el.clientWidth && el.offsetHeight === 66;
        }""")
        assert first.locator('.lib-btn').count() == 7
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
    assert first.locator('.lib-save').is_hidden()
    first.locator('.track-more').click()
    assert p.locator('#mobileMenu a').get_attribute('href') == '/api/local/0?download=1'
    p.click('#mobileMenuActions .danger')
    p.click('#actionCancel')
    assert p.evaluate("queue.join() === 'local:9' && localItems.length === 1200")
    p.click('#openPlaylists')
    p.click('.pl-row[data-pid=p]')
    p.wait_for_selector('.pl-item .pl-flag.down')
    assert not p.locator('.pl-item .pl-item-download').count()
    lists[0]['items'][0]['downloaded'] = False
    p.evaluate('loadPlaylists()')
    p.wait_for_selector('.pl-item.missing .pl-flag.missing')
    assert p.is_disabled('.pl-item.missing .pl-item-play')
    assert not p.locator('.pl-item .pl-item-download').count()
    assert p.locator('#plPlayAllBtn').is_disabled()
    p.click('.pl-item .q-main')
    assert p.evaluate("!currentId && queue.join() === 'local:9'")
    assert not errors, errors
    p.close()


def check_dialogs(browser):
    p, errors = setup(browser, ROOT / 'static')
    p.on('dialog', lambda d: (errors.append('Browser dialog: ' + d.type), d.dismiss()))
    lists, writes = [], []

    def respond(r):
        method = r.request.method
        if method == 'GET':
            return r.fulfill(json={'playlists': lists})
        data = r.request.post_data_json if method != 'DELETE' else {}
        writes.append((method, data))
        if method == 'DELETE':
            lists.pop()
            return r.fulfill(json={'ok': True})
        if data['name'] == '重复':
            return r.fulfill(status=409, json={'error': '已有同名播放列表'})
        if method == 'POST':
            items = []
            if 'localId' in data:
                items.append(dict(id='r', title='本地测试', artist='示例', localOnly=True,
                                  localId=data['localId'], downloaded=True))
            lists.append(dict(id='p' + str(len(lists)), name=data['name'], items=items))
        else:
            lists[-1]['name'] = data['name']
        return r.fulfill(json={'ok': True, 'playlist': lists[-1]})

    p.route('**/api/playlists', respond)
    p.route('**/api/playlists/*', respond)
    p.click('#openLibrary')
    p.locator('.lib-item').first.hover()
    p.locator('.lib-add').first.click()
    p.click('#plPickerNewBtn')
    assert p.evaluate("document.activeElement.id === 'actionInput'")
    p.keyboard.press('Escape')
    p.wait_for_selector('#plPicker[open]')
    assert not writes and p.evaluate("plPickerTrack.localId === '0'")
    p.click('#plPickerNewBtn')
    for name in ['   ', '字' * 61]:
        p.fill('#actionInput', name)
        assert p.is_disabled('#actionSubmit')
    p.fill('#actionInput', '重复')
    p.keyboard.press('Enter')
    p.wait_for_selector('#actionError')
    assert p.input_value('#actionInput') == '重复'
    p.fill('#actionInput', '  周末  ')
    p.keyboard.press('Enter')
    p.wait_for_selector('dialog[open]', state='detached')
    assert writes[-1] == ('POST', {'name':'周末', 'localId':'0'}) and len(writes) == 2
    assert p.evaluate("!currentId && !queue.length && !plPickerTrack")
    p.click('[data-tab=playlists]')
    p.click('#plNewBtn')
    p.fill('#actionInput', '测试列表')
    p.click('#actionSubmit')
    p.wait_for_selector('#plRenameBtn')
    p.click('#plRenameBtn')
    assert p.input_value('#actionInput') == '测试列表' and p.is_disabled('#actionSubmit')
    p.fill('#actionInput', '  新名称 <音乐>  ')
    p.keyboard.press('Enter')
    p.wait_for_function("document.getElementById('plDetailName').textContent === '新名称 <音乐>'")
    assert writes[-1] == ('PATCH', {'name': '新名称 <音乐>'})
    for cancel in ['#actionClose', '#actionCancel', 'outside', 'escape']:
        p.click('#plDeleteBtn')
        assert p.evaluate("document.activeElement.id === 'actionCancel'")
        if cancel == 'outside':
            p.mouse.click(6, 8)
        elif cancel == 'escape':
            p.keyboard.press('Escape')
        else:
            p.click(cancel)
        p.wait_for_selector('#actionDialog', state='hidden')
        assert len(lists) == 2 and p.is_visible('#plRenameBtn')
    p.click('#plDeleteBtn')
    p.click('#actionSubmit')
    p.wait_for_selector('#plNewBtn')
    assert len(lists) == 1 and len(writes) == 5
    p.click('[data-tab=library]')
    p.locator('.lib-item').first.hover()
    p.locator('.lib-del').first.click()
    p.click('#actionCancel')
    assert p.evaluate('localItems.length === 1200')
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
        p.wait_for_function("""() => {
            const el = document.querySelector('.pl-item');
            return el && el.scrollWidth <= el.clientWidth && el.offsetHeight === 66;
        }""")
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
    p.wait_for_function('!playlistDownloads.size && !taskStreams.size')
    assert not errors, errors
    p.close()


def check_order(browser):
    p, errors = setup(browser, ROOT / 'static')
    ids = list('abc')
    def reorder(route):
        payload = route.request.post_data_json
        assert payload['expected'] == ids
        ids[:] = payload['order']
        route.fulfill(json={'ok': True, 'order': ids})
    p.route('**/api/playlists', lambda r: r.fulfill(json={
        'playlists': [dict(id=i, name=i, items=[]) for i in ids]}))
    p.route('**/api/playlists/reorder', reorder)
    p.click('#openPlaylists')
    p.locator('#sideDrawer').evaluate('el => Promise.all(el.getAnimations().map(a => a.finished))')
    handles = p.locator('.pl-grip')
    handles.first.drag_to(handles.last)
    p.wait_for_function("playlists.map(pl=>pl.id).join('')==='bca'")
    assert p.evaluate('!currentPlaylistId && !document.querySelector("#mobileMenu").open')
    handles.last.press('ArrowUp')
    p.wait_for_function("playlists.map(pl=>pl.id).join('')==='bac'")
    handles.first.click()
    p.get_by_text('移到最下方', exact=True).click()
    p.wait_for_function("playlists.map(pl=>pl.id).join('')==='acb'")
    assert ids == list('acb') and not errors, errors
    p.click('#drawerClose')
    p.click('#chooseSources')
    p.fill('#sourceFind', '网易')
    assert p.locator('#setSources .set-src:visible').count() == 1
    p.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        check(browser)
        check_local(browser)
        check_dialogs(browser)
        check_order(browser)
        browser.close()
        print('Playlist download, local picker and dialog UI PASS')
