#!/usr/bin/env python3
"""Check that every external link in README.md resolves."""

from __future__ import annotations

import concurrent.futures
import re
import urllib.error
import urllib.parse
import urllib.request

README = "README.md"
URL_RE = re.compile(r"https?://[^\s\)\"'<>]+")
SKIP_HOSTS = {"img.shields.io", "komarev.com"}
# Hosts that block bot user agents or require login; non-200 is not a dead link.
BOT_BLOCKED_HOSTS = {
    "buymeacoffee.com",
    "www.linkedin.com",
    "linkedin.com",
    "x.com",
    "www.threads.net",
    "www.instagram.com",
}
USER_AGENT = "Mozilla/5.0 (profile-link-check)"


def extract_urls(markdown: str) -> list[str]:
    urls = []
    for raw in URL_RE.findall(markdown):
        url = raw.rstrip(".,;:")
        host = urllib.parse.urlparse(url).hostname or ""
        if host in SKIP_HOSTS or url in urls:
            continue
        urls.append(url)
    return sorted(urls)


def check_url(url: str, timeout: float = 20.0) -> tuple[str, int | str]:
    headers = {"User-Agent": USER_AGENT}
    status: int | str = "error"
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return url, resp.status
        except urllib.error.HTTPError as exc:
            status = exc.code
            if method == "HEAD" and exc.code in (403, 405, 429):
                continue
            return url, exc.code
        except Exception as exc:  # noqa: BLE001 - report the error class instead of crashing
            return url, type(exc).__name__
    return url, status


def is_failure(url: str, status: int | str) -> bool:
    if isinstance(status, int) and 200 <= status < 400:
        return False
    host = urllib.parse.urlparse(url).hostname or ""
    return host not in BOT_BLOCKED_HOSTS


def main() -> int:
    with open(README, encoding="utf-8") as f:
        urls = extract_urls(f.read())
    failures = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for url, status in pool.map(check_url, urls):
            print(f"{status}\t{url}")
            if is_failure(url, status):
                failures.append((url, status))
    if failures:
        print(f"{len(failures)} dead link(s):", flush=True)
        for url, status in failures:
            print(f"  {status}\t{url}")
        return 1
    print(f"all {len(urls)} links ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
