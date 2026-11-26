"""Compare SCR-08 in Edge using a disposable library and intercepted starts."""
import argparse
import base64
import json
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from PIL import Image
from playwright.sync_api import expect

from check_desktop_processing_browser import ROOT, Review as ProcessingReview

REFERENCE = ROOT / 'projects/scrapers-desktop'
SITES = ('facebook', 'instagram', 'threads', 'youtube', 'reddit')
FIXTURES = (('checking', 'dark', 708, 1313), ('missing', 'dark', 1440, 900),
            ('ready', 'light', 1440, 900))


class Review(ProcessingReview):
    @staticmethod
    def open_scrapers(page):
        page.get_by_role('button', name='File', exact=True).click()
        page.get_by_role('menuitem', name='Scrapers').click()
        return page.get_by_role('dialog', name='Scrapers', exact=True)

    def fixtures(self, ctx, state):
        calls, pending = [], []
        runtime = dict(state='ready' if state == 'ready' else 'missing', supported=True,
                       python=True, workers=True, version='1.61.0')
        control = dict(hold=state == 'checking', fail=False, installs=None, fail_registry=False)
        registry = dict(platforms=[dict(key=s, label=s.title(), target='https://example.invalid') for s in SITES],
                        playwright=[dict(key=s, label=s.title()) for s in SITES if s != 'youtube'],
                        watching=False, dir=str(self.downloads))
        ctx.add_init_script('Object.defineProperty(navigator, "clipboard", {value: {writeText: async () => { window.clipboardWrites = (window.clipboardWrites || 0) + 1 }}})')

        def route(req):
            path = req.request.url.split('?')[0].split('/api/')[-1]
            if path == 'scrapers':
                if control['fail_registry']:
                    req.fulfill(status=500, json={'detail': 'Fixture platform list failed'})
                else:
                    req.fulfill(json=registry)
            elif path == 'settings/scraper-runtime' and req.request.method == 'GET':
                if control['hold']:
                    pending.append(req)
                elif control['fail']:
                    req.fulfill(status=500, json={'detail': 'Fixture probe failed'})
                else:
                    req.fulfill(json=runtime)
            elif path == 'settings/scraper-runtime' and control['installs'] is not None:
                action = req.request.post_data_json['action']
                control['installs'].append(action)
                runtime['state'] = 'installing' if action == 'install' else 'missing'
                req.fulfill(json=runtime)
            elif path == 'scrapers/watch' and req.request.post_data_json == {'on': False}:
                req.fulfill(json=dict(watching=False, dir=registry['dir']))
            else:
                calls.append((path, req.request.method))
                req.fulfill(status=409, json={'detail': 'Fixture intercepted this action.'})

        ctx.route('**/api/scrapers**', route)
        ctx.route('**/api/settings/scraper-runtime', route)
        ctx.route('**/api/import/youtube-playlist', route)
        return calls, pending, runtime, registry, control

    @staticmethod
    def chooser(page):
        return page.get_by_role('dialog', name='Scrapers', exact=True)

    def entry_points(self, page, baseline=False):
        def check_default():
            win = self.chooser(page)
            if baseline:
                expect(win.locator('button[data-site="instagram"]')).to_have_attribute('aria-expanded', 'true')
                expect(win.get_by_role('tab', name=re.compile('^Automatic'))).to_have_attribute('aria-selected', 'true')
            else:
                expect(win.get_by_role('radio', name='Instagram')).to_be_checked()
                expect(win.get_by_role('radio', name='Automatic')).to_be_checked()
            return win

        check_default()
        page.keyboard.press('Escape')
        assert self.palette(page, 'Scrapers')
        expect(check_default()).to_have_count(1)
        page.keyboard.press('Escape')
        deck = page.locator('.deck button').filter(has=page.get_by_text('SCRAPE', exact=True))
        deck.click()
        check_default().get_by_role('button', name='Close', exact=True).first.click()
        expect(deck).to_be_focused()
        assert self.palette(page, 'Help')
        help_window = page.get_by_role('dialog', name='Help', exact=True)
        help_window.get_by_role('button', name='Scrapers…', exact=True).click()
        check_default()
        page.keyboard.press('Escape')
        expect(help_window.get_by_role('button', name='Scrapers…', exact=True)).to_be_focused()
        page.keyboard.press('Escape')
        self.measures['entry_points'] = ['File menu', 'Command palette', 'Library deck', 'Help']

    @staticmethod
    def geometry(win, selectors):
        return {s: (win if s == 'frame' else win.locator(s).first).evaluate("""e => {
            const {x, y, width, height} = e.getBoundingClientRect()
            const {fontFamily, fontSize, fontWeight, gridTemplateColumns, gap} = getComputedStyle(e)
            return {x, y, width, height, fontFamily, fontSize, fontWeight, gridTemplateColumns, gap}
        }""") for s in selectors}

    def capture(self, browser, baseline=False):
        self.measures.update(edge=browser.version, head=subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(), status=subprocess.check_output(
            ['git', 'status', '--short'], cwd=ROOT, text=True, stderr=subprocess.DEVNULL).splitlines())
        for state, theme, width, height in FIXTURES:
            ctx = self.context(browser, theme)
            calls, pending, runtime, registry, control = self.fixtures(ctx, state)
            page = ctx.new_page()
            page.set_default_timeout(8000)
            self.open_library(page)
            win = self.open_scrapers(page)
            if state == 'ready':
                self.entry_points(page, baseline)
                win = self.open_scrapers(page)
            page.set_viewport_size(dict(width=width, height=height))
            button = win.locator('[data-run]')
            if state == 'ready':
                expect(button).to_be_enabled()
            elif baseline or state == 'checking':
                expect(button).to_be_disabled()
            if not baseline:
                expect(win.locator('.display h2')).to_have_text(dict(checking='Checking browser tools…',
                    missing='Browser tools needed', ready='Ready to scan')[state])
            page.evaluate('document.fonts.ready')
            page.evaluate('document.activeElement?.blur()')
            page.mouse.move(2, 2)
            folder = self.out if baseline else self.out / state
            folder.mkdir(exist_ok=True)
            page.screenshot(path=folder / (f'{state}.png' if baseline else 'app.png'), animations='disabled')
            self.measures[state] = dict(viewport=[width, height], theme=theme, runtime=state,
                bundle=page.locator('script[type="module"][src]').first.get_attribute('src'),
                app=self.geometry(win, ('frame', '.cw-body', '[data-run]') if baseline else
                    ('frame', '.window-head', '.source-band', '.methods', '.display', '.scraper-art', '[data-run]')))
            if baseline and state == 'checking':
                win.locator('.cw-body').evaluate('e => e.scrollTop = e.scrollHeight')
                page.screenshot(path=folder / 'checking-action.png', animations='disabled')
            if not baseline:
                self.pair_scrapers(browser, page, win, folder, state, theme)
                if state == 'missing':
                    self.narrow_pairs(browser, page, win)
                if state == 'checking':
                    self.runtime_flow(page, win, pending, runtime, registry, control, calls)
            assert not calls, calls
            assert not page.evaluate('window.clipboardWrites')
            for route in pending:
                route.abort()
            ctx.close()

    def capture_baseline(self, browser):
        self.capture(browser, baseline=True)

    def candidate(self, browser):
        self.capture(browser)
        self.onboarding_entry(browser)

    def onboarding_entry(self, browser):
        ctx = self.context(browser, 'dark')
        calls, *_ = self.fixtures(ctx, 'ready')
        answer = 'youtube'
        onboarding = self.api('GET', '/api/onboarding')
        items = self.api('GET', '/api/items?fmt=cols')
        ctx.route('**/api/onboarding', lambda route: route.fulfill(
            json=dict(onboarding, answer=answer, items=0, step='content', welcome=False)))
        ctx.route('**/api/items?fmt=cols*', lambda route: route.fulfill(json=dict(items, rows=[], total=0)))
        page = ctx.new_page()
        page.goto(self.url())
        empty = page.get_by_role('region', name='Your library is empty')
        launch = empty.get_by_role('button', name='Bring in a YouTube playlist')
        launch.click()
        win = self.chooser(page)
        expect(win.get_by_role('radio', name='YouTube')).to_be_checked()
        expect(win.get_by_role('radio', name='Manual Scraping')).to_be_checked()
        page.keyboard.press('Escape')
        expect(launch).to_be_focused()
        assert self.palette(page, 'Set up Brainamon')
        setup = page.get_by_role('dialog', name='Set up Brainamon', exact=True)
        setup.get_by_role('button', name='Bring in a YouTube playlist', exact=True).click()
        expect(win.get_by_role('radio', name='Manual Scraping')).to_be_checked()
        page.keyboard.press('Escape')
        page.keyboard.press('Escape')
        answer = 'files'
        page.reload()
        empty.get_by_role('button', name='Choose a file').click()
        expect(page.get_by_role('dialog', name='Import CSV or JSON')).to_be_visible()
        expect(win).to_have_count(0)
        assert not calls
        self.measures['entry_points'] += ['empty Library', 'Setup content', 'files onboarding']
        ctx.close()

    def pair_scrapers(self, browser, page, win, folder, state, theme):
        ref = browser.new_page(viewport=page.viewport_size, device_scale_factor=1, color_scheme=theme)
        ref.goto((REFERENCE / 'mockup.html').as_uri() + f'?state={state}')
        if theme == 'light':
            ref.get_by_role('button', name='Switch to light theme').click()
        if state == 'ready':
            ref.locator('#sample').select_option('ready')
        ref.evaluate('document.fonts.ready')
        ref.mouse.move(2, 2)
        ref.screenshot(path=folder / 'reference.png', animations='disabled')
        frame = ref.locator('#window')
        record = self.measures[state]
        record['reference'] = self.geometry(frame, ('frame', '.window-head', '.source-band',
                                                   '.methods', '.display', '.art', '#primary'))
        crops = []
        for name in ('reference', 'app'):
            top = record[name]['.window-head']
            with Image.open(folder / f'{name}.png') as image:
                x, y, w = (round(top[k]) for k in ('x', 'y', 'width'))
                crop = image.crop((x, y, x + w, min(image.height, y + 690))).convert('RGB')
                crop.save(folder / f'{name}-body.png')
                crops.append(crop)
        pair = Image.new('RGB', (sum(c.width for c in crops), max(c.height for c in crops)))
        pair.paste(crops[0], (0, 0))
        pair.paste(crops[1], (crops[0].width, 0))
        pair.save(folder / 'comparison.png')
        (folder / 'geometry.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
        ref.close()
        app, ref = record['app'], record['reference']
        for key in ('frame', '.source-band', '.methods', '.display', '.art', '#primary'):
            app_key = {'.art': '.scraper-art', '#primary': '[data-run]'}.get(key, key)
            for dim in ('width', 'height') if key != 'frame' else ('width',):
                assert abs(app[app_key][dim] - ref[key][dim]) <= 4, (state, key, dim)
            if key != 'frame':
                for axis in ('x', 'y'):
                    offset = app[app_key][axis] - app['.window-head'][axis]
                    original = ref[key][axis] - ref['.window-head'][axis]
                    assert abs(offset - original) <= 4, (state, key, axis, offset, original)

    def narrow_pairs(self, browser, page, win):
        for width, height in ((700, 900), (678, 934)):
            page.set_viewport_size(dict(width=width, height=height))
            key = f'missing-{width}'
            folder = self.out / key
            folder.mkdir(exist_ok=True)
            page.screenshot(path=folder / 'app.png', animations='disabled')
            self.measures[key] = dict(app=self.geometry(win, ('frame', '.window-head', '.source-band',
                    '.methods', '.display', '.scraper-art', '[data-run]')))
            self.pair_scrapers(browser, page, win, folder, key, 'dark')
        page.set_viewport_size(dict(width=1440, height=900))

    def runtime_flow(self, page, win, pending, runtime, registry, control, calls):
        expect(win.locator('.source-key')).to_have_count(5)
        expect(win.locator('.method-key')).to_have_count(3)
        expect(win.get_by_role('switch')).to_have_count(2)
        assert not win.get_by_role('switch').first.is_checked()
        assert not win.get_by_role('switch').last.is_checked()
        expect(win.locator('details[open]')).to_have_count(0)
        expect(win.locator('[data-run]')).to_be_in_viewport()
        expect(win.locator('#scraper-reason')).to_be_in_viewport()
        win.get_by_role('heading', name='Import saved posts').focus()
        page.keyboard.press('Tab')
        expect(win.get_by_role('radio', name='Instagram')).to_be_focused()
        page.keyboard.press('Tab')
        expect(win.get_by_role('radio', name='Automatic')).to_be_focused()
        page.keyboard.press('Shift+Tab')
        expect(win.get_by_role('radio', name='Instagram')).to_be_focused()
        page.wait_for_function('document.querySelector(".scrapers-win") !== null')
        assert len(pending) == 1
        pending.pop().fulfill(json=runtime)
        win.get_by_role('button', name='Use Manual Scraping').click()
        expect(win.get_by_role('radio', name='Manual Scraping')).to_be_checked()
        expect(win.get_by_role('button', name='Copy script & open site')).to_be_enabled()
        assert not calls and not page.evaluate('window.clipboardWrites')

        win.get_by_role('radio', name='Automatic').check()
        win.get_by_text('Browser tool details', exact=True).click()
        recheck = win.get_by_role('button', name='Check browser tools again')
        recheck.click()
        for _ in range(50):
            if pending:
                break
            page.wait_for_timeout(20)
        assert len(pending) == 1
        expect(win.locator('[data-run]')).to_be_disabled()
        pending.pop().fulfill(json=dict(runtime, state='ready'))
        expect(win.get_by_role('button', name='Open Instagram & scan')).to_be_enabled()
        win.get_by_text('Browser tool details', exact=True).click()

        radio = win.get_by_role('radio', name='Instagram')
        picker = win.get_by_role('combobox', name='Platform')
        for width in (901, 900, 761, 760, 641, 640, 561, 560, 391, 390, 320):
            page.set_viewport_size(dict(width=width, height=720))
            expect(radio).to_have_count(int(width > 560))
            expect(picker).to_have_count(int(width <= 560))
            assert win.locator('.cw-body').evaluate('e => e.scrollWidth <= e.clientWidth + 1'), width
            assert abs(win.bounding_box()['width'] - (width - 44 if width > 760 else min(width, 700))) <= 1
            if width == 561:
                radio.focus()
            if width == 560:
                expect(picker).to_be_focused()
                expect(picker).to_have_value('instagram')
        page.set_viewport_size(dict(width=708, height=450))
        win.locator('[data-run]').scroll_into_view_if_needed()
        expect(win.locator('[data-run]')).to_be_in_viewport()
        page.emulate_media(forced_colors='active')
        win.get_by_role('radio', name='Instagram').focus()
        page.keyboard.press('Tab')
        page.keyboard.press('Shift+Tab')
        expect(win.get_by_role('radio', name='Instagram')).to_be_focused()
        page.screenshot(path=self.out / 'forced-colors-focus.png', animations='disabled')
        page.emulate_media(forced_colors='none')
        page.set_viewport_size(dict(width=720, height=450))
        assert win.locator('.cw-body').evaluate('e => e.scrollWidth <= e.clientWidth + 1')
        self.measures['zoom_equivalent'] = '720 × 450 CSS viewport, half the wide fixture'
        page.set_viewport_size(dict(width=1440, height=900))
        bar = win.locator('.wbar')
        before = win.bounding_box()
        point = bar.bounding_box()
        page.mouse.move(point['x'] + 20, point['y'] + 12)
        page.mouse.down()
        page.mouse.move(point['x'] + 60, point['y'] + 22)
        page.mouse.up()
        assert abs(win.bounding_box()['x'] - before['x'] - 40) < 2

        installs = []
        control.update(hold=False, installs=installs)
        runtime['state'] = 'missing'
        while pending:
            pending.pop().fulfill(json=runtime)
        details = win.locator('summary').get_by_text('Browser tool details', exact=True)
        details.click()
        recheck.click()
        expect(win.locator('#scraper-state')).to_have_text('Browser tools needed')
        install = win.locator('.display').get_by_role('button', name='Install browser tools', exact=True)
        install.click()
        confirm = page.get_by_role('alertdialog', name='Install browser tools?')
        expect(confirm).to_contain_text('540 MiB')
        page.keyboard.press('Escape')
        expect(install).to_be_focused()
        assert not installs
        install.click()
        confirm.get_by_role('button', name='Install tools').click()
        win.get_by_role('button', name='Cancel installation', exact=True).first.click()
        expect(win.get_by_role('button', name='Use Manual Scraping')).to_be_visible()
        assert installs == ['install', 'cancel']
        control['fail'] = True
        recheck.click()
        expect(win.locator('#scraper-state')).to_have_text('Browser tool check failed')
        expect(win.locator('#scraper-reason')).to_have_text('Fixture probe failed')
        registry['playwright'] = [p for p in registry['playwright'] if p['key'] != 'instagram']
        control['fail'] = False
        control['fail_registry'] = True
        runtime['state'] = 'ready'
        page.reload()
        self.close_windows(page)
        win = self.open_scrapers(page)
        expect(win.locator('#scraper-state')).to_have_text('Could not check platforms')
        control['fail_registry'] = False
        win.get_by_role('button', name='Retry platform check').click()
        expect(win.locator('#scraper-state')).to_have_text('Automatic worker unavailable')
        expect(win.get_by_role('button', name='Use Manual Scraping')).to_be_enabled()

    def webview(self, pw):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        endpoint = f'http://127.0.0.1:{port}'
        env = dict(self.env, CM_PORT=str(self.port),
                   WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f'--remote-debugging-port={port}')
        # This fixture already owns the server and window lifecycle. Skip tray and existing-window
        # hooks so the normal shell cannot interact with another Brainamon instance.
        code = """
from server import desktop
desktop._focus_existing = lambda: False
desktop._running = lambda port: True
desktop._sleep = lambda *args: None
desktop._show_front = lambda *args: None
raise SystemExit(desktop.main())
"""
        with (self.out / 'webview-shell.log').open('w', encoding='utf-8') as log:
            shell = subprocess.Popen([sys.executable, '-c', code], cwd=ROOT, env=env,
                                     stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline and shell.poll() is None:
                    try:
                        with urlopen(endpoint + '/json/version', timeout=1) as r:
                            runtime = json.load(r)['Browser']
                        break
                    except (URLError, TimeoutError):
                        time.sleep(.2)
                else:
                    raise AssertionError('WebView2 did not expose the fixture debugging endpoint')
                browser = pw.chromium.connect_over_cdp(endpoint)
                ctx = browser.contexts[0]
                page = next((p for p in ctx.pages if p.url.startswith(self.base)), None)
                if page is None:
                    page = ctx.pages[0] if ctx.pages else ctx.wait_for_event('page')
                page.wait_for_url(f'{self.base}/**')
                calls, *_ = self.fixtures(ctx, 'ready')
                page.reload(wait_until='domcontentloaded')
                expect(page.locator('.cell[data-id]').first).to_be_visible()
                session = ctx.new_cdp_session(page)
                session.send('Emulation.setFocusEmulationEnabled', {'enabled': True})

                def capture(name):
                    png = session.send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': False})
                    (self.out / name).write_bytes(base64.b64decode(png['data']))
                deck = page.locator('.deck button').filter(has=page.get_by_text('SCRAPE', exact=True))
                deck.click()
                win = self.chooser(page)
                ready = win.get_by_role('button', name='Open Instagram & scan')
                expect(ready).to_be_enabled()
                remove = win.get_by_role('switch', name='Remove from saved posts after export')
                remove.press('Space')
                expect(remove).to_be_checked()
                review = win.get_by_role('button', name='Review scan & removal')
                review.press('Enter')
                confirm = page.get_by_role('alertdialog', name='Unsave after export?')
                expect(confirm).to_contain_text('Instagram')
                confirm.get_by_role('button', name='Cancel', exact=True).press('Enter')
                expect(review).to_be_focused()
                csv = win.get_by_role('radio', name='Import CSV')
                csv.press('Space')
                expect(csv).to_be_checked()
                choose = win.get_by_role('button', name='Choose CSV file')
                choose.press('Enter')
                importer = page.get_by_role('dialog', name='Import CSV or JSON')
                expect(importer).to_be_visible()
                importer.get_by_role('button', name='Cancel', exact=True).press('Enter')
                expect(choose).to_be_focused()
                win.get_by_role('button', name='Close', exact=True).click()
                expect(deck).to_be_focused()
                assert not calls
                self.measures['webview'] = dict(runtime=runtime, dist=str(Path(self.args.dist).resolve()),
                    bundle=page.locator('script[type="module"][src]').first.get_attribute('src'),
                    viewport=page.evaluate('({width: innerWidth, height: innerHeight, dpr: devicePixelRatio})'), result='passed')
                deck.click()
                expect(ready).to_be_enabled()
                capture('webview-ready.png')
                browser.close()
            finally:
                shell.terminate()
                shell.wait(timeout=10)

    def start(self, root):
        self.downloads = root / 'Downloads'
        self.downloads.mkdir()
        super().start(root)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist', required=True)
    parser.add_argument('--out', required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--baseline', action='store_true')
    mode.add_argument('--webview', action='store_true')
    args = parser.parse_args()
    args.repo, args.only, args.port = ROOT, None, 0
    Review(args).go()
