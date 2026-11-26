"""Capture and check the desktop processing chooser with a disposable library."""
import argparse
import json
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from helpers import shots
from PIL import Image
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'projects/processing-desktop'
STEPS = ('Fetch link info', 'Describe', 'Auto-categorize', 'Analyze videos', 'Index for search')
JOB = dict(id=42, kind='analyze', label='Analyze videos', state='running', total=1, done=0, skipped=0,
           err=0, current=3821, auto=False, t0=2_000_000_000, t1=0)
EVENTS = """window.EventSource = class extends EventTarget {
    constructor() {
        super();
        window.fixtureEvent = (name, data) => this.dispatchEvent(new MessageEvent(name, {data: JSON.stringify(data)}));
        setTimeout(() => fixtureEvent('hello', {jobs: {current: null, last: null}}));
    }
    close() {}
}"""


class Review(shots.Run):
    def fixture(self, ctx, scenario, size=None):
        cols = self.sample['cols']
        sample = dict(zip(cols, self.sample['rows'][0]))
        local = scenario == 'selected'
        count = size or (12 if local else 3821)
        data = {}
        for i in range(1, count + 1):
            needs = (2 if i <= (3 if local else 975) else 0) | (8 if i <= (2 if local else 801) else 0)
            if not local:
                needs |= (1 if i <= 76 else 0) | (4 if i <= 1416 else 0)
            if scenario == 'changed':
                needs = (4 if i <= 1416 else 0) | (16 if i == 1 else 0)
            if scenario == 'complete':
                needs = 0
            row = dict(sample, id=i, title=f'Fixture {i}', nd=needs, created=2_000_000_000 - i,
                       url=f'file:///fixture/{i}' if local else f'https://example.invalid/item/{i}',
                       type='Article' if local or i > 3373 else 'Video', thumb=int(not needs & 1))
            data[i] = [row[key] for key in cols]

        def items(route):
            query = parse_qs(urlsplit(route.request.url).query)
            ids = map(int, query['ids'][0].split(',')) if 'ids' in query else data
            rows = [data[i] for i in ids if i in data]
            route.fulfill(json=dict(cols=cols, rows=rows, total=len(rows)))

        ctx.route(re.compile(r'/api/items\?fmt=cols'), items)
        return data

    def pair(self, browser, page, win, name, theme, scenario):
        ref = browser.new_page(viewport=page.viewport_size, device_scale_factor=1, color_scheme=theme)
        ref.goto((REFERENCE / 'mockup.html').as_uri())
        if theme == 'light':
            ref.get_by_role('button', name='Switch to light theme').click()
        ref.get_by_label('Mockup scenario').select_option(scenario)
        measures = {}
        for variant, tab, frame in (('app', page, win), ('reference', ref, ref.locator('.window'))):
            tab.evaluate('document.fonts.ready')
            tab.evaluate('document.activeElement?.blur()')
            tab.mouse.move(2, 2)
            tab.screenshot(path=self.out / f'{name}-{variant}-full.png', animations='disabled')
            targets = (
                'frame', '.window-head', '.window-head h1', '.workbench', '.steps', '.inspector',
                '.step-display', '.card-art', '.counts', '.rerun', '.cost', '.review-line button', '.use-saved',
            )
            measures[variant] = {
                selector: (frame if selector == 'frame' else frame.locator(selector)).evaluate(
                    """el => {
                        const {x, y, width, height} = el.getBoundingClientRect();
                        const css = getComputedStyle(el);
                        return {x, y, width, height, fontSize: css.fontSize, fontFamily: css.fontFamily,
                                fontWeight: css.fontWeight, columns: css.gridTemplateColumns, gap: css.columnGap};
                    }""")
                for selector in targets
            }
            for section, selector in (('header', '.window-head'), ('workbench', '.workbench')):
                frame.locator(selector).screenshot(path=self.out / f'{name}-{variant}-{section}.png',
                                                   animations='disabled')
        for section in ('header', 'workbench'):
            with Image.open(self.out / f'{name}-reference-{section}.png') as left, \
                    Image.open(self.out / f'{name}-app-{section}.png') as right:
                pair = Image.new('RGB', (left.width + right.width, max(left.height, right.height)), '#353942')
                pair.paste(left, (0, 0))
                pair.paste(right, (left.width, 0))
                pair.save(self.out / f'{name}-comparison-{section}.png')
        self.measures[name] = measures
        ref.close()
        app, reference = measures['app'], measures['reference']
        for selector in targets:
            keys = ('width',) if selector == 'frame' else ('width', 'height')
            for key in keys:
                assert abs(app[selector][key] - reference[selector][key]) <= 4, (name, selector, key)
            if selector != 'frame':
                for axis, origin in (('x', 'frame'), ('y', '.window-head')):
                    delta = (app[selector][axis] - app[origin][axis]
                             - reference[selector][axis] + reference[origin][axis])
                    assert abs(delta) <= 4, (name, selector, axis, delta)

    @staticmethod
    def event(page, name, data):
        page.wait_for_function('window.fixtureEvent != null')
        page.evaluate('([name, data]) => fixtureEvent(name, data)', [name, data])

    @staticmethod
    def process(page, label):
        page.get_by_role('button', name='Process', exact=True).click()
        page.get_by_role('menuitem', name=re.compile('^' + re.escape(label) + '…?$')).click()

    def candidate(self, browser):
        self.requests = []
        self.questions = []
        for scenario, theme, size, check in (
            ('visible', 'dark', None, self.visible),
            ('visible', 'light', None, self.light_layouts),
            ('selected', 'light', None, self.selected),
            ('selected', 'dark', 35, self.selected),
            ('complete', 'dark', 3, self.complete),
            ('changed', 'dark', None, self.changed),
            ('running', 'dark', None, self.running),
        ):
            print(f'Checking {scenario} ({theme}, {size or "default"} rows)', flush=True)
            ctx = self.context(browser, theme)
            ctx.add_init_script(EVENTS)
            ctx.add_init_script("""document.addEventListener('DOMContentLoaded', () => {
                const style = document.createElement('style');
                style.textContent = '#toasts.toasts { visibility: visible !important }';
                document.head.append(style);
            })""")
            data = self.fixture(ctx, scenario, size)
            requests = []
            response = dict(count=2, preview_error=False, start_error=False, defer=False, delayed=None)
            self.requests.append(dict(scenario=scenario, size=size, requests=requests))
            self.stub_jobs(ctx, requests, response)
            ask = self.api('GET', '/api/ask/options')
            ctx.route('**/api/ask/options', lambda route: route.fulfill(json=dict(ask, problems={})))

            def wiskit(route):
                self.questions.append(route.request.post_data_json['question'])
                result = dict(text='Fixture answer', sources=[], cited=[], notes=[],
                              chat={'slug': 'fixture', 'name': 'Fixture chat'})
                route.fulfill(content_type='text/event-stream', body=f'event: done\ndata: {json.dumps(result)}\n\n')

            ctx.route('**/api/ask', wiskit)
            ctx.route('**/api/search?*', lambda route: route.fulfill(json={
                'ids': list(range(1, 11)) if scenario == 'selected' else [],
            }))
            page = ctx.new_page()
            if check == self.light_layouts:
                page.set_viewport_size({'width': 620, 'height': 720})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            self.open_library(page)
            self.settle(page)
            win = page.get_by_role('dialog', name='Process items', exact=True)
            try:
                check(browser, page, win, data, requests, response, size)
                assert not errors, errors
            finally:
                (self.out / 'requests.json').write_text(json.dumps(
                    dict(jobs=self.requests, questions=self.questions), indent=2), encoding='utf-8')
                ctx.close()

    @staticmethod
    def stub_jobs(ctx, requests, response):
        def jobs(route):
            request = route.request
            path = urlsplit(request.url).path
            if request.method != 'POST':
                route.continue_()
                return
            requests.append(dict(method=request.method, route=path, **request.post_data_json))
            if path.endswith('/preview'):
                if response['defer']:
                    response['delayed'] = route
                elif response['preview_error']:
                    route.fulfill(status=400, json={'detail': 'Fixture preview failed'})
                else:
                    route.fulfill(json={'count': response['count'], 'provider': 'Fixture AI', 'model': 'Fixture model'})
            elif response['start_error']:
                route.fulfill(status=409, json={'detail': 'Fixture job refused the start'})
            else:
                route.fulfill(json=JOB)

        ctx.route(re.compile(r'/api/jobs(?:/preview)?$'), jobs)

    @staticmethod
    def sent(requests, kind, ids, force=False, opts=None, start=False):
        assert requests[-1] == dict(method='POST', route='/api/jobs' if start else '/api/jobs/preview',
                                    kind=kind, ids=list(ids), force=force, opts=opts or {})

    def visible(self, browser, page, win, data, requests, response, size):
        tools = page.get_by_role('button', name='Processing tools', exact=True)
        tools.click()
        expect(win.locator('.scope')).to_have_text('3,821Visible items')
        expect(win.locator('h1')).to_be_focused()
        review = win.locator('.review-line button')
        rerun = win.get_by_role('switch')
        expect(review).to_have_text('Review 76 items')
        self.pair(browser, page, win, 'visible-dark', 'dark', 'visible')
        page.set_viewport_size({'width': 678, 'height': 934})
        self.pair(browser, page, win, 'visible-compact', 'dark', 'visible')
        expect(win.get_by_role('radio')).to_have_count(5)
        assert win.locator('.use-key').last.bounding_box()['y'] + 48 < 934
        self.all_step_layouts(page, win)
        page.set_viewport_size({'width': 1440, 'height': 900})
        radio = win.get_by_role('radio').first
        radio.check()
        radio.focus()
        page.keyboard.press('ArrowDown')
        expect(win.get_by_role('radio').nth(1)).to_be_checked()
        self.shot(page, 'focus-radio')
        page.keyboard.press('Tab')
        expect(rerun).to_be_focused()
        page.keyboard.press('Space')
        expect(review).to_have_text('Review 3,821 items')
        self.shot(page, 'focus-switch')
        page.keyboard.press('Shift+Tab')
        expect(win.get_by_role('radio').nth(1)).to_be_focused()
        page.keyboard.press('ArrowUp')
        expect(rerun).not_to_be_checked()
        rerun.check()
        expect(win.locator('.counts')).to_contain_text('3,745')
        expect(win.locator('.rerun')).to_contain_text('Custom titles and creators are kept.')
        assert not requests
        self.responsive(page, win)

        response['defer'] = True
        review.press('Enter')
        expect(review).to_have_text('Reviewing…')
        expect(review).to_be_disabled()
        expect(win.get_by_role('radio').first).to_be_disabled()
        review.press('Enter')
        page.wait_for_function('window.__busy > 0')
        assert len(requests) == 1
        route = response.pop('delayed')
        assert route is not None
        route.fulfill(json={'count': 2})
        response['defer'] = False
        confirm = page.get_by_role('alertdialog')
        expect(confirm).to_contain_text('Fetch link info 2 items?')
        assert confirm.evaluate("e => e.classList.contains('anchored')")
        page.keyboard.press('Escape')
        expect(review).to_be_focused()
        expect(review).to_have_text('Review 3,821 items')
        self.shot(page, 'focus-review-after-cancel')
        self.sent(requests, 'thumb', range(1, 3822), True)

        rerun.uncheck()
        response['preview_error'] = True
        review.click()
        expect(page.get_by_text('Fixture preview failed', exact=True)).to_be_visible()
        expect(review).to_be_enabled()
        response.update(preview_error=False, start_error=True)
        review.click()
        confirm.get_by_role('button', name='Fetch 2', exact=True).click()
        expect(page.get_by_text('Fixture job refused the start', exact=True)).to_be_visible()
        expect(review).to_be_focused()
        expect(page.get_by_role('dialog', name='Processing progress')).to_have_count(0)
        self.sent(requests, 'thumb', range(1, 77), start=True)
        response['start_error'] = False

        nd = self.sample['cols'].index('nd')
        data[1][nd] &= ~1
        data[3822] = data[76].copy()
        data[3822][self.sample['cols'].index('id')] = 3822
        data[3822][self.sample['cols'].index('created')] = 1_999_996_178
        del data[2]
        self.event(page, 'items_changed', {'ids': [1, 2, 3822]})
        expect(win.locator('.scope')).to_contain_text('3,820')
        expect(review).to_have_text('Review 74 items')
        review.click()
        confirm.get_by_role('button', name='Fetch 2', exact=True).click()
        expect(win).to_have_count(0)
        self.sent(requests, 'thumb', range(3, 77), start=True)
        expect(page.get_by_role('dialog', name='Processing progress')).to_be_visible()
        page.keyboard.press('Escape')

        self.process(page, 'Process items')
        expect(win).to_be_visible()
        page.keyboard.press('Escape')
        for title in STEPS:
            self.process(page, title)
            expect(win.locator('.step-display h2')).to_have_text(title)
            if title == 'Analyze videos':
                review.click()
                options = page.get_by_role('dialog', name='Analyze 2 videos', exact=True)
                expect(options).to_be_visible()
                options.get_by_role('button', name='Cancel').click()
                expect(review).to_be_focused()
                self.sent(requests, 'analyze', [1, *range(3, 1417), 3822])
            page.keyboard.press('Escape')
        assert self.palette(page, 'Process items')
        page.keyboard.press('Control+k')
        page.locator('#pal-in').fill('Describe')
        page.locator('.cw.pal .pal-i').filter(has_text=re.compile('^Describe…')).first.click()
        expect(win).to_have_count(1)
        expect(win.locator('.step-display h2')).to_have_text('Describe')
        page.keyboard.press('Escape')
        page.get_by_role('button', name=re.compile('^Choose a processing step')).click()
        expect(win).to_be_visible()
        self.note(page, win, requests, [1, *range(3, 32)])
        self.close_windows(page)
        tools.click()
        prior = len(requests)
        win.get_by_role('button', name=re.compile('^Ask Wiskit')).click()
        expect(win).to_have_count(0)
        self.settle(page)
        assert self.questions[-1] == 'What do No. 1, No. 3, No. 4, No. 5, No. 6, No. 7, No. 8, No. 9 have in common?'
        assert len(requests) == prior

        page.get_by_role('searchbox', name='Search the library').fill('No fixture matches')
        expect(page.locator('.cell[data-id]')).to_have_count(0)
        tools.click()
        expect(win.locator('.scope')).to_have_text('0Visible items')
        expect(win.get_by_role('heading', name='No items in this view')).to_be_visible()
        expect(win.get_by_role('radio')).to_have_count(0)
        self.event(page, 'job', {'current': JOB, 'last': None})
        expect(win.get_by_role('button', name='Show progress')).to_be_visible()
        page.keyboard.press('Escape')
        expect(tools).to_be_focused()

    def responsive(self, page, win):
        picker = win.get_by_role('combobox', name='Processing step')
        review = win.locator('.review-line button')
        widths = (891, 890, 761, 760, 678, 641, 640, 621, 620, 414, 375, 320)
        for width in widths:
            height = 934 if width == 678 else 720
            page.set_viewport_size({'width': width, 'height': height})
            box = win.bounding_box()
            expected = width if width <= 620 else width - (24 if width <= 760 else 44)
            assert abs(box['width'] - expected) <= 1, (width, box)
            assert box['height'] <= height + 1, (width, box)
            expect(win.get_by_role('radio')).to_have_count(0 if width <= 620 else 5)
            expect(picker).to_have_count(1 if width <= 620 else 0)
            for selector in ('.cw-body', '.inspector'):
                assert win.locator(selector).evaluate('e => e.scrollWidth <= e.clientWidth + 1'), (width, selector)
            if width == 620:
                expect(picker).to_have_value('thumb')
                expect(win.get_by_role('switch')).to_be_checked()
                picker.focus()
                self.shot(page, 'focus-picker')
            review.scroll_into_view_if_needed()
            expect(review).to_be_in_viewport()
        page.set_viewport_size({'width': 720, 'height': 450})
        review.scroll_into_view_if_needed()
        expect(review).to_be_in_viewport()
        self.shot(page, 'short-desktop')
        page.emulate_media(forced_colors='active')
        win.get_by_role('radio').first.focus()
        page.keyboard.press('Tab')
        page.keyboard.press('Shift+Tab')
        assert win.get_by_role('radio').first.evaluate(
            "e => getComputedStyle(e.closest('label')).outlineStyle === 'solid'")
        self.shot(page, 'forced-colors')
        page.emulate_media(forced_colors='none')
        page.set_viewport_size({'width': 1440, 'height': 900})

    def light_layouts(self, browser, page, win, data, requests, response, size):
        page.get_by_role('button', name='Processing tools', exact=True).click()
        picker = win.get_by_role('combobox', name='Processing step')
        expect(win.locator('h1')).to_be_focused()
        page.keyboard.press('Tab')
        expect(picker).to_be_focused()
        self.all_step_layouts(page, win)
        assert not requests

    @staticmethod
    def all_step_layouts(page, win):
        picker = win.get_by_role('combobox', name='Processing step')
        rerun = win.get_by_role('switch')
        for width in (620, 678, 1440):
            page.set_viewport_size({'width': width, 'height': 934})
            for i, (kind, missing, total, unit) in enumerate((
                ('thumb', '76', '3,821', 'items'), ('describe', '975', '3,821', 'items'),
                ('categorize', '801', '3,821', 'items'), ('analyze', '1,416', '3,373', 'videos'),
                ('index', '3,821', '3,821', 'items'),
            )):
                if width == 620:
                    picker.select_option(kind)
                else:
                    win.get_by_role('radio').nth(i).check()
                expect(win.locator('.step-display h2')).to_have_text(STEPS[i])
                expect(win.locator('.review-line button')).to_have_text(f'Review {missing} {unit}')
                if kind != 'index':
                    rerun.check()
                    expect(win.locator('.review-line button')).to_have_text(f'Review {total} {unit}')
                else:
                    expect(rerun).to_have_count(0)

    def note(self, page, win, requests, ids):
        note = win.get_by_role('button', name=re.compile('^Synthesize a note'))
        topic = page.get_by_role('dialog', name=f'Synthesize {len(ids)} items into a note', exact=True)
        prior = len(requests)
        note.click()
        field = topic.get_by_role('textbox', name='Topic')
        expect(field).to_be_focused()
        expect(topic).to_contain_text('Estimated AI cost')
        field.fill(' ')
        topic.get_by_role('button', name='Synthesize', exact=True).click()
        expect(topic.get_by_text('Enter a name.')).to_be_visible()
        topic.get_by_role('button', name='Cancel').click()
        expect(note).to_be_focused()
        assert len(requests) == prior
        note.click()
        field.fill('Fixture topic')
        field.press('Enter')
        expect(page.get_by_role('dialog', name='Processing progress')).to_be_visible()
        assert len(requests) == prior + 2
        for start in (False, True):
            self.sent(requests if start else requests[:-1], 'note', ids, True, {'topic': 'Fixture topic'}, start)

    def selected(self, browser, page, win, data, requests, response, size):
        page.keyboard.press('Control+a')
        if size is None:
            page.get_by_role('searchbox', name='Search the library').fill('First ten')
            expect(page.locator('.cell[data-id="12"]')).to_have_count(0)
        page.locator('#tray .process').click()
        expect(win.locator('.scope')).to_have_text(f'{size or 12}Selected items')
        if size:
            self.note(page, win, requests, range(1, 36))
            return
        expect(win.locator('.outside')).to_have_text('2 items outside the current filters')
        expect(win.get_by_role('radio').nth(1)).to_be_checked()
        expect(win.get_by_role('radio').first).to_be_disabled()
        expect(win.get_by_role('radio').nth(3)).to_be_disabled()
        self.pair(browser, page, win, 'selection-light', 'light', 'selected')
        page.set_viewport_size({'width': 375, 'height': 720})
        picker = win.get_by_role('combobox', name='Processing step')
        picker.focus()
        page.keyboard.press('ArrowDown')
        expect(win.locator('.step-display h2')).to_have_text('Auto-categorize')
        page.keyboard.press('ArrowDown')
        expect(win.locator('.step-display h2')).to_have_text('Index for search')
        page.set_viewport_size({'width': 678, 'height': 934})
        expect(win.get_by_role('radio').last).to_be_checked()
        page.set_viewport_size({'width': 1440, 'height': 900})
        page.keyboard.press('Escape')
        for title, reason in ((STEPS[0], 'No web links in scope'), (STEPS[3], 'No videos in scope')):
            self.process(page, title)
            expect(win.locator('.step-display h2')).to_have_text(title)
            expect(win.locator('.rerun')).to_contain_text(reason)
            expect(win.get_by_role('switch')).to_be_disabled()
            expect(win.get_by_role('button', name='Unavailable')).to_be_disabled()
            page.set_viewport_size({'width': 620, 'height': 720})
            expect(picker).to_have_value('thumb' if title == STEPS[0] else 'analyze')
            picker.select_option('describe')
            expect(win.get_by_role('button', name='Review 3 items')).to_be_enabled()
            page.set_viewport_size({'width': 1440, 'height': 900})
            page.keyboard.press('Escape')
        page.locator('#tray .process').click()
        self.note(page, win, requests, range(1, 13))

    def complete(self, browser, page, win, data, requests, response, size):
        page.get_by_role('group', name='View', exact=True).get_by_role('button', name='List').click()
        page.keyboard.press('Control+a')
        trigger = page.locator('.cell[data-id="1"] .processing-status')
        trigger.click()
        expect(win.locator('.scope')).to_have_text('1Chosen item')
        expect(win.locator('.step-display h2')).to_have_text(STEPS[-1])
        expect(win.locator('.routine-status')).to_be_visible()
        win.get_by_role('radio').first.check()
        expect(win.get_by_role('button', name='Already complete')).to_be_disabled()
        win.get_by_role('switch').check()
        response['count'] = 1
        win.get_by_role('button', name='Review 1 item', exact=True).click()
        page.get_by_role('alertdialog').get_by_role('button', name='Fetch 1', exact=True).click()
        progress = page.get_by_role('dialog', name='Processing progress')
        expect(progress).to_be_visible()
        self.sent(requests, 'thumb', [1], True, start=True)
        page.keyboard.press('Escape')
        expect(progress).to_have_count(0)
        trigger.click()
        win.get_by_role('button', name=re.compile('^Ask Wiskit')).click()
        self.settle(page)
        assert self.questions[-1] == 'Tell me more about No. 1'
        assert len(requests) == 2

    def changed(self, browser, page, win, data, requests, response, size):
        page.get_by_role('button', name='Processing tools', exact=True).click()
        expect(win.locator('.step-display h2')).to_have_text(STEPS[-1])
        expect(win.get_by_role('switch')).to_have_count(0)
        expect(win.locator('.counts > div')).to_have_count(1)
        review = win.get_by_role('button', name='Review 3,821 items', exact=True)
        response['count'] = 0
        review.click()
        expect(page.get_by_text(re.compile('^Nothing to do'))).to_be_visible()
        expect(review).to_be_focused()
        self.sent(requests, 'index', range(1, 3822))
        assert len(requests) == 1

    def running(self, browser, page, win, data, requests, response, size):
        self.event(page, 'hello', {'jobs': {'current': JOB, 'last': None}})
        page.route('**/api/jobs/progress', lambda route: route.fulfill(json={
            'job': JOB, 'items': [{'id': 3821, 'state': 'working', 'title': 'Fixture video'}],
        }))
        self.process(page, 'Analyze videos')
        review = win.get_by_role('button', name='Review 1,416 videos', exact=True)
        expect(win.locator('.processing-busy')).to_contain_text('join the running analysis')
        win.get_by_role('switch').check()
        expect(win.locator('.rerun')).to_contain_text('current job’s options')
        expect(win.get_by_role('button', name='Review 3,373 videos')).to_be_enabled()
        win.get_by_role('switch').uncheck()
        review.click()
        confirm = page.get_by_role('alertdialog', name='Add 2 videos to the running analysis?')
        expect(confirm).to_contain_text('use its options')
        confirm.get_by_role('button', name='Cancel').click()
        expect(review).to_be_focused()
        assert len(requests) == 1
        review.click()
        response['start_error'] = True
        confirm.get_by_role('button', name='Add 2').click()
        expect(page.get_by_text('Fixture job refused the start', exact=True)).to_be_visible()
        expect(review).to_be_focused()
        self.sent(requests, 'analyze', range(1, 1417), start=True)
        response['start_error'] = False
        win.get_by_role('radio').first.check()
        expect(win.get_by_role('button', name='Review 76 items')).to_be_disabled()
        expect(win.locator('.processing-busy')).to_contain_text('Analyze videos is running')
        expect(win.get_by_role('button', name=re.compile('^Synthesize a note'))).to_be_disabled()
        expect(win.get_by_role('button', name=re.compile('^Ask Wiskit'))).to_be_enabled()
        win.get_by_role('button', name='Show progress').click()
        expect(page.get_by_role('dialog', name='Processing progress')).to_be_visible()
        page.keyboard.press('Escape')
        self.event(page, 'job', {'current': None, 'last': dict(JOB, state='stopped')})
        expect(win.get_by_role('button', name='Review 76 items')).to_be_enabled()
        expect(win.get_by_role('button', name=re.compile('^Synthesize a note'))).to_be_enabled()
        expect(win.get_by_role('button', name='Show progress')).to_have_count(0)
        self.event(page, 'job', {'current': JOB, 'last': None})
        win.get_by_role('radio').nth(3).check()
        review.click()
        confirm.get_by_role('button', name='Add 2').click()
        expect(win).to_have_count(0)
        self.sent(requests, 'analyze', range(1, 1417), start=True)
        expect(page.get_by_role('dialog', name='Processing progress')).to_be_visible()

    def open_library(self, page):
        page.goto(self.url())
        expect(page.locator('.cell[data-id]').first).to_be_visible()
        self.close_windows(page)

    def capture_baseline(self, browser):
        for theme in ('dark', 'light'):
            for width, height in ((1440, 900), (678, 934)):
                ctx = self.context(browser, theme)
                self.fixture(ctx, 'visible')
                ctx.route('**/api/jobs/preview', lambda route: route.fulfill(json={'count': 76}))
                page = ctx.new_page()
                page.set_viewport_size({'width': width, 'height': height})
                self.open_library(page)
                page.get_by_role('button', name='Processing tools', exact=True).click()
                win = page.get_by_role('dialog', name='Process items', exact=True)
                expect(win.locator('.processing-choice')).to_have_count(5)
                label = f'{theme}-{width}'
                self.shot(page, label)
                self.shot_pages(page, f'{label}-body', '.processing-body')
                review = win.get_by_role('button', name=re.compile('^Review fetch link info'))
                review.focus()
                self.shot(page, f'{label}-review')
                review.press('Enter')
                expect(page.get_by_role('alertdialog')).to_be_visible()
                self.shot(page, f'{label}-confirmation')
                self.measures[label] = win.bounding_box()
                ctx.close()

    def webview(self, pw):
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            debug_port = reservation.getsockname()[1]
        endpoint = f'http://127.0.0.1:{debug_port}'
        env = dict(self.env, CM_PORT=str(self.port),
                   WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f'--remote-debugging-port={debug_port}')
        code = "from server import desktop; desktop._destroy_all = lambda: None; raise SystemExit(desktop.main())"
        with (self.out / 'webview-shell.log').open('w', encoding='utf-8') as log:
            shell = subprocess.Popen([sys.executable, '-c', code, '--smoke'], cwd=ROOT, env=env,
                                     stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline and shell.poll() is None:
                    try:
                        with urlopen(endpoint + '/json/version', timeout=1) as response:
                            runtime = json.load(response)['Browser']
                        break
                    except (URLError, TimeoutError):
                        time.sleep(.2)
                else:
                    raise AssertionError('WebView2 did not expose the fixture debugging endpoint')
                browser = pw.chromium.connect_over_cdp(endpoint)
                context = browser.contexts[0]
                page = next((p for p in context.pages if p.url.startswith(self.base)), None)
                if page is None:
                    page = context.pages[0] if context.pages else context.wait_for_event('page')
                page.wait_for_url(f'{self.base}/**')
                # Chromium input goes to the owned fixture window via CDP.
                context.new_cdp_session(page).send('Emulation.setFocusEmulationEnabled', {'enabled': True})
                origin = page.get_by_role('button', name='Processing tools', exact=True)
                origin.click()
                win = page.get_by_role('dialog', name='Process items', exact=True)
                win.get_by_role('radio', name=re.compile('^Describe')).check()
                win.get_by_role('radio', name=re.compile('^Fetch link info')).check()
                win.get_by_role('switch').check()
                review = win.locator('.review-line button')
                expect(review).to_be_enabled()
                page.evaluate('document.fonts.ready')
                page.screenshot(path=self.out / 'webview-chooser.png', animations='disabled')
                review.click()
                confirm = page.get_by_role('alertdialog')
                expect(confirm.get_by_role('button', name=re.compile(r'^Fetch \d+$'))).to_be_visible()
                page.screenshot(path=self.out / 'webview-confirmation.png', animations='disabled')
                page.keyboard.press('Escape')
                expect(review).to_be_focused()
                page.keyboard.press('Escape')
                expect(origin).to_be_focused()
                self.measures['webview'] = dict(runtime=runtime, viewport=page.evaluate(
                    '({width: innerWidth, height: innerHeight, dpr: devicePixelRatio})'),
                    dist=str(Path(self.args.dist).resolve()),
                    bundle=page.locator('script[type="module"][src]').first.get_attribute('src'), result='passed')
                browser.close()
            finally:
                shell.terminate()
                shell.wait(timeout=10)

    def go(self):
        self.measures = {}
        with tempfile.TemporaryDirectory(prefix='brainamon-processing-', ignore_cleanup_errors=True) as folder:
            root = Path(folder)
            try:
                self.start(root)
                self.seed()
                self.sample = self.api('GET', '/api/items?fmt=cols')
                with sync_playwright() as pw:
                    if self.args.webview:
                        self.webview(pw)
                    else:
                        browser = pw.chromium.launch(channel='msedge', headless=True, args=shots.BROWSER_ARGS, env=self.env)
                        if self.args.baseline:
                            self.capture_baseline(browser)
                        else:
                            self.candidate(browser)
                        browser.close()
            finally:
                if hasattr(self, 'server'):
                    self.stop()
                log = root / 'server.log'
                if log.exists():
                    (self.out / 'server.log').write_bytes(log.read_bytes())
                (self.out / 'geometry.json').write_text(json.dumps(self.measures, indent=2), encoding='utf-8')
        print(f'Processing browser checks passed. Evidence in {self.out}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist', required=True)
    parser.add_argument('--out', required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--baseline', action='store_true')
    mode.add_argument('--webview', action='store_true', help='Smoke-test a disposable Windows WebView2 shell')
    args = parser.parse_args()
    Review(SimpleNamespace(**vars(args), repo=ROOT, only=None, port=0)).go()
