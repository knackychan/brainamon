"""Signed-out, read-only rendering for pages that deliver their article through JavaScript."""
import json
import sys

from playwright.sync_api import sync_playwright


def read(url, proxy, limit):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chromium', chromium_sandbox=True,
            proxy={'server': proxy, 'bypass': '<-loopback>'},
            args=['--disable-quic', '--force-webrtc-ip-handling-policy=disable_non_proxied_udp'])
        context = browser.new_context(accept_downloads=False, service_workers='block')

        def route(req):
            r = req.request
            if (r.method in ('GET', 'HEAD') and r.url.startswith(('https://', 'http://')) and
                    r.resource_type in ('document', 'script', 'stylesheet', 'xhr', 'fetch')):
                req.continue_()
            else:
                req.abort()
        context.route('**/*', route)
        context.route_web_socket('**/*', lambda ws: ws.close())
        page = context.new_page()
        response = page.goto(url, wait_until='domcontentloaded', timeout=18_000)
        if not response or not response.ok:
            raise ValueError('Unreadable page')
        node = page.wait_for_function("""() => {
            const root = document.querySelector('article') || document.querySelector('main, [role=main]') || document.body;
            const paragraphs = Array.from(root.querySelectorAll('p, li')).filter(
                p => !p.closest('header, nav, footer, aside, form') && p.innerText.trim().length > 60);
            return paragraphs.length && root.innerText.length >= 200 ? root : false;
        }""", timeout=12_000)
        result = node.evaluate("""(el, max) => {
            const text = el.innerText.trim();
            return {title: document.title.slice(0, 300), text: text.slice(0, max), truncated: text.length > max};
        }""", limit)
        browser.close()
        return result


if __name__ == '__main__':
    print(json.dumps(read(*json.load(sys.stdin))))
