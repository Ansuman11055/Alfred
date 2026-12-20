"""Vault location and the bus token. The vault is shared with OpenJarvis (~/.openjarvis)."""
import os
import secrets
from pathlib import Path


def vault_dir() -> Path:
    # Same override OpenJarvis honours, so both always agree on one vault.
    return Path(os.environ.get("OPENJARVIS_HOME") or Path.home() / ".openjarvis")


PERF_FLAG = vault_dir() / "performance_mode"  # exists while performance mode is on


def performance_mode() -> bool:
    return PERF_FLAG.exists()


DEFAULT_SETTINGS = Path(__file__).resolve().parents[1] / "core" / "config" / "alfred.toml"


def settings() -> dict:
    """Alfred's own settings (location, news feeds): the user's vault/alfred.toml, which setup
    writes; the first run copies the defaults from core/config/alfred.toml."""
    import shutil
    import tomllib
    path = vault_dir() / "alfred.toml"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DEFAULT_SETTINGS, path)
    return tomllib.loads(path.read_text(encoding="utf-8"))


def address() -> str:
    """How Alfred addresses the user ([user] address in alfred.toml): "sir" unless setup changed it."""
    return settings().get("user", {}).get("address") or "sir"


def use_address(text: str, word: str) -> str:
    """Swap Alfred's built-in "sir" for the user's own address word, keeping a capital letter."""
    import re
    if word.lower() == "sir":
        return text
    return re.sub(r"\bsir\b", lambda m: word[0].upper() + word[1:] if m.group()[0] == "S" else word,
                  text, flags=re.IGNORECASE)


def tz_name() -> str:
    """The user's IANA time zone, e.g. "Asia/Kolkata" (setup finds it from the city)."""
    return settings().get("location", {}).get("timezone") or "UTC"


def local_tz():
    from zoneinfo import ZoneInfo
    return ZoneInfo(tz_name())


def load_bus_token() -> str:
    """Return the bus token, creating it on first use.

    Any local process of this user can read it; web pages cannot. That is what stops a
    malicious site from approving permission requests over ws://127.0.0.1.
    """
    path = vault_dir() / "bus.token"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "x", encoding="utf-8") as f:  # 'x': never overwrite a racing creator
            f.write(secrets.token_urlsafe(32))
    except FileExistsError:
        pass
    token = path.read_text(encoding="utf-8").strip()
    if not token:
        raise RuntimeError(f"{path} is empty; delete it and restart to regenerate")
    return token
