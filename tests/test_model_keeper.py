from datetime import UTC, datetime, timedelta

from core import model_keeper


def expires(last_use: datetime) -> str:
    return (last_use + timedelta(seconds=model_keeper.KEEP_ALIVE_SEC)).isoformat()


def test_idle_seconds_from_expiry():
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    last = now - timedelta(minutes=3)
    assert round(model_keeper.idle_seconds(expires(last), now.timestamp())) == 180


class FakeClient:
    def __init__(self, idle_min):
        last = datetime.now(UTC) - timedelta(minutes=idle_min)
        self.models = [{"name": "gemma4:e4b", "expires_at": expires(last)}]
        self.unloaded = []

    def get(self, url, timeout=None):
        return type("R", (), {"json": lambda _s: {"models": self.models}})()

    def post(self, url, json=None, timeout=None):
        self.unloaded.append(json)


def test_unloads_only_when_cad_running_and_idle(monkeypatch):
    import shared.vault
    monkeypatch.setattr(shared.vault, "performance_mode", lambda: False)  # not the real switch
    monkeypatch.setattr(model_keeper, "cad_running", lambda: True)
    assert model_keeper.tick(FakeClient(idle_min=3)) == ["gemma4:e4b"]
    assert model_keeper.tick(FakeClient(idle_min=1)) == []  # recently used: keep
    monkeypatch.setattr(model_keeper, "cad_running", lambda: False)
    assert model_keeper.tick(FakeClient(idle_min=20)) == []  # no CAD: 30-min rule applies
