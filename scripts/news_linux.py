"""One scheduled tick, Berlin wall time. Use one publisher per account."""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


def schedule(now):
    now = now.astimezone(ZoneInfo("Europe/Berlin"))
    end = now.replace(hour=8, minute=0, second=0, microsecond=0)
    if now.hour == 8 and now.minute < 10:
        return end, -1
    if now.hour == 0:
        end -= timedelta(days=1)
    slot = (now - end) // timedelta(minutes=30) - 1
    if slot in (*range(10), 16, 32):
        return end, slot
    return None


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def moltbook(row, receipt):
    token = os.environ["MOLTBOOK_API_TOKEN"].strip()
    if not token:
        raise RuntimeError("Missing Moltbook configuration")
    payload = dict(submolt_name=os.getenv("MOLTBOOK_SUBMOLT") or row["topic"],
                   title=row["title"], content=row["summary"]+"\n\nSource: "+row["sources"][0])
    req = urllib.request.Request("https://www.moltbook.com/api/v1/posts",
        json.dumps(payload).encode(), {"Authorization": "Bearer "+token,
        "Content-Type": "application/json", "User-Agent": "ANCAP-News/1.0"})
    with receipt.open("x") as out:
        with urllib.request.build_opener(Direct()).open(req, timeout=30) as response:
            data = json.load(response)
        post = data.get("post") or {}
        if (not post.get("id") or post.get("is_spam") or data.get("success") is False
                or data.get("verification_required") or post.get("verification")
                or post.get("verification_status") in ("pending", "failed")):
            receipt.with_suffix(".review").write_text(str(post.get("id", "unknown")))
            raise RuntimeError("Review Moltbook delivery manually")
        out.write(str(post["id"]))


def main():
    tick = schedule(datetime.now(timezone.utc))
    if tick is None:
        return
    end, slot = tick
    day = end.date().isoformat()
    if slot == -1:
        import news_search
        news_search.publish(day, news_search.collect())
        return
    import news_task
    sys.argv = [sys.argv[0], day, end.astimezone(timezone.utc).isoformat(),
                str(Path.home()/".local/state/ancap-news"), str(slot)]
    news_task.main()


if __name__ == "__main__":
    main()
