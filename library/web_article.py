"""Read a public article for Wiskit. JavaScript shells use the optional desktop browser tools."""
import json
import re
import subprocess

from core import app_paths
from core.urls import http_url
from library import linkinfo, scraper_runtime
from library.public_http import public_proxy

MAX_CHARS = 120_000


def _render(url):
    worker = app_paths.BUNDLE / 'scrapers' / 'read_article.py'
    with scraper_runtime.use() as (python, env), public_proxy(url) as proxy:
        with subprocess.Popen([python, '-I', str(worker)], env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              creationflags=app_paths.NO_WINDOW) as process:
            try:
                out, _ = process.communicate(json.dumps([url, proxy, MAX_CHARS]).encode(), timeout=35)
            except subprocess.TimeoutExpired:
                scraper_runtime.kill_tree(process)
                raise ValueError('The article took too long to render.') from None
            if process.returncode:
                raise ValueError('The page did not return readable article text.')
            return json.loads(out)


def read(url):
    if not http_url(url):
        raise ValueError('Give a public HTTP(S) article URL.')
    response = linkinfo._get(url, linkinfo.MAX_PAGE + 1)
    if not response or response[0] != 200:
        reason = f' (HTTP {response[0]})' if response else ''
        raise ValueError(f'The page could not be read{reason}.')
    _, raw, charset, mime = response
    if mime not in ('text/html', 'application/xhtml+xml', 'text/plain', 'text/markdown'):
        raise ValueError('This URL does not serve a text page.')
    try:
        page = raw.decode(charset or 'utf-8', 'replace')
    except LookupError:
        page = raw.decode('utf-8', 'replace')
    text = page.strip()
    title = ''
    if mime in ('text/html', 'application/xhtml+xml'):
        title = linkinfo.meta(page, 'og:title') or linkinfo.page_title(page)
        region = next((tag for tag in ('article', 'main') if re.search(fr'<{tag}\b', page, re.I)), None)
        text = linkinfo.text_of(page, MAX_CHARS + 1, region)
        if len(text) < 200 and '<script' in page.lower() and not (region == 'article' and text):
            return _render(url)
    if not text:
        raise ValueError('The page returned no readable text.')
    return {'title': title[:300], 'text': text[:MAX_CHARS], 'truncated': len(text) > MAX_CHARS or len(raw) > linkinfo.MAX_PAGE}
