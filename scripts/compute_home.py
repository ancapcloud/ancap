"""Standalone ANCAP CPU agent. No SSH, no public listener, no model keys."""

import json
import os
import socket
import subprocess
import time
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from pathlib import Path
from threading import Thread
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


class InferenceClient(HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect("/opt/ancap-compute-home/socket/llama.sock")


def local(path, body=None):
    client = InferenceClient("localhost", timeout=42 if body else 2)
    try:
        client.request(
            "POST" if body else "GET",
            path,
            json.dumps(body).encode() if body else None,
            {"Content-Type": "application/json"},
        )
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("Inference unavailable")
        return json.loads(response.read(100000))
    finally:
        client.close()


def healthy():
    try:
        return local("/health").get("status") == "ok"
    except (OSError, ValueError, HTTPException):
        return False


def serve_model(node, token):
    while True:
        try:
            job = post(node, token, "provider/claim")
            if job:
                prompt = job["prompt"]
                if not isinstance(prompt, str) or not 1 <= len(prompt) <= 2000:
                    raise ValueError("Invalid input")
                data = local(
                    "/v1/chat/completions",
                    {
                        "model": "qwen2.5:1.5b",
                        "temperature": 0,
                        "max_tokens": 240,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                choice = data["choices"][0]
                text = choice["message"]["content"].strip()
                if (
                    choice["finish_reason"] == "stop"
                    and text
                    and len(text) <= 12000
                    and chr(0) not in text
                ):
                    post(
                        node, token, "provider/" + str(UUID(job["id"])), {"text": text}
                    )
        except (
            OSError,
            ValueError,
            KeyError,
            IndexError,
            AttributeError,
            TypeError,
            HTTPException,
        ) as exc:
            print("Inference retry", type(exc).__name__, flush=True)
        time.sleep(3)


def run():
    token = (Path(os.environ["CREDENTIALS_DIRECTORY"]) / "token").read_text().strip()
    node = UUID(os.environ["ANCAP_NODE_ID"])
    worker = Thread(target=serve_model, args=(node, token), daemon=True)
    worker.start()
    while True:
        try:
            post(
                node,
                token,
                "heartbeat",
                {
                    **metrics(local=True),
                    "catalog_v2": True,
                    "ai_trial": False,
                    "qwen_cpu": worker.is_alive() and healthy(),
                },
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
