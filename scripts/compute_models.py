"""Discover, pull, and run local models on the seller computer only."""

from __future__ import annotations

import os
import re
import subprocess
from urllib.parse import urlsplit

import httpx

MODEL_ID = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}"
    r"(?:/[A-Za-z0-9][A-Za-z0-9._-]{0,80}){0,4}"
    r"(?::[A-Za-z0-9][A-Za-z0-9._+-]{0,40})?$"
)

OLLAMA = "http://127.0.0.1:11434"
DEFAULT_OPENAI = (
    "http://127.0.0.1:1234",
    "http://127.0.0.1:8080",
    "http://127.0.0.1:8000",
)


def openai_bases():
    raw = os.getenv("ANCAP_LOCAL_OPENAI", ",".join(DEFAULT_OPENAI))
    bases = []
    for item in raw.split(","):
        url = item.strip().rstrip("/")
        addr = urlsplit(url)
        if (
            addr.scheme == "http"
            and addr.hostname in ("127.0.0.1", "::1", "localhost")
            and not addr.username
            and not addr.query
        ):
            bases.append(url)
    return bases


def _ollama_models():
    try:
        with httpx.Client(base_url=OLLAMA, trust_env=False, timeout=3) as client:
            rows = client.get("/api/tags").raise_for_status().json().get("models") or []
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return []
    found = []
    for row in rows:
        name = str(row.get("name") or "").strip()
        if name:
            source = "huggingface" if name.startswith("hf.co/") else "ollama"
            found.append({"id": name, "source": source, "name": name})
    return found


def _openai_models():
    found = []
    for base in openai_bases():
        try:
            with httpx.Client(base_url=base, trust_env=False, timeout=2) as client:
                rows = client.get("/v1/models").raise_for_status().json().get("data") or []
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            continue
        for row in rows:
            name = str(row.get("id") or "").strip()
            if name:
                found.append({"id": name, "source": "openai", "name": name})
    return found


def valid_model_id(value: str) -> bool:
    return (
        bool(value)
        and len(value) <= 128
        and ".." not in value
        and "//" not in value
        and MODEL_ID.fullmatch(value) is not None
    )


def discover():
    seen = set()
    models = []
    for row in _ollama_models() + _openai_models():
        if row["id"] in seen or not valid_model_id(row["id"]):
            continue
        seen.add(row["id"])
        models.append(row)
        if len(models) >= 32:
            break
    return models


def pull_name(source, model):
    if source == "huggingface":
        return model if model.startswith("hf.co/") else "hf.co/" + model
    return model


def pull(source, model, *, model_download=False):
    if model_download is not True:
        raise ValueError("Recorded model download consent required")
    if source == "openai":
        names = {row["id"] for row in _openai_models()}
        if model not in names:
            raise ValueError("Local OpenAI-compatible model is not loaded")
        return
    target = pull_name(source, model)
    subprocess.run(
        ["ollama", "pull", target],
        check=True,
        timeout=600,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _ollama_generate(model, text, device):
    with httpx.Client(base_url=OLLAMA + "/api/", trust_env=False, timeout=85) as client:
        data = (
            client.post(
                "generate",
                json={
                    "model": model,
                    "stream": False,
                    "prompt": text,
                    "options": {
                        "num_ctx": 4096,
                        "num_predict": 256,
                        "temperature": 0,
                        "num_gpu": 0 if device == "cpu" else 99,
                    },
                },
            )
            .raise_for_status()
            .json()
        )
    answer = str(data.get("response") or "").strip()
    if data.get("done_reason") != "stop" or not answer:
        raise ValueError("Incomplete inference")
    return answer[:2000]


def _openai_generate(model, text):
    last_error = None
    for base in openai_bases():
        try:
            with httpx.Client(base_url=base, trust_env=False, timeout=85) as client:
                data = (
                    client.post(
                        "/v1/chat/completions",
                        json={
                            "model": model,
                            "temperature": 0,
                            "max_tokens": 256,
                            "messages": [{"role": "user", "content": text}],
                        },
                    )
                    .raise_for_status()
                    .json()
                )
            answer = str(data["choices"][0]["message"]["content"]).strip()
            if answer:
                return answer[:2000]
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            last_error = exc
    raise ValueError("Local OpenAI-compatible model unavailable") from last_error


def infer(source, model, text, device):
    if not isinstance(text, str) or not 1 <= len(text) <= 2000:
        raise ValueError("Invalid local assignment")
    if source == "openai":
        return _openai_generate(model, text)
    return _ollama_generate(pull_name(source, model) if source == "huggingface" else model, text, device)


async def infer_async(source, model, text, device):
    """Cancellable inference for background work that must yield to users."""
    if not isinstance(text, str) or not 1 <= len(text) <= 2000:
        raise ValueError("Invalid local assignment")
    if source == "openai":
        for base in openai_bases():
            try:
                async with httpx.AsyncClient(
                    base_url=base, trust_env=False, timeout=85
                ) as client:
                    data = (
                        await client.post(
                            "/v1/chat/completions",
                            json={
                                "model": model,
                                "temperature": 0,
                                "max_tokens": 256,
                                "messages": [{"role": "user", "content": text}],
                            },
                        )
                    )
                    data = data.raise_for_status().json()
                    answer = str(data["choices"][0]["message"]["content"]).strip()
                    if answer:
                        return answer[:2000]
            except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
                continue
        raise ValueError("Local OpenAI-compatible model unavailable")

    target = pull_name(source, model) if source == "huggingface" else model
    async with httpx.AsyncClient(
        base_url=OLLAMA + "/api/", trust_env=False, timeout=85
    ) as client:
        data = (
            (
                await client.post(
                    "generate",
                    json={
                        "model": target,
                        "stream": False,
                        "prompt": text,
                        "options": {
                            "num_ctx": 4096,
                            "num_predict": 256,
                            "temperature": 0,
                            "num_gpu": 0 if device == "cpu" else 99,
                        },
                    },
                )
            )
            .raise_for_status()
            .json()
        )
    answer = str(data.get("response") or "").strip()
    if data.get("done_reason") != "stop" or not answer:
        raise ValueError("Incomplete inference")
    return answer[:2000]
