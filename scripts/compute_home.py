"""Standalone ANCAP CPU agent. No SSH, no public listener, no model keys."""

import json
import os
import subprocess
import time
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from uuid import UUID

from compute_server_cpu import execute, metrics
from compute_tasks import COUNT_PROGRAM


def post(node, token, endpoint, payload=None):
    client = HTTPSConnection("ancap.cloud", timeout=12)
    try:
        client.request(
            "POST",
            f"/v1/compute/nodes/{node}/{endpoint}",
            None if payload is None else json.dumps(payload).encode(),
            {"Content-Type": "application/json", "X-Node-Token": token},
        )
        response = client.getresponse()
        if response.status in (401, 403):
            raise SystemExit(77)
        if response.status not in (200, 204):
            raise ValueError("Request rejected")
        data = response.read(260000)
        return json.loads(data) if data else None
    finally:
        client.close()


def run():
    token = (Path(os.environ["CREDENTIALS_DIRECTORY"]) / "token").read_text().strip()
    node = UUID(os.environ["ANCAP_NODE_ID"])
    while True:
        try:
            post(
                node,
                token,
                "heartbeat",
                {**metrics(local=True), "catalog_v2": True, "ai_trial": False},
            )
            job = post(node, token, "work")
            if job:
                kind, text = job["kind"], job["text"]
                if (
                    kind not in ("benchmark", "stats")
                    or not isinstance(text, str)
                    or len(text) > 40000
                ):
                    raise ValueError("Invalid job")
                counts = execute(
                    COUNT_PROGRAM, json.dumps([kind, text]).encode(), local=True
                )
                post(
                    node,
                    token,
                    "work/" + str(UUID(job["id"])),
                    {"lease_id": str(UUID(job["lease_id"])), "counts": counts},
                )
        except (
            HTTPException,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            subprocess.SubprocessError,
        ) as exc:
            print("CPU worker retry", type(exc).__name__, flush=True)
        time.sleep(20)


if __name__ == "__main__":
    run()
