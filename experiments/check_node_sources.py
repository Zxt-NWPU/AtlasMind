"""Check the shipped reading index. Never use web search results or user records."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import httpx

from atlas import catalog, node_library


def inventory():
    urls = {entry[3] for entry in node_library.MANUALS}
    for guide in catalog.GUIDES:
        state = catalog.starter(guide)
        rows = node_library.view(state)
        if set(rows) != set(state["route"]):
            raise ValueError(guide["id"])
        print(guide["id"], len(rows))
        urls.update(r["url"] for links in rows.values() for r in links)
    return sorted(urls)


def fetch(url):
    try:
        with httpx.stream(
            "GET",
            url,
            follow_redirects=True,
            trust_env=False,
            timeout=12,
            headers={"User-Agent": "AtlasMind-reading-check/1.0"},
        ) as response:
            if response.url.host != urlsplit(url).hostname:
                return f"redirect {response.url.host}"
            if response.status_code == 200 and next(response.iter_bytes(512), None):
                return "ok"
            return str(response.status_code)
    except httpx.HTTPError as exc:
        return type(exc).__name__


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--online", action="store_true")
    args = parser.parse_args()
    entries = inventory()
    print("unique urls", len(entries))
    if args.online:
        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(fetch, entries))
        for url, status in zip(entries, outcomes, strict=True):
            print(status, url)
        print(
            "200 with non-empty body and matching host",
            outcomes.count("ok"),
            "/",
            len(entries),
        )
        raise SystemExit(int(any(s != "ok" for s in outcomes)))
