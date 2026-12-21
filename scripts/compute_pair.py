"""Persistent noncommercial two-host pilot. Accepts explicit public text only."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from scripts import compute_agent, compute_server_cpu


def worker(server, probe):
    try:
        metrics = compute_server_cpu.metrics() if server else compute_agent.metrics()
        row = {"online": True, "metrics": metrics}
        if probe and metrics["cpu_percent"] < 85:
            kind = "relu_0" if server else "relu_1"
            row["result"] = compute_agent.isolated_count("3 2 1", kind, server=server)[
                "value"
            ]
        return row
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        return {"online": False, "error": type(exc).__name__}


def database(folder):
    db = sqlite3.connect(folder / "pilot.sqlite", timeout=10)
    db.execute("PRAGMA secure_delete=ON")
    db.execute(
        "CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, created REAL NOT NULL, payload TEXT, result TEXT)"
    )
    return db


def submit(db, text):
    if not text.strip() or len(text) > 2000 or "\x00" in text:
        raise ValueError("Expected 1 to 2000 public characters")
    key = str(uuid4())
    with db:
        db.execute(
            "INSERT INTO jobs(id,created,payload) VALUES(?,?,?)",
            (key, time.time(), text),
        )
    return key


def process(db, pool, local, server):
    from app.services.compute_catalog import evaluate

    now = time.time()
    with db:
        db.execute("DELETE FROM jobs WHERE created<?", (now - 86400,))
        db.execute(
            "UPDATE jobs SET payload=NULL,result=? WHERE payload IS NOT NULL AND created<?",
            (json.dumps({"status": "expired"}), now - 900),
        )
    row = db.execute(
        "SELECT id,payload FROM jobs WHERE payload IS NOT NULL ORDER BY created LIMIT 1"
    ).fetchone()
    if not row or not all(
        n.get("online") and n["metrics"]["cpu_percent"] < 85 for n in (local, server)
    ):
        return
    key, text = row
    if (
        not isinstance(text, str)
        or not text.strip()
        or len(text) > 2000
        or "\x00" in text
    ):
        result = {"status": "invalid"}
    else:
        futures = {
            op: pool.submit(
                compute_agent.isolated_count, text, op, server=op == "stats"
            )
            for op in ("stats", "lengths")
        }
        try:
            values = {op: job.result() for op, job in futures.items()}
            if all(values[k] == evaluate(k, text) for k in values):
                result = {"status": "verified", **values}
            else:
                result = {"status": "mismatch"}
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            return
    with db:
        db.execute(
            "UPDATE jobs SET payload=NULL,result=? WHERE id=? AND payload IS NOT NULL",
            (json.dumps(result), key),
        )


def main():
    os.environ.update(
        ANCAP_SERVER_CPU="0", ANCAP_AI_TRIAL="1", ANCAP_ISOLATED="1", ANCAP_QWEN="0"
    )
    folder = Path(os.environ["LOCALAPPDATA"]) / "ANCAP" / "Compute"
    folder.mkdir(parents=True, exist_ok=True)
    parser = argparse.ArgumentParser()
    args = parser.add_mutually_exclusive_group()
    args.add_argument(
        "--submit-public",
        action="store_true",
        help="Send public stdin to both hosts for statistics",
    )
    args.add_argument("--result", metavar="ID")
    options = parser.parse_args()
    db = database(folder)
    if options.submit_public:
        print(submit(db, sys.stdin.read(2001)))
        return
    if options.result:
        row = db.execute(
            "SELECT result FROM jobs WHERE id=?", (options.result,)
        ).fetchone()
        print((row[0] or "queued") if row else "unknown")
        return
    state = folder / "pair.json"
    previous = None
    due = 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        while True:
            stamp = datetime.now(UTC).isoformat()
            probe = not previous or time.monotonic() >= due
            local, server = pool.map(
                lambda remote, probe=probe: worker(remote, probe), [False, True]
            )
            if probe:
                passed = local.get("result") == 5 and server.get("result") == 13
                previous = {
                    "at": stamp,
                    "verified": passed,
                    "result": 18 if passed else None,
                }
                due = time.monotonic() + (3600 if passed else 300)
            data = {
                "at": stamp,
                "local": local,
                "server": server,
                "trial": previous,
                "paid": False,
            }
            temp = state.with_suffix(".tmp")
            temp.write_text(json.dumps(data), encoding="utf8")
            temp.replace(state)
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                process(db, pool, local, server)
                time.sleep(10)


if __name__ == "__main__":
    main()
