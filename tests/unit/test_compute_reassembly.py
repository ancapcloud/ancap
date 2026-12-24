"""Unit checks for drop reasons and safe reassembly flags."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.compute_dijkstra import build_graph, choose_from_graph
from app.services.compute_reassembly import SAFETY, drop_reason, in_working_graph, node_view


STAMP = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)


def _node(**overrides):
    data = dict(
        id="n1",
        enabled=True,
        paused=False,
        seen_at=STAMP,
        owner_id="owner",
        benchmark={"latency_ms": 10},
        metrics={"cpu_percent": 10},
        routing_load=0,
    )
    data.update(overrides)
    return SimpleNamespace(**data)


def test_paused_silent_offline_and_withdrawn_nodes_leave_the_graph():
    live = _node()
    paused = _node(id="p", paused=True)
    silent = _node(id="s", seen_at=STAMP - timedelta(seconds=91))
    offline = _node(id="o", seen_at=None)
    withdrawn = _node(id="w")
    assert drop_reason(live, True, STAMP) is None
    assert drop_reason(paused, True, STAMP) == "paused"
    assert drop_reason(silent, True, STAMP) == "silent"
    assert drop_reason(offline, True, STAMP) == "offline"
    assert drop_reason(withdrawn, False, STAMP) == "consent_withdrawn"
    assert in_working_graph(live, True, STAMP)
    assert not in_working_graph(paused, True, STAMP)
    graph = build_graph([live])
    winner, path = choose_from_graph(graph)
    assert winner == "n1"
    assert path[0] == "coordinator"
    view = node_view(paused, True, STAMP)
    assert view["dropped"] is True
    assert view["in_working_graph"] is False
    assert view["continues_on_remaining_nodes"] is True


def test_reassembly_does_not_copy_hide_infect_or_scan():
    assert SAFETY["copies_agent"] is False
    assert SAFETY["hides"] is False
    assert SAFETY["infects"] is False
    assert SAFETY["scans_other_computers"] is False
    assert SAFETY["searches_other_machines"] is False
    assert SAFETY["eur_acp_rate"] == 100
    assert SAFETY["compute_payout_owner_percent"] == 95
    assert SAFETY["presence_pays_acp"] is False
    assert SAFETY["public_chat_free"] is True
    assert SAFETY["computer_help_free"] is True
