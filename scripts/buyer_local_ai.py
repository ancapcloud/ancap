"""Experimental buyer-side inference; never uses ANCAP or a seller node.

Run on the buyer's own computer with an installed, trusted Ollama server whose
cloud features are disabled. The server's status is a prerequisite, not remote
attestation. See docs/BUYER_LOCAL_AI.md.
"""

import argparse
import http.client
import json
import re
import sys

MAX_PROMPT = 8000
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*:[A-Za-z0-9][A-Za-z0-9_.-]*")


class LocalUnavailable(Exception):
    """A safe, fixed error message that does not contain user input."""


def _request(path, payload=None):
    # Literal loopback only. No proxy environment, redirect handler, bearer
    # credentials, configurable URL, ANCAP API, or retry/fallback.
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=120)
    try:
        if payload is None:
            conn.request("GET", path)
        else:
            conn.request("POST", path, json.dumps(payload).encode(),
                         {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise LocalUnavailable("Local Ollama request failed; stopped.")
        raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise LocalUnavailable("Local response exceeded limit; stopped.")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise LocalUnavailable("Invalid local response; stopped.")
        return data
    except (OSError, http.client.HTTPException, ValueError):
        raise LocalUnavailable("Local Ollama is unavailable or incompatible; stopped.") from None
    finally:
        conn.close()


def _require_cloud_disabled():
    cloud = _request("/api/status").get("cloud")
    if not isinstance(cloud, dict) or cloud.get("disabled") is not True:
        raise LocalUnavailable("Ollama must report cloud.disabled=true; stopped.")


def _require_model(model):
    # Deliberately limited to explicit, simple installed tags for this pilot.
    if (not MODEL_NAME.fullmatch(model)
            or "cloud" in model.lower()):
        raise LocalUnavailable("Choose a simple installed local model tag.")
    _require_cloud_disabled()
    installed = _request("/api/tags").get("models")
    if not isinstance(installed, list) or not any(
        isinstance(m, dict) and m.get("name") == model and
        isinstance(m.get("size"), int) and not isinstance(m.get("size"), bool)
        and m["size"] > 0 and not m.get("remote_host") and not m.get("remote_model")
        for m in installed
    ):
        raise LocalUnavailable("Model is not listed as installed locally; stopped.")
    info = _request("/api/show", {"model": model})
    if (info.get("remote_host") or info.get("remote_model")
            or not isinstance(info.get("model_info"), dict)
            or not info["model_info"]):
        raise LocalUnavailable("Model metadata does not establish a local model; stopped.")


def run(model, prompt):
    if not isinstance(model, str) or not isinstance(prompt, str):
        raise LocalUnavailable("Invalid local model or input.")
    if not prompt.strip() or len(prompt) > MAX_PROMPT:
        raise LocalUnavailable("Input must be nonempty and at most 8000 characters.")
    _require_model(model)
    # Check again immediately before sending any prompt. A trusted,
    # operator-controlled server is still required; status is not attestation.
    _require_cloud_disabled()
    result = _request("/api/generate", {
        "model": model, "prompt": prompt, "stream": False,
        "options": {"num_predict": 512},
    })
    answer = result.get("response")
    if (result.get("done") is not True or result.get("done_reason") != "stop"
            or result.get("model") != model or result.get("remote_host")
            or result.get("remote_model") or not isinstance(answer, str)
            or not answer.strip()):
        raise LocalUnavailable("Incomplete or unexpected local result; stopped.")
    return answer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="Explicit installed local tag")
    args = parser.parse_args()
    try:
        # Never put the prompt in a command-line argument or a log.
        prompt = sys.stdin.read(MAX_PROMPT + 1)
        answer = run(args.model, prompt)
    except LocalUnavailable as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(answer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
