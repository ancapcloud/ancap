"""Public sample only. The coordinator accepts one matching attempt before its deadline."""

import asyncio
import os
from collections import Counter
from dataclasses import dataclass, field
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

SAMPLE = "ANCAP runs public workflows. Public workflows use compute nodes."


def word_counts(text):
    return dict(Counter(text.lower().replace(".", "").split()))


@dataclass(frozen=True)
class Node:
    name: str
    url: str
    token: str = field(repr=False)

    def __post_init__(self):
        addr = urlsplit(self.url)
        if not (
            addr.hostname
            and (
                addr.scheme == "https"
                or (addr.scheme == "http" and addr.hostname in ("127.0.0.1", "::1"))
            )
            and not addr.username
            and not addr.password
            and not addr.query
            and not addr.fragment
            and self.name
            and len(self.token) >= 24
        ):
            raise ValueError("Invalid compute endpoint or token")


def configured_nodes():
    return [
        Node(
            os.environ[f"COMPUTE_{k}_NAME"],
            os.environ[f"COMPUTE_{k}_URL"],
            os.environ[f"COMPUTE_{k}_TOKEN"],
        )
        for k in ("A", "B")
    ]


async def dispatch(nodes, deadline=3):
    if (
        len(nodes) != 2
        or nodes[0].name == nodes[1].name
        or nodes[0].url == nodes[1].url
        or nodes[0].token == nodes[1].token
    ):
        raise ValueError("Two distinct nodes and credentials required")
    job = str(uuid4())
    attempts = []
    async with httpx.AsyncClient(
        trust_env=False, follow_redirects=False, timeout=deadline
    ) as client:
        for node in nodes:
            attempt = str(uuid4())
            request = {
                "job": job,
                "attempt": attempt,
                "node": node.name,
                "text": SAMPLE,
            }
            attempts.append({"node": node.name, "attempt": attempt})
            try:
                response = await asyncio.wait_for(
                    client.post(
                        node.url.rstrip("/") + "/count",
                        json=request,
                        headers={"Authorization": "Bearer " + node.token},
                        timeout=deadline,
                    ),
                    deadline,
                )
                response.raise_for_status()
                result = response.json()
                expected = {
                    "node": node.name,
                    "job": job,
                    "attempt": attempt,
                    "counts": word_counts(SAMPLE),
                }
                if result == expected:
                    return {**result, "attempts": attempts}
            except (TimeoutError, httpx.HTTPError, ValueError):
                continue
    raise RuntimeError("No verified compute result")
