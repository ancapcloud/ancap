"""Unit checks for Dijkstra path choice on non-negative weights."""

from types import SimpleNamespace

from app.services.compute_dijkstra import (
    COORDINATOR,
    JOB,
    build_graph,
    choose_from_graph,
    delay_of,
    dijkstra,
    load_of,
    mark_assigned,
    reconstruct,
    weight_of,
)


def _node(key, latency=10, cpu=10, routing_load=0):
    return SimpleNamespace(
        id=key,
        benchmark={"latency_ms": latency},
        metrics={"cpu_percent": cpu},
        routing_load=routing_load,
    )


def test_weights_are_non_negative_and_grow_with_load_failures():
    cheap = _node("a", latency=5, cpu=4)
    slow = _node("b", latency=40, cpu=4)
    busy = _node("c", latency=5, cpu=40)
    assert delay_of(cheap) >= 0
    assert load_of(busy) > load_of(cheap)
    assert weight_of(slow) == weight_of(cheap)
    assert weight_of(busy) > weight_of(cheap)
    assert weight_of(cheap, failed_jobs=1) > weight_of(cheap)
    assert weight_of(_node("d", latency=-3, cpu=-8, routing_load=-2)) >= 0


def test_dijkstra_does_not_prefer_lower_ping():
    nodes = [
        _node("slow", latency=80, cpu=10),
        _node("fast", latency=8, cpu=10),
        _node("mid", latency=30, cpu=10),
    ]
    winner, path = choose_from_graph(build_graph(nodes))
    assert winner in {"slow", "fast", "mid"}
    assert path == [COORDINATOR, winner, JOB]
    lighter = [
        _node("busy", latency=1, cpu=40),
        _node("idle", latency=90, cpu=4),
    ]
    winner, path = choose_from_graph(build_graph(lighter))
    assert winner == "idle"
    assert path == [COORDINATOR, "idle", JOB]


def test_load_update_changes_the_next_path():
    first = _node("one", latency=10, cpu=5)
    second = _node("two", latency=12, cpu=5)
    winner, _ = choose_from_graph(build_graph([first, second]))
    assert winner == "one"
    mark_assigned(first)
    winner, path = choose_from_graph(build_graph([first, second]))
    assert winner == "two"
    assert path[1] == "two"


def test_negative_weight_is_rejected():
    graph = {COORDINATOR: [("bad", -1)], "bad": [(JOB, 0)]}
    try:
        dijkstra(graph, COORDINATOR)
    except ValueError as exc:
        assert "non-negative" in str(exc)
    else:
        raise AssertionError("negative weights must be rejected")


def test_reconstruct_empty_when_job_is_unreachable():
    dist, prev = dijkstra({COORDINATOR: []}, COORDINATOR)
    assert JOB not in dist
    assert reconstruct(prev, COORDINATOR, JOB) == []
