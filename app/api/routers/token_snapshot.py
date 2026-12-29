"""Free first-pass token evidence check.

For EVM addresses on a configured chain RPC, check for deployed bytecode
and strictly decode supported ERC-20 metadata. Missing or malformed RPC
evidence is not proof of an absent contract or unsafe token.
"""
from __future__ import annotations

import re

import httpx
from fastapi import APIRouter, Request

from app.config import get_settings
from app.schemas.token_snapshot import (
    TokenSnapshotCheck,
    TokenSnapshotRequest,
    TokenSnapshotResponse,
)
from app.services.rate_limit import enforce_rate_limit, get_request_ip

router = APIRouter(prefix="/token-snapshot", tags=["Token snapshot"])

_EVM_ADDRESS_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")

# ERC-20 selectors
_SEL_NAME = "0x06fdde03"
_SEL_SYMBOL = "0x95d89b41"
_SEL_DECIMALS = "0x313ce567"
_SEL_TOTAL_SUPPLY = "0x18160ddd"

_DISCLAIMER = (
    "Free first-pass snapshot based on public on-chain evidence only. "
    "Not financial advice. The score is a limited check, not a safety rating. "
    "Liquidity, holder concentration, and treasury controls are not verified; "
    "they require separate evidence."
)


def _rpc_url_for_chain(chain: str) -> str | None:
    s = get_settings()
    normalized = (chain or "").strip().lower()
    if normalized in ("bsc", "bnb", "binance", "binance smart chain", "bep20", "bep-20"):
        return s.bridge_bsc_rpc_url or None
    if normalized in ("eth", "ethereum", "mainnet", "erc20", "erc-20"):
        return s.ethereum_rpc_url or None
    return None


def _is_hex_data(value: object) -> bool:
    # EVM DATA is a 0x-prefixed even number of hexadecimal digits. Empty
    # bytes ("0x") are valid; quantities ("0x0") are not DATA.
    return (
        isinstance(value, str)
        and len(value) % 2 == 0
        and re.fullmatch(r"0x[0-9a-fA-F]*", value) is not None
    )


async def _rpc_data(
    client: httpx.AsyncClient, rpc: str, method: str, params: list
) -> str | None:
    try:
        response = await client.post(
            rpc,
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        )
        response.raise_for_status()
        payload = response.json()
        if (
            not isinstance(payload, dict)
            or payload.get("jsonrpc") != "2.0"
            or type(payload.get("id")) is not int
            or payload["id"] != 1
            or "error" in payload
        ):
            return None
        result = payload.get("result")
        return result if _is_hex_data(result) else None
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, RecursionError):
        return None


async def _eth_call(client: httpx.AsyncClient, rpc: str, to: str, data: str) -> str | None:
    return await _rpc_data(client, rpc, "eth_call", [{"to": to, "data": data}, "latest"])


def _decode_string(hex_result: str | None) -> str | None:
    # ABI return of a single dynamic string: offset, length, padded UTF-8 bytes.
    # Limit decoded strings to 256 bytes; reject truncated or noncanonical data.
    if hex_result is None or not 130 <= len(hex_result) <= 642 or not _is_hex_data(hex_result):
        return None
    raw = bytes.fromhex(hex_result[2:])
    if int.from_bytes(raw[:32], "big") != 32:
        return None
    length = int.from_bytes(raw[32:64], "big")
    if not 0 < length <= 256:
        return None
    padded_length = (length + 31) // 32 * 32
    if len(raw) != 64 + padded_length or any(raw[64 + length:]):
        return None
    try:
        return raw[64:64 + length].decode("utf-8").strip() or None
    except UnicodeDecodeError:
        return None


def _decode_uint(hex_result: str | None) -> int | None:
    # ABI static uint values occupy exactly one unsigned 32-byte word.
    if hex_result is None or len(hex_result) != 66 or not _is_hex_data(hex_result):
        return None
    return int(hex_result, 16)


async def _analyze_contract(rpc: str, address: str) -> dict:
    out: dict = {
        "has_code": False,
        "name": None,
        "symbol": None,
        "decimals": None,
        "total_supply": None,
        "code_response_valid": False,
    }
    async with httpx.AsyncClient(timeout=8) as client:
        code = await _rpc_data(client, rpc, "eth_getCode", [address, "latest"])
        if code is None:
            return out
        # A successful, valid empty result is the only evidence of no code.
        out["code_response_valid"] = True
        out["has_code"] = code != "0x"

        if not out["has_code"]:
            return out

        out["name"] = _decode_string(await _eth_call(client, rpc, address, _SEL_NAME))
        out["symbol"] = _decode_string(await _eth_call(client, rpc, address, _SEL_SYMBOL))
        decimals = _decode_uint(await _eth_call(client, rpc, address, _SEL_DECIMALS))
        if decimals is not None and 0 <= decimals <= 36:
            out["decimals"] = decimals
        supply = _decode_uint(await _eth_call(client, rpc, address, _SEL_TOTAL_SUPPLY))
        if supply is not None:
            out["total_supply"] = str(supply)
    return out


@router.post("", response_model=TokenSnapshotResponse)
async def token_snapshot(request: Request, body: TokenSnapshotRequest):
    ip = get_request_ip(request)
    await enforce_rate_limit(key=f"token-snapshot:{ip}", limit=20, window_seconds=60)

    subject = body.subject.strip()
    chain = body.chain.strip() or "bsc"
    is_address = bool(_EVM_ADDRESS_RE.match(subject))

    checks: list[TokenSnapshotCheck] = []
    score = 50
    onchain_verified = False
    token_name = token_symbol = None
    token_decimals = None
    total_supply = None

    if is_address:
        rpc = _rpc_url_for_chain(chain)
        if rpc:
            info = await _analyze_contract(rpc, subject.lower())
            if not info["code_response_valid"]:
                checks.append(TokenSnapshotCheck(
                    key="onchain_lookup", label="On-chain lookup", status="needs_evidence",
                    note=f"No valid contract-code response received from the RPC for '{chain}'; retry the check. Contract presence is unknown.",
                ))
            elif not info["has_code"]:
                score -= 30
                checks.append(TokenSnapshotCheck(
                    key="contract_code", label="Contract deployed", status="warn",
                    note="The configured RPC returned empty bytecode at this address. Check the address and network.",
                ))
            else:
                onchain_verified = True
                score += 15
                checks.append(TokenSnapshotCheck(
                    key="contract_code", label="Contract deployed", status="pass",
                    note="Non-empty bytecode returned by the configured RPC. This does not establish contract safety.",
                ))
                token_name = info["name"]
                token_symbol = info["symbol"]
                token_decimals = info["decimals"]
                total_supply = info["total_supply"]
                erc20_ok = bool(token_symbol and token_decimals is not None and total_supply is not None)
                if erc20_ok:
                    score += 15
                    checks.append(TokenSnapshotCheck(
                        key="erc20_interface", label="ERC-20 metadata", status="pass",
                        note=f"Readable token metadata: {token_symbol}, {token_decimals} decimals.",
                    ))
                else:
                    checks.append(TokenSnapshotCheck(
                        key="erc20_interface", label="ERC-20 metadata", status="needs_evidence",
                        note="Token metadata could not be fully decoded. This may reflect an RPC failure or unsupported return format; contract behavior remains unverified.",
                    ))
        else:
            checks.append(TokenSnapshotCheck(
                key="onchain_lookup", label="On-chain lookup", status="needs_evidence",
                note=f"No RPC configured for chain '{chain}'. BSC and Ethereum are supported for free on-chain checks.",
            ))
    else:
        checks.append(TokenSnapshotCheck(
            key="contract_address", label="Contract address", status="needs_evidence",
            note="Provide the 0x contract address for on-chain verification; name-only input cannot be verified.",
        ))
        score -= 5

    # Evidence areas the free snapshot cannot verify.
    for key, label in [
        ("holder_concentration", "Holder concentration"),
        ("liquidity_proof", "Liquidity proof"),
        ("treasury_controls", "Treasury controls"),
        ("campaign_disclosure", "Campaign disclosure"),
    ]:
        checks.append(TokenSnapshotCheck(
            key=key, label=label, status="needs_evidence",
            note="Not checked by this snapshot; independent evidence is required.",
        ))

    score = max(5, min(95, score))
    risk_level = "low" if score >= 70 else "medium" if score >= 45 else "high"

    return TokenSnapshotResponse(
        subject=subject,
        chain=chain,
        score=score,
        risk_level=risk_level,
        is_contract_address=is_address,
        onchain_verified=onchain_verified,
        token_name=token_name,
        token_symbol=token_symbol,
        token_decimals=token_decimals,
        total_supply=total_supply,
        checks=checks,
        disclaimer=_DISCLAIMER,
    )
