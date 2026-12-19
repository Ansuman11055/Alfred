import asyncio
import json

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from shared.bus import EventBus, connect_bus, publish, subscribe

TOKEN = "test-token"


@pytest.fixture
async def port():
    server = await EventBus(TOKEN).start(port=0)
    yield server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()


async def test_pub_sub_fan_out(port):
    sub = await connect_bus(port, TOKEN)
    other = await connect_bus(port, TOKEN)
    pub = await connect_bus(port, TOKEN)
    await subscribe(sub, "permission.request")
    await subscribe(other, "voice")
    await asyncio.sleep(0.05)  # let the sub frames land before publishing
    await publish(pub, "permission.request", {"request_id": "r1"})
    msg = json.loads(await asyncio.wait_for(sub.recv(), 2))
    assert msg["topic"] == "permission.request" and msg["data"] == {"request_id": "r1"}
    with pytest.raises(asyncio.TimeoutError):  # wrong topic gets nothing
        await asyncio.wait_for(other.recv(), 0.2)
    for c in (sub, other, pub):
        await c.close()


async def test_rejects_bad_token(port):
    with pytest.raises(InvalidStatus):
        await connect_bus(port, "wrong")


async def test_rejects_foreign_web_origin(port):
    # A random website must not be able to approve requests over localhost.
    with pytest.raises(InvalidStatus):
        await connect(f"ws://127.0.0.1:{port}/?token={TOKEN}", origin="https://evil.example")


async def test_malformed_and_unknown_topic_get_error(port):
    c = await connect_bus(port, TOKEN)
    for frame in ("not json", json.dumps({"op": "pub", "topic": "nope", "data": {}})):
        await c.send(frame)
        assert json.loads(await asyncio.wait_for(c.recv(), 2))["op"] == "error"
    await c.close()
