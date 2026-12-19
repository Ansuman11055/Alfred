"""Local WebSocket pub/sub event bus (127.0.0.1:8765).

Protocol (JSON text frames), connect to ws://127.0.0.1:8765/?token=<vault bus.token>:
  -> {"op": "sub", "topics": ["voice", "permission.request"]}   ("*" = everything)
  -> {"op": "pub", "topic": "voice", "data": {...}}
  <- {"topic": "...", "data": {...}, "timestamp": "..."}         (fan-out to other subscribers)
  <- {"op": "error", "detail": "..."}
"""
import asyncio
import hmac
import json
import logging
from typing import Any
from urllib.parse import parse_qs, urlparse

from pydantic import ValidationError
from websockets.asyncio.client import ClientConnection, connect
from websockets.asyncio.server import Server, ServerConnection, broadcast, serve
from websockets.http11 import Request, Response

from shared.schemas.events import BusMessage
from shared.vault import load_bus_token

log = logging.getLogger("alfred.bus")

HOST = "127.0.0.1"  # loopback only, never 0.0.0.0
PORT = 8765
# None = native clients (no Origin header). The rest are the HUD (Tauri, Vite dev server).
ALLOWED_ORIGINS = [None, "tauri://localhost", "http://tauri.localhost", "http://localhost:5173"]
MAX_FRAME = 1 << 20


class EventBus:
    def __init__(self, token: str) -> None:
        self._token = token
        self._subs: dict[ServerConnection, set[str]] = {}

    def _auth(self, conn: ServerConnection, request: Request) -> Response | None:
        token = parse_qs(urlparse(request.path).query).get("token", [""])[0]
        if not hmac.compare_digest(token, self._token):
            return conn.respond(401, "bad token\n")
        return None

    async def _handler(self, conn: ServerConnection) -> None:
        self._subs[conn] = set()
        try:
            async for raw in conn:
                try:
                    msg = json.loads(raw)
                    op = msg.get("op") if isinstance(msg, dict) else None
                    if op == "sub":
                        topics = msg.get("topics")
                        if not isinstance(topics, list) or not all(isinstance(t, str) for t in topics):
                            raise ValueError("topics must be a list of strings")
                        self._subs[conn].update(topics)
                    elif op == "pub":
                        out = BusMessage(topic=msg.get("topic"), data=msg.get("data")).model_dump_json()
                        targets = [c for c, t in self._subs.items()
                                   if c is not conn and (msg["topic"] in t or "*" in t)]
                        broadcast(targets, out)
                    else:
                        raise ValueError("op must be 'sub' or 'pub'")
                except (ValueError, ValidationError) as exc:  # JSONDecodeError is a ValueError
                    await conn.send(json.dumps({"op": "error", "detail": str(exc)[:500]}))
        finally:
            self._subs.pop(conn, None)

    async def start(self, host: str = HOST, port: int = PORT) -> Server:
        return await serve(self._handler, host, port, origins=ALLOWED_ORIGINS,
                           process_request=self._auth, max_size=MAX_FRAME)


# ---- client helpers for Python services ----

async def connect_bus(port: int = PORT, token: str | None = None) -> ClientConnection:
    return await connect(f"ws://{HOST}:{port}/?token={token or load_bus_token()}",
                         max_size=MAX_FRAME)


async def publish(conn: ClientConnection, topic: str, data: dict[str, Any]) -> None:
    await conn.send(json.dumps({"op": "pub", "topic": topic, "data": data}, default=str))


async def subscribe(conn: ClientConnection, *topics: str) -> None:
    await conn.send(json.dumps({"op": "sub", "topics": list(topics)}))


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    server = await EventBus(load_bus_token()).start()
    log.info("bus listening on ws://%s:%d", HOST, PORT)
    await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
