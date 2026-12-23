# Buyer-side local AI (experimental CLI)

This is the first buyer-device execution pilot, separate from the marketplace's seller-side Compute nodes. It is not a paid marketplace order, browser inference, a hosted Private mode, a distributed model, or a proof that a compromised runtime cannot leak data. The website and remote MCP still refuse new Private/Local external orders.

## Trust boundary

Run the CLI **on the buyer's own computer**, not on an ANCAP server, remote SSH host, seller node or local port forwarded to another computer. Install the trusted Ollama runtime and the model yourself in advance. Do not expose its port to a network. If actual offline confidentiality is required, isolate the machine/runtime from external networks before supplying sensitive data. This pilot checks the runtime's reported state; it cannot attest that state, enforce OS isolation, prevent local logs, or detect changes to the runtime after a check.

Disable Ollama's cloud features and restart the runtime yourself: see [Ollama's local FAQ](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features). This may affect other Ollama workflows, so the CLI never changes the setting, installs software, restarts services or pulls weights.

The CLI requires `GET /api/status` to return `cloud.disabled: true` (see [Ollama server implementation](https://github.com/ollama/ollama/blob/main/server/routes.go)). A runtime without this endpoint is unsupported, not implicitly safe. It then checks the exact installed model name in `/api/tags`, rejects remote metadata in `/api/show`, and rechecks cloud status before sending the prompt. Only simple explicit tags (e.g. `qwen2.5:3b`) are supported. Cloud-tagged models, missing metadata, redirects, failures and incomplete responses stop the operation. There is no fallback, automatic download, ANCAP login, account token, server order, or billing. Network traffic from the CLI goes only to literal `127.0.0.1:11434`, not through environment proxies.

## Trial with fictional data

From the repository on your own computer, with Python 3 and a compatible running Ollama:

Linux or macOS:

```sh
printf '%s\n' 'Synthetic test: a shop price rose from 10 to 12 EUR. What is the percentage increase?' | python3 -m scripts.buyer_local_ai --model qwen2.5:3b
```

Windows PowerShell:

```powershell
'Synthetic test: a shop price rose from 10 to 12 EUR. What is the percentage increase?' | python -m scripts.buyer_local_ai --model qwen2.5:3b
```

For non-test input, use stdin from a local file instead of embedding private text in shell history. The runner reads at most 8,001 characters and refuses inputs over 8,000. The response is printed locally; it is not automatically stored or uploaded. Model answers are unverified and can be wrong or incomplete; output is limited to 512 generated tokens. Electricity and local hardware costs still apply.

## Verification and release

```sh
python -m unittest discover -s tests/unit -p 'test_buyer_local_ai.py' -v
```

These tests mock the transport; they validate the entry point, loopback-only connection, blocked cloud state, missing/remote models, changed status, errors, incomplete results and lack of fallback. They do not prove actual model quality or a real device's isolation. Before integrating with the website, test a real local runtime on a buyer computer with fictional input, with external network access blocked during the confidential-mode test. Do not label the Marketplace Local option as available until the full buyer-device flow and its failure behavior are verified. Private hosted execution needs a separate trust/consent boundary.
