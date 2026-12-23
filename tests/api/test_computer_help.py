"""Paid computer and server help."""
from __future__ import annotations

import os
import subprocess
from decimal import Decimal
from uuid import uuid4

from app.main import app
from app.services.computer_help import evaluate_check, path_is_forbidden, preview_cleanup
from app.services.eur_pricing import eur_to_acp


def _register_user(client):
    email = f"computer_help_{uuid4().hex[:12]}@test.com"
    res = client.post(
        "/v1/auth/users",
        json={"email": email, "password": "password123", "display_name": "computer_help_user"},
        headers={"Authorization": ""},
    )
    assert res.status_code in (200, 201), res.text
    token = res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/v1/users/me", headers=headers)
    assert me.status_code == 200, me.text
    return me.json(), headers


def _user_balance(client, user_id: str, headers=None) -> Decimal:
    res = client.get(f"/v1/ledger/balance?owner_type=user&owner_id={user_id}", headers=headers)
    assert res.status_code == 200, res.text
    for item in res.json()["balances"]:
        if item["currency"] == "ACP":
            return Decimal(item["amount"])
    return Decimal("0")


def _deposit(client, user_id: str, headers, amount: str) -> None:
    deposit = client.post(
        "/v1/ledger/deposit",
        headers=headers,
        json={
            "account_owner_type": "user",
            "account_owner_id": user_id,
            "amount": {"amount": amount, "currency": "ACP"},
            "reference": "computer-help-test",
        },
    )
    assert deposit.status_code == 201, deposit.text


def test_computer_help_routes_registered():
    paths = {getattr(route, "path", "") for route in app.routes}
    assert "/v1/computer-help/catalog" in paths
    assert "/v1/computer-help/orders" in paths
    assert "/v1/computer-help/install/{os_name}" in paths
    assert "/v1/computer-help/files/{name}" in paths
    assert "/v1/computer-help/reports" in paths


def test_catalog_price_is_one_euro_and_hundred_acp(client):
    assert eur_to_acp("1.00") == Decimal("100.00")
    res = client.get("/v1/computer-help/catalog", headers={"Authorization": ""})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["price_eur"] == "1.00"
    assert body["charge_acp"] == "100.00"
    assert body["accounting_rate"] == "1 EUR = 100 ACP"
    assert any("YES" in item or "confirm" in item.lower() for item in body["safety"])


def test_order_requires_auth_and_confirm_and_does_not_charge_on_failure(client):
    user, headers = _register_user(client)
    unauth = client.post(
        "/v1/computer-help/orders",
        json={"confirm_charge": True, "target": "computer"},
        headers={"Authorization": ""},
    )
    assert unauth.status_code in (401, 403), unauth.text

    no_confirm = client.post(
        "/v1/computer-help/orders",
        json={"confirm_charge": False, "target": "computer"},
        headers=headers,
    )
    assert no_confirm.status_code == 400, no_confirm.text
    assert _user_balance(client, user["id"], headers) == Decimal("0")

    unpaid = client.post(
        "/v1/computer-help/orders",
        json={"confirm_charge": True, "target": "computer"},
        headers=headers,
    )
    assert unpaid.status_code == 402, unpaid.text
    assert _user_balance(client, user["id"], headers) == Decimal("0")
    me = client.get("/v1/computer-help/me", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["paid"] is False
    assert me.json()["latest_order"] is None


def test_paid_order_issues_unique_commands_and_charges_once(client):
    user_a, headers_a = _register_user(client)
    user_b, headers_b = _register_user(client)
    _deposit(client, user_a["id"], headers_a, "150")
    _deposit(client, user_b["id"], headers_b, "150")

    order_a = client.post(
        "/v1/computer-help/orders",
        json={"confirm_charge": True, "target": "computer"},
        headers=headers_a,
    )
    order_b = client.post(
        "/v1/computer-help/orders",
        json={"confirm_charge": True, "target": "server"},
        headers=headers_b,
    )
    assert order_a.status_code == 201, order_a.text
    assert order_b.status_code == 201, order_b.text
    body_a = order_a.json()
    body_b = order_b.json()
    assert body_a["price_eur"] == "1.00"
    assert Decimal(body_a["charge_acp"]) == Decimal("100.00")
    assert body_a["commands"]["command_code"] != body_b["commands"]["command_code"]
    assert body_a["commands"]["linux"] != body_b["commands"]["linux"]
    assert "computer-help/install/windows" in body_a["commands"]["windows"]
    assert "computer-help/install/linux" in body_a["commands"]["linux"]
    assert "computer-help/install/macos" in body_a["commands"]["macos"]
    assert _user_balance(client, user_a["id"], headers_a) == Decimal("50.000000000000000000")
    assert _user_balance(client, user_b["id"], headers_b) == Decimal("50.000000000000000000")

    linux = body_a["commands"]["linux"]
    query = linux.split("install/linux?", 1)[1].split("'", 1)[0]
    install = client.get(f"/v1/computer-help/install/linux?{query}", headers={"Authorization": ""})
    assert install.status_code == 200, install.text
    assert "helper.sh" in install.text
    assert "computer-help/files/" in install.text
    assert "api.ancap.cloud" in install.text or "computer-help/files/" in install.text

    files = client.get(f"/v1/computer-help/files/helper.sh?{query}", headers={"Authorization": ""})
    assert files.status_code == 200, files.text
    assert "Cleanup preview" in files.text
    stolen = client.get(
        f"/v1/computer-help/files/helper.sh?{query.replace(body_a['commands']['command_code'], body_b['commands']['command_code'])}",
        headers={"Authorization": ""},
    )
    assert stolen.status_code == 401, stolen.text

    report = client.post(
        "/v1/computer-help/reports",
        headers={
            "Authorization": "",
            "X-Computer-Help-Code": body_a["commands"]["command_code"],
            "X-Computer-Help-Token": query.split("token=", 1)[1],
        },
        json={
            "target": "computer",
            "os_name": "linux",
            "facts": {"disk_free_gb": 20, "memory_mb": 8192, "curl": True, "python3": True},
            "cleanup": {"applied": False, "candidates": 2},
        },
    )
    assert report.status_code == 200, report.text
    assert "ready" in report.json()["summary"] or "attention" in report.json()["summary"] or report.json()["summary"]

    me = client.get("/v1/computer-help/me", headers=headers_a)
    assert me.status_code == 200, me.text
    payload = me.json()
    assert payload["paid"] is True
    assert payload["latest_report"]["id"] == report.json()["id"]
    actions = {row["action"] for row in payload["usage"]}
    assert "order_paid" in actions
    assert "install_download" in actions
    assert "file_download" in actions
    assert "report_submitted" in actions
    assert all(row["command_code"] == body_a["commands"]["command_code"] for row in payload["usage"])

    other = client.get("/v1/computer-help/me", headers=headers_b)
    other_codes = {row["command_code"] for row in other.json()["usage"]}
    assert body_a["commands"]["command_code"] not in other_codes


def test_site_check_and_cleanup_share_backend_and_require_confirmation(client):
    user, headers = _register_user(client)
    blocked = client.post("/v1/computer-help/check", json={"target": "computer"}, headers=headers)
    assert blocked.status_code == 402, blocked.text

    _deposit(client, user["id"], headers, "100")
    paid = client.post(
        "/v1/computer-help/orders",
        json={"confirm_charge": True, "target": "server"},
        headers=headers,
    )
    assert paid.status_code == 201, paid.text

    check = client.post(
        "/v1/computer-help/check",
        json={"target": "server", "facts": {"disk_free_gb": 1, "memory_mb": 1024, "curl": True}},
        headers=headers,
    )
    assert check.status_code == 200, check.text
    assert check.json()["summary"].startswith("Needs attention")
    assert any(item["id"] == "ssh_local" for item in check.json()["needed"])

    preview = client.post(
        "/v1/computer-help/cleanup/preview",
        json={
            "candidates": [
                {"path": "/tmp/old.tmp", "category": "user_temp"},
                {"path": "/home/user/Documents/tax.pdf", "category": "user_temp"},
                {"path": "/home/user/.ssh/id_rsa", "category": "user_temp"},
                {"path": "/etc/passwd", "category": "user_temp"},
            ]
        },
        headers=headers,
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert [item["path"] for item in body["items"]] == ["/tmp/old.tmp"]
    skipped = {item["path"] for item in body["skipped"]}
    assert "/home/user/Documents/tax.pdf" in skipped
    assert "/home/user/.ssh/id_rsa" in skipped
    assert "/etc/passwd" in skipped

    denied = client.post(
        "/v1/computer-help/cleanup/confirm",
        json={"preview_id": body["preview_id"], "confirm": False, "confirm_phrase": "YES"},
        headers=headers,
    )
    assert denied.status_code == 400, denied.text
    wrong = client.post(
        "/v1/computer-help/cleanup/confirm",
        json={"preview_id": body["preview_id"], "confirm": True, "confirm_phrase": "no"},
        headers=headers,
    )
    assert wrong.status_code == 400, wrong.text
    ok = client.post(
        "/v1/computer-help/cleanup/confirm",
        json={"preview_id": body["preview_id"], "confirm": True, "confirm_phrase": "YES"},
        headers=headers,
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["accepted"] is True


def test_cleanup_policy_helpers_reject_protected_paths():
    assert path_is_forbidden("/home/user/Documents/a.txt")
    assert path_is_forbidden("C:/Users/me/Downloads/wallet.dat")
    preview = preview_cleanup([{"path": "/tmp/cache.bin", "category": "user_temp"}])
    assert preview["items"][0]["path"] == "/tmp/cache.bin"
    check = evaluate_check("computer", {"disk_free_gb": 9, "memory_mb": 4096, "curl": True})
    assert check["summary"] == "Basic operating checks look ready."


def test_linux_helper_offline_preview_does_not_delete_documents(tmp_path):
    helper = os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "computer_help", "helper.sh")
    helper = os.path.abspath(helper)
    docs = tmp_path / "Documents"
    docs.mkdir()
    secret = docs / "notes.txt"
    secret.write_text("keep me", encoding="utf-8")
    env = os.environ.copy()
    env["HOME"] = str(tmp_path)
    env["TMPDIR"] = str(tmp_path / "tmp")
    os.makedirs(env["TMPDIR"], exist_ok=True)
    result = subprocess.run(
        ["bash", helper, "--offline", "--target", "computer"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    assert "Cleanup preview" in result.stdout
    assert secret.read_text(encoding="utf-8") == "keep me"
