#!/usr/bin/env python3
from __future__ import annotations

import argparse
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

COOKIE_STATE = Path.home() / '.x-content-skill' / 'cookies' / 'default.json'
LOGIN_URL = 'https://x.com/i/flow/login'
HOME_URL = 'https://x.com/home'


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Login to X and save cookie state.')
    parser.add_argument('--headless', action='store_true', help='Use headless mode (not recommended for first login)')
    parser.add_argument('--timeout', type=int, default=240, help='Login timeout in seconds')
    return parser.parse_args()


def is_x_logged_in_url(url: str) -> bool:
    if not url:
        return False
    host = (urlparse(url).hostname or '').lower()
    if host != 'x.com' and not host.endswith('.x.com'):
        return False
    return '/i/flow/login' not in url and '/login' not in url


def has_logged_in_dom(page) -> bool:
    selectors = [
        'a[data-testid="AppTabBar_Home_Link"]',
        'a[href="/home"][aria-label]',
        'a[data-testid="SideNav_NewTweet_Button"]',
        'div[data-testid="primaryColumn"]',
        'a[href="/compose/post"]',
    ]
    for sel in selectors:
        try:
            if page.locator(sel).first.is_visible(timeout=500):
                return True
        except Exception:
            continue
    return False


def main() -> None:
    args = parse_args()
    COOKIE_STATE.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=args.headless, args=['--disable-blink-features=AutomationControlled'])
        context = browser.new_context(viewport={'width': 1440, 'height': 960})
        page = context.new_page()

        page.goto(LOGIN_URL, wait_until='domcontentloaded')
        print(f'[x-prompt] Opened login page: {LOGIN_URL}')
        print(f'[x-prompt] Please finish login in browser within {args.timeout}s...')

        deadline = time.time() + args.timeout
        while time.time() < deadline:
            page.wait_for_timeout(1500)
            url = page.url
            if is_x_logged_in_url(url) or has_logged_in_dom(page):
                page.goto(HOME_URL, wait_until='domcontentloaded')
                page.wait_for_timeout(1500)
                context.storage_state(path=str(COOKIE_STATE))
                print(f'[x-prompt] Login success. Cookie saved: {COOKIE_STATE}')
                browser.close()
                return

        browser.close()
        raise SystemExit('[x-prompt] Login timeout. Please retry.')


if __name__ == '__main__':
    main()
