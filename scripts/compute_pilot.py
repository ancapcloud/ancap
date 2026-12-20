"""Run with python -m scripts.compute_pilot worker or check."""

import argparse
import asyncio
import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.services.compute_pilot import SAMPLE, configured_nodes, dispatch, word_counts


def serve(name, token, port, ready=None, started=None, release=None):
    if not name or len(token) < 24:
        raise ValueError("Missing worker credentials")

    class Worker(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != "/count" or not secrets.compare_digest(
                self.headers.get("Authorization", ""), "Bearer " + token
            ):
                self.send_error(403)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 2048:
                    raise ValueError
                data = json.loads(self.rfile.read(length))
                if data["node"] != name or data["text"] != SAMPLE:
                    raise ValueError
                if started is not None:
                    started.set()
                if release is not None:
                    release.wait(10)
                result = json.dumps(
                    {
                        "job": data["job"],
                        "attempt": data["attempt"],
                        "node": name,
                        "counts": word_counts(data["text"]),
                    }
                ).encode()
            except (KeyError, ValueError, TypeError):
                self.send_error(400)
                return
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(result)))
                self.end_headers()
                self.wfile.write(result)
            except ConnectionError:
                return

    with ThreadingHTTPServer(("127.0.0.1", port), Worker) as server:
        if ready is not None:
            ready.put(server.server_port)
        server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["worker", "check"])
    args = parser.parse_args()
    if args.action == "worker":
        serve(
            os.environ["COMPUTE_NAME"],
            os.environ["COMPUTE_TOKEN"],
            int(os.environ["COMPUTE_PORT"]),
        )
    else:
        nodes = configured_nodes()
        for pair in (nodes, nodes[::-1]):
            result = asyncio.run(dispatch(pair))
            print(json.dumps(result))
            if result["node"] != pair[0].name:
                raise SystemExit("Primary unavailable")
