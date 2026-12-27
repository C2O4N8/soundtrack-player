"""Generate six UI and Windows icons using the original purple SVG as master."""
from pathlib import Path
from struct import pack
import re
from base64 import b64decode
from playwright.sync_api import sync_playwright

ASSETS = Path(__file__).resolve().parents[1] / 'static'
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
# Tile (three stops), wave (three stops), rim. Keep the rim visible on like surfaces.
VARIANTS = {
    'noir':   ('#47474d', '#202023', '#08080a', '#fff', '#fff', '#cacbd2', '#67676e'),
    'ivory':  ('#fff', '#f5f6ff', '#dbe1f4', '#382969', '#5940b4', '#8c357a', '#bec4dc'),
    'ocean':  ('#11b9d7', '#076ace', '#103d8e', '#fff', '#effdff', '#90eeff', '#1785dd'),
    'forest': ('#49bb72', '#0a8756', '#07402f', '#fff', '#efffee', '#b9f7c2', '#37a36f'),
    'sunset': ('#ff973d', '#e34e1c', '#a61d4a', '#fff', '#fff9ee', '#ffd29a', '#ed682b'),
}


def render_ico(page, svg):
    page.set_content('<style>body{margin:0}svg{display:block}</style>' + svg)
    directory = bytearray(pack('<HHH', 0, 1, len(SIZES)))
    data = bytearray()
    for size in SIZES:
        page.set_viewport_size({'width': size, 'height': size})
        # Classic DIB entries keep .NET Framework small-icon resizing reliable.
        # Windows accepts PNG for the large Explorer and high-DPI entries.
        if size <= 64:
            rgba = b64decode(page.evaluate("""async size => {
                const image = new Image();
                image.src = 'data:image/svg+xml,' + encodeURIComponent(document.querySelector('svg').outerHTML);
                await image.decode();
                const canvas = document.createElement('canvas');
                canvas.width = canvas.height = size;
                const ctx = canvas.getContext('2d');
                ctx.drawImage(image, 0, 0, size, size);
                return btoa(String.fromCharCode(...ctx.getImageData(0,0,size,size).data));
            }""", size))
            data_size = len(rgba)
            dib = bytearray(pack('<IiiHHIIiiII', 40, size, size * 2, 1, 32, 0, data_size, 0, 0, 0, 0))
            mask = bytearray(((size + 31) // 32) * 4 * size)
            for y in reversed(range(size)):
                for x in range(size):
                    offset = (size * y + x) * 4
                    r, g, b, a = rgba[offset:offset + 4]
                    dib.extend((b, g, r, a))
                    if not a:
                        mask[(size - y - 1) * (len(mask) // size) + x // 8] |= 128 >> (x % 8)
            entry = dib + mask
        else:
            entry = page.screenshot(omit_background=True)
        directory.extend(pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32,
                              len(entry), 6 + len(SIZES) * 16 + len(data)))
        data.extend(entry)
    return directory + data


def main():
    master = (ASSETS / 'soundtrack.svg').read_text(encoding='utf-8')
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        (ASSETS / 'soundtrack.ico').write_bytes(render_ico(page, master))
        for name, colors in VARIANTS.items():
            stops = iter(colors[:6])
            svg, count = re.subn(r'stop-color="[^"]+"', lambda _: f'stop-color="{next(stops)}"', master)
            assert count == 6
            svg = svg.replace('fill="url(#tile)"', f'fill="url(#tile)" stroke="{colors[6]}" stroke-width="1.5"')
            base = ASSETS / ('soundtrack-' + name)
            base.with_suffix('.svg').write_text(svg, encoding='utf-8', newline='\n')
            base.with_suffix('.ico').write_bytes(render_ico(page, svg))
        browser.close()


if __name__ == '__main__':
    main()
