"""Shared node pool: even spread, lower ping preferred, no invented capacity."""

from types import SimpleNamespace

from app.services.compute_model_pool import (
    can_host,
    even_shares,
    pick_node,
    plan_from_nodes,
    ram_need,
    spare_ram_mb,
)


def _node(key, ram_free, *, latency=10, cpu=10, routing_load=0, qwen=True):
    used = 512
    return SimpleNamespace(
        id=key,
        owner_id="owner-" + key,
        enabled=True,
        paused=False,
        routing_load=routing_load,
        ceiling_ram_spare_mb=128,
        ceiling_cpu_percent=90,
        benchmark={"latency_ms": latency},
        metrics={
            "qwen": qwen,
            "qwen_cpu": False,
            "cpu_count": 4,
            "cpu_percent": cpu,
            "ram_total_mb": ram_free + used,
            "ram_used_mb": used,
        },
    )


def test_spare_ram_uses_measured_values_only():
    assert spare_ram_mb(_node("a", 4000)) == 4000 - 128
    missing = _node("b", 4000)
    missing.metrics = {"qwen": True, "cpu_percent": 10}
    assert spare_ram_mb(missing) == 0


def test_one_capable_node_stays_single_and_prefers_lower_ping():
    slow = _node("slow", 4096, latency=90, routing_load=0)
    fast = _node("fast", 4096, latency=1, routing_load=1)
    planned = plan_from_nodes([slow, fast], "qwen2.5:3b")
    assert planned["mode"] == "single"
    assert planned["prefer_ping"] is True
    assert planned["nodes"][0].id == "fast"
    assert can_host(slow, "qwen2.5:3b")


def test_underpowered_nodes_pool_when_combined_ram_is_enough():
    first = _node("one", 1800, latency=80)
    second = _node("two", 1800, latency=5)
    assert not can_host(first, "qwen2.5:3b")
    assert ram_need("qwen2.5:3b") == 3072
    planned = plan_from_nodes([first, second], "qwen2.5:3b")
    assert planned["mode"] == "pooled"
    assert planned["prefer_ping"] is True
    assert planned["combined_ram_mb"] >= planned["need_ram_mb"]
    assert [node.id for node in planned["nodes"]] == ["two", "one"]
    assert planned["invented_capacity"] is False


def test_pool_prefers_lower_ping_nodes_when_more_nodes_are_available():
    slow = _node("slow", 1800, latency=90)
    mid = _node("mid", 1800, latency=40)
    fast = _node("fast", 1800, latency=5)
    planned = plan_from_nodes([slow, mid, fast], "qwen2.5:3b")
    assert planned["mode"] == "pooled"
    assert [node.id for node in planned["nodes"]] == ["fast", "mid"]
    assert planned["combined_ram_mb"] >= planned["need_ram_mb"]


def test_pool_refuses_when_measured_ram_is_still_short():
    first = _node("one", 800)
    second = _node("two", 800)
    assert plan_from_nodes([first, second], "qwen2.5:3b") is None


def test_even_shares_split_work_without_dropping_text():
    shares = even_shares("abcdefghij", 3)
    assert shares == ["abc", "def", "ghij"]
    assert "".join(shares) == "abcdefghij"
    assert pick_node([_node("b", 4000, routing_load=2), _node("a", 4000)]).id == "a"
    assert pick_node(
        [
            _node("slow", 4000, latency=40, routing_load=0),
            _node("fast", 4000, latency=4, routing_load=3),
        ]
    ).id == "fast"


def test_node_without_the_model_does_not_join_the_pool():
    ready = _node("ready", 1800)
    other = _node("other", 1800, qwen=False)
    assert plan_from_nodes([ready, other], "qwen2.5:3b") is None
