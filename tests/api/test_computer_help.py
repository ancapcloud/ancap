"""Free computer and server help."""
from __future__ import annotations

import hashlib
import io
import os
import subprocess
import zipfile
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from app.main import app
from app.services.computer_help import (
    bundle_zip_bytes,
    checksums_payload,
    evaluate_check,
    file_bytes,
    path_is_forbidden,
    preview_cleanup,
)
from app.services.eur_pricing import eur_to_acp
from tests.compute_consent import grant_node_consent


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
    assert "/v1/computer-help/installer/{os_name}" in paths
    assert "/v1/computer-help/files/{name}" in paths
    assert "/v1/computer-help/reports" in paths
    assert "/v1/computer-help/nodes" in paths


def test_catalog_is_free_and_reports_earn_blockers(client):
    assert eur_to_acp("1.00") == Decimal("100.00")
    res = client.get("/v1/computer-help/catalog", headers={"Authorization": ""})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["free"] is True
    assert body["price_eur"] == "0.00"
    assert body["charge_acp"] == "0.00"
    assert body["accounting_rate"] == "1 EUR = 100 ACP"
    assert "1 EUR" not in body["summary"]
    assert any("YES" in item or "confirm" in item.lower() for item in body["safety"])
    assert any("install" in item.lower() for item in body["includes"])
    assert any("compute-agent" in item.lower() or "ANCAP" in item for item in body["installs"])
    assert any("Ollama" in item for item in body["installs"])
    assert any("Docker" in item for item in body["installs"])
    assert any("Python" in item for item in body["installs"])
    assert any("consent" in item.lower() for item in body["installs"])
    earn = body["earn"]
    assert earn["connect_path"] == "/computer-help"
    assert earn["register_endpoint"] == "/v1/compute/nodes"
    assert earn["consent_required"] is True
    assert earn["consent_endpoint"] == "/v1/compute/node-consent"
    assert earn["terms_url"] == "/legal/terms"
    assert earn["ff_compute_orders"] is False
    assert earn["ff_ai_paid_calls"] is False
    assert earn["node_registration_available"] is True
    assert earn["paid_compute_orders_available"] is False
    assert any("FF_COMPUTE_ORDERS" in item for item in earn["blockers"])
    assert any("FF_AI_PAID_CALLS" in item for item in earn["blockers"])


def test_order_requires_auth_and_does_not_charge(client):
    user, headers = _register_user(client)
    unauth = client.post(
        "/v1/computer-help/orders",
        json={"target": "computer"},
        headers={"Authorization": ""},
    )
    assert unauth.status_code in (401, 403), unauth.text

    free = client.post(
        "/v1/computer-help/orders",
        json={"target": "computer"},
        headers=headers,
    )
    assert free.status_code == 201, free.text
    assert free.json()["price_eur"] == "0.00"
    assert Decimal(free.json()["charge_acp"]) == Decimal("0.00")
    assert free.json()["status"] == "active"
    assert _user_balance(client, user["id"], headers) == Decimal("0")

    installer = client.get("/v1/computer-help/installer/linux", headers={"Authorization": ""})
    assert installer.status_code == 401, installer.text


def test_free_access_issues_unique_commands_without_charge(client):
    user_a, headers_a = _register_user(client)
    user_b, headers_b = _register_user(client)

    order_a = client.post(
        "/v1/computer-help/orders",
        json={"target": "computer"},
        headers=headers_a,
    )
    order_b = client.post(
        "/v1/computer-help/orders",
        json={"target": "server"},
        headers=headers_b,
    )
    assert order_a.status_code == 201, order_a.text
    assert order_b.status_code == 201, order_b.text
    body_a = order_a.json()
    body_b = order_b.json()
    assert body_a["price_eur"] == "0.00"
    assert Decimal(body_a["charge_acp"]) == Decimal("0.00")
    assert body_a["commands"]["command_code"] != body_b["commands"]["command_code"]
    assert body_a["commands"]["linux"] != body_b["commands"]["linux"]
    assert body_a["installers"]["linux"]["filename"] != body_b["installers"]["linux"]["filename"]
    assert body_a["installers"]["windows"]["filename"].endswith(".ps1")
    assert "computer-help/installer/linux" in body_a["installers"]["linux"]["download_url"]
    assert "computer-help/install/windows" in body_a["commands"]["windows"]
    assert "computer-help/install/linux" in body_a["commands"]["linux"]
    assert "computer-help/install/macos" in body_a["commands"]["macos"]
    for os_name in ("windows", "linux", "macos"):
        assert "ANCAP_NODE_TOKEN" not in body_a["commands"][os_name]
        assert "ancap-master.zip" not in body_a["commands"][os_name]
    assert _user_balance(client, user_a["id"], headers_a) == Decimal("0")
    assert _user_balance(client, user_b["id"], headers_b) == Decimal("0")

    linux = body_a["commands"]["linux"]
    query = linux.split("install/linux?", 1)[1].split("'", 1)[0]
    install = client.get(f"/v1/computer-help/install/linux?{query}", headers={"Authorization": ""})
    assert install.status_code == 200, install.text
    assert "install_client.sh" in install.text
    assert "$HOME/.ancap" in install.text
    assert "Will install:" in install.text
    assert "register this computer only after recorded consent" in install.text
    assert "print the node token" in install.text
    assert "Python, Docker, and Ollama" in install.text
    assert "You can close this window" in install.text
    assert '"$@"' in install.text
    assert "computer-help/files/" in install.text
    assert "api.ancap.cloud" in install.text or "computer-help/files/" in install.text

    windows_install = client.get(f"/v1/computer-help/install/windows?{query}", headers={"Authorization": ""})
    assert windows_install.status_code == 200, windows_install.text
    assert "install_client.ps1" in windows_install.text
    assert "LOCALAPPDATA" in windows_install.text
    assert "You can close this window" in windows_install.text
    assert "recorded consent" in windows_install.text

    macos_install = client.get(f"/v1/computer-help/install/macos?{query}", headers={"Authorization": ""})
    assert macos_install.status_code == 200, macos_install.text
    assert "install_client.sh" in macos_install.text

    installer = client.get(f"/v1/computer-help/installer/linux?{query}", headers={"Authorization": ""})
    assert installer.status_code == 200, installer.text
    assert installer.headers["content-disposition"] == f'attachment; filename="{body_a["installers"]["linux"]["filename"]}"'
    assert "ANCAP installer for" in installer.text
    assert body_a["commands"]["command_code"] in installer.text
    assert "checksums.json" in installer.text
    windows_file = client.get("/v1/computer-help/installer/windows", headers=headers_a)
    assert windows_file.status_code == 200, windows_file.text
    assert windows_file.headers["content-disposition"] == f'attachment; filename="{body_a["installers"]["windows"]["filename"]}"'
    stolen_installer = client.get(
        f"/v1/computer-help/installer/linux?{query.replace(body_a['commands']['command_code'], body_b['commands']['command_code'])}",
        headers={"Authorization": ""},
    )
    assert stolen_installer.status_code == 401, stolen_installer.text

    files = client.get(f"/v1/computer-help/files/helper.sh?{query}", headers={"Authorization": ""})
    assert files.status_code == 200, files.text
    assert "Cleanup preview" in files.text

    bundle = client.get(f"/v1/computer-help/files/bundle.zip?{query}", headers={"Authorization": ""})
    assert bundle.status_code == 200, bundle.text
    with zipfile.ZipFile(io.BytesIO(bundle.content)) as archive:
        names = set(archive.namelist())
    assert "scripts/compute_agent.py" in names
    assert "scripts/compute_shard.py" in names
    assert "app/services/compute_model_shard.py" in names
    assert "app/services/compute_pilot.py" in names
    assert "requirements-compute-agent.txt" in names
    assert "README.txt" in names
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
    assert payload["has_access"] is True
    assert payload["paid"] is False
    assert payload["earn"]["ff_compute_orders"] is False
    assert payload["latest_report"]["id"] == report.json()["id"]
    actions = {row["action"] for row in payload["usage"]}
    assert "access_issued" in actions
    assert "install_download" in actions
    assert "file_download" in actions
    assert "report_submitted" in actions
    assert all(row["command_code"] == body_a["commands"]["command_code"] for row in payload["usage"])

    other = client.get("/v1/computer-help/me", headers=headers_b)
    other_codes = {row["command_code"] for row in other.json()["usage"]}
    assert body_a["commands"]["command_code"] not in other_codes


def test_site_check_and_cleanup_share_backend_and_require_confirmation(client):
    user, headers = _register_user(client)
    guest = client.post(
        "/v1/computer-help/check",
        json={"target": "computer"},
        headers={"Authorization": ""},
    )
    assert guest.status_code in (401, 403), guest.text

    enrolled = client.post(
        "/v1/computer-help/orders",
        json={"target": "server"},
        headers=headers,
    )
    assert enrolled.status_code == 201, enrolled.text
    assert _user_balance(client, user["id"], headers) == Decimal("0")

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


def test_bundle_contains_client_files_needed_to_run_ancap():
    with zipfile.ZipFile(io.BytesIO(bundle_zip_bytes())) as archive:
        names = set(archive.namelist())
        agent = archive.read("scripts/compute_agent.py").decode("utf-8")
    assert {
        "app/__init__.py",
        "app/services/__init__.py",
        "app/services/compute_pilot.py",
        "app/services/compute_model_shard.py",
        "scripts/__init__.py",
        "scripts/compute_agent.py",
        "scripts/compute_shard.py",
        "scripts/compute_models.py",
        "scripts/compute_tasks.py",
        "scripts/compute_server_cpu.py",
        "scripts/requirements-compute-agent.txt",
        "requirements-compute-agent.txt",
        "README.txt",
    } <= names
    assert "from app.services.compute_pilot import SAMPLE, word_counts" in agent
    assert "wallet" not in names
    assert not any("token" in name.lower() for name in names)


def test_extracted_bundle_can_import_compute_agent_modules(tmp_path):
    with zipfile.ZipFile(io.BytesIO(bundle_zip_bytes())) as archive:
        archive.extractall(tmp_path)
    import_check = "\n".join(
        [
            "from app.services.compute_pilot import SAMPLE, word_counts",
            "from scripts.compute_models import discover",
            "from scripts.compute_tasks import COUNT_PROGRAM",
            "from scripts.compute_agent import MODELS",
            "from scripts.compute_shard import ready",
            "assert SAMPLE and COUNT_PROGRAM and MODELS and word_counts('ANCAP')",
            "assert ready('ancap-tiny')",
            "assert isinstance(discover(), list)",
        ]
    )
    result = subprocess.run(
        [
            os.environ.get("PYTHON", "python3"),
            "-c",
            import_check,
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(tmp_path)},
    )
    assert result.returncode == 0, result.stderr


def test_linux_install_dry_run_shows_plan_and_writes_nothing(tmp_path):
    installer = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "computer_help", "install_client.sh")
    )
    env = os.environ.copy()
    env["HOME"] = str(tmp_path)
    result = subprocess.run(
        ["bash", installer, "--dry-run", "--os", "linux"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    assert "ANCAP installer for" in result.stdout
    assert "ANCAP install plan" in result.stdout
    assert "Will install:" in result.stdout
    assert "Will not:" in result.stdout
    assert "Compute-node registration only after recorded consent" in result.stdout
    assert "Python 3.12 if Python 3 is missing" in result.stdout
    assert "Docker if Docker is missing" in result.stdout
    assert "Ollama if Ollama is missing" in result.stdout
    linux_installer = Path(installer).read_text(encoding="utf-8")
    windows_installer = Path(
        installer.replace("install_client.sh", "install_client.ps1")
    ).read_text(encoding="utf-8")
    assert "ANCAP_QWEN" in linux_installer
    assert "ANCAP_PC_PROVIDER" in linux_installer
    assert "ANCAP_QWEN" in windows_installer
    assert "ANCAP_PC_PROVIDER" in windows_installer
    assert "Reusing the compute node already registered on this computer." in linux_installer
    assert 'ANCAP_QWEN=1' in linux_installer
    assert "Reusing the compute node already registered on this computer." in windows_installer
    assert '$env:ANCAP_QWEN = "1"' in windows_installer
    assert "keeps running after this window is closed" in result.stdout
    assert "Cannot do automatically:" in result.stdout
    assert "Register a compute node before recorded consent" in result.stdout
    assert "ancap-master.zip" not in result.stdout
    assert "uninstall.sh" in result.stdout
    assert "Dry run only" in result.stdout
    assert not (tmp_path / ".ancap").exists()


def test_linux_install_rejects_wrong_confirm_phrase(tmp_path):
    installer = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "computer_help", "install_client.sh")
    )
    env = os.environ.copy()
    env["HOME"] = str(tmp_path)
    result = subprocess.run(
        ["bash", installer, "--confirm", "no", "--api", "http://127.0.0.1", "--code", "ch_test", "--token", "tok"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 3
    assert "Confirmation phrase must be YES" in result.stderr
    assert not (tmp_path / ".ancap").exists()


def test_checksums_match_published_install_files():
    payload = checksums_payload()
    assert payload["algorithm"] == "sha256"
    for name, digest in payload["files"].items():
        body, _media = file_bytes(name)
        assert hashlib.sha256(body).hexdigest() == digest
    first = bundle_zip_bytes()
    second = bundle_zip_bytes()
    assert first == second


def test_generated_linux_installer_is_self_contained_and_dry_runs(client, tmp_path):
    user, headers = _register_user(client)
    order = client.post(
        "/v1/computer-help/orders",
        json={"target": "computer"},
        headers=headers,
    )
    assert order.status_code == 201, order.text
    body = order.json()
    installer = client.get("/v1/computer-help/installer/linux", headers=headers)
    assert installer.status_code == 200, installer.text
    path = tmp_path / body["installers"]["linux"]["filename"]
    path.write_text(installer.text, encoding="utf-8")
    env = os.environ.copy()
    env["HOME"] = str(tmp_path / "home")
    os.makedirs(env["HOME"], exist_ok=True)
    result = subprocess.run(
        ["bash", str(path), "--dry-run"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    assert body["commands"]["command_code"] in result.stdout
    assert "ANCAP install plan" in result.stdout
    assert "computer-help/nodes" in path.read_text(encoding="utf-8")
    assert "recorded consent" in path.read_text(encoding="utf-8")
    assert "ANCAP_NODE_TOKEN" not in body["commands"]["linux"]
    assert "Dry run only" in result.stdout
    windows = client.get("/v1/computer-help/installer/windows", headers=headers)
    assert windows.status_code == 200, windows.text
    assert f"[string]$Code = '{body['commands']['command_code']}'" in windows.text
    assert "param(" in windows.text.split("$env:", 1)[0] or windows.text.index("param(") < windows.text.find("$ErrorActionPreference")


def test_linux_uninstall_requires_yes_and_keeps_documents(tmp_path):
    installer = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "computer_help", "install_client.sh")
    )
    dest = tmp_path / ".ancap"
    dest.mkdir()
    (dest / "marker.txt").write_text("installed", encoding="utf-8")
    docs = tmp_path / "Documents"
    docs.mkdir()
    keep = docs / "notes.txt"
    keep.write_text("keep me", encoding="utf-8")
    env = os.environ.copy()
    env["HOME"] = str(tmp_path)
    denied = subprocess.run(
        ["bash", installer, "--uninstall"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert denied.returncode == 3
    assert dest.exists()
    ok = subprocess.run(
        ["bash", installer, "--uninstall", "--confirm", "YES"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert ok.returncode == 0, ok.stderr
    assert "ANCAP uninstall finished successfully." in ok.stdout
    assert not dest.exists()
    assert keep.read_text(encoding="utf-8") == "keep me"


def _command_auth(client, headers):
    order = client.post(
        "/v1/computer-help/orders",
        json={"target": "computer"},
        headers=headers,
    )
    assert order.status_code == 201, order.text
    body = order.json()
    linux = body["commands"]["linux"]
    query = linux.split("install/linux?", 1)[1].split("'", 1)[0]
    code = body["commands"]["command_code"]
    token = query.split("token=", 1)[1]
    return body, code, token


def test_command_register_requires_recorded_consent(client):
    user, headers = _register_user(client)
    body, code, token = _command_auth(client, headers)

    guest = client.post(
        "/v1/computer-help/nodes",
        json={"name": "office-pc"},
        headers={"Authorization": ""},
    )
    assert guest.status_code == 401, guest.text

    denied = client.post(
        "/v1/computer-help/nodes",
        json={"name": "office-pc"},
        headers={
            "Authorization": "",
            "X-Computer-Help-Code": code,
            "X-Computer-Help-Token": token,
        },
    )
    assert denied.status_code == 403, denied.text
    listed = client.get("/v1/compute/nodes", headers=headers)
    assert listed.status_code == 200, listed.text
    assert listed.json() == []
    assert _user_balance(client, user["id"], headers) == Decimal("0")
    assert "ANCAP_NODE_TOKEN" not in body["commands"]["linux"]


def test_command_registers_node_after_consent_without_publishing_token(client):
    user, headers = _register_user(client)
    body, code, token = _command_auth(client, headers)
    grant_node_consent(client, headers)

    registered = client.post(
        "/v1/computer-help/nodes",
        json={"name": "office-pc"},
        headers={
            "Authorization": "",
            "X-Computer-Help-Code": code,
            "X-Computer-Help-Token": token,
        },
    )
    assert registered.status_code == 201, registered.text
    node = registered.json()
    assert node["id"]
    assert node["token"]
    assert node["token"] not in body["commands"]["linux"]
    assert node["token"] not in body["commands"]["windows"]
    assert node["token"] not in body["commands"]["macos"]

    mine = client.get("/v1/compute/nodes", headers=headers)
    assert mine.status_code == 200, mine.text
    assert any(item["id"] == node["id"] for item in mine.json())

    me = client.get("/v1/computer-help/me", headers=headers)
    assert me.status_code == 200, me.text
    payload = me.json()
    dumped = str(payload)
    assert node["token"] not in dumped
    actions = {row["action"] for row in payload["usage"]}
    assert "node_registered" in actions
    assert payload["earn"]["consent_required"] is True
    assert _user_balance(client, user["id"], headers) == Decimal("0")

    withdrawn = client.post("/v1/compute/node-consent/withdraw", headers=headers)
    assert withdrawn.status_code == 200, withdrawn.text
    after = client.post(
        "/v1/computer-help/nodes",
        json={"name": "office-pc-2"},
        headers={
            "Authorization": "",
            "X-Computer-Help-Code": code,
            "X-Computer-Help-Token": token,
        },
    )
    assert after.status_code == 403, after.text
