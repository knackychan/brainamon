"""D3 tray through authenticated local SSE; synthetic jobs and imports only."""
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright

from core.db import Database
from server.app import create_app

ROOT = Path(__file__).resolve().parents[1]


class MotionScrapeBrowser(unittest.TestCase):
    def test_scrape_tray_and_library_handoff(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            root = Path(folder)
            db = Database(root / 'data/content_manager.db')
            old = db.add_item({'url': 'https://example.invalid/old', 'description': 'Old fixture'})
            db.set_setting('onboarding_hidden', '1')
            db.close()
            with socket.socket() as reservation:
                reservation.bind(('127.0.0.1', 0))
                port = reservation.getsockname()[1]
            app = create_app(data_dir=root / 'data', cloud_dir=root / 'cloud', port=port,
                             web_dist=ROOT / 'web/dist')
            server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, log_level='error',
                                                   timeout_graceful_shutdown=1))
            thread = threading.Thread(target=server.run, daemon=True)
            thread.start()
            try:
                deadline = time.monotonic() + 10
                while not server.started and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertTrue(server.started)
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(channel='msedge', headless=True)
                    try:
                        for motion in ('normal', 'off', 'reduced', 'rest'):
                            with self.subTest(motion=motion):
                                context = browser.new_context(viewport={'width': 1440, 'height': 1000},
                                                              reduced_motion='reduce' if motion == 'reduced' else 'no-preference')
                                page = context.new_page()
                                errors = []
                                page.on('pageerror', lambda error: errors.append(str(error)))
                                current = None
                                serial = 0
                                fail_start = False

                                def start(route):
                                    nonlocal current, serial
                                    if fail_start:
                                        route.fulfill(status=400, json={'detail': 'Synthetic start failure'})
                                        return
                                    serial += 1
                                    current = dict(id=7000 + serial, kind='scrape', label='Playwright scraper',
                                                   state='running', total=1, done=0, skipped=0, err=0,
                                                   current=-1, auto=False, t0=0, t1=0)
                                    app.state.hub.publish('job', {'current': current, 'last': None})
                                    route.fulfill(json=current)

                                def end(state='finished', errors=0):
                                    app.state.hub.publish('job', {'current': None, 'last': dict(
                                        current, state=state, err=errors, done=0 if errors else 1, current=None, t1=1)})

                                context.route('**/api/settings/scraper-runtime', lambda route: route.fulfill(json={
                                    'state': 'ready', 'workers': True, 'python': True, 'supported': True,
                                }))
                                context.route('**/api/scrapers', lambda route: route.fulfill(json={
                                    'platforms': [{'key': 'instagram', 'label': 'Instagram', 'target': ''}],
                                    'playwright': [{'key': 'instagram', 'label': 'Instagram'}],
                                    'watching': False, 'dir': str(root / 'downloads'),
                                }))
                                context.route('**/api/scrapers/watch', lambda route: route.fulfill(json={
                                    'watching': route.request.post_data_json.get('on', False), 'dir': str(root / 'downloads'),
                                }))
                                context.route('**/api/scrapers/playwright', start)
                                try:
                                    with page.expect_response(lambda r: r.url.endswith('/api/events') and r.status == 200):
                                        try:
                                            page.goto(f'http://127.0.0.1:{port}/?zoom=0#cm-auth=' + app.state.api_token)
                                        except Exception:
                                            raise AssertionError('Test bootstrap failed; credential URL omitted') from None
                                    expect(page.locator(f'#grid .cell[data-id="{old}"]')).to_have_count(1)
                                    if motion in ('off', 'rest'):
                                        page.evaluate('name => document.documentElement.classList.add(name)',
                                                      'motion-off' if motion == 'off' else 'cm-rest')
                                    if motion == 'normal':
                                        page.locator(f'#grid .cell[data-id="{old}"]').click(modifiers=['Control'])
                                        page.get_by_label('Search the library', exact=True).fill('Old fixture')
                                        expect(page.locator('#fchips .fchip')).to_have_count(1)
                                        page.get_by_role('radiogroup', name='Sort', exact=True).get_by_role('radio', name='Oldest', exact=True).click()
                                        page.locator('#tab-know').click()
                                    page.get_by_role('button', name='File', exact=True).click()
                                    page.get_by_role('menuitem', name='Scrapers').click()
                                    scraper = page.get_by_role('dialog', name='Scrapers', exact=True)
                                    tray = scraper.locator('.mo-scrape-tray')
                                    state = tray.locator('.mo-tray-state')
                                    count = tray.locator('.mo-tray-count')
                                    panel = scraper.locator('#scraper-state')
                                    expect(panel).to_have_text('Ready to scan')
                                    expect(tray).to_have_count(0)
                                    scraper.get_by_role('radio', name='Manual Scraping', exact=True).check()
                                    expect(tray).to_have_count(0)
                                    scraper.get_by_role('radio', name='Automatic', exact=True).check()
                                    launch = scraper.get_by_role('button', name='Open Instagram & scan', exact=True)
                                    expect(launch).to_be_enabled()
                                    launch.click()
                                    expect(panel).to_have_text('Waiting for the browser')
                                    job = {'job': current['id'], 'site': 'instagram'}
                                    app.state.hub.publish('scrape', {**job, 'phase': 'login'})
                                    expect(panel).to_have_text('Finish signing in')
                                    app.state.hub.publish('scrape', {**job, 'read': 8, 'phase': 'collecting'})
                                    expect(panel).to_have_text('8 posts read')
                                    app.state.hub.publish('scrape', {**job, 'read': 3})
                                    app.state.hub.publish('scrape', {'job': 999, 'read': 12})
                                    app.state.hub.publish('scrape', {'line': 'Synthetic scan status', 'c': 'd'})
                                    activity = scraper.get_by_text('Activity', exact=True)
                                    activity.click()
                                    expect(scraper.get_by_text('Synthetic scan status', exact=True)).to_be_visible()
                                    expect(panel).to_have_text('8 posts read')
                                    self.assertNotIn('undefined', activity.locator('..').inner_text())
                                    activity.click()

                                    def file_result(filename='instagram_saved_fixture.csv', **counts):
                                        app.state.hub.publish('scrape', {'site': 'instagram',
                                            'file': {'name': filename, 'stage': 'imported'}, 'imported': counts})

                                    def restart():
                                        scraper.get_by_role('button', name='Start another import').click()
                                        launch.click()

                                    if motion == 'normal':
                                        ids = app.state.writer.call(lambda db: [db.add_item({
                                            'url': f'https://example.invalid/import/{i}',
                                            'description': f'Imported fixture {i}',
                                        }) for i in range(16)])
                                        # The result can precede row refetch and the ending job snapshot.
                                        page.evaluate("""() => {
                                            window.traySeen = [];
                                            new MutationObserver(() => {
                                                document.querySelectorAll('.mo-tray-row[data-id]').forEach(e => {
                                                    const id = +e.dataset.id;
                                                    if (!window.traySeen.includes(id)) window.traySeen.push(id);
                                                });
                                            }).observe(document.querySelector('.display'), {subtree:true, childList:true});
                                        }""")
                                        file_result(added=16, duplicates=2, invalid=3, ids=ids)
                                        expect(tray).to_have_attribute('data-phase', 'play')
                                        expect(tray.locator('.mo-tray-row')).to_have_count(0)
                                        expect(scraper.get_by_role('button', name='Stop scan', exact=True)).to_be_enabled()
                                        scraper.get_by_role('radio', name='Import CSV', exact=True).check()
                                        expect(scraper.get_by_role('button', name='Choose CSV file')).to_be_enabled()
                                        scraper.get_by_role('button', name='Return to active import').click()
                                        expect(scraper.get_by_role('button', name='Stop scan', exact=True)).to_be_enabled()
                                        with page.expect_response(lambda r: '/api/items?fmt=cols&ids=' in r.url and r.status == 200):
                                            app.state.hub.publish('items_changed', {'ids': ids, 'added': True})
                                        end()
                                        expect(tray).to_have_attribute('data-phase', 'done')
                                        expect(count).to_have_text('16')
                                        expect(state).to_contain_text('Saved posts imported')
                                        expect(tray).to_contain_text('2 were already in your library.')
                                        expect(tray).to_contain_text('3 rows had no link.')
                                        expect(tray.locator('.mo-tray-row')).to_have_count(5)
                                        self.assertEqual(page.evaluate('window.traySeen'), ids[:12])
                                        self.assertEqual(tray.locator('.mo-tray-row').evaluate_all('rows => rows.map(e => +e.dataset.id)'),
                                                         list(reversed(ids[7:12])))
                                        self.assertEqual(tray.locator('.mo-tray-row').first.evaluate('e => e.getBoundingClientRect().height'), 44)
                                        expect(tray.get_by_role('progressbar')).to_have_attribute('aria-valuenow', '100')
                                        # The finish does not expire on the common D1 hold timer.
                                        page.wait_for_timeout(2900)
                                        expect(tray).to_have_attribute('data-phase', 'done')
                                        tray.get_by_role('button', name='Show in Library', exact=True).click()
                                        expect(scraper).to_have_count(0)
                                        expect(page.locator('#tab-lib')).to_have_attribute('aria-selected', 'true')
                                        expect(page.locator('#q')).to_have_value('')
                                        expect(page.locator('#fchips .fchip')).to_have_count(0)
                                        expect(page.get_by_role('radiogroup', name='Sort', exact=True).get_by_role('radio', name='Newest', exact=True)).to_have_attribute('aria-checked', 'true')
                                        expect(page.locator('#tray-n')).to_contain_text('16 selected')
                                        expect(page.locator(f'#grid .cell[data-id="{old}"].sel')).to_have_count(0)
                                        expect(page.locator('#grid .cell.sel')).to_have_count(16)
                                        expect(page.get_by_text('Selected the 16 new items', exact=True)).to_be_visible()
                                        self.assertEqual(page.locator('#board').evaluate('e => e.scrollTop'), 0)

                                        def reopen():
                                            page.get_by_role('button', name='File', exact=True).click()
                                            page.get_by_role('menuitem', name='Scrapers').click()
                                            expect(scraper).to_be_visible()

                                        # A response arriving after Close can stop its own ID only.
                                        reopen()
                                        delayed = []
                                        context.route('**/api/scrapers/playwright', lambda route: delayed.append(route))
                                        context.route('**/api/jobs/stop', lambda route: route.fulfill(
                                            status=400, json={'detail': 'That job is not running any more.'}))
                                        launch.click()
                                        expect(panel).to_have_text('Preparing the import…')
                                        for _ in range(70):
                                            if delayed:
                                                break
                                            page.wait_for_timeout(50)
                                        self.assertEqual(len(delayed), 1, scraper.locator('.display').inner_text())
                                        scraper.get_by_role('button', name='Close').click()
                                        reopen()
                                        original = dict(current, id=7101)
                                        replacement = dict(current, id=7102)
                                        app.state.hub.publish('hello', {'jobs': {'current': replacement, 'last': None}})
                                        expect(scraper.get_by_role('button', name='Stop scan')).to_be_enabled()
                                        expect(scraper.locator('.route')).to_contain_text('Active import')
                                        with page.expect_request('**/api/jobs/stop') as stop:
                                            delayed.pop().fulfill(json=original)
                                        self.assertEqual(stop.value.post_data_json, {'id': 7101})
                                        expect(scraper.get_by_role('button', name='Stop scan')).to_be_enabled()
                                        scraper.get_by_role('button', name='Stop scan').click()
                                        expect(scraper.get_by_role('alert')).to_contain_text('That job is not running')
                                        expect(scraper.get_by_role('button', name='Stop scan')).to_be_enabled()
                                        app.state.hub.publish('job', {'current': None, 'last': dict(replacement, state='stopped')})

                                        # Watched files retain their own provenance and backup/fetch status.
                                        watch = {'name': 'fb_saved_unrelated.csv', 'stage': 'reading'}
                                        app.state.hub.publish('scrape', {'site': 'facebook', 'file': watch})
                                        outcome = scraper.get_by_role('region', name='Watched-file result')
                                        expect(outcome).to_contain_text('Watched CSV · Facebook')
                                        expect(outcome).to_contain_text('Reading the exported CSV')
                                        for stage in ('backup_failed', 'imported', 'fetch_failed'):
                                            payload = {'site': 'facebook', 'file': dict(watch, stage=stage)}
                                            if stage == 'imported':
                                                payload['imported'] = dict(added=0, duplicates=2, invalid=1, ids=[])
                                            app.state.hub.publish('scrape', payload)
                                        expect(outcome).to_contain_text('The backup copy could not be made')
                                        expect(outcome).to_contain_text('Link details could not be queued')
                                        expect(outcome).to_contain_text('2 were already in your library.')

                                        # Closing during watch startup queues the old cleanup before the new watch.
                                        context.route('**/api/scrapers/instagram.js?*', lambda route: route.fulfill(
                                            body='// synthetic script', content_type='text/javascript'))
                                        page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: {writeText: async () => {}}})")
                                        watch_calls, pending_watch = [], []
                                        def track_watch(route):
                                            on = route.request.post_data_json['on']
                                            watch_calls.append(on)
                                            if len(watch_calls) == 1:
                                                pending_watch.append(route)
                                            else:
                                                route.fulfill(json={'watching': on, 'dir': str(root / 'downloads')})
                                        context.route('**/api/scrapers/watch', track_watch)
                                        manual = scraper.get_by_role('radio', name='Manual Scraping')
                                        copy = scraper.get_by_role('button', name='Copy script only')
                                        manual.check()
                                        copy.click()
                                        for _ in range(70):
                                            if pending_watch:
                                                break
                                            page.wait_for_timeout(50)
                                        self.assertEqual(watch_calls, [True])
                                        scraper.get_by_role('button', name='Close').click()
                                        reopen()
                                        manual.check()
                                        copy.click()
                                        pending_watch.pop().fulfill(json={'watching': True, 'dir': str(root / 'downloads')})
                                        expect(panel).to_have_text('Script copied')
                                        self.assertEqual(watch_calls, [True, False, True])
                                    else:
                                        end()
                                        expect(panel).to_have_text('Waiting for the exported CSV')
                                        expect(tray).to_have_count(0)
                                        # Missing item snapshots use the bounded 1.5-second fallback.
                                        file_result(added=1, duplicates=1, invalid=1, ids=[999999])
                                        expect(tray).to_have_attribute('data-phase', 'play')
                                        expect(tray).to_have_attribute('data-phase', 'done', timeout=5000)
                                        expect(count).to_have_text('1')
                                        expect(tray).to_contain_text('1 was already in your library.')
                                        expect(tray).to_contain_text('1 row had no link.')
                                        expect(tray.locator('.mo-tray-row')).to_have_count(1)
                                        pop = tray.locator('.mo-pop').first
                                        style = pop.evaluate('e => {const s=getComputedStyle(e);return {name:s.animationName,play:s.animationPlayState}}')
                                        self.assertEqual(style['name'], 'none')
                                        restart()
                                        expect(panel).to_have_text('Waiting for the browser')
                                        stop_calls = []
                                        stop = scraper.get_by_role('button', name='Stop scan', exact=True)
                                        context.route('**/api/jobs/stop', lambda route: (
                                            stop_calls.append(route.request.post_data_json), route.fulfill(json={})))
                                        stop.click()
                                        expect(scraper.get_by_role('button', name='Stopping…')).to_be_disabled()
                                        self.assertEqual(stop_calls, [{'id': current['id']}])
                                        end('stopped')
                                        expect(panel).to_have_text('Scan stopped')
                                        # An exported file may arrive after Stop; importing must still finish.
                                        file_result(added=0, duplicates=0, invalid=0, ids=[])
                                        expect(tray).to_have_attribute('data-phase', 'done')
                                        expect(tray).to_contain_text('None were already in your library.')
                                        expect(tray.get_by_role('button', name='Show in Library', exact=True)).to_have_count(0)
                                        restart()
                                        expect(panel).to_have_text('Waiting for the browser')
                                        end(errors=1)
                                        expect(panel).to_have_text('Import ended with an error')
                                        fail_start = True
                                        restart()
                                        expect(scraper.get_by_role('alert')).to_contain_text('Synthetic start failure')
                                        scraper.get_by_role('radio', name='Manual Scraping', exact=True).check()
                                        file_result(added=0, duplicates=2, invalid=0, ids=[])
                                        expect(tray).to_have_attribute('data-phase', 'done')
                                        expect(state).to_contain_text('Saved posts imported')
                                    self.assertEqual(errors, [])
                                finally:
                                    context.close()
                    finally:
                        browser.close()
            finally:
                server.should_exit = True
                thread.join(5)


if __name__ == '__main__':
    unittest.main()
