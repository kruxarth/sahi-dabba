"""End-to-end check of Sahi Dabba in headless Chrome with a fake camera.

Serve the app first (python3 tools/serve.py 4174), then: python3 tools/e2e/test_e2e.py
Screenshots go to tools/e2e/shots/. The first run downloads the model from Hugging Face;
the browser profile in tools/e2e/.profile keeps it cached for later runs.
"""
import asyncio, json, os, sys, time

from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, 'shots')
EXE = '/home/krutarth/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome'
URL = os.environ.get('URL', 'http://127.0.0.1:4174/')
SAMPLES = ['milk_pouch', 'banana_peel', 'battery', 'tetra_pak', 'cfl', 'flowers', 'chips_packet', 'medicines']
ARGS = ['--use-gl=angle', '--use-angle=gl', '--ignore-gpu-blocklist',
        '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream',
        f'--use-file-for-fake-video-capture={os.path.join(HERE, "banana.y4m")}']

problems = []

async def sheet_text(page):
    await page.wait_for_selector('#sheet:not([hidden])', timeout=60000)
    await page.wait_for_timeout(350)
    return (await page.inner_text('#sheet-body')).replace('\n', ' | ')

async def close_sheet(page):
    await page.click('#sheet-close')
    await page.wait_for_timeout(300)

async def main():
    os.makedirs(SHOTS, exist_ok=True)
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            os.path.join(HERE, '.profile'), executable_path=EXE, headless=True, args=ARGS,
            viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
            permissions=['camera'], locale='en-IN')
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        page.on('console', lambda m: m.type in ('error', 'warning') and problems.append(f'console {m.type}: {m.text[:300]}'))
        page.on('pageerror', lambda e: problems.append(f'pageerror: {e}'))
        page.on('requestfailed', lambda r: problems.append(f'requestfailed: {r.url[:120]} {r.failure}'))
        await page.goto(URL, wait_until='networkidle')
        await page.evaluate("localStorage.clear()")
        await page.reload(wait_until='networkidle')
        iso = await page.evaluate('self.crossOriginIsolated')
        print('crossOriginIsolated:', iso)
        await page.screenshot(path=f'{SHOTS}/01-first-visit.png')

        t0 = time.time()
        if await page.is_visible('#setup-go'):
            await page.click('#setup-go')
        await page.wait_for_selector('body.model-ready', timeout=300000)
        print(f'model ready in {time.time() - t0:.1f}s')
        if not await page.evaluate("document.querySelector('#finder').classList.contains('on')"):
            await page.click('#cam-start')
        await page.wait_for_selector('#finder.on video:not([hidden])', timeout=30000)
        await page.wait_for_timeout(1500)
        await page.screenshot(path=f'{SHOTS}/02-camera.png')

        t0 = time.time()
        await page.click('#btn-scan')
        txt = await sheet_text(page)
        print(f'camera scan ({time.time() - t0:.1f}s):', txt[:160])
        await page.screenshot(path=f'{SHOTS}/03-camera-result.png')
        await close_sheet(page)

        for i, s in enumerate(SAMPLES):
            await page.click('#btn-samples')
            await page.click(f'[data-sample="{s}"]')
            txt = await sheet_text(page)
            print(f'sample {s}:', txt[:140])
            if i in (0, 3):
                await page.screenshot(path=f'{SHOTS}/04-sample-{s}.png')
            await close_sheet(page)

        await page.fill('#q', 'doodh ki thaili')
        await page.wait_for_timeout(300)
        print('search "doodh ki thaili":', (await page.inner_text('#results')).replace('\n', ' | ')[:200])
        await page.screenshot(path=f'{SHOTS}/05-search.png')
        await page.click('#results button')
        print('search pick:', (await sheet_text(page))[:120])
        await close_sheet(page)
        await page.fill('#q', '')

        await page.click('[data-lang="hi"]')
        await page.wait_for_timeout(300)
        await page.screenshot(path=f'{SHOTS}/06-hindi.png')
        await page.click('#btn-samples')
        await page.click('[data-sample="battery"]')
        print('hindi battery:', (await sheet_text(page))[:140])
        await page.screenshot(path=f'{SHOTS}/07-hindi-result.png')
        await close_sheet(page)
        await page.click('[data-lang="mr"]')
        await page.wait_for_timeout(300)
        await page.screenshot(path=f'{SHOTS}/08-marathi.png')
        await page.click('[data-lang="en"]')

        await page.click('.tabs [data-view="guide"]')
        await page.wait_for_timeout(300)
        await page.screenshot(path=f'{SHOTS}/09-guide.png', full_page=False)
        await page.click('#guide [data-pick="sanitary_pad"]')
        print('guide sanitary pad:', (await sheet_text(page))[:140])
        await close_sheet(page)

        await page.click('.tabs [data-view="bins"]')
        await page.wait_for_timeout(300)
        await page.click('[data-audit="dry"]')
        await page.click('[data-act="goscan"]')
        for s in ['chips_packet', 'banana_peel']:
            await page.click('#btn-samples')
            await page.click(f'[data-sample="{s}"]')
            await sheet_text(page)
            if await page.is_visible('[data-act="sorted"]'):
                await page.click('[data-act="sorted"]')
                await page.wait_for_timeout(300)
            else:
                await close_sheet(page)
        await page.click('.tabs [data-view="bins"]')
        await page.wait_for_timeout(300)
        print('audit:', (await page.inner_text('#audit')).replace('\n', ' | ')[:200])
        await page.screenshot(path=f'{SHOTS}/10-audit.png')

        print(f'\n{len(problems)} problems')
        for x in problems[:30]:
            print(' ', x)
        await ctx.close()

asyncio.run(main())
