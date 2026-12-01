"""Render the Devpost gallery images (3:2, 1500x1000) from tools/gallery.html and fresh e2e screenshots.

Run tools/e2e/test_e2e.py first (it writes tools/e2e/shots/), serve the repo on 127.0.0.1:4174, then:
    python3 tools/render_gallery.py      ->  docs/gallery/<slide>.jpg
"""
import asyncio, os
from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'docs', 'gallery')
EXE = '/home/krutarth/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome'
SLIDES = ['scan', 'unsure', 'langs', 'audit', 'private']


async def main():
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=EXE)
        page = await b.new_page(viewport={'width': 1500, 'height': 1000})
        for i, s in enumerate(SLIDES, 1):
            await page.goto(f'http://127.0.0.1:4174/tools/gallery.html?s={s}')
            await page.evaluate('document.fonts.ready.then(() => new Promise((r) => { const i = document.getElementById("shot"); i.complete ? r() : i.onload = r; }))')
            await page.wait_for_timeout(300)
            path = os.path.join(OUT, f'{i}-{s}.png')
            await page.screenshot(path=path)
            os.system(f'magick "{path}" -quality 90 "{path[:-4]}.jpg" && rm "{path}"')
            print('wrote', path[:-4] + '.jpg')
        await b.close()

asyncio.run(main())
