"""Best-effort publisher to the local event bus: the voice loop must keep working without it."""
import json
import logging

from websockets.sync.client import connect

from shared.bus import HOST, PORT
from shared.vault import load_bus_token

log = logging.getLogger("alfred.voice.bus")


class BusClient:
    def __init__(self) -> None:
        self._ws = None

    def publish(self, topic: str, data: dict) -> None:
        try:
            if self._ws is None:
                self._ws = connect(f"ws://{HOST}:{PORT}/?token={load_bus_token()}", open_timeout=1)
            self._ws.send(json.dumps({"op": "pub", "topic": topic, "data": data}, default=str))
        except Exception as exc:  # noqa: BLE001 - bus down: drop the event, retry next time
            log.debug("bus publish failed: %s", exc)
            self._ws = None
