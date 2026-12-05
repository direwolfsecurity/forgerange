#!/usr/bin/env python3
"""
Network map exercises without a ForgeRange server
(docs/design/network_map_exercises.md).

Try a map from a learn repo checkout: check it, make one try, and print
the map's addresses and every question with its answer (read maps), or
the goals and whether the solution meets them (build maps).

    python scripts/netmap_exercise.py try ../learn/packs/netmap/netmap-team-network --seed 7

Every --seed gives different addresses, the same way every student try does.

Copy the engine (app/services/learn/netmap, standard library only) to the
learn repo, so authors and their AI can run real tries without ForgeRange.
Run it after any change to the engine, and commit both:

    python scripts/netmap_exercise.py export-kit ../learn/tools/netmapkit
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.services.learn.netmap.build import evaluate  # noqa: E402
from app.services.learn.netmap.check import check_map, render  # noqa: E402
from app.services.learn.netmap.readmap import make  # noqa: E402
from app.services.learn.packs import _refs  # noqa: E402


def cmd_try(args: argparse.Namespace) -> int:
    folder = Path(args.pack)
    doc = json.loads((folder / "map.json").read_text(encoding="utf-8"))
    settings, items, errors = check_map(doc, folder.name, _refs)
    if errors:
        for error in errors:
            print(f"ERROR {error}")
        return 1
    if settings["mode"] == "build":
        results = evaluate(settings, items, settings["solution"])
        for goal in items:
            print(f"[{'ok' if results[goal['id']] else '--'}] {goal['text']}")
        return 0
    made = make(settings, args.seed)
    print(f"{folder.name}: seed {args.seed}, values {made.values}\n")
    for net_id, net in made.networks.items():
        print(f"  network {net_id:12} {net['cidr']}")
    for dev in made.devices:
        ports = ", ".join(f"{p.net} {p.ip}/{p.prefix}" for p in dev.ports)
        print(f"  {dev.name:12} {dev.kind:9} {dev.zone or '-':8} {ports}")
    print()
    for number, question in enumerate(items, start=1):
        fact = made.facts[question["answer"]]
        print(f"{number}. {render(question['ask'], made.facts)}")
        print(f"   answer: {fact.shown}")
        if question.get("hint"):
            print(f"   hint:   {render(question['hint'], made.facts)}")
        print(f"   why:    {render(question['explain'], made.facts)}\n")
    return 0


KIT_NOTE = """# netmapkit: ForgeRange's network map engine (a copy)

Copied from ForgeRange (`app/services/learn/netmap/`) by
`scripts/netmap_exercise.py export-kit`. Don't edit these files here:
change them in ForgeRange and copy them again, so the maps authors try
are the ones students get.

Standard library only (Python 3.10+). See `tools/netmap.py` and
NETMAP-AUTHORING.md.
"""


def cmd_export_kit(args: argparse.Namespace) -> int:
    source = REPO_ROOT / "app" / "services" / "learn" / "netmap"
    target = Path(args.folder)
    target.mkdir(parents=True, exist_ok=True)
    for old in target.glob("*.py"):
        old.unlink()
    for path in sorted(source.glob("*.py")):
        shutil.copyfile(path, target / path.name)
    (target / "README.md").write_text(KIT_NOTE, encoding="utf-8")
    print(f"copied {len(list(source.glob('*.py')))} files to {target}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    try_it = sub.add_parser("try", help="check a map and show one try with its answers")
    try_it.add_argument("pack", help="a pack folder with map.json")
    try_it.add_argument("--seed", type=int, default=1)
    try_it.set_defaults(run=cmd_try)
    kit = sub.add_parser("export-kit", help="copy the engine to the learn repo (tools/netmapkit)")
    kit.add_argument("folder")
    kit.set_defaults(run=cmd_export_kit)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
