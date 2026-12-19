"""CAD adapters. cad/registry.json lists them; adding one is a folder plus one entry there."""
import json
from pathlib import Path

from shared.schemas.cad import CadAdapterManifest

REGISTRY = Path(__file__).with_name("registry.json")
PROJECTS = Path.home() / "CAD_Projects"


def adapters() -> list[CadAdapterManifest]:
    entries = [CadAdapterManifest(**e) for e in json.loads(REGISTRY.read_text(encoding="utf-8"))]
    return [a for a in entries if a.enabled]


def tool_kinds() -> dict[str, str]:
    """Every enabled CAD tool and its kind (read / create / write), for the gateway."""
    return {name: kind for a in adapters() for name, kind in a.tools.items()}
