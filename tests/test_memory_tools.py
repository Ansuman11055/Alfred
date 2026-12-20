from core.memory import AlfredFactStore
from core.tools import memory_tools


def test_forget_removes_only_matching_facts(tmp_path):
    store = AlfredFactStore(tmp_path / "facts.jsonl")
    for t in ("User likes Spotify", "User uses a standing desk", "Spotify playlist is lo-fi"):
        store.add(t)
    assert memory_tools.forget("spotify", store) == 2
    assert [f.text for f in AlfredFactStore(tmp_path / "facts.jsonl").list()] == ["User uses a standing desk"]
    assert memory_tools.forget("", store) == 0
