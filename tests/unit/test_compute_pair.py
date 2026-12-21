"""Persistent queue checks without Docker, SSH or credentials."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services.compute_catalog import evaluate
from scripts import compute_pair as pair


def test_pilot_recovery_and_cleanup(tmp_path, monkeypatch):
    db = pair.database(tmp_path)
    for invalid in ("", " " * 3, "x" * 2001):
        with pytest.raises(ValueError):
            pair.submit(db, invalid)
    key = pair.submit(db, "a b a")
    db.close()
    db = pair.database(tmp_path)
    machine = {"online": True, "metrics": {"cpu_percent": 25}}

    def lookup():
        return db.execute(
            "SELECT payload,result FROM jobs WHERE id=?", (key,)
        ).fetchone()

    def execute(text, kind, *, server):
        assert server == (kind == "stats")
        return evaluate(kind, text)

    monkeypatch.setattr(pair.compute_agent, "isolated_count", execute)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pair.process(db, pool, machine, {"online": False})
        assert lookup() == ("a b a", None)
        pair.process(db, pool, machine, machine)
        payload, raw = lookup()
        assert payload is None and json.loads(raw)["status"] == "verified"
        key = pair.submit(db, "incorrect answer")
        monkeypatch.setattr(pair.compute_agent, "isolated_count", lambda *a, **kw: {})
        pair.process(db, pool, machine, machine)
        assert json.loads(lookup()[1])["status"] == "mismatch"
        key = pair.submit(db, "expire")
        with db:
            db.execute("UPDATE jobs SET created=created-901 WHERE id=?", (key,))
        pair.process(db, pool, machine, machine)
        assert lookup()[0] is None and json.loads(lookup()[1])["status"] == "expired"
    db.close()
