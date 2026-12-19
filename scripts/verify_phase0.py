"""Phase 0 exit gate. Exits 0 only if every check passes.

Run from alfred-root:  uv run python scripts/verify_phase0.py
"""
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shared.vault import vault_dir

results = []


def check(name, fn):
    try:
        ok, detail = fn()
    except Exception as exc:  # noqa: BLE001 - a crashing check is a failing check
        ok, detail = False, f"{type(exc).__name__}: {exc}"
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{' - ' + detail if detail else ''}")


def python_version():
    v = sys.version_info
    return (3, 11) <= v[:2] < (3, 13), f"{v.major}.{v.minor}.{v.micro}"


def lockfile():
    if not (ROOT / "uv.lock").exists():
        return False, "uv.lock missing"
    r = subprocess.run(["uv", "lock", "--check"], cwd=ROOT, capture_output=True, text=True, check=False)
    return r.returncode == 0, (r.stderr or r.stdout).strip().splitlines()[-1] if r.returncode else ""


def vault():
    v = vault_dir()
    missing = [d for d in ("voices", "models", "library/civil_codes") if not (v / d).is_dir()]
    if missing:
        return False, f"missing in {v}: {missing} (run scripts/init_vault.ps1)"
    policy = tomllib.loads((v / "permissions.toml").read_text(encoding="utf-8"))
    ok = policy["general"]["default_deny"] is True and set(policy["profiles"]) == {"L0", "L1", "L2", "L3"}
    ok = ok and not any(p.get("allow_host_shell") for p in policy["profiles"].values())
    return ok, str(v)


def tests():
    r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT, capture_output=True, text=True, check=False)
    return r.returncode == 0, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:]


check("Python 3.11/3.12", python_version)
check("uv.lock in sync with pyproject", lockfile)
check("vault structure + default-deny policy", vault)
check("schema round-trip, types.ts mirror, bus tests", tests)

sys.exit(0 if all(results) else 1)
