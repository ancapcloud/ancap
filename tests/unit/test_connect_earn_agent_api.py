"""Connect-earn installers store ANCAP_API as the origin, and the agent joins /v1 once."""

from uuid import UUID

from app.services.connect_earn import agent_api_origin, install_script
from scripts.compute_agent import node_compute_base

NODE = UUID("00000000-0000-4000-8000-000000000001")
SOURCES = ["https://api.ancap.cloud/v1", "https://ancap.cloud/api/v1"]


def test_agent_api_origin_strips_trailing_v1_only():
    assert agent_api_origin("https://api.ancap.cloud/v1") == "https://api.ancap.cloud"
    assert agent_api_origin("https://api.ancap.cloud/v1/") == "https://api.ancap.cloud"
    assert agent_api_origin("https://ancap.cloud") == "https://ancap.cloud"
    assert agent_api_origin("https://ancap.cloud/api/v1") == "https://ancap.cloud/api"
    assert agent_api_origin("http://127.0.0.1:8000/v1") == "http://127.0.0.1:8000"


def test_windows_and_unix_installers_write_origin_and_keep_v1_join_urls():
    windows = install_script(
        "windows",
        "https://api.ancap.cloud/v1",
        "setup-code",
        "setup-token-value",
        SOURCES,
    )
    linux = install_script(
        "linux",
        "https://api.ancap.cloud/v1",
        "setup-code",
        "setup-token-value",
        SOURCES,
    )
    for text in (windows, linux):
        assert "/connect-earn/join" in text
        assert "/connect-earn/files/" in text
        assert "ANCAP_API=https://api.ancap.cloud/v1" not in text
        assert "ANCAP_API={{}}" in text or "ANCAP_API={}" in text
    assert "$Api = 'https://api.ancap.cloud'" in windows
    assert "$Api = 'https://api.ancap.cloud/v1'" not in windows
    assert "$Sources = @('https://api.ancap.cloud/v1', 'https://ancap.cloud/api/v1')" in windows
    assert "API='https://api.ancap.cloud'" in linux
    assert "API='https://api.ancap.cloud/v1'" not in linux
    assert "SOURCES='https://api.ancap.cloud/v1 https://ancap.cloud/api/v1'" in linux


def test_agent_does_not_double_v1_and_keeps_origin_bases():
    assert (
        node_compute_base("https://api.ancap.cloud/v1", NODE)
        == f"https://api.ancap.cloud/v1/compute/nodes/{NODE}/"
    )
    assert (
        node_compute_base("https://api.ancap.cloud/v1/", NODE)
        == f"https://api.ancap.cloud/v1/compute/nodes/{NODE}/"
    )
    assert (
        node_compute_base("https://ancap.cloud", NODE)
        == f"https://ancap.cloud/v1/compute/nodes/{NODE}/"
    )
    assert (
        node_compute_base("https://ancap.cloud/api/v1", NODE)
        == f"https://ancap.cloud/api/v1/compute/nodes/{NODE}/"
    )
    doubled = node_compute_base("https://api.ancap.cloud/v1", NODE)
    assert "/v1/v1/" not in doubled
