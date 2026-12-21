"""Outbound-only pilot agent. Run with python -m scripts.compute_agent."""

import json
import os
import subprocess
import time
from urllib.parse import urlsplit
from uuid import UUID

import httpx

from app.services.compute_pilot import SAMPLE, word_counts

MODELS = {"qwen": "qwen2.5:3b", "coder": "qwen2.5-coder:7b-instruct"}


def local_model():
    return httpx.Client(
        base_url="http://127.0.0.1:11434/api/", trust_env=False, timeout=85
    )


def infer(text, device, operation="qwen"):
    model = MODELS[operation]
    if (
        os.getenv("ANCAP_QWEN") != "1"
        or device not in ("cpu", "gpu")
        or not 1 <= len(text) <= 2000
    ):
        raise ValueError("Invalid local assignment")
    with local_model() as client:
        data = (
            client.post(
                "generate",
                json={
                    "model": model,
                    "stream": False,
                    "system": "Summarize the supplied text in one short sentence in its original language.",
                    "prompt": text,
                    "options": {
                        "num_ctx": 4096,
                        "num_predict": 128,
                        "temperature": 0,
                        "num_gpu": 0 if device == "cpu" else 99,
                    },
                },
            )
            .raise_for_status()
            .json()
        )
        models = client.get("ps").raise_for_status().json()["models"]
        if not any(
            m["name"] == model and (m["size_vram"] > 0) == (device == "gpu")
            for m in models
        ):
            raise ValueError("Requested device unavailable")
        if data.get("done_reason") != "stop" or not data["response"].strip():
            raise ValueError("Incomplete inference")
        return data["response"].strip()


def metrics():
    if os.getenv("ANCAP_SERVER_CPU") == "1":
        from scripts.compute_server_cpu import metrics as server_metrics

        if os.getenv("ANCAP_ISOLATED") != "1":
            raise ValueError("Server requires isolation")
        return {
            **server_metrics(),
            "catalog_v2": True,
            "ai_trial": os.getenv("ANCAP_AI_TRIAL") == "1",
        }
    import psutil

    memory = psutil.virtual_memory()
    data = {
        "catalog_v2": os.environ.get("ANCAP_ISOLATED") == "1",
        "ai_trial": os.environ.get("ANCAP_ISOLATED") == "1"
        and os.environ.get("ANCAP_AI_TRIAL") == "1",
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
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).splitlines()
        if values:
            data.update(
                gpu_count=len(values), gpu_percent=sum(map(int, values)) / len(values)
            )
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    if os.getenv("ANCAP_QWEN") == "1" and data["catalog_v2"]:
        try:
            with local_model() as client:
                installed = {
                    m["name"]
                    for m in client.get("tags", timeout=3)
                    .raise_for_status()
                    .json()["models"]
                }
                data.update({op: model in installed for op, model in MODELS.items()})
        except (httpx.HTTPError, ValueError, KeyError):
            data["qwen"] = False
    return data


COUNT_PROGRAM = """import json,sys
from collections import Counter
kind,text=json.load(sys.stdin)
if kind=="stats":
    result=dict(words=len(text.split()),characters=len(text),lines=len(text.splitlines()),unique=len(set(text.lower().split())))
elif kind=="lengths":
    result=Counter(str(min(32,len(w))) for w in text.split())
elif kind in ("relu_0","relu_1"):
    x,y,z=map(int,text.split())
    score=2*max(0,x+2*y-z)+max(0,-x+y+2*z) if kind=="relu_0" else max(0,2*x-y+z)+3*max(0,y-3*z)
    result={"value":score}
else:
    result=Counter(text.lower().replace('.','').split())
print(json.dumps(result))
"""


def isolated_count(text, kind="count", *, server=False):
    if kind not in ("benchmark", "count", "stats", "lengths", "relu_0", "relu_1"):
        raise ValueError("Unsupported operation")
    if kind.startswith("relu_") and (
        os.environ.get("ANCAP_AI_TRIAL") != "1" or text != "3 2 1"
    ):
        raise ValueError("Trial not enabled or invalid vector")
    if not isinstance(text, str) or len(text) > 40000:
        raise ValueError("Invalid input size")
    if server:
        from scripts.compute_server_cpu import execute

        return execute(COUNT_PROGRAM, json.dumps([kind, text]).encode())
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
        input=json.dumps([kind, text]).encode(),
        stdout=subprocess.PIPE,
        timeout=15,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return json.loads(output.stdout)


def submit_result(client, work, result):
    path = "work/" + str(UUID(work["id"]))
    payload = {"lease_id": work["lease_id"], **result}
    for attempt in range(3):
        try:
            client.post(path, json=payload).raise_for_status()
            return
        except httpx.HTTPStatusError as exc:
            if attempt == 2 or exc.response.status_code < 500:
                raise
        except httpx.RequestError:
            if attempt == 2:
                raise
        time.sleep(2**attempt)


def tick(client):
    client.post("heartbeat", json=metrics()).raise_for_status()
    if os.environ.get("ANCAP_ISOLATED") == "1":
        work = client.post("work").raise_for_status().json()
        if work:
            if work["kind"] in MODELS:
                if os.getenv("ANCAP_SERVER_CPU") == "1":
                    raise ValueError("CPU relay does not provide LLM inference")
                result = {
                    "answer": infer(work["text"], work["device"], work["kind"]),
                    "device": work["device"],
                }
            else:
                result = {
                    "counts": isolated_count(
                        work["text"],
                        work["kind"],
                        server=os.getenv("ANCAP_SERVER_CPU") == "1",
                    )
                }
            submit_result(client, work, result)
            return
    job = client.post("claim").raise_for_status().json()
    if job is not None:
        if job["text"] != SAMPLE:
            raise ValueError("Unsupported compute task")
        client.post(
            "jobs/" + str(UUID(job["id"])),
            json={
                "lease_id": job["lease_id"],
                "counts": isolated_count(job["text"], server=True)
                if os.getenv("ANCAP_SERVER_CPU") == "1"
                else word_counts(job["text"]),
            },
        ).raise_for_status()


def provider_tick(client):
    job = client.post("provider/claim").raise_for_status().json()
    if not job:
        return
    key = str(UUID(job["id"]))
    prompt = job["prompt"]
    if not isinstance(prompt, str) or not 1 <= len(prompt) <= 2000:
        raise ValueError("Invalid provider prompt")
    with local_model() as ollama:
        data = (
            ollama.post(
                "generate",
                timeout=45,
                json={
                    "model": MODELS["qwen"],
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "num_ctx": 4096,
                        "num_predict": 512,
                        "temperature": 0,
                        "num_gpu": 99,
                    },
                },
            )
            .raise_for_status()
            .json()
        )
        if data.get("done_reason") != "stop" or not isinstance(
            data.get("response"), str
        ):
            return
        text = data["response"].strip()
        if text and len(text) <= 12000 and chr(0) not in text:
            client.post("provider/" + key, json={"text": text}).raise_for_status()


def serve(client):
    from concurrent.futures import ThreadPoolExecutor, wait

    delay = 2
    with ThreadPoolExecutor(max_workers=1) as pool:
        while True:
            try:
                job = pool.submit(tick, client)
                while not wait([job], timeout=30).done:
                    try:
                        client.post("heartbeat", json=metrics()).raise_for_status()
                    except httpx.HTTPStatusError as exc:
                        if exc.response.status_code in (401, 403):
                            return
                    except (
                        httpx.RequestError,
                        OSError,
                        ValueError,
                        KeyError,
                        subprocess.SubprocessError,
                    ):
                        pass
                job.result()
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (401, 403):
                    print("Node credential rejected")
                    return
                print("Compute API status", exc.response.status_code)
            except (
                httpx.RequestError,
                OSError,
                ValueError,
                KeyError,
                subprocess.SubprocessError,
            ):
                print("Node temporarily unavailable. No host fallback.")
            else:
                delay = 2
                if (
                    os.getenv("ANCAP_PC_PROVIDER") == "1"
                    and os.getenv("ANCAP_QWEN") == "1"
                ):
                    for _ in range(5):
                        time.sleep(4)
                        try:
                            provider_tick(client)
                        except (httpx.HTTPError, ValueError, TypeError, KeyError):
                            break
                else:
                    time.sleep(20)
                continue
            time.sleep(delay)
            delay = min(60, delay * 2)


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
        headers={"X-Node-Token": os.environ.pop("ANCAP_NODE_TOKEN")},
        trust_env=False,
        timeout=10,
    ) as client:
        serve(client)


if __name__ == "__main__":
    main()
