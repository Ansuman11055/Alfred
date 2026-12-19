"""Show or change Alfred's trust level (until voice and the HUD can do it).

    uv run python scripts/trust.py show
    uv run python scripts/trust.py set L2
    uv run python scripts/trust.py set L3 [--ttl 300]    # auto-reverts to L1 after ttl seconds
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.security.audit import AuditLog
from core.security.policy import LEVELS, Policy


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show")
    s = sub.add_parser("set")
    s.add_argument("level", choices=LEVELS)
    s.add_argument("--ttl", type=int, help="L3 only: seconds before reverting to L1")
    a = ap.parse_args()

    policy = Policy()
    if a.cmd == "set":
        before = policy.active().level
        policy.set_level(a.level, a.ttl)
        AuditLog().write(trust_level=a.level, agent_name="USER", tool_name="trust.set",
                         target=f"{before} -> {a.level}", decision="allowed", decided_by="terminal")
    p = policy.active()
    left = f" (reverts to L1 in {p.l3_expires_in_sec}s)" if p.l3_expires_in_sec else ""
    print(f"Trust level: {p.level}{left}")
    print(f"  folders: {', '.join(str(d) for d in p.allowed_dirs) or 'none'}")
    print(f"  web: {p.allow_web_search}   apps: {', '.join(p.allowed_apps) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
