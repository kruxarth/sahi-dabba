"""Render the judges' brief (tools/brief.html) to docs/sahi-dabba-brief.pdf, plus PNG previews of each page.

Run tools/e2e/test_e2e.py first (the brief uses its screenshots), then:
    python3 tools/render_brief.py
"""
import asyncio, functools, http.server, os, sys, threading
from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'docs', 'sahi-dabba-brief.pdf')
EXE = '/home/krutarth/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome'
PREVIEW = sys.argv[1] if len(sys.argv) > 1 else None   # optional folder for page PNGs


async def main():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{srv.server_address[1]}/tools/brief.html'
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        page = await b.new_page(viewport={'width': 794, 'height': 1123}, device_scale_factor=2)
        await page.goto(url)
        await page.evaluate('document.fonts.ready.then(() => Promise.all([...document.images].map((i) => i.complete ? 0 : new Promise((r) => { i.onload = i.onerror = r; }))))')
        await page.wait_for_timeout(300)
        # anything that spills out of its page is a layout bug: the footer must end inside the page's padding
        over = await page.evaluate('''() => [...document.querySelectorAll('.page')].map((pg, i) => {
            const r = pg.getBoundingClientRect(), f = pg.querySelector('footer').getBoundingClientRect();
            const pad = parseFloat(getComputedStyle(pg).paddingBottom);
            return [i + 1, Math.round(r.bottom - pad - f.bottom)];
        })''')
        print('room left under the footer (px, must be >= 0):', over)
        if PREVIEW:
            os.makedirs(PREVIEW, exist_ok=True)
            for i, el in enumerate(await page.query_selector_all('.page'), 1):
                await el.screenshot(path=os.path.join(PREVIEW, f'page{i}.png'))
        await page.pdf(path=OUT, format='A4', print_background=True, prefer_css_page_size=True)
        await b.close()
    srv.shutdown()
    print('wrote', OUT, os.path.getsize(OUT) // 1024, 'KB')

asyncio.run(main())
