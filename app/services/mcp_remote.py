"""Remote MCP tool catalogue and in-process API dispatch (Streamable HTTP / SSE)."""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import uuid4

import httpx
from fastapi import FastAPI
from pydantic import ValidationError

from app.schemas.ai_providers import PaidRequest, QuoteRequest
from app.schemas.claim_codes import ClaimCodeCreateRequest, ClaimCodeRedeemRequest
from app.schemas.merchant import InvoiceCreateRequest, PaymentLinkCreateRequest
from app.schemas.payment_scanner import PaymentScannerParseRequest
from app.schemas.workflow_store import WorkflowRunCreateRequest

PROTOCOL_VERSION = "2025-03-26"
SUPPORTED_PROTOCOL_VERSIONS = {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"}
SERVER_INFO = {"name": "ancap-mcp", "version": "0.3.0"}
_UUID = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)

# Tools that may run without an API key (public read / free preview).
PUBLIC_TOOLS = frozenset(
    {
        "ancap.check_payment_status",
        "ancap.list_models",
        "ancap.list_workflows",
        "ancap.get_workflow",
        "ancap.get_workflow_sample",
    }
)

TOOL_DEFS: dict[str, dict[str, Any]] = {
    "ancap.token_snapshot": {
        "description": (
            "Run a free token snapshot workflow preview. "
            "Use this when the user wants a quick unpaid token risk glance."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string", "description": "Token symbol or contract reference"},
                "chain": {"type": "string", "description": "Optional chain id or name"},
                "api_key": {
                    "type": "string",
                    "description": "Optional ANCAP API key (ancap_…). Prefer Authorization header when available.",
                },
            },
            "additionalProperties": True,
        },
        "path": "/workflow-store/runs",
        "method": "POST",
        "build": lambda args: {
            "workflow_slug": "token-risk-report",
            "payment_currency": "ACP",
            "unlock_full_result": False,
            "inputs": {k: v for k, v in args.items() if k != "api_key"},
        },
    },
    "ancap.create_risk_report": {
        "description": (
            "Create a paid token risk report workflow run. "
            "Requires ANCAP API key. Charges apply — confirm with the user first."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string"},
                "chain": {"type": "string"},
                "api_key": {"type": "string", "description": "ANCAP API key (ancap_…)"},
            },
            "additionalProperties": True,
        },
        "path": "/workflow-store/runs",
        "method": "POST",
        "build": lambda args: {
            "workflow_slug": "token-risk-report-pro",
            "payment_currency": "ACP",
            "unlock_full_result": True,
            "inputs": {k: v for k, v in args.items() if k != "api_key"},
        },
    },
    "ancap.create_payment_link": {
        "description": (
            "Create an ANCAP Pay payment link. Requires API key. "
            "Use when the user wants to invoice or collect ACP/stable payment."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "amount": {"type": "string"},
                "currency": {"type": "string", "description": "ACP, SACP, USDT, or USD"},
                "description": {"type": "string"},
                "expires_in_hours": {"type": "integer"},
                "api_key": {"type": "string", "description": "ANCAP API key (ancap_…)"},
            },
            "required": ["title", "amount"],
            "additionalProperties": True,
        },
        "path": "/pay/payment-links",
        "method": "POST",
        "build": lambda args: {k: v for k, v in args.items() if k != "api_key"},
    },
    "ancap.create_invoice": {
        "description": "Create a merchant invoice with optional payment link. Requires API key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "api_key": {"type": "string", "description": "ANCAP API key (ancap_…)"},
            },
            "additionalProperties": True,
        },
        "path": "/pay/invoices",
        "method": "POST",
        "build": lambda args: {k: v for k, v in args.items() if k != "api_key"},
    },
    "ancap.check_payment_status": {
        "description": "Get public payment link status by short code. No API key required.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Public payment link code"},
            },
            "required": ["code"],
        },
        "path": None,  # dynamic
        "method": "GET",
        "build": None,
    },
    "ancap.create_claim_code": {
        "description": "Lock ACP balance into a claim code. Requires API key. Confirm amount with the user first.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "amount": {"type": "string"},
                "currency": {"type": "string"},
                "max_redemptions": {"type": "integer"},
                "expires_in_hours": {"type": "integer"},
                "api_key": {"type": "string", "description": "ANCAP API key (ancap_…)"},
            },
            "required": ["amount"],
            "additionalProperties": True,
        },
        "path": "/claim-codes/create",
        "method": "POST",
        "build": lambda args: {k: v for k, v in args.items() if k != "api_key"},
    },
    "ancap.redeem_claim_code": {
        "description": "Redeem a claim code to wallet credits. Requires API key of the redeeming account.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "pin": {"type": "string"},
                "api_key": {"type": "string", "description": "ANCAP API key (ancap_…)"},
            },
            "required": ["code"],
            "additionalProperties": True,
        },
        "path": "/claim-codes/redeem",
        "method": "POST",
        "build": lambda args: {k: v for k, v in args.items() if k != "api_key"},
    },
    "ancap.quote_smart_pay": {
        "description": "Parse a payment QR / URI for manual confirmation. Requires API key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw": {"type": "string", "description": "QR payload or payment URI"},
                "api_key": {"type": "string", "description": "ANCAP API key (ancap_…)"},
            },
            "additionalProperties": True,
        },
        "path": "/payment-scanner/parse",
        "method": "POST",
        "build": lambda args: {k: v for k, v in args.items() if k != "api_key"},
    },
    "ancap.run_workflow": {
        "description": (
            "Run any workflow by slug via the workflow store. Requires API key for paid runs. "
            "Confirm charges with the user before unlock_full_result=true."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "workflow_slug": {"type": "string"},
                "payment_currency": {"type": "string"},
                "unlock_full_result": {"type": "boolean"},
                "inputs": {"type": "object"},
                "api_key": {"type": "string", "description": "ANCAP API key (ancap_…)"},
            },
            "required": ["workflow_slug"],
            "additionalProperties": True,
        },
        "path": "/workflow-store/runs",
        "method": "POST",
        "build": lambda args: {k: v for k, v in args.items() if k != "api_key"},
    },
    "ancap.list_workflows": {
        "description": (
            "List public workflow catalog cards with EUR service prices. "
            "Read-only: does not create a run and does not charge ACP. "
            "Quote EUR first, then ACP at 1 EUR = 100 ACP. "
            "1 ACP = 10 rACP is a display equivalent, not a market price. "
            "Starting a workflow is a separate paid action; this phase does not start a run without the user's explicit consent."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "Optional search text"},
                "category": {"type": "string", "description": "Optional category filter"},
            },
        },
        "path": "/workflow-store/templates",
        "method": "GET",
        "build": None,
    },
    "ancap.get_workflow": {
        "description": (
            "Read one workflow catalog card, EUR price, ACP settlement amount, and sample_report_url. "
            "Read-only: does not create a run and does not charge ACP. "
            "Starting a workflow is a separate paid action and is not started by this tool."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "workflow_slug": {"type": "string", "description": "Catalog slug, for example token-risk-report"},
            },
            "required": ["workflow_slug"],
        },
        "path": None,
        "method": "GET",
        "build": None,
    },
    "ancap.get_workflow_sample": {
        "description": (
            "Read the editorial sample report for a workflow, including full section text. "
            "The sample is fictional and is not a report on the buyer's token. "
            "Read-only: does not create a run and does not charge ACP."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "workflow_slug": {"type": "string"},
            },
            "required": ["workflow_slug"],
        },
        "path": None,
        "method": "GET",
        "build": None,
    },
    "ancap.list_models": {
        "description": (
            "List published AI Marketplace models and per-request ACP prices. "
            "No API key required. Use this before quoting or buying a seller model."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "offset": {"type": "integer", "description": "Catalog offset, default 0"},
                "limit": {"type": "integer", "description": "Page size 1-100, default 25"},
            },
        },
        "path": "/ai-models",
        "method": "GET",
        "build": None,
    },
    "ancap.quote_model": {
        "description": (
            "Save a 15-minute ACP quote for one published marketplace model. "
            "Requires the buyer account API key. Does not charge. Confirm the amount "
            "with the user before ancap.ask_model. Only Public data processing is supported."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "data_scope": {
                    "type": "string",
                    "enum": ["public"],
                    "default": "public",
                    "description": "Public only; Private and Local cannot be executed through this tool.",
                },
                "offer_id": {"type": "string", "description": "Published listing UUID from list_models"},
                "request_id": {"type": "string", "description": "Optional idempotency UUID"},
                "api_key": {"type": "string", "description": "Buyer ANCAP API key (ancap_…)"},
            },
            "additionalProperties": False,
            "required": ["offer_id"],
        },
        "path": "/ai-models/quotes",
        "method": "POST",
        "build": None,
    },
    "ancap.ask_model": {
        "description": (
            "Buy one marketplace model answer for ACP. Requires the buyer account API key. "
            "First call ancap.quote_model, show charge_acp to the user, then call this with "
            "the same offer_id, the quoted confirmed_acp, confirm_charge=true and "
            "confirm_external_review_48h=true. The prompt is sent to the seller provider. "
            "Only Public data processing is supported; Private and Local are unavailable. "
            "Do not send secrets. Seller provider keys are never accepted here."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "data_scope": {
                    "type": "string",
                    "enum": ["public"],
                    "default": "public",
                    "description": "Public only; Private and Local cannot be executed through this tool.",
                },
                "offer_id": {"type": "string"},
                "quote_id": {"type": "string", "description": "Optional saved quote UUID"},
                "prompt": {"type": "string", "description": "Buyer question, 1-2000 characters"},
                "confirmed_acp": {"type": "string", "description": "Exact ACP amount from the quote"},
                "confirm_charge": {
                    "type": "boolean",
                    "description": "Must be true after the user confirms the ACP hold",
                },
                "confirm_external_review_48h": {
                    "type": "boolean",
                    "description": "Must be true: the prompt is processed by the seller provider",
                },
                "api_key": {"type": "string", "description": "Buyer ANCAP API key (ancap_…)"},
            },
            "additionalProperties": False,
            "required": [
                "offer_id",
                "prompt",
                "confirmed_acp",
                "confirm_charge",
                "confirm_external_review_48h",
            ],
        },
        "path": None,
        "method": "POST",
        "build": None,
    },
    "ancap.list_orders": {
        "description": "List the authenticated buyer's marketplace orders. Requires the account API key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "offset": {"type": "integer"},
                "limit": {"type": "integer"},
                "api_key": {"type": "string", "description": "Buyer ANCAP API key (ancap_…)"},
            },
        },
        "path": "/ai-models/orders",
        "method": "GET",
        "build": None,
    },
    "ancap.get_order": {
        "description": "Read one marketplace order and its answer. Requires the buyer account API key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "quote_id": {"type": "string", "description": "Quote/order UUID"},
                "api_key": {"type": "string", "description": "Buyer ANCAP API key (ancap_…)"},
            },
            "required": ["quote_id"],
        },
        "path": None,
        "method": "GET",
        "build": None,
    },
}


# Derive function contracts from the same models used by HTTP routes.
REQUEST_MODELS = {
    "ancap.create_payment_link": PaymentLinkCreateRequest,
    "ancap.create_invoice": InvoiceCreateRequest,
    "ancap.create_claim_code": ClaimCodeCreateRequest,
    "ancap.redeem_claim_code": ClaimCodeRedeemRequest,
    "ancap.quote_smart_pay": PaymentScannerParseRequest,
    "ancap.run_workflow": WorkflowRunCreateRequest,
}
for _name, _model in REQUEST_MODELS.items():
    _schema = _model.model_json_schema()
    _schema["properties"]["api_key"] = {"type": "string", "description": "Account API key; prefer Authorization header."}
    TOOL_DEFS[_name]["inputSchema"] = _schema
TOOL_DEFS["ancap.token_snapshot"]["description"] += " Requires an account API key; preview does not unlock a paid result."
TOOL_DEFS["ancap.quote_smart_pay"]["build"] = lambda args: {
    **{k: v for k, v in args.items() if k not in {"api_key", "raw"}},
    "raw_text": args.get("raw_text", args.get("raw")),
}


def list_tools_payload() -> list[dict[str, Any]]:
    return [
        {
            "name": name,
            "description": meta["description"],
            "inputSchema": meta["inputSchema"],
        }
        for name, meta in TOOL_DEFS.items()
    ]


def extract_api_key(header_auth: str | None, header_x_api_key: str | None, arguments: dict[str, Any]) -> str:
    if header_x_api_key and header_x_api_key.strip():
        return header_x_api_key.strip()
    if header_auth:
        token = header_auth.strip()
        if token.lower().startswith("bearer "):
            token = token[7:].strip()
        if token.startswith("ancap_"):
            return token
    raw_arg = arguments.get("api_key")
    if isinstance(raw_arg, str) and raw_arg.strip():
        return raw_arg.strip()
    return ""


def _require_slug(value: Any) -> str:
    text = str(value or "").strip()
    if not re.fullmatch(r"[a-z0-9-]{1,80}", text):
        raise ValueError("workflow_slug is invalid")
    return text


def _public_workflow_card(item: dict[str, Any]) -> dict[str, Any]:
    eur = item.get("eur_sticker") or {}
    acp = item.get("price_acp") or item.get("price") or {}
    eur_amount = str(eur.get("amount") or "")
    acp_amount = str(acp.get("amount") or "")
    racp = ""
    try:
        racp = str((Decimal(acp_amount) * 10).quantize(Decimal("0.01"))) if acp_amount else ""
    except (InvalidOperation, ValueError):
        racp = ""
    slug = str(item.get("slug") or "")
    return {
        "slug": slug,
        "title": item.get("title"),
        "summary": item.get("summary"),
        "category": item.get("category"),
        "price_eur": eur_amount,
        "price_currency": "EUR",
        "settlement_acp": acp_amount,
        "racp_equivalent": racp,
        "racp_note": "Display equivalent, not an ERC-20 balance or market price. 1 EUR = 100 ACP.",
        "sample_report_url": f"https://ancap.cloud/sample-reports/{slug}",
        "checkout_url": f"https://ancap.cloud/ai/run/{slug}",
        "paid_run": "Starting a workflow is a separate paid action and requires the user's explicit consent.",
    }


def _require_uuid(value: Any, field: str) -> str:
    text = str(value or "").strip()
    if not _UUID.fullmatch(text):
        raise ValueError(f"{field} must be a UUID")
    return text


def _page_args(arguments: dict[str, Any], default_limit: int) -> dict[str, int]:
    try:
        offset = int(arguments.get("offset", 0))
        limit = int(arguments.get("limit", default_limit))
    except (TypeError, ValueError) as exc:
        raise ValueError("offset and limit must be integers") from exc
    if offset < 0 or not 1 <= limit <= 100:
        raise ValueError("offset must be >= 0 and limit must be 1-100")
    return {"offset": offset, "limit": limit}


def _decimal_amount(value: Any, field: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a decimal ACP amount") from exc
    if amount <= 0:
        raise ValueError(f"{field} must be greater than 0")
    return amount


async def _api_call(
    *,
    app: FastAPI,
    method: str,
    path: str,
    api_key: str,
    payload: dict[str, Any] | None = None,
    query: dict[str, Any] | None = None,
    timeout: float = 60.0,
) -> Any:
    headers: dict[str, str] = {"Accept": "application/json"}
    if api_key:
        headers["X-API-Key"] = api_key
        headers["Authorization"] = f"Bearer {api_key}"

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://ancap.internal", timeout=timeout) as client:
        target = httpx.URL("http://ancap.internal").copy_with(path=f"/v1{path}")
        if query:
            target = target.copy_with(params=query)
        if method == "GET":
            response = await client.get(target, headers=headers, timeout=timeout)
        else:
            headers["Content-Type"] = "application/json"
            response = await client.request(
                method,
                target,
                headers=headers,
                content=json.dumps(payload or {}).encode("utf-8"),
                timeout=timeout,
            )

    body_text = response.text
    try:
        body: Any = response.json() if body_text else {}
    except Exception:
        body = {"raw": body_text}

    if response.status_code >= 400:
        detail = body.get("detail") if isinstance(body, dict) else body
        raise RuntimeError(f"HTTP {response.status_code}: {detail}")
    return body if isinstance(body, dict) else {"result": body}


async def _quote_model(app: FastAPI, arguments: dict[str, Any], api_key: str) -> dict[str, Any]:
    offer_id = _require_uuid(arguments.get("offer_id"), "offer_id")
    request_id = arguments.get("request_id") or str(uuid4())
    request_id = _require_uuid(request_id, "request_id")
    payload = QuoteRequest.model_validate(
        {"request_id": request_id, "offer_ids": [offer_id], "rows": 1}
    ).model_dump(mode="json")
    return await _api_call(
        app=app, method="POST", path="/ai-models/quotes", api_key=api_key, payload=payload
    )


async def _ask_model(app: FastAPI, arguments: dict[str, Any], api_key: str) -> dict[str, Any]:
    if arguments.get("confirm_charge") is not True:
        raise ValueError("confirm_charge must be true after the user confirms the ACP amount")
    if arguments.get("confirm_external_review_48h") is not True:
        raise ValueError("confirm_external_review_48h must be true before sending the prompt")
    offer_id = _require_uuid(arguments.get("offer_id"), "offer_id")
    prompt = str(arguments.get("prompt") or "").strip()
    confirmed = _decimal_amount(arguments.get("confirmed_acp"), "confirmed_acp")
    quote_id = arguments.get("quote_id")
    if quote_id:
        quote = await _api_call(
            app=app,
            method="GET",
            path=f"/ai-models/quotes/{_require_uuid(quote_id, 'quote_id')}",
            api_key=api_key,
        )
    else:
        quote = await _quote_model(app, arguments, api_key)
    if quote.get("status") != "current":
        raise ValueError(f"Quote is not current: {quote.get('status')}")
    offer_ids = [str(item) for item in quote.get("offer_ids") or []]
    if offer_ids != [offer_id]:
        raise ValueError("offer_id does not match the saved quote")
    quoted = _decimal_amount((quote.get("estimate") or {}).get("charge_acp"), "quote.charge_acp")
    if quoted != confirmed:
        raise ValueError(f"confirmed_acp must equal the quoted amount {quoted}")
    payload = PaidRequest.model_validate(
        {
            "offer_id": offer_id,
            "confirmed_acp": str(confirmed),
            "prompt": prompt,
            "confirm_external_review_48h": True,
        }
    ).model_dump(mode="json")
    return await _api_call(
        app=app,
        method="POST",
        path=f"/ai-models/quotes/{quote['id']}/execute",
        api_key=api_key,
        payload=payload,
        timeout=120.0,
    )


async def dispatch_tool(
    *,
    app: FastAPI,
    name: str,
    arguments: dict[str, Any],
    api_key: str,
) -> dict[str, Any]:
    if name not in TOOL_DEFS:
        raise KeyError(name)
    meta = TOOL_DEFS[name]
    if name not in PUBLIC_TOOLS and not api_key:
        raise PermissionError(
            "ANCAP API key required. Create one at https://ancap.cloud/developers/connect "
            "or on https://ancap.cloud/ai/models and pass it as tool argument api_key, "
            "or send Authorization: Bearer ancap_… / X-API-Key."
        )

    if name in {"ancap.quote_model", "ancap.ask_model"}:
        # Remote MCP projects arguments into request models instead of validating
        # the advertised JSON schema. Fail closed before quote lookup/creation or
        # sending any prompt when a caller requests an unsupported data scope.
        # Missing scope preserves the historical public-only contract.
        if arguments.get("data_scope", "public") != "public":
            raise ValueError("Only Public data processing is supported; Private and Local are unavailable")
        if arguments.keys() - meta["inputSchema"]["properties"].keys():
            raise ValueError("Unknown marketplace argument; use the advertised Public-only tool schema")

    if name == "ancap.check_payment_status":
        code = str(arguments.get("code") or "").strip()
        if not code:
            raise ValueError("code is required")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", code):
            raise ValueError("Invalid payment link code")
        return await _api_call(app=app, method="GET", path=f"/pay/{code}", api_key=api_key)

    if name == "ancap.list_models":
        return await _api_call(
            app=app,
            method="GET",
            path="/ai-models",
            api_key=api_key,
            query=_page_args(arguments, 25),
        )

    if name == "ancap.list_workflows":
        query = {}
        if arguments.get("q"):
            query["q"] = str(arguments["q"])
        if arguments.get("category"):
            query["category"] = str(arguments["category"])
        payload = await _api_call(
            app=app, method="GET", path="/workflow-store/templates", api_key="", query=query or None
        )
        return {"items": [_public_workflow_card(item) for item in payload.get("items", [])]}

    if name == "ancap.get_workflow":
        slug = _require_slug(arguments.get("workflow_slug"))
        item = await _api_call(
            app=app, method="GET", path=f"/workflow-store/templates/{slug}", api_key=""
        )
        return _public_workflow_card(item)

    if name == "ancap.get_workflow_sample":
        slug = _require_slug(arguments.get("workflow_slug"))
        return await _api_call(
            app=app, method="GET", path=f"/workflow-store/samples/{slug}", api_key=""
        )

    if name == "ancap.quote_model":
        return await _quote_model(app, arguments, api_key)

    if name == "ancap.ask_model":
        return await _ask_model(app, arguments, api_key)

    if name == "ancap.list_orders":
        return await _api_call(
            app=app,
            method="GET",
            path="/ai-models/orders",
            api_key=api_key,
            query=_page_args(arguments, 25),
        )

    if name == "ancap.get_order":
        quote_id = _require_uuid(arguments.get("quote_id"), "quote_id")
        return await _api_call(
            app=app, method="GET", path=f"/ai-models/orders/{quote_id}", api_key=api_key
        )

    path = meta["path"]
    method = meta["method"]
    builder = meta["build"]
    payload = builder(arguments) if builder else None
    model = REQUEST_MODELS.get(name)
    if model:
        payload = model.model_validate(payload).model_dump(mode="json")
    return await _api_call(app=app, method=method, path=path, api_key=api_key, payload=payload)


def jsonrpc_result(msg_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def jsonrpc_error(msg_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


async def handle_mcp_message(
    *,
    app: FastAPI,
    message: dict[str, Any],
    header_auth: str | None,
    header_x_api_key: str | None,
) -> dict[str, Any] | None:
    if message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return jsonrpc_error(message.get("id"), -32600, "Invalid Request")
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params", {})
    if not isinstance(params, dict):
        return jsonrpc_error(msg_id, -32602, "params must be an object")
    if "id" not in message:
        return None

    if method == "initialize":
        return jsonrpc_result(
            msg_id,
            {
                "protocolVersion": params.get("protocolVersion") if params.get("protocolVersion") in SUPPORTED_PROTOCOL_VERSIONS else PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
                "instructions": (
                    "ANCAP remote MCP. ChatGPT URL: https://ancap.cloud/api/v1/mcp "
                    "(Streamable HTTP; auth: No authentication for discover, pass api_key on paid tools "
                    "or use Authorization/X-API-Key). Create keys at https://ancap.cloud/developers/connect "
                    "or https://ancap.cloud/ai/models. Confirm charges before paid workflow, claim, "
                    "payment or marketplace tools. Marketplace buy: list_models, quote_model, then "
                    "ask_model with the quoted ACP amount. Seller provider keys are never buyer credentials."
                ),
            },
        )

    if method == "notifications/initialized":
        return None

    if method == "tools/list":
        return jsonrpc_result(msg_id, {"tools": list_tools_payload()})

    if method == "ping":
        return jsonrpc_result(msg_id, {})

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(arguments, dict):
            return jsonrpc_error(msg_id, -32602, "arguments must be an object")
        if not isinstance(name, str) or name not in TOOL_DEFS:
            return jsonrpc_error(msg_id, -32601, f"Unknown tool: {name}")
        api_key = extract_api_key(header_auth, header_x_api_key, arguments)
        try:
            result = await dispatch_tool(app=app, name=name, arguments=arguments, api_key=api_key)
            return jsonrpc_result(
                msg_id,
                {"content": [{"type": "text", "text": json.dumps(result, indent=2, default=str)}]},
            )
        except PermissionError as exc:
            return jsonrpc_error(msg_id, -32001, str(exc))
        except (ValueError, ValidationError) as exc:
            return jsonrpc_result(msg_id, {"isError": True, "content": [{"type": "text", "text": str(exc)}]})
        except Exception as exc:
            return jsonrpc_result(msg_id, {"isError": True, "content": [{"type": "text", "text": str(exc)}]})

    if msg_id is not None:
        return jsonrpc_error(msg_id, -32601, f"Unsupported method: {method}")
    return None
