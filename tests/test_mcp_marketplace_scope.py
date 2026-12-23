"""Marketplace MCP refuses unsupported data handling before any internal request."""
import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI

from app.services import mcp_remote


OFFER = "00000000-0000-4000-8000-000000000001"
QUOTE = "00000000-0000-4000-8000-000000000002"


class TestMarketplaceDataScope(unittest.TestCase):
    def call(self, tool, args):
        return asyncio.run(
            mcp_remote.handle_mcp_message(
                app=FastAPI(),
                message={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": tool, "arguments": args},
                },
                header_auth="Bearer ancap_test",
                header_x_api_key=None,
            )
        )

    def quote(self):
        return {"id": QUOTE, "status": "current", "offer_ids": [OFFER],
                "estimate": {"charge_acp": "1.00"}}

    def args(self, tool):
        if tool == "ancap.quote_model":
            return {"offer_id": OFFER}
        return {
            "offer_id": OFFER, "quote_id": QUOTE, "prompt": "Synthetic test data",
            "confirmed_acp": "1.00", "confirm_charge": True,
            "confirm_external_review_48h": True,
        }

    def test_unsupported_scope_never_reaches_quote_or_execution(self):
        for tool in ("ancap.quote_model", "ancap.ask_model"):
            for value in ("private", "local", "PUBLIC", None, False, [], {}):
                with self.subTest(tool=tool, scope=value):
                    with patch.object(mcp_remote, "_api_call", AsyncMock(return_value=self.quote())) as call:
                        result = self.call(tool, {**self.args(tool), "data_scope": value})
                        self.assertTrue(result["result"].get("isError"), result)
                        self.assertIn("Public", result["result"]["content"][0]["text"])
                        call.assert_not_awaited()

    def test_restricted_ask_without_saved_quote_is_blocked_first(self):
        args = self.args("ancap.ask_model")
        del args["quote_id"]
        with patch.object(mcp_remote, "_api_call", AsyncMock(return_value=self.quote())) as call:
            result = self.call("ancap.ask_model", {**args, "data_scope": "local"})
            self.assertTrue(result["result"].get("isError"), result)
            call.assert_not_awaited()

    def test_unknown_scope_argument_is_not_silently_discarded(self):
        for tool in ("ancap.quote_model", "ancap.ask_model"):
            with self.subTest(tool=tool):
                with patch.object(mcp_remote, "_api_call", AsyncMock(return_value=self.quote())) as call:
                    result = self.call(tool, {**self.args(tool), "scope": "local"})
                    self.assertTrue(result["result"].get("isError"), result)
                    call.assert_not_awaited()

    def test_explicit_public_and_legacy_calls_remain_compatible(self):
        for tool in ("ancap.quote_model", "ancap.ask_model"):
            for scope in ({}, {"data_scope": "public"}):
                with self.subTest(tool=tool, scope=scope):
                    responses = [self.quote(), {"answer": "test answer"}]
                    with patch.object(mcp_remote, "_api_call", AsyncMock(side_effect=responses)) as call:
                        result = self.call(tool, {**self.args(tool), **scope})
                        self.assertFalse(result["result"].get("isError"), result)
                        self.assertEqual(call.await_count, 1 if tool == "ancap.quote_model" else 2)
                        for request in call.await_args_list:
                            self.assertNotIn("data_scope", request.kwargs.get("payload", {}))

    def test_catalogue_declares_only_supported_scope(self):
        for name in ("ancap.quote_model", "ancap.ask_model"):
            schema = mcp_remote.TOOL_DEFS[name]["inputSchema"]
            self.assertFalse(schema["additionalProperties"])
            self.assertEqual(schema["properties"]["data_scope"]["enum"], ["public"])


if __name__ == "__main__":
    unittest.main()
