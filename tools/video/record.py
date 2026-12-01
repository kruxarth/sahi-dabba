"""Record the Sahi Dabba demo: drive the real app inside stage.html (a phone frame next to a
text panel) and capture the screen with a CDP screencast. Writes frames/ and timeline.json;
build.py turns them into the MP4 with the narration and the app's own voice clips.

The camera is Chrome's fake capture device playing tools/e2e/banana.y4m (a Commons photo of a
banana peel); everything else is the real app, real model, real answers.

Usage: serve the repo root first (python3 tools/serve.py 4174), then
       python3 tools/video/record.py [--test]     (--test: estimated timings, no narration needed)
"""
import asyncio, base64, json, os, re, shutil, subprocess, sys, time, wave

from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
FRAMES = os.path.join(HERE, 'frames')
PROFILE = os.path.join(HERE, '.profile')
EXE = '/home/krutarth/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome'
CAM = os.path.join(ROOT, 'tools', 'e2e', 'banana.y4m')
DOG = os.path.join(HERE, 'dog.jpg')
URL = os.environ.get('STAGE', 'http://127.0.0.1:4174/tools/video/stage.html')
ZOOM = 1.2   # stage.html: html { zoom: 1.2 }
ARGS = ['--use-gl=angle', '--use-angle=gl', '--ignore-gpu-blocklist', '--hide-scrollbars', '--force-color-profile=srgb',
        '--autoplay-policy=no-user-gesture-required',
        '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', f'--use-file-for-fake-video-capture={CAM}']


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.?!])\s+', text.strip()) if s.strip()]


VOICE = {(m['lang'], m['id']): m['text'] for m in json.load(open(os.path.join(ROOT, 'raw', 'voice_manifest.json')))}
ROWS = {r[0]: r for r in json.load(open(os.path.join(HERE, 'narration.json')))}
SPOKEN = {k: sentences(r[2] if len(r) > 2 else r[1]) for k, r in ROWS.items()}
NDUR, CUES = {}, {}
for k in ROWS:
    w, c = os.path.join(HERE, f'{k}.wav'), os.path.join(HERE, f'{k}.json')
    if os.path.exists(w) and os.path.exists(c) and '--test' not in sys.argv:
        with wave.open(w) as f:
            NDUR[k] = f.getnframes() / f.getframerate()
        CUES[k] = [(a, b) for a, b, _ in json.load(open(c))]
    else:  # estimate, for test runs
        t, cues = 0.0, []
        for s in SPOKEN[k]:
            d = len(s.split()) / 2.9 + 0.2 * sum(s.count(x) for x in ',:;') + 0.1
            cues.append((t, t + d)); t += d + 0.34
        NDUR[k], CUES[k] = t - 0.34, cues
        print(f'note: {k} timing estimated ({NDUR[k]:.1f}s)')


def clip_len(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 3)


class Rec:
    def __init__(self, page, ctx):
        self.page, self.ctx = page, ctx
        self.frames = []

    async def ev(self, js, arg=None):
        return await self.page.evaluate(js, arg)

    async def until(self, t):
        d = t - time.time()
        if d > 0:
            await asyncio.sleep(d)

    async def narr(self, key, wait=True, pad=0.0):
        """Start a narration take; returns its start time (or waits it out)."""
        await self.ev('k => stage.mark("narr", {key: k})', key)
        t = time.time()
        if wait:
            await self.until(t + NDUR[key] + pad)
        return t

    def at(self, key, t0, sentence, phrase=None):
        """When the narrator reaches a sentence (or a phrase inside it) of a take that started at t0."""
        a, b = CUES[key][sentence]
        if phrase is None:
            return t0 + a
        s = SPOKEN[key][sentence]
        i = s.lower().index(phrase.lower())
        return t0 + a + (b - a) * i / len(s)

    async def nspeak(self):
        return await self.ev('stageLog.filter(e => e.type === "speak").length')

    async def tap(self, frame, sel, settle=0.0):
        """A real mouse tap on an element inside the phone, with the touch ring drawn on the stage.

        stage.html is zoomed 1.2x, which Playwright's own click maths gets wrong inside the iframe, so the
        point is worked out here: the iframe's box (page pixels) plus the element's centre inside it x ZOOM.
        Before tapping, the app is asked what sits at that point, so a covered target fails loudly.
        """
        loc = frame.locator(sel).first
        await loc.scroll_into_view_if_needed()
        cx, cy, hit = await loc.evaluate("""el => {
            const r = el.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2;
            const at = document.elementFromPoint(x, y);
            return [x, y, !!at && (at === el || el.contains(at))];
        }""")
        if not hit:
            raise RuntimeError(f'covered or off screen: {sel}')
        fx, fy = await self.ev("() => { const r = document.querySelector('#app').getBoundingClientRect(); return [r.x, r.y]; }")
        x, y = fx + cx * ZOOM, fy + cy * ZOOM
        await self.page.mouse.move(x, y, steps=1)
        await self.ev('([x, y]) => stage.touchDown(x, y)', [x, y])
        await asyncio.sleep(0.14)
        await self.page.mouse.down()
        await asyncio.sleep(0.06)
        await self.page.mouse.up()
        await self.ev('stage.touchUp()')
        if settle:
            await asyncio.sleep(settle)

    async def answer(self, app, timeout=20):
        """Wait for the answer sheet and read what it says."""
        await app.wait_for_selector('#sheet.open', timeout=timeout * 1000)
        await asyncio.sleep(0.35)
        return await app.evaluate('''() => {
          const sh = document.querySelector('#sheet'), q = (s) => sh.querySelector(s);
          const bn = q('.binname');
          return { colour: sh.style.getPropertyValue('--c').trim(), stream: q('.ans .stream')?.textContent.trim() || q('.ans .big')?.textContent.trim() || '',
                   bin: bn ? bn.childNodes[0].textContent.trim() : '', item: q('.what h2')?.textContent.trim() || '',
                   conf: q('.what .conf')?.textContent.trim() || '', prep: q('.prep')?.textContent.trim() || '', lang: document.documentElement.lang };
        }''')

    async def sample(self, app, sid, mirror=True):
        await self.tap(app, '#btn-samples', settle=0.6)
        await self.tap(app, f'[data-sample="{sid}"]')
        a = await self.answer(app)
        if mirror:
            await self.ev('a => stage.mirror(a)', a)
        print(f'  {sid}: {a["stream"]} | {a["item"]} {a["conf"]}')
        return a

    async def close(self, app):
        if await app.locator('#sheet.open').count():
            await self.tap(app, '#sheet-close', settle=0.35)

    async def wait_speak(self, before):
        """The clip the app started after `before` clips had played (None if none did)."""
        t0 = time.time()
        while await self.nspeak() <= before:
            if time.time() - t0 > 3:
                print('  warning: no clip played')
                return None
            await asyncio.sleep(0.03)
        return await self.ev('stageLog.filter(e => e.type === "speak").at(-1)')

    async def speech_done(self, before, pad=0.3):
        e = await self.wait_speak(before)
        if e:
            await self.until(e['t'] / 1000 + clip_len(os.path.join(ROOT, e['src'].lstrip('/'))) + pad)


async def script(r, app):
    ev = r.ev
    # ------------------------------------------------ 0. the rule, the problem
    await ev('stage.show("title")')
    await ev('stage.mark("start")')
    await asyncio.sleep(1.3)
    t = await r.narr('n1', wait=False)
    for i, w in enumerate(['wet', 'dry', 'sanitary', 'special care'], 1):
        await r.until(r.at('n1', t, 0, w) - 0.05)
        await ev(f'stage.bin({i})')
    await r.until(t + NDUR['n1'] + 0.15)
    await ev('stage.src()')
    await asyncio.sleep(0.35)
    t = await r.narr('n2', wait=False)
    for i, si in enumerate([2, 3, 4], 1):
        await r.until(r.at('n2', t, si) + 0.1)
        await ev(f'stage.ask({i})')
    await r.until(t + NDUR['n2'] + 0.7)

    # ------------------------------------------------ 1. point and know
    await ev('stage.show("appLayer")')
    await ev('stage.panel("scan")')
    await asyncio.sleep(1.1)
    t = await r.narr('n3', wait=False)
    await r.until(r.at('n3', t, 1, 'in your hand'))
    await r.tap(app, '#btn-scan')
    a = await r.answer(app)
    print(f'  camera: {a["stream"]} | {a["item"]} {a["conf"]}')
    await ev('a => stage.mirror(a)', a)
    await r.until(t + NDUR['n3'] + 0.45)
    await r.narr('n4', pad=0.6)

    # ------------------------------------------------ 2. everyday items
    await r.close(app)
    await ev('stage.panel("samples")')
    await asyncio.sleep(0.5)
    t = await r.narr('n5', wait=False)
    await r.sample(app, 'milk_pouch')
    await r.until(r.at('n5', t, 1) - 0.9)
    await r.close(app)
    await r.sample(app, 'battery')
    await r.until(t + NDUR['n5'] + 0.8)

    # ------------------------------------------------ 3. honest when unsure
    await r.close(app)
    await ev('stage.panel("unsure")')
    await asyncio.sleep(0.4)
    t = await r.narr('n6', wait=False)
    await r.until(r.at('n6', t, 1) - 0.6)
    await r.sample(app, 'tetra_pak', mirror=False)
    await ev('stage.focus("probably")')
    await r.until(r.at('n6', t, 1, 'lets you pick'))
    await r.tap(app, '#sheet [data-pick="tetra_pak"]')
    await asyncio.sleep(0.3)
    await ev('stage.focus("sure")')
    await r.until(t + NDUR['n6'] + 0.9)

    # ------------------------------------------------ 4. Hindi, Marathi, English, read out loud
    await r.close(app)
    await ev('stage.panel("langs")')
    await asyncio.sleep(0.3)
    await r.tap(app, '.langs [data-lang="hi"]')
    t = await r.narr('n7', wait=False)
    await asyncio.sleep(0.9)
    a = await r.sample(app, 'milk_pouch', mirror=False)
    await r.until(t + NDUR['n7'] + 0.35)
    n = await r.nspeak()
    await r.tap(app, '#sheet [data-act="speak"]')
    await ev('([s, g]) => stage.said(s, g, "hi")', [VOICE[('hi', 'milk_pouch')], re.sub(r', ([A-Z])', lambda m: ', ' + m.group(1).lower(), VOICE[('en', 'milk_pouch')])])
    await r.speech_done(n, pad=0.4)
    await r.close(app)          # the language switch sits behind the open answer
    await r.tap(app, '.langs [data-lang="mr"]', settle=0.35)
    await r.sample(app, 'milk_pouch', mirror=False)
    n = await r.nspeak()
    await r.tap(app, '#sheet [data-act="speak"]')
    await ev('([s, g]) => stage.said(s, g, "mr")', [VOICE[('mr', 'milk_pouch')].split(' पूर्ण')[0], 'The same answer in Marathi.'])
    e = await r.wait_speak(n)
    # Let it name the item and the bin, then close the card, which stops the voice (as it does for anyone).
    await r.until((e['t'] / 1000 if e else time.time()) + 2.3)

    # ------------------------------------------------ 5. search
    await r.close(app)
    await r.tap(app, '.langs [data-lang="en"]')
    await ev('stage.panel("search")')
    t = await r.narr('n8', wait=False)
    await asyncio.sleep(0.5)
    for i in range(5):
        await ev('i => stage.revealOne(".pills span", i)', i)
        await asyncio.sleep(0.12)
    await r.tap(app, '#q')
    await r.page.keyboard.type('doodh ki thaili', delay=75)
    await asyncio.sleep(0.5)
    await r.tap(app, '#results button')
    a = await r.answer(app)
    await ev('a => stage.mirror(a)', a)
    await r.until(t + NDUR['n8'] + 0.9)

    # ------------------------------------------------ 6. not waste
    await r.close(app)
    await app.fill('#q', '')
    await ev('stage.panel("none")')
    t = await r.narr('n9', wait=False)
    await asyncio.sleep(0.7)
    async with r.page.expect_file_chooser() as fc:
        await r.tap(app, '#btn-photo')
    await (await fc.value).set_files(DOG)
    a = await r.answer(app)
    print(f'  dog: {a["stream"]}')
    await r.until(t + NDUR['n9'] + 1.0)

    # ------------------------------------------------ 7. check a bin
    await r.close(app)
    await ev('stage.panel("audit")')
    t = await r.narr('n10a', wait=False)
    await asyncio.sleep(0.4)
    await r.tap(app, '.tabs [data-view="bins"]', settle=0.6)
    await r.tap(app, '[data-audit="dry"]', settle=0.5)
    await r.tap(app, '[data-act="goscan"]', settle=0.4)
    await r.until(t + NDUR['n10a'] + 0.2)
    t = await r.narr('n10b', wait=False)
    for sid in ['chips_packet', 'banana_peel']:
        await r.sample(app, sid, mirror=False)
        await asyncio.sleep(0.35)
        await r.tap(app, '#sheet [data-act="sorted"]', settle=0.4)
    await r.tap(app, '.tabs [data-view="bins"]')
    await r.until(max(t + NDUR['n10b'] + 0.6, time.time() + 2.8))   # let the score be read
    await r.tap(app, '[data-act="finish"]', settle=0.3)

    # ------------------------------------------------ 8. on the phone, offline
    await ev('stage.panel("private")')
    await r.tap(app, '.tabs [data-view="scan"]')
    await r.ctx.set_offline(True)
    await ev('stage.offline(true)')
    t = await r.narr('n11', wait=False)
    marks = [r.at('n11', t, 0), r.at('n11', t, 1, 'Clip'), r.at('n11', t, 1, 'browser'), r.at('n11', t, 1, 'photos are never')]
    for i, m in enumerate(marks):
        await r.until(m)
        await ev('i => stage.revealOne(".node", i)', i)
    await ev('stage.hot(1)')
    await r.until(r.at('n11', t, 2) - 0.2)
    for i in range(4):
        await ev('i => stage.revealOne(".pills span", i)', i)
        await asyncio.sleep(0.15)
    await r.tap(app, '#btn-scan')
    a = await r.answer(app)
    print(f'  offline camera: {a["stream"]} | {a["item"]} {a["conf"]}')
    await ev('stage.hot(3)')
    await r.until(t + NDUR['n11'] + 0.8)

    # ------------------------------------------------ 9. measured
    await r.close(app)
    await ev('stage.panel("numbers")')
    await asyncio.sleep(0.4)
    t = await r.narr('n12', wait=False)
    for i, m in enumerate([r.at('n12', t, 0, 'eighty-nine'), r.at('n12', t, 0, 'ninety-five'), t + NDUR['n12'] + 0.1]):
        await r.until(m)
        await ev('i => stage.revealOne(".num", i)', i)
    await asyncio.sleep(0.5)
    await ev('stage.reveal(".note")')
    await asyncio.sleep(3.1)

    # ------------------------------------------------ 10. end card
    await ev('stage.show("end")')
    await asyncio.sleep(1.2)
    await r.narr('n13', pad=2.4)
    await ev('stage.mark("end")')


async def main():
    shutil.rmtree(FRAMES, ignore_errors=True)
    os.makedirs(FRAMES)
    if not os.path.exists(PROFILE) and os.path.exists(os.path.join(ROOT, 'tools/e2e/.profile')):
        shutil.copytree(os.path.join(ROOT, 'tools/e2e/.profile'), PROFILE, symlinks=True,
                        ignore=shutil.ignore_patterns('Singleton*', 'lockfile'))
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            PROFILE, executable_path=EXE, headless=True, args=ARGS,
            viewport={'width': 1920, 'height': 1080}, device_scale_factor=1,   # stage.html zooms itself 1.2x
            permissions=['camera'], locale='en-IN')
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        page.on('console', lambda m: m.type in ('error', 'warning') and print('  console:', m.text[:160], m.location.get('url', '')))
        page.on('pageerror', lambda e: print('  pageerror:', e))
        ctx.on('response', lambda resp: resp.status >= 400 and print('  http', resp.status, resp.url))
        await page.goto(URL)
        await page.evaluate('stage.ready')
        await page.evaluate('stage.show("appLayer")')   # hidden layers take no clicks, so set up with the phone showing
        app = page.frame(name='app')
        t0 = time.time()
        await app.wait_for_selector('body.model-ready', timeout=300000)
        print(f'model ready in {time.time() - t0:.1f}s, isolated={await app.evaluate("self.crossOriginIsolated")}')
        if not await app.evaluate("document.querySelector('#finder').classList.contains('on')"):
            await app.evaluate("document.querySelector('#cam-start').click()")
        await app.wait_for_selector('#finder.on video:not([hidden])', timeout=30000)
        # one warm-up classification so the first scan on camera answers at its normal speed
        await app.evaluate("document.querySelector('#btn-scan').click()")
        await app.wait_for_selector('#sheet.open', timeout=30000)
        await app.evaluate("document.querySelector('#sheet-close').click()")
        await asyncio.sleep(0.8)
        await page.evaluate('''() => { stageLog.length = 0; document.querySelectorAll('.layer').forEach((l) => l.classList.add('off')); }''')
        await page.evaluate('''() => document.querySelectorAll('.layer').forEach((l) => l.classList.remove('go'))''')
        await asyncio.sleep(0.8)

        cdp = await ctx.new_cdp_session(page)
        r = Rec(page, ctx)

        async def on_frame(prm):
            i = len(r.frames)
            path = os.path.join(FRAMES, f'f{i:05d}.jpg')
            with open(path, 'wb') as fh:
                fh.write(base64.b64decode(prm['data']))
            r.frames.append([prm['metadata'].get('timestamp', time.time()), os.path.basename(path)])
            try:
                await cdp.send('Page.screencastFrameAck', {'sessionId': prm['sessionId']})
            except Exception:
                pass
        cdp.on('Page.screencastFrame', lambda prm: asyncio.ensure_future(on_frame(prm)))
        await cdp.send('Page.startScreencast', {'format': 'jpeg', 'quality': 92, 'maxWidth': 1920, 'maxHeight': 1080, 'everyNthFrame': 1})
        await asyncio.sleep(0.5)
        try:
            await script(r, app)
        except Exception:
            await page.screenshot(path=os.path.join(HERE, 'fail.png'))
            print('  screenshot of the failure: tools/video/fail.png')
            raise
        finally:
            await asyncio.sleep(0.3)
            await cdp.send('Page.stopScreencast')
            log = await page.evaluate('stageLog')
            json.dump({'frames': r.frames, 'log': log, 'ndur': NDUR}, open(os.path.join(HERE, 'timeline.json'), 'w'), indent=0)
            span = r.frames[-1][0] - r.frames[0][0] if r.frames else 0
            print(f'{len(r.frames)} frames over {span:.1f}s ({len(r.frames) / max(span, 1):.1f} fps)')
            await ctx.close()

asyncio.run(main())
