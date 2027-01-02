"""Offline checks for the WebView2 handshake, appearance controls and opaque fallback."""
from playwright.sync_api import sync_playwright
from ui_smoke import setup, ROOT


def notify(page, status):
    page.evaluate("""value => chrome.webview.dispatchEvent(
        new MessageEvent('message', { data: 'glass:' + value }))""", status)


def live(page):
    return page.evaluate("document.documentElement.classList.contains('desktop-glass')")


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        p, errors = setup(browser, ROOT / 'static', legacy=True, width=1000, height=650)
        p.click('#appearanceBtn')
        assert not live(p) and not p.is_visible('#glassControls')
        notify(p, 'ready')
        assert live(p) and p.is_visible('#glassControls')
        assert p.input_value('#glassTransparency') == '68'
        p.locator('#glassTransparency').press('End')
        assert p.inner_text('#glassPercent') == '100%'
        assert p.evaluate("getComputedStyle(document.body).backgroundImage") == 'none'
        p.click('[data-ink=dark]')
        p.click('#glassTuning summary')
        ranges = p.locator('#glassRanges input')
        assert ranges.count() == 6
        for slider in ranges.all():
            slider.press('End')
            assert slider.input_value() == slider.get_attribute('max')
        p.click('button[aria-label="重置面板饱和度"]')
        assert p.input_value('#glass-saturation') == '160'
        assert p.input_value('#glass-blur') == '24'
        assert p.locator('#appearancePanel').evaluate(
            'el => el.scrollWidth <= el.clientWidth + 1 && el.getBoundingClientRect().bottom < innerHeight')
        p.reload()
        p.click('#appearanceBtn')
        notify(p, 'ready')
        assert p.input_value('#glassTransparency') == '100'
        assert p.input_value('#glass-blur') == '24'
        assert p.locator('html').get_attribute('data-glass-ink') == 'dark'
        for status in ('energy', 'transparency', 'contrast', 'remote', 'unavailable'):
            notify(p, status)
            assert not live(p) and not p.is_visible('#glassControls')
            assert p.inner_text('#glassStatus')
            if status == 'energy':
                assert '节能' in p.inner_text('#glassStatus')
            assert p.evaluate("getComputedStyle(document.body).backgroundColor.startsWith('rgb(')")
            assert p.locator('#glassToggle').get_attribute('aria-checked') == 'true'
            notify(p, 'ready')
            assert live(p) and p.input_value('#glassTransparency') == '100'
        p.click('#glassReset')
        assert p.input_value('#glassTransparency') == '68'
        assert p.input_value('#glass-blur') == '0'
        assert p.locator('html').get_attribute('data-glass-ink') == 'auto'
        for choice in p.locator('#themeSelect button').all():
            choice.click()
            assert live(p)
        p.click('#glassToggle')
        notify(p, 'ready')  # Delayed reply must not turn the effect back on.
        assert not live(p) and not p.is_visible('#glassSettings')
        assert not errors, errors
        web, web_errors = setup(browser, ROOT / 'static')
        web.goto('http://127.0.0.1:28643/')
        web.click('#appearanceBtn')
        web.click('#glassToggle')
        assert not live(web) and not web.is_visible('#glassSettings')
        assert 'radial-gradient' in web.evaluate('getComputedStyle(document.body).backgroundImage')
        assert not web_errors, web_errors
        browser.close()
        print('PASS: desktop glass, preferences, fallback, ordinary browser')


if __name__ == '__main__':
    main()
