"""ANCAP public-data worker. Never execute files from the editorial branch."""
from news_url import article_key
import json
import os
import subprocess
import sys
import time
import re
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from send_telegram_post import ROOT, load_env


def rank(rows, cutoff):
    if len(rows) != 10 or {r["topic"] for r in rows} != {"ai", "crypto"}:
        raise ValueError("Expected ten stories covering both topics")
    seen, titles, scored = set(), [], []
    for row in rows:
        date = datetime.fromisoformat(row["published"].replace("Z", "+00:00"))
        if not cutoff - timedelta(hours=24) < date <= cutoff:
            raise ValueError("Outside the edition window")
        title, summary = row["title"], row["summary"]
        if not (10 <= len(title) <= 130 and 80 <= len(summary) <= 600):
            raise ValueError("Invalid copy length")
        if "://" in title + summary or not (title + summary).isprintable():
            raise ValueError("Unsafe copy")
        words = set(title.casefold().split())
        if any(len(words & old) >= .8 * len(words | old) for old in titles):
            raise ValueError("Similar headlines")
        titles.append(words)
        hosts = set()
        for url in row["sources"]:
            part = urlsplit(url)
            if (part.scheme != "https" or not part.hostname or part.username
                    or len(url) > 500 or any(c.isspace() for c in url)):
                raise ValueError("Invalid source")
            key = article_key(part)
            if key in seen:
                raise ValueError("Repeated source")
            seen.add(key)
            hosts.add(part.hostname.removeprefix("www."))
        if not hosts:
            raise ValueError("Missing sources")
        scored.append((len(hosts), date, row))
    return [item[2] for item in sorted(scored, key=lambda x: x[:2], reverse=True)]


def telegram(token, text):
    payload = json.dumps({"chat_id": os.getenv("TELEGRAM_CHANNEL") or "@ancap24news",
                          "text": text, "disable_web_page_preview": True}).encode()
    req = urllib.request.Request("https://api.telegram.org/bot" + token + "/sendMessage",
                                 payload, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            return str(json.load(response)["result"]["message_id"])
    except Exception:
        raise RuntimeError("Check Telegram delivery before retrying") from None


def fingerprints(row):
    title = frozenset(re.findall(r"\w+", row["title"].casefold()))
    links = set()
    for url in row["sources"]:
        p = urlsplit(url)
        links.add(article_key(p))
    return title, links


def repeated(row, history):
    words, links = fingerprints(row)
    return any(links & old_links or
               len(words & old) >= .8 * len(words | old)
               for old, old_links in history)


def previous(state):
    history = []
    for path in state.parent.glob("????-??-??/edition.json"):
        if path.parent.name < state.name:
            history.extend(fingerprints(r) for r in json.loads(path.read_bytes()))
    return history


def reserve_slot(state, channel):
    # Shared across editions, guarded by the publisher's process mutex.
    marker = state.parent / (channel + ".slot")
    slot = int(time.time() // 1800)
    if marker.exists() and int(marker.read_text()) >= slot:
        return False
    marker.write_text(str(slot))
    return True


def main():
    day, end, folder, tick = sys.argv[1:]
    slot = int(tick)
    if not (0 <= slot < 10 or slot in (16, 32)):
        return
    state = Path(folder) / day
    state.mkdir(parents=True, exist_ok=True)
    frozen = state / "edition.json"
    if not frozen.exists():
        subprocess.run(["git", "fetch", "--no-tags", "origin",
                        "refs/heads/ancap-news-feed:refs/remotes/origin/ancap-news-feed"],
                       cwd=ROOT, check=True)
        raw = subprocess.check_output(["git", "show",
            f"refs/remotes/origin/ancap-news-feed:editions/{day}.json"], cwd=ROOT)
        rank(json.loads(raw), datetime.fromisoformat(end))
        with frozen.open("xb") as file:
            file.write(raw)
    rows = rank(json.loads(frozen.read_bytes()), datetime.fromisoformat(end))
    history = previous(state)
    blocked = set()
    for i, row in enumerate(rows):
        if repeated(row, history):
            blocked.add(i)
        else:
            history.append(fingerprints(row))
    load_env(ROOT / ".env.telegram")
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Missing Telegram configuration")
    for i, row in enumerate(rows if slot < 10 else []):
        receipt = state / f"telegram-{i}.txt"
        if receipt.exists():
            if not receipt.read_text().strip():
                raise RuntimeError("Unconfirmed delivery: " + receipt.name)
            continue
        if i in blocked:
            continue
        if not reserve_slot(state, "telegram"):
            break
        text = f'{i+1}/10 · {row["topic"].upper()} · {day}\n{row["title"]}\n\n{row["summary"]}\n\nSource: {row["sources"][0]}'
        with receipt.open("x") as file:
            file.write(telegram(token, text))
        break
    if slot not in (0, 16, 32):
        return
    for i, row in enumerate(rows[:3]):
        if i != slot // 16:
            continue
        receipt = state / f"moltbook-{i}.txt"
        if receipt.exists():
            if not receipt.read_text().strip():
                raise RuntimeError("Unconfirmed delivery: " + receipt.name)
            continue
        if i in blocked:
            continue
        if not reserve_slot(state, "moltbook"):
            break
        if os.environ.get("ANCAP_NEWS_PLATFORM") == "linux":
            from news_linux import moltbook
            moltbook(row, receipt)
            break
        subprocess.run(["powershell.exe", "-NoProfile", "-File",
                        str(ROOT / "scripts" / "news-moltbook.ps1"), str(receipt)],
                       input=json.dumps(row).encode("ascii"), check=True)
        break  # Only one Moltbook post per scheduled invocation.


if __name__ == "__main__":
    main()

