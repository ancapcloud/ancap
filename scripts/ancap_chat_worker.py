"""Outbound-only Windows worker for the dedicated ANCAP chat node."""
import os
import time
from pathlib import Path
from uuid import UUID

import httpx

MODEL = "ancap-qwen:9b"
NODE = "5f4e2be9-1388-472b-b560-8a8071027c08"


def generate(local, prompt):
    if not isinstance(prompt, str) or not 1 <= len(prompt) <= 2000:
        return ""
    body = local.post("/api/chat", json={
        "model": MODEL, "think": False, "stream": False,
        "messages": [{"role": "user", "content": prompt}],
        "options": {"num_ctx": 4096, "num_predict": 320, "temperature": 0.2},
    }).raise_for_status().json()
    if body.get("model") != MODEL or body.get("done_reason") != "stop":
        return ""
    text = body["message"]["content"]
    return text.strip() if isinstance(text, str) and len(text) <= 12000 else ""


def main():
    status = Path(os.environ["LOCALAPPDATA"]) / "ANCAP" / "Compute" / "chat-status.txt"
    token = os.environ.pop("ANCAP_CHAT_NODE_TOKEN")
    with httpx.Client(base_url=f"https://api.ancap.cloud/v1/compute/nodes/{NODE}/ancap-chat/",
                      headers={"X-Node-Token": token}, timeout=8, trust_env=False) as api, httpx.Client(
        base_url="http://127.0.0.1:11434", timeout=19, trust_env=False
    ) as local:
        last = ""
        while True:
            state = "ready"
            delay = 3
            try:
                tags = local.get("/api/tags", timeout=3).raise_for_status().json()["models"]
                if not any(item["name"] == MODEL for item in tags):
                    state, delay = "model missing", 30
                else:
                    job = api.post("claim").raise_for_status().json()
                    if job and job.get("wait"):
                        state, delay = job["wait"], 10
                    elif job and job["model"] == MODEL:
                        key = str(UUID(job["id"]))
                        try:
                            text = generate(local, job["prompt"])
                        except (httpx.HTTPError, ValueError, KeyError, TypeError):
                            text = ""
                        result = api.post(key, json={"text": text, "failed": not text}).raise_for_status().json()
                        state = "answered" if text and result["accepted"] else "fallback"
            except httpx.HTTPStatusError as exc:
                state, delay = f"HTTP {exc.response.status_code}", 20
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                state, delay = "temporarily unavailable", 10
            if last != state:
                status.write_text(state, encoding="utf-8")
                last = state
            time.sleep(delay)


if __name__ == "__main__":
    main()
