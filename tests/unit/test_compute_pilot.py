import asyncio
import multiprocessing
import secrets
from dataclasses import replace

import pytest

from app.services.compute_pilot import Node, dispatch
from scripts.compute_pilot import serve


def test_two_process_failover():
    ctx = multiprocessing.get_context("spawn")
    ready = ctx.Queue()
    started = ctx.Event()
    release = ctx.Event()
    processes = []
    nodes = []
    try:
        for name in ("alpha", "beta"):
            token = secrets.token_urlsafe(32)
            sync = (started, release) if name == "alpha" else (None, None)
            process = ctx.Process(target=serve, args=(name, token, 0, ready, *sync))
            process.start()
            processes.append(process)
            port = ready.get(timeout=30)
            nodes.append(Node(name, f"http://127.0.0.1:{port}", token))
        first = asyncio.run(dispatch(nodes, deadline=1))
        assert (
            started.is_set() and first["node"] == "beta" and len(first["attempts"]) == 2
        )
        release.set()
        second = asyncio.run(dispatch(nodes))
        assert second["node"] == "alpha" and first["job"] != second["job"]
        release.clear()
        started.clear()

        async def disconnect():
            pending = asyncio.create_task(dispatch(nodes, deadline=3))
            assert await asyncio.to_thread(started.wait, 5)
            processes[0].terminate()
            processes[0].join(5)
            return await pending

        result = asyncio.run(disconnect())
        assert (
            result["node"] == "beta"
            and result["attempt"] == result["attempts"][1]["attempt"]
        )
        assert first["node"] == "beta"
        with pytest.raises(RuntimeError):
            asyncio.run(dispatch([nodes[0], replace(nodes[1], token="x" * 32)]))
    finally:
        for p in processes:
            if p.is_alive():
                p.terminate()
            p.join(5)
        ready.close()
