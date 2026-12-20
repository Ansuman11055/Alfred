"""Start OpenJarvis's server with Alfred's agent, tools and config.

    uv run python -m core.server            (same options as `jarvis serve`)
"""
import os
import sys
from pathlib import Path

def _config() -> str:
    """openjarvis.toml with the user's time zone (from setup) written in; kept in the vault."""
    import re

    from shared.vault import address, tz_name, use_address, vault_dir
    text = (Path(__file__).parent / "config" / "openjarvis.toml").read_text(encoding="utf-8")
    out = vault_dir() / "openjarvis.alfred.toml"
    out.parent.mkdir(parents=True, exist_ok=True)
    text = use_address(text, address())  # the persona's "sir" becomes the user's own word
    out.write_text(re.sub(r'(?m)^timezone = ".*"$', f'timezone = "{tz_name()}"', text), encoding="utf-8")
    return str(out)


os.environ.setdefault("OPENJARVIS_CONFIG", _config())

from openjarvis.cli.serve import serve

import core.agent  # registers the "alfred" agent (needed even though the name looks unused)
import core.memory  # registers the "alfred" fact store
import core.tools  # noqa: F401  registers Alfred's tools

if __name__ == "__main__":
    from core import model_keeper, streaming
    model_keeper.start()
    streaming.install()
    serve.main(args=sys.argv[1:], prog_name="alfred-server")
