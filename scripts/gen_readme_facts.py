#!/usr/bin/env python3
"""Refresh the auto-maintained fact blocks in README.md."""

from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

USERNAME = os.environ.get("GITHUB_REPOSITORY_OWNER", "AkashPriyadarshii")
API = "https://api.github.com"
RSS_URL = "https://akashpriyadarshi.is-a.dev/rss.xml"
README = "README.md"

OSS_LIMIT = 6
WRITING_LIMIT = 5
OPEN_SOURCE_MARKER = "OPEN-SOURCE"
WRITING_MARKER = "WRITING"
RELEASE_PINS = (("AkashPriyadarshii/kharcha", "KHARCHA_VERSION"),)
# Curated profile showcase: only these merged external PRs appear in the README.
OPEN_SOURCE_ALLOWLIST = frozenset(
    {
        "atuinsh/atuin#5084",
        "modelcontextprotocol/rust-sdk#1793",
        "priyaranjan122002/kharcha-lens#1",
    }
)


def marker_bounds(readme: str, name: str) -> tuple[int, int]:
    start = f"<!-- AUTO:{name}:START -->"
    end = f"<!-- AUTO:{name}:END -->"
    if readme.count(start) != 1 or readme.count(end) != 1:
        raise ValueError(f"README must contain exactly one {start} and one {end}")
    start_idx = readme.index(start) + len(start)
    end_idx = readme.index(end)
    if end_idx < start_idx:
        raise ValueError(f"markers for {name} are out of order")
    return start_idx, end_idx


def replace_marker(readme: str, name: str, body: str, *, inline: bool = False) -> str:
    start_idx, end_idx = marker_bounds(readme, name)
    body = body.strip("\n")
    if body.count("<!-- AUTO:"):
        raise ValueError(f"generated body for {name} must not contain AUTO markers")
    if inline:
        return readme[:start_idx] + body + readme[end_idx:]
    return readme[:start_idx] + "\n" + body + "\n" + readme[end_idx:]


def md_text(value: str) -> str:
    return " ".join(value.split()).replace("[", r"\[").replace("]", r"\]")


def select_open_source_prs(
    payload: dict,
    author: str,
    limit: int,
    allowlist: frozenset[str] | None = OPEN_SOURCE_ALLOWLIST,
) -> list[dict]:
    prs = []
    for item in payload.get("items", []):
        if "pull_request" not in item or not item.get("closed_at"):
            continue
        user = (item.get("user") or {}).get("login", "")
        if user.lower() != author.lower():
            continue
        repo_url = item.get("repository_url", "").rstrip("/")
        repo = "/".join(repo_url.split("/")[-2:])
        if allowlist is not None and f"{repo}#{item.get('number')}" not in allowlist:
            continue
        prs.append(
            {
                "repo": repo,
                "number": item.get("number"),
                "title": item.get("title", ""),
                "url": item.get("html_url", ""),
                "merged": item["closed_at"],
            }
        )
    prs.sort(key=lambda pr: pr["merged"], reverse=True)
    return prs[:limit]


def render_open_source(prs: list[dict]) -> str:
    lines = []
    for pr in prs:
        merged = dt.date.fromisoformat(pr["merged"][:10])
        lines.append(
            f"* [**{pr['repo']}#{pr['number']}**]({pr['url']}) "
            f"(merged {merged:%b} {merged.year}) — {md_text(pr['title'])}"
        )
    return "\n".join(lines)


def render_writing(posts: list[dict]) -> str:
    return "\n".join(f"* [{md_text(post['title'])}]({post['url']})" for post in posts)


def parse_rss(xml_bytes: bytes, limit: int) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    posts = []
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        url = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        if not title or not url:
            continue
        try:
            published = email.utils.parsedate_to_datetime(pub)
        except (TypeError, ValueError):
            published = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        posts.append({"title": title, "url": url, "published": published})
    posts.sort(key=lambda post: post["published"], reverse=True)
    return posts[:limit]


def fetch_json(url: str, token: str = "") -> dict:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "readme-facts"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_search_prs(token: str, author: str, limit: int, pages: int = 3) -> list[dict]:
    query = urllib.parse.quote(f"is:pr is:merged author:{author} -user:{author}")
    items: list[dict] = []
    total = 0
    for page in range(1, pages + 1):
        payload = fetch_json(
            f"{API}/search/issues?q={query}&sort=updated&order=desc&per_page=100&page={page}",
            token,
        )
        total = payload.get("total_count", 0)
        batch = payload.get("items", [])
        items.extend(batch)
        if not batch or len(items) >= total:
            break
    prs = select_open_source_prs({"items": items}, author, limit)
    if not prs:
        raise RuntimeError("no merged external PRs found")
    return prs


def fetch_rss(url: str, limit: int, attempts: int = 2) -> list[dict]:
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "readme-facts"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                posts = parse_rss(resp.read(), limit)
            if not posts:
                raise ValueError(f"RSS feed {url} has no items")
            return posts
        except Exception as exc:  # noqa: BLE001 - retry once on any fetch/parse error
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(2)
    raise RuntimeError(f"failed to fetch RSS {url}: {last_error}")


def fetch_latest_release(repo: str, token: str = "") -> str:
    payload = fetch_json(f"{API}/repos/{repo}/releases/latest", token)
    tag = (payload.get("tag_name") or "").strip()
    if not tag:
        raise RuntimeError(f"no latest release tag for {repo}")
    return tag


def build_readme(readme: str, token: str = "") -> str:
    author = USERNAME
    prs = fetch_search_prs(token, author, OSS_LIMIT)
    posts = fetch_rss(RSS_URL, WRITING_LIMIT)
    releases = {repo: fetch_latest_release(repo, token) for repo, _ in RELEASE_PINS}

    updated = replace_marker(readme, OPEN_SOURCE_MARKER, render_open_source(prs))
    updated = replace_marker(updated, WRITING_MARKER, render_writing(posts))
    for repo, marker in RELEASE_PINS:
        updated = replace_marker(updated, marker, f"`{releases[repo]}`", inline=True)
    return updated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 if README facts are stale instead of writing",
    )
    parser.add_argument("--readme", default=README)
    args = parser.parse_args(argv)

    token = os.environ.get("GITHUB_TOKEN", "")
    with open(args.readme, encoding="utf-8", newline="") as f:
        original = f.read()
    updated = build_readme(original, token)
    if updated == original:
        print("README facts are up to date")
        return 0
    if args.check:
        print(
            "README facts are stale; run python3 scripts/gen_readme_facts.py",
            file=sys.stderr,
        )
        return 1
    with open(args.readme, "w", encoding="utf-8", newline="\n") as f:
        f.write(updated)
    print("README facts updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
