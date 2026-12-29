"""Export formal design PNGs. Run from the checkout with Playwright and Chrome."""
from playwright.sync_api import sync_playwright

from layout import STYLE, OUT
from operations_pages import PAGES as OPS
from platform_pages import PAGES as PLATFORM


def render():
    pages = {**PLATFORM, **OPS}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        errors = []
        for key, build in pages.items():
            page.set_content(f'<!doctype html><meta charset="utf-8"><style>{STYLE}</style>{build()}')
            page.evaluate("document.fonts.ready")
            faults = page.evaluate("""() => Array.from(document.querySelectorAll(
              'body,main,nav,header,.box,.field,.card,td,.title,.btn,.editor'
            )).filter(el => el.scrollWidth > el.clientWidth+1 || el.scrollHeight > el.clientHeight+1
              || el.getBoundingClientRect().bottom>900 || el.getBoundingClientRect().right>1440)
              .map(el => [el.className||el.tagName,el.innerText.slice(0,12),el.scrollWidth-el.clientWidth,
                          el.scrollHeight-el.clientHeight, Math.round(el.getBoundingClientRect().bottom)])""")
            if faults:
                errors.append((key, faults))
            page.screenshot(path=OUT / f"p7-platform-{key}-reference.png")
        if not errors:
            gallery = OUT / "p7-platform-gallery.html"
            gallery.write_text(
                '<!doctype html><meta charset="utf-8"><title>P7 · 开发者平台设计稿</title>'
                '<style>@page{size:1440px 900px;margin:0}body{margin:0;background:#dce4f0}'
                'img{display:block;width:100%;break-after:page}@media screen{img{margin-bottom:24px}}</style>'
                + "".join(f'<img src="p7-platform-{key}-reference.png" alt="{key}">' for key in pages),
                encoding="utf8")
            page.goto(gallery.as_uri())
            page.evaluate("Promise.all(Array.from(document.images,i=>i.decode()))")
            page.pdf(path=OUT / "p7-platform-designs.pdf", prefer_css_page_size=True, print_background=True)
        browser.close()
        if errors:
            raise RuntimeError(errors)
        print(f"{len(pages)} reference designs exported at 1440x900")


if __name__ == "__main__":
    render()
