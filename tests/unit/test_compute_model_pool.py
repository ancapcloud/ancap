"""Shared node pool: layer shards, lower ping preferred, no invented capacity."""

from types import SimpleNamespace

from app.services.compute_model_pool import (
    can_host,
    pick_node,
    plan_from_nodes,
    ram_need,
    spare_ram_mb,
)
from app.services.compute_model_shard import assign_layers, layer_count


def _node(key, ram_free, *, latency=10, cpu=10, routing_load=0, qwen=True, shard=True, digest="sha256:" + "a" * 64):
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
            "shard": shard,
            "shard_digests": {"qwen2.5:3b": digest} if digest else {},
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


def test_underpowered_nodes_shard_one_model_when_combined_ram_is_enough():
    first = _node("one", 2200, latency=80)
    second = _node("two", 2200, latency=5)
    assert not can_host(first, "qwen2.5:3b")
    assert ram_need("qwen2.5:3b") == 3072
    planned = plan_from_nodes([first, second], "qwen2.5:3b")
    assert planned["mode"] == "sharded"
    assert planned["model_digest"] == "sha256:" + "a" * 64
    assert planned["prefer_ping"] is True
    assert planned["combined_ram_mb"] >= planned["need_ram_mb"]
    assert [node.id for node in planned["nodes"]] == ["two", "one"]
    assert planned["invented_capacity"] is False
    shards = planned["shards"]
    assert shards[0]["layer_start"] == 0
    assert shards[-1]["layer_end"] == layer_count("qwen2.5:3b")
    assert shards[0]["layer_end"] == shards[1]["layer_start"]
    assert shards[0]["layer_end"] < shards[1]["layer_end"]


def test_pool_prefers_lower_ping_nodes_when_more_nodes_are_available():
    slow = _node("slow", 2200, latency=90)
    mid = _node("mid", 2200, latency=40)
    fast = _node("fast", 2200, latency=5)
    planned = plan_from_nodes([slow, mid, fast], "qwen2.5:3b")
    assert planned["mode"] == "sharded"
    assert [node.id for node in planned["nodes"]] == ["fast", "mid"]
    assert planned["combined_ram_mb"] >= planned["need_ram_mb"]


def test_pool_refuses_when_measured_ram_is_still_short():
    first = _node("one", 800)
    second = _node("two", 800)
    assert plan_from_nodes([first, second], "qwen2.5:3b") is None


def test_pick_node_prefers_lower_ping():
    assert pick_node([_node("b", 4000, routing_load=2), _node("a", 4000)]).id == "a"
    assert pick_node(
        [
            _node("slow", 4000, latency=40, routing_load=0),
            _node("fast", 4000, latency=4, routing_load=3),
        ]
    ).id == "fast"


def test_node_without_the_model_does_not_join_the_pool():
    ready = _node("ready", 2200)
    other = _node("other", 2200, qwen=False)
    assert plan_from_nodes([ready, other], "qwen2.5:3b") is None


def test_node_without_shard_runtime_does_not_join_the_pool():
    ready = _node("ready", 2200)
    other = _node("other", 2200, shard=False)
    assert plan_from_nodes([ready, other], "qwen2.5:3b") is None


def test_layer_assignment_covers_the_whole_model():
    nodes = [_node("fast", 2200, latency=4), _node("slow", 2200, latency=40)]
    shards = assign_layers(nodes, "qwen2.5:3b", 3072, spare_ram_mb)
    assert shards[0]["layer_start"] == 0
    assert shards[-1]["layer_end"] == 36
    covered = 0
    for shard in shards:
        assert shard["layer_start"] == covered
        covered = shard["layer_end"]
        assert shard["spare_ram_mb"] >= shard["need_ram_mb"]
    assert covered == 36


def test_shards_require_same_valid_manifest_digest():
    first = _node("a", 2200)
    for digest in (None, "invalid", "sha256:" + "b" * 64):
        assert plan_from_nodes([first, _node("b", 2200, digest=digest)], "qwen2.5:3b") is None
    # A full local host does not need a shard identity.
    assert plan_from_nodes([_node("single", 4096, digest=None)], "qwen2.5:3b")["mode"] == "single"


def test_pool_chooses_feasible_matching_digest_not_mixed_ram():
    wrong = _node("fast-incompatible", 2200, latency=1, digest="sha256:" + "b" * 64)
    first = _node("a", 2200, latency=4)
    second = _node("b", 2200, latency=5)
    planned = plan_from_nodes([wrong, first, second], "qwen2.5:3b")
    assert planned["mode"] == "sharded"
    assert planned["model_digest"] == "sha256:" + "a" * 64
    assert [node.id for node in planned["nodes"]] == ["a", "b"]
    assert planned["combined_ram_mb"] == sum(spare_ram_mb(n) for n in planned["nodes"])


def test_shard_heartbeat_digest_schema_is_optional_and_bounded():
    import pytest
    from pydantic import ValidationError
    from app.schemas.compute import Metrics

    metrics = dict(cpu_percent=10.0, cpu_count=4, ram_total_mb=4096, ram_used_mb=512)
    digest = "sha256:" + "a" * 64
    assert Metrics(**metrics).shard_digests == {}
    assert Metrics(**metrics, shard=True, shard_digests={"qwen2.5:3b": digest}).shard_digests == {"qwen2.5:3b": digest}
    for invalid in ({"qwen2.5:3b": "bad"}, {"unknown": digest}, {"qwen2.5:3b": True}):
        with pytest.raises(ValidationError):
            Metrics(**metrics, shard_digests=invalid)


def test_pool_only_selects_the_model_slot_polled_by_the_node():
    dual = _node("dual", 4096, latency=1)
    dual.metrics["qwen_cpu"] = True
    gpu = _node("gpu", 4096, latency=80)

    # Even though both flags are reported, this claim protocol polls CPU.
    assert not can_host(dual, "qwen2.5:3b")
    assert can_host(dual, "qwen2.5:1.5b")
    assert plan_from_nodes([dual], "qwen2.5:3b") is None
    assert plan_from_nodes([dual, gpu], "qwen2.5:3b")["nodes"] == [gpu]
    assert plan_from_nodes([dual, gpu], "qwen2.5:1.5b")["nodes"] == [dual]


def test_pool_shards_exclude_unreachable_slots_and_other_advertised_models():
    dual = _node("dual", 2200, latency=1)
    dual.metrics["qwen_cpu"] = True
    gpu_a = _node("gpu-a", 2200, latency=20)
    gpu_b = _node("gpu-b", 2200, latency=30)
    assert plan_from_nodes([dual, gpu_a], "qwen2.5:3b") is None
    planned = plan_from_nodes([dual, gpu_a, gpu_b], "qwen2.5:3b")
    assert planned["mode"] == "sharded"
    assert planned["nodes"] == [gpu_a, gpu_b]

    for cpu in (dual, gpu_a):
        cpu.metrics["qwen_cpu"] = True
        cpu.metrics["shard_digests"]["qwen2.5:1.5b"] = "sha256:" + "c" * 64
    planned = plan_from_nodes([dual, gpu_a, gpu_b], "qwen2.5:1.5b")
    assert planned["mode"] == "sharded"
    assert planned["nodes"] == [dual, gpu_a]

    # Custom installed models can be listed elsewhere, but have no slot
    # in this Qwen-only broker. Do not promise that this pool can run them.
    custom = _node("custom", 8192, qwen=False)
    custom.metrics["models"] = [{"id": "custom/model"}]
    assert not can_host(custom, "custom/model")
    assert plan_from_nodes([custom], "custom/model") is None


def test_pool_reorders_small_node_into_middle_instead_of_rejecting_fit():
    # 36 layers × 86 MB plus the two 256 MB endpoint allowances.
    fast = _node("fast", 1728, latency=1)  # 1600 spare; 15 endpoint layers
    mid = _node("mid", 2128, latency=2)    # 2000 spare; 20 endpoint layers
    slow = _node("slow", 428, latency=3)   # 300 spare; no endpoint layer fits
    plan = plan_from_nodes([slow, mid, fast], "qwen2.5:3b")
    assert plan is not None
    assert plan["mode"] == "sharded"
    assert [n.id for n in plan["nodes"]] == ["fast", "slow", "mid"]
    shards = plan["shards"]
    assert shards[0]["layer_start"] == 0
    assert shards[-1]["layer_end"] == 36
    assert all(a["layer_end"] == b["layer_start"] for a, b in zip(shards, shards[1:]))
    assert all(0 < s["need_ram_mb"] <= s["spare_ram_mb"] for s in shards)


def test_pool_needs_two_nodes_with_endpoint_capacity_even_with_enough_total_ram():
    # A single endpoint-capable node cannot be both first and last.
    nodes = [_node("big", 2128, latency=1)] + [
        _node(f"small-{i}", 428, latency=i + 2) for i in range(7)
    ]
    assert sum(spare_ram_mb(n) for n in nodes) >= 3072 + 512
    assert plan_from_nodes(nodes, "qwen2.5:3b") is None


def test_layer_assignment_matches_exhaustive_endpoint_capacity_oracle():
    from itertools import permutations, product

    # Include insufficient, interior-only, minimum endpoint, and larger nodes.
    for spares in product((0, 86, 342, 1600, 2000), repeat=3):
        nodes = list(enumerate(spares))
        feasible = False
        for count in (2, 3):
            for order in permutations(nodes, count):
                caps = [
                    max(0, (spare - (256 if i in (0, count - 1) else 0)) // 86)
                    for i, (_, spare) in enumerate(order)
                ]
                if min(caps) >= 1 and sum(caps) >= 36:
                    feasible = True
        shards = assign_layers(nodes, "qwen2.5:3b", 3072, lambda node: node[1])
        assert (shards is not None) == feasible, spares
        if shards:
            cursor = 0
            seen = set()
            for item in shards:
                assert item["node"][0] not in seen
                seen.add(item["node"][0])
                assert item["layer_start"] == cursor < item["layer_end"]
                expected = 86 * (item["layer_end"] - cursor)
                if cursor == 0 or item["layer_end"] == 36:
                    expected += 256
                assert item["need_ram_mb"] == expected <= item["node"][1]
                cursor = item["layer_end"]
            assert cursor == 36


def test_pool_can_find_capacity_beyond_first_eight_ping_ranked_nodes():
    fast = [_node(f"fast-{i}", 428, latency=i + 1) for i in range(8)]
    a = _node("capacity-a", 1728, latency=20)
    b = _node("capacity-b", 2128, latency=30)
    assert plan_from_nodes(fast, "qwen2.5:3b") is None
    plan = plan_from_nodes(fast + [a, b], "qwen2.5:3b")
    assert plan is not None
    assert plan["mode"] == "sharded"
    assert a in plan["nodes"] and b in plan["nodes"]
    assert len(plan["nodes"]) <= 8
    assert plan["shards"][0]["layer_start"] == 0
    assert plan["shards"][-1]["layer_end"] == 36
    assert all(s["need_ram_mb"] <= s["spare_ram_mb"] for s in plan["shards"])
    assert plan["combined_ram_mb"] == sum(spare_ram_mb(n) for n in plan["nodes"])


def test_capacity_fallback_keeps_existing_ping_plan_in_other_digest_group():
    fast = [_node(f"fast-{i}", 428, latency=i + 1) for i in range(8)]
    a = _node("capacity-a", 1728, latency=20)
    b = _node("capacity-b", 2128, latency=30)
    digest = "sha256:" + "b" * 64
    c = _node("other-c", 2200, latency=40, digest=digest)
    d = _node("other-d", 2200, latency=50, digest=digest)
    plan = plan_from_nodes(fast + [a, b, c, d], "qwen2.5:3b")
    assert plan["model_digest"] == digest
    assert plan["nodes"] == [c, d]


def test_capacity_fallback_does_not_mix_digests_or_include_paused_nodes():
    fast = [_node(f"fast-{i}", 428, latency=i + 1) for i in range(8)]
    a = _node("capacity-a", 1728, latency=20)
    b = _node("capacity-b", 2128, latency=30, digest="sha256:" + "b" * 64)
    assert plan_from_nodes(fast + [a, b], "qwen2.5:3b") is None
    b.metrics["shard_digests"]["qwen2.5:3b"] = a.metrics["shard_digests"]["qwen2.5:3b"]
    b.paused = True
    assert plan_from_nodes(fast + [a, b], "qwen2.5:3b") is None


def test_capacity_fallback_does_not_expand_eight_shard_limit():
    # 500 MB per node holds five interior or two endpoint layers.
    # Eight nodes hold at most 34 layers; nine would fit but are not allowed.
    nodes = [_node(f"n-{i}", 628, latency=i + 1) for i in range(9)]
    assert sum(spare_ram_mb(n) for n in nodes) > 3072 + 512
    assert plan_from_nodes(nodes, "qwen2.5:3b") is None


def test_cpu_full_host_preserves_owner_ram_reserve():
    near = _node("near", 4090, latency=1)
    near.ceiling_ram_spare_mb = 1024
    assert spare_ram_mb(near) == 3066
    assert not can_host(near, "qwen2.5:3b")
    assert plan_from_nodes([near], "qwen2.5:3b") is None
    enough = _node("enough", 4096, latency=10)
    enough.ceiling_ram_spare_mb = 1024
    assert spare_ram_mb(enough) == 3072
    assert can_host(enough, "qwen2.5:3b")
    plan = plan_from_nodes([near, enough], "qwen2.5:3b")
    assert plan["mode"] == "single"
    assert plan["nodes"] == [enough]
    assert plan["combined_ram_mb"] == 3072

    peer = _node("peer", 3172, latency=20)
    peer.ceiling_ram_spare_mb = 1024
    sharded = plan_from_nodes([near, peer], "qwen2.5:3b")
    assert sharded["mode"] == "sharded"
    assert sharded["nodes"] == [near, peer]
    assert all(s["need_ram_mb"] <= s["spare_ram_mb"] for s in sharded["shards"])


def test_cpu_full_host_does_not_count_invalid_memory_measurement():
    node = _node("invalid", 4096)
    node.metrics["ram_used_mb"] = -1
    assert spare_ram_mb(node) == 0
    assert not can_host(node, "qwen2.5:3b")


def test_cpu_reserve_threshold_does_not_change_existing_gpu_host_rule():
    gpu = _node("gpu", 700, cpu=20)
    gpu.metrics.update(gpu_count=1, gpu_percent=10)
    assert spare_ram_mb(gpu) < ram_need("qwen2.5:3b")
    assert can_host(gpu, "qwen2.5:3b")
    gpu.metrics["gpu_percent"] = 85
    assert not can_host(gpu, "qwen2.5:3b")
