"""Run with python -m scripts.marketplace_baseline on a read-only analytics replica."""

import argparse
import asyncio
import json
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import text

from app.services.marketplace_baseline import CAPTURES, summarize


async def report(until, costs):
    from app.db.session import engine

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SET TRANSACTION READ ONLY"))
            await conn.execute(text("SET LOCAL statement_timeout = '60s'"))
            result = await conn.execute(text(CAPTURES), {"until": until})
            return summarize(result.mappings(), until, costs)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--until", type=datetime.fromisoformat, default=datetime.now(timezone.utc)
    )
    parser.add_argument(
        "--costs-acp", type=Decimal, help="Total costs for verified orders only"
    )
    args = parser.parse_args()
    if args.until.tzinfo is None:
        parser.error("--until requires a timezone")
    print(json.dumps(asyncio.run(report(args.until, args.costs_acp)), indent=2))
