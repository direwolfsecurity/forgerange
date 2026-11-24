#!/usr/bin/env python3
"""
Show what each Dreyfus level resolves to for an experience profile: the
instruction level and environment complexity (with their written definitions),
the transforms that would be deployed, and the instruction text a learner would
see. Read-only: no database, no network. This is exactly the snapshot a session
records and the completion report cites.

    python scripts/show_framing.py                       # every level
    python scripts/show_framing.py --level expert
    python scripts/show_framing.py --key network_service_identification --ip 10.13.13.50
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.services.experience_profile import LEVELS, DescriptorError, render_instruction, resolve  # noqa: E402
from app.services.session_framing import load_descriptors  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--key", default="network_service_identification", help="profile folder under config/experiences/")
    ap.add_argument("--perspective", default="offensive")
    ap.add_argument("--level", choices=LEVELS, help="one level (default: all)")
    ap.add_argument("--ip", default="10.13.13.50", help="sample target IP for the instruction text")
    ap.add_argument("--cidr", default="10.13.13.0/24", help="sample network for the instruction text")
    ap.add_argument("--json", action="store_true", help="print the raw snapshots")
    args = ap.parse_args(argv)

    try:
        profile, scales = load_descriptors(args.key)
        snaps = [
            resolve(profile, scales, perspective=args.perspective, level=lvl)
            for lvl in ([args.level] if args.level else [l for l in LEVELS if l in profile["levels"]])
        ]
    except DescriptorError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(snaps, indent=2))
        return 0

    variables = {"target_ip": args.ip, "network_cidr": args.cidr,
                 "target_host": "target-01", "service_port": "?"}
    print(f"{profile['experience_key']}  ({profile['skill']})")
    print(f"perspective: {args.perspective}   scales {scales['version']}   profile {profile['version']}\n")
    for s in snaps:
        print(f"=== {s['level'].upper().replace('_', ' ')}   instruction {s['instruction_level']} · environment {s['environment_level']}   [{s['descriptor_hash'][:12]}]")
        print(f"  instruction {s['instruction_level']}: {s['instruction_definition']}")
        print(f"  environment {s['environment_level']}: {s['environment_definition']}")
        print("  deployed transforms:")
        for t in s["transforms"]:
            params = ", ".join(f"{k}={v}" for k, v in t.items() if k != "op")
            print(f"    - {t['op']}({params})")
        hint = "  (hints available)" if s["instruction"].get("hints") else ""
        print(f"  learner sees: {render_instruction(s['instruction'], variables)}{hint}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
