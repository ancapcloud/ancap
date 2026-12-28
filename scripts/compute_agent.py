"""Outbound-only ANCAP agent. Talks only to ANCAP_API.

The node does not copy itself, scan the local network, or change the owner
system. Run with python -m scripts.compute_agent.
"""

from functools import lru_cache
import asyncio
import json
import os
import subprocess
import threading
import time
from urllib.parse import urlsplit
from uuid import UUID

import httpx

from app.services.compute_pilot import SAMPLE, word_counts
from scripts.compute_models import (
    discover,
    infer as local_infer,
    infer_async,
    pull,
    pull_name,
)
from scripts.compute_shard import expire_runs as expire_shard_runs
from scripts.compute_shard import ready as shard_ready
from scripts.compute_shard import run_job as shard_run
from scripts.compute_shard import shard_digest
from scripts.compute_tasks import COUNT_PROGRAM

MODELS = {"qwen": "qwen2.5:3b", "coder": "qwen2.5-coder:7b-instruct"}


def node_compute_base(api: str, node: UUID) -> str:
    """Join the node heartbeat base. ANCAP_API may already end in /v1."""
    url = api.rstrip("/")
    prefix = url if url.endswith("/v1") else f"{url}/v1"
    return f"{prefix}/compute/nodes/{node}/"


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


@lru_cache(maxsize=1)
def sample_cpu_us():
    # Fixed local workload, once per agent process. Never used as proof of payment.
    start = time.perf_counter_ns()
    for _ in range(64):
        word_counts(SAMPLE)
    return min(60_000_000, max(1, (time.perf_counter_ns() - start) // 1000))


def gpu_readings(values):
    rows = [[int(part) for part in line.split(",")] for line in values]
    if not rows or any(len(row) not in (1, 2) or not 0 <= row[0] <= 100 for row in rows):
        return {}
    result = dict(gpu_count=len(rows), gpu_percent=sum(row[0] for row in rows) / len(rows))
    if all(len(row) == 2 and 0 <= row[1] <= 10**7 for row in rows):
        result["vram_free_mb"] = sum(row[1] for row in rows)
    return result


def metrics():
    if os.getenv("ANCAP_SERVER_CPU") == "1":
        from scripts.compute_server_cpu import metrics as server_metrics

        if os.getenv("ANCAP_ISOLATED") != "1":
            raise ValueError("Server requires isolation")
        return {
            **server_metrics(),
            "catalog_v2": True,
            "ai_trial": os.getenv("ANCAP_AI_TRIAL") == "1",
            "models": [],
        }
    import psutil

    memory = psutil.virtual_memory()
    data = {
        "catalog_v2": os.environ.get("ANCAP_ISOLATED") == "1",
        "ai_trial": os.environ.get("ANCAP_ISOLATED") == "1"
        and os.environ.get("ANCAP_AI_TRIAL") == "1",
        "cpu_percent": psutil.cpu_percent(interval=0.25),
        "cpu_count": psutil.cpu_count() or 1,
        "sample_cpu_us": sample_cpu_us(),
        "ram_total_mb": memory.total // 1048576,
        "ram_used_mb": (memory.total - memory.available) // 1048576,
    }
    try:
        values = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,memory.free",
                "--format=csv,noheader,nounits",
            ],
            timeout=3,
            text=True,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).splitlines()
        data.update(gpu_readings(values))
    except (OSError, ValueError, subprocess.SubprocessError):
        # GPU probes are optional; missing nvidia-smi must not stop heartbeats.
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
    digests = {}
    for flag, model in (("qwen", "qwen2.5:3b"), ("qwen_cpu", "qwen2.5:1.5b")):
        if data.get(flag) and shard_ready(model):
            digest = shard_digest(model)
            if digest:
                digests[model] = digest
    if digests:
        data["shard"] = True
        data["shard_digests"] = digests
    if data.get("catalog_v2"):
        data["models"] = discover()
    return data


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


def finish_load(client, load, status, detail=None):
    payload = {"status": status}
    if detail:
        payload["detail"] = str(detail)[:180]
    client.post("models/" + str(UUID(load["id"])), json=payload).raise_for_status()


def load_model(client):
    load = client.post("models/claim").raise_for_status().json()
    if not load:
        return False
    if (
        load.get("checks_passed") is not True
        or load.get("owner_consented") is not True
        or load.get("model_download") is not True
    ):
        finish_load(client, load, "failed", "Checks or owner consent missing")
        return True
    try:
        pull(load["source"], load["model"], model_download=True)
        advertised = {row["id"] for row in discover()}
        target = (
            load["model"]
            if load["source"] == "openai"
            else pull_name(load["source"], load["model"])
        )
        if target not in advertised and load["model"] not in advertised:
            raise ValueError("Model not advertised after load")
        finish_load(client, load, "ready")
    except (
        OSError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
        httpx.HTTPError,
    ) as exc:
        finish_load(client, load, "failed", exc)
    return True


_provider_lock = threading.Lock()
_heartbeat_lock = threading.Lock()
_provider_active = 0
_provider_generation = 0
_background_done = None
_background_running = False
SPLICE_POLL_SECONDS = 1
PREEMPTIBLE_HEADERS = {"X-ANCAP-Preemptible": "1"}


def preemptible_infer(client, work):
    """Return (answer, completed). Cancel background inference for user requests."""
    done = threading.Event()
    state = {}
    with _provider_lock:
        generation = _provider_generation
        if _provider_active:
            return None, False

    def run():
        loop = asyncio.new_event_loop()
        try:
            task = loop.create_task(
                infer_async(
                    work.get("source") or "ollama",
                    work["model"],
                    work["text"],
                    work["device"],
                )
            )
            state["loop"] = loop
            state["task"] = task
            if state.get("cancel"):
                task.cancel()
            state["answer"] = loop.run_until_complete(task)
        except asyncio.CancelledError:
            # The caller discards the result of cancelled background inference.
            pass
        except Exception as exc:
            state["error"] = exc
        finally:
            loop.close()
            done.set()

    def cancel():
        state["cancel"] = True
        loop = state.get("loop")
        task = state.get("task")
        if loop is not None and task is not None:
            try:
                loop.call_soon_threadsafe(task.cancel)
            except RuntimeError:
                # The inference loop already closed after completing.
                pass
        done.wait(timeout=2)
        return None, False

    global _background_done
    thread = threading.Thread(target=run, name="ancap-background-inference", daemon=True)
    path = "work/" + str(UUID(work["id"])) + "/splice-status"
    with _provider_lock:
        _background_done = done
    thread.start()
    next_poll = time.monotonic() + SPLICE_POLL_SECONDS
    try:
        while not done.wait(timeout=min(0.1, SPLICE_POLL_SECONDS)):
            with _provider_lock:
                provider_busy = bool(
                    _provider_active or _provider_generation != generation
                )
            if provider_busy:
                return cancel()
            if time.monotonic() >= next_poll:
                next_poll = time.monotonic() + SPLICE_POLL_SECONDS
                try:
                    status = (
                        client.get(path, timeout=5).raise_for_status().json()
                    )
                except (httpx.HTTPError, ValueError):
                    # Stop background work if its lease cannot be confirmed.
                    return cancel()
                if not isinstance(status, dict) or status.get("status") != "running":
                    return cancel()
    except BaseException:
        cancel()
        raise
    if "error" in state:
        raise state["error"]
    with _provider_lock:
        if _provider_active or _provider_generation != generation:
            return None, False
    return state.get("answer"), "answer" in state


def tick(client, *, retry_after_yield=True):
    with _heartbeat_lock:
        client.post(
            "heartbeat", json=metrics(), headers=PREEMPTIBLE_HEADERS
        ).raise_for_status()
    if os.environ.get("ANCAP_ISOLATED") == "1":
        if load_model(client):
            client.post(
                "heartbeat", json=metrics(), headers=PREEMPTIBLE_HEADERS
            ).raise_for_status()
            return
        work = client.post("work").raise_for_status().json()
        if work:
            if work["kind"] == "local":
                if os.getenv("ANCAP_SERVER_CPU") == "1":
                    raise ValueError("CPU relay does not provide LLM inference")
                if work.get("preemptible") is True:
                    global _background_running
                    _background_running = True
                    try:
                        answer, completed = preemptible_infer(client, work)
                    finally:
                        _background_running = False
                    if not completed:
                        if retry_after_yield:
                            tick(client, retry_after_yield=False)
                            return
                        return
                    # Report actual load now that background inference has stopped.
                    try:
                        with _heartbeat_lock:
                            client.post(
                                "heartbeat",
                                json=metrics(),
                                headers=PREEMPTIBLE_HEADERS,
                            ).raise_for_status()
                    except httpx.HTTPError:
                        # The next tick sends another heartbeat; keep the answer.
                        pass
                else:
                    answer = local_infer(
                        work.get("source") or "ollama",
                        work["model"],
                        work["text"],
                        work["device"],
                    )
                result = {
                    "answer": answer,
                    "device": work["device"],
                }
            elif work["kind"] in MODELS:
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
    global _provider_active, _provider_generation
    expire_shard_runs()
    job = client.post("provider/claim").raise_for_status().json()
    if not job:
        return None
    with _provider_lock:
        _provider_active += 1
        _provider_generation += 1
        background = _background_done
    try:
        if background is not None:
            background.wait(timeout=2)
        return _provider_execute(client, job)
    finally:
        with _provider_lock:
            _provider_active -= 1


def _provider_execute(client, job):
    key = str(UUID(job["id"]))
    if job.get("kind") == "shard":
        try:
            result = shard_run(job.get("job") or {})
        except (ValueError, KeyError, TypeError, OSError):
            # A failed shard must not invent an answer. The coordinator fails closed.
            client.post(
                "provider/" + key,
                json={"text": "", "failed": True},
                timeout=60,
            ).raise_for_status()
            return
        payload = {
            "text": str(result.get("text") or "shard")[:12000],
            "activation": result.get("activation"),
            "token": result.get("token"),
            "done": result.get("done"),
        }
        if (
            type(result.get("token")) is int
            and type(result.get("done")) is bool
            and result.get("activation") is None
            and isinstance(result.get("text"), str)
        ):
            # Keep the legacy text sentinel separate from the exact cumulative
            # terminal output, including an empty incomplete UTF-8 prefix.
            payload["terminal_text"] = result["text"][:12000]
        client.post("provider/" + key, json=payload, timeout=60).raise_for_status()
        return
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
    stop = threading.Event()
    provider = None
    if client is not None:
        provider = httpx.Client(
            base_url=str(client.base_url),
            headers=client.headers,
            trust_env=False,
            timeout=60,
        )

    def provider_loop():
        while not stop.is_set():
            if (
                provider is not None
                and os.getenv("ANCAP_PC_PROVIDER") == "1"
                and os.getenv("ANCAP_QWEN") == "1"
            ):
                try:
                    provider_tick(provider)
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code in (401, 403):
                        stop.set()
                        return
                except (httpx.HTTPError, ValueError, TypeError, KeyError, OSError):
                    # A transient provider poll must not stop heartbeats or the next hop.
                    continue
            stop.wait(0.1)

    worker = None
    if provider is not None:
        worker = threading.Thread(target=provider_loop, name="ancap-provider", daemon=True)
        worker.start()
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            while not stop.is_set():
                try:
                    job = pool.submit(tick, client)
                    while not wait([job], timeout=30).done:
                        try:
                            with _heartbeat_lock:
                                background = _background_running
                                sample = metrics()
                                headers = dict(PREEMPTIBLE_HEADERS)
                                if background or _background_running:
                                    headers["X-ANCAP-Background"] = "1"
                                client.post(
                                    "heartbeat", json=sample, headers=headers
                                ).raise_for_status()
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
                            # Heartbeats can fail while a job is still running.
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
                        provider is None
                        or os.getenv("ANCAP_PC_PROVIDER") != "1"
                        or os.getenv("ANCAP_QWEN") != "1"
                    ):
                        time.sleep(20)
                    else:
                        time.sleep(2)
                    continue
                time.sleep(delay)
                delay = min(60, delay * 2)
        finally:
            stop.set()
            if provider is not None:
                provider.close()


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
        base_url=node_compute_base(url, node),
        headers={"X-Node-Token": os.environ.pop("ANCAP_NODE_TOKEN")},
        trust_env=False,
        timeout=60,
    ) as client:
        serve(client)


if __name__ == "__main__":
    main()
