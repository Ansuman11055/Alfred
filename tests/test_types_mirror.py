"""types.ts must declare every field of every Python model (catches drift between HUD and services)."""
import re
from pathlib import Path

import pytest
from pydantic import BaseModel

from shared.schemas import cad, events, security, tutor

TS = (Path(__file__).parents[1] / "shared" / "schemas" / "types.ts").read_text(encoding="utf-8")
MODELS = [obj for mod in (events, security, cad, tutor) for obj in vars(mod).values()
          if isinstance(obj, type) and issubclass(obj, BaseModel) and obj is not BaseModel
          and obj.__module__ == mod.__name__]


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.__name__)
def test_ts_interface_matches(model):
    m = re.search(rf"export interface {model.__name__} \{{(.*?)\n\}}", TS, re.DOTALL)
    assert m, f"types.ts has no interface {model.__name__}"
    ts_fields = set(re.findall(r"^\s*(\w+):", m.group(1), re.MULTILINE))
    assert ts_fields == set(model.model_fields), f"{model.__name__} fields differ"
