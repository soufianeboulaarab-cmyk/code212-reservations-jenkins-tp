"""Capture the rendered Jenkins/SonarQube pages for the lab report."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

from client import JENKINS_URL, PROOFS, RUNTIME, SONAR_URL, lab_password


def jenkins_page(page, url):
    page.goto(JENKINS_URL + url, wait_until='domcontentloaded')
    if '/login' in page.url:
        page.locator('input[name=j_username]').fill('tp')
        page.locator('input[name=j_password]').fill(lab_password())
        page.locator('button[type=submit]').click()
        page.wait_for_url(lambda address: '/login' not in address)
        page.goto(JENKINS_URL + url, wait_until='domcontentloaded')


def sonar_page(page, url):
    login = page.request.post(SONAR_URL + 'api/authentication/login', form={
        'login': 'admin', 'password': (RUNTIME / 'sonar-admin.txt').read_text(),
    })
    if not login.ok:
        raise RuntimeError(f'SonarQube sign-in returned HTTP {login.status}')
    page.goto(SONAR_URL + url, wait_until='domcontentloaded')


def capture(page, name, path, needle=None, sonar=False):
    (sonar_page if sonar else jenkins_page)(page, path)
    page.wait_for_timeout(1900)
    if '/sessions/new' in page.url or '/login?' in page.url:
        raise RuntimeError(f'Authentication required for {page.url}')
    page.evaluate('document.fonts.ready')
    if needle:
        position = page.evaluate('''needle => {
            const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
            while (walk.nextNode()) {
                const node = walk.currentNode;
                const index = node.textContent.indexOf(needle);
                if (index < 0) continue;
                const range = document.createRange();
                range.setStart(node, index);
                range.setEnd(node, index + needle.length);
                const rect = range.getBoundingClientRect();
                if (rect.height) return rect.top + window.scrollY;
            }
            return null;
        }''', needle)
        if position is None:
            raise RuntimeError(f'{needle!r} missing on {page.url}')
        page.evaluate('y => window.scrollTo(0, Math.max(0, y - 410))', position)
        page.wait_for_timeout(300)
    path = PROOFS / f'{name}.png'
    page.screenshot(path=str(path), animations='disabled')
    print(f'{path.name}  {page.url}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('url', help='path, or @label to use the build URL from proof JSON')
    parser.add_argument('--subpath', default='')
    parser.add_argument('--find')
    parser.add_argument('--sonar', action='store_true')
    args = parser.parse_args()
    path = args.url
    if path.startswith('@'):
        data = json.loads((PROOFS / (path[1:] + '.json')).read_text(encoding='utf-8'))
        path = data['url'].removeprefix(JENKINS_URL)
    PROOFS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as browser:
        chrome = Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
        context = browser.chromium.launch(executable_path=str(chrome), headless=True)
        page = context.new_page(viewport={'width': 1440, 'height': 930}, locale='en-US')
        capture(page, args.name, path + args.subpath, args.find, args.sonar)
        context.close()


if __name__ == '__main__':
    main()
