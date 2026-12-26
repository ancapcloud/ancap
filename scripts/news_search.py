"""Collect public links via the local SearXNG instance, without sending credentials."""
from news_url import article_key
import json
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
FEED = "ancap-news-feed"
SEARCH = "http://127.0.0.1:9080/search?"
QUERIES = {
    "ai": ["artificial intelligence", "AI models research", "AI chips industry", "AI regulation"],
    "crypto": ["cryptocurrency", "bitcoin ethereum", "stablecoin regulation", "blockchain industry"],
}


def collect():
    opener = build_opener(ProxyHandler({}))
    seen = set()
    rows = []
    for topic, queries in QUERIES.items():
        for query in queries:
            params = urlencode(dict(q=query, categories="news", format="json",
                                    language="en", time_range="day"))
            try:
                with opener.open(SEARCH + params, timeout=25) as response:
                    results = json.loads(response.read(4000000))["results"]
            except (OSError, ValueError, KeyError, TypeError):
                continue
            for hit in results[:30]:
                try:
                    url = hit["url"]
                    part = urlsplit(url)
                    key = article_key(part)
                    if (part.scheme != "https" or not part.hostname or part.username
                            or len(url) > 500 or key in seen or not url.isprintable()):
                        continue
                    title = " ".join(hit["title"].split())[:180]
                    if not title:
                        continue
                    rows.append(dict(topic=topic, title=title, url=url))
                    seen.add(key)
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue
    if len(rows) < 10 or len({r["topic"] for r in rows}) < 2:
        raise RuntimeError("Insufficient SearXNG results; check local port 9080 and news engines")
    return rows


def publish(day, rows):
    # Isolated temporary checkout, never stage local credentials or user edits.
    name = date.fromisoformat(day).isoformat() + ".json"
    remote = subprocess.check_output(["git", "remote", "get-url", "origin"], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory() as tmp:
        def git(*args):
            subprocess.run(["git", *args], cwd=tmp, check=True, timeout=100)
        git("clone", "--depth=1", "--single-branch", "--branch", FEED, "--no-checkout", remote, ".")
        git("read-tree", "HEAD")
        path = Path(tmp, "candidates", name)
        path.parent.mkdir()
        rel = "candidates/" + name
        if subprocess.run(["git", "cat-file", "-e", "HEAD:" + rel],
                          cwd=tmp, stderr=subprocess.DEVNULL).returncode == 0:
            return
        path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        git("add", "-f", "--", rel)
        git("-c", "user.name=ANCAP News", "-c", "user.email=news@ancap.cloud",
            "commit", "-m", "news: SearXNG candidates " + day)
        git("push", "origin", "HEAD:refs/heads/" + FEED)


if __name__ == "__main__":
    publish(sys.argv[1], collect())
