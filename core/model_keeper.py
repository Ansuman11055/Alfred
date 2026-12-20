"""Free the GPU in performance mode.

Ollama keeps an idle model loaded for OLLAMA_KEEP_ALIVE (30 min). In performance mode the keeper
unloads it after IDLE_SEC of no use instead, so games and heavy apps get the VRAM.
"""
import logging
import threading
import time
from datetime import datetime

import httpx

log = logging.getLogger("alfred.keeper")

OLLAMA = "http://127.0.0.1:11434"
KEEP_ALIVE_SEC = 30 * 60  # must match OLLAMA_KEEP_ALIVE
IDLE_SEC = 120


def idle_seconds(expires_at: str, now: float, keep_alive_sec: int = KEEP_ALIVE_SEC) -> float:
    # Ollama sets expires_at = last use + keep_alive, so last use = expires_at - keep_alive.
    expires = datetime.fromisoformat(expires_at).timestamp()
    return now - (expires - keep_alive_sec)


def tick(client: httpx.Client) -> list[str]:
    from shared.vault import performance_mode
    if not performance_mode():
        return []
    unloaded = []
    for m in client.get(f"{OLLAMA}/api/ps", timeout=5).json().get("models", []):
        if idle_seconds(m["expires_at"], time.time()) > IDLE_SEC:
            client.post(f"{OLLAMA}/api/generate", json={"model": m["name"], "keep_alive": 0},
                        timeout=30)
            unloaded.append(m["name"])
            log.info("unloaded %s to free VRAM (performance mode)", m["name"])
    return unloaded


def start(interval_sec: int = 30) -> threading.Thread:
    def loop() -> None:
        with httpx.Client() as c:
            while True:
                try:
                    tick(c)
                except Exception as exc:  # noqa: BLE001 - Ollama down must not kill the server
                    log.debug("keeper tick failed: %s", exc)
                time.sleep(interval_sec)

    t = threading.Thread(target=loop, name="alfred-model-keeper", daemon=True)
    t.start()
    return t
