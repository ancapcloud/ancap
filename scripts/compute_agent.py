"""Outbound-only pilot agent. Run with python -m scripts.compute_agent."""

import json
import os
import subprocess
import time
from urllib.parse import urlsplit
from uuid import UUID

import httpx

from app.services.compute_pilot import SAMPLE, word_counts


def metrics():
    import psutil

    memory = psutil.virtual_memory()
    data = {
        "cpu_percent": psutil.cpu_percent(interval=0.25),
        "cpu_count": psutil.cpu_count() or 1,
        "ram_total_mb": memory.total // 1048576,
        "ram_used_mb": (memory.total - memory.available) // 1048576,
    }
    try:
        values = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            timeout=3,
            text=True,
            stderr=subprocess.DEVNULL,
        ).splitlines()
        if values:
            data.update(
                gpu_count=len(values), gpu_percent=sum(map(int, values)) / len(values)
            )
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return data


COUNT_PROGRAM = """import json,sys
from collections import Counter
text=json.load(sys.stdin)
print(json.dumps(Counter(text.lower().replace('.','').split())))
"""


def isolated_count(text):
    if not isinstance(text, str) or len(text) > 40000:
        raise ValueError("Invalid input size")
    output = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "-i",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--pids-limit=16",
            "--memory=128m",
            "--cpus=1",
            "python:3.12-slim",
            "python",
            "-I",
            "-S",
            "-B",
            "-c",
            COUNT_PROGRAM,
        ],
        input=json.dumps(text).encode(),
        stdout=subprocess.PIPE,
        timeout=15,
        check=True,
    )
    return json.loads(output.stdout)


def tick(client):
    client.post("heartbeat", json=metrics()).raise_for_status()
    if os.environ.get("ANCAP_ISOLATED") == "1":
        work = client.post("work").raise_for_status().json()
        if work:
            if work["kind"] not in ("benchmark", "count"):
                raise ValueError("Unsupported operation")
            counts = isolated_count(work["text"])
            client.post(
                "work/" + str(UUID(work["id"])),
                json={"lease_id": work["lease_id"], "counts": counts},
            ).raise_for_status()
            return
    job = client.post("claim").raise_for_status().json()
    if job is not None:
        if job["text"] != SAMPLE:
            raise ValueError("Unsupported compute task")
        client.post(
            "jobs/" + str(UUID(job["id"])),
            json={"lease_id": job["lease_id"], "counts": word_counts(job["text"])},
        ).raise_for_status()


def main():
    url = os.environ["ANCAP_API"].rstrip("/")
    addr = urlsplit(url)
    if (
        not addr.hostname
        or addr.username
        or addr.password
        or addr.query
        or addr.fragment
        or not (
            addr.scheme == "https"
            or (addr.scheme == "http" and addr.hostname in ("127.0.0.1", "::1"))
        )
    ):
        raise ValueError("Use HTTPS or loopback")
    node = UUID(os.environ["ANCAP_NODE_ID"])
    with httpx.Client(
        base_url=f"{url}/v1/compute/nodes/{node}/",
        headers={"X-Node-Token": os.environ["ANCAP_NODE_TOKEN"]},
        trust_env=False,
        timeout=10,
    ) as client:
        while True:
            try:
                tick(client)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (401, 403):
                    raise SystemExit("Node credential rejected") from None
                print("Compute API status", exc.response.status_code)
            except httpx.RequestError:
                print("Compute API unavailable")
            except (OSError, subprocess.SubprocessError):
                print("Isolated worker unavailable. No host fallback.")
            time.sleep(20)


if __name__ == "__main__":
    main()
