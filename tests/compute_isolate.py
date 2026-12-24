"""Keep only the nodes under test online so Dijkstra cannot pick leftovers."""

from datetime import timedelta

from sqlalchemy import select

from app.db.models import ComputeNode
from app.db.session import SessionLocal


async def isolate_nodes(keep_ids):
    keep = {str(item) for item in keep_ids}
    async with SessionLocal.begin() as session:
        rows = (await session.scalars(select(ComputeNode))).all()
        for node in rows:
            if str(node.id) not in keep and node.seen_at is not None:
                node.seen_at = node.seen_at - timedelta(minutes=10)
                node.reserve_purpose = None
