"""Start or read the splicing task using the configured ANCAP database.

python -m scripts.compute_splice status
python -m scripts.compute_splice start
"""

import argparse
import asyncio
import json

from fastapi.encoders import jsonable_encoder


async def run(action: str):
    from app.db.session import SessionLocal, _sessionlocal_engine

    from app.services import compute_splice

    try:
        async with SessionLocal.begin() as session:
            if action == "start":
                result = await compute_splice.start(session)
            else:
                result = await compute_splice.overview(session)
        print(json.dumps(jsonable_encoder(result), ensure_ascii=False, indent=2))
    finally:
        await _sessionlocal_engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "start"))
    args = parser.parse_args()
    asyncio.run(run(args.action))


if __name__ == "__main__":
    main()
