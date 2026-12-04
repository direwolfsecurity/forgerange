#!/usr/bin/env python3
"""
PCAP exercises without a ForgeRange server (docs/design/pcap_exercises.md).

Write the scenario list for authors (the learn repo keeps a copy as
schema/pcap-scenarios.json; run this after adding or changing a scenario):

    python scripts/pcap_exercise.py manifest > ../learn/schema/pcap-scenarios.json

Try out an exercise from a learn repo checkout: check it, make one capture,
and print the questions with their answers and where they are.

    python scripts/pcap_exercise.py try ../learn/packs/pcap/pcap-arp-basics --seed 7 --out /tmp/arp.pcap

Every --seed gives a different capture, the same way every student try does.

Copy the capture engine (app/services/learn/pcap, standard library only) to
the learn repo, so authors and their AI can run real tries without
ForgeRange. Run it after any change to the engine, and commit both:

    python scripts/pcap_exercise.py export-kit ../learn/tools/pcapkit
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

from app.services.learn.packs import _refs  # noqa: E402
from app.services.learn.pcap import exercise as ex  # noqa: E402
from app.services.learn.pcap.registry import SCENARIOS, generate_for, scenario_for  # noqa: E402
from app.services.learn.pcap.scenarios import manifest  # noqa: E402
from app.services.learn.pcap.trace import pcap_bytes  # noqa: E402


def cmd_manifest(_: argparse.Namespace) -> int:
    print(json.dumps(manifest(SCENARIOS), indent=2))
    return 0


def cmd_try(args: argparse.Namespace) -> int:
    folder = Path(args.pack)
    doc = json.loads((folder / "exercise.json").read_text(encoding="utf-8"))
    settings, questions, errors = ex.check_exercise(doc, folder.name, _refs)
    if errors:
        for error in errors:
            print(f"ERROR {error}")
        return 1
    made = generate_for(scenario_for(settings), settings.get("options"), args.seed)
    print(f"{folder.name}: seed {args.seed}, {len(made.frames)} frames, options {made.options}\n")
    for frame in made.frames:
        print(f"  {frame.number:3}  {frame.source:17}  {frame.destination:17}  {frame.info}")
    print()
    for number, question in enumerate(questions, start=1):
        fact = made.facts[question["answer"]]
        print(f"{number}. {ex.render(question['ask'], made.facts)}")
        print(f"   answer: {fact.value}")
        if fact.frame:
            print(f"   where:  frame {fact.frame}, {fact.field}")
        if fact.filter:
            print(f"   filter: {fact.filter}")
        if question.get("hint"):
            print(f"   hint:   {ex.render(question['hint'], made.facts)}")
        print(f"   why:    {ex.render(question['explain'], made.facts)}\n")
    if args.out:
        Path(args.out).write_bytes(pcap_bytes(made.frames))
        print(f"wrote {args.out}")
    return 0


KIT_NOTE = """# pcapkit: ForgeRange's capture engine (a copy)

Copied from ForgeRange (`app/services/learn/pcap/`) by
`scripts/pcap_exercise.py export-kit`. Don't edit these files here: change
them in ForgeRange and copy them again, so the captures authors try are
the ones students get.

Standard library only (Python 3.10+). See `tools/pcap.py` and
PCAP-AUTHORING.md.
"""


def cmd_export_kit(args: argparse.Namespace) -> int:
    source = REPO_ROOT / "app" / "services" / "learn" / "pcap"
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
    sub.add_parser("manifest", help="print the scenario list for authors").set_defaults(run=cmd_manifest)
    try_it = sub.add_parser("try", help="check an exercise and show one try with its answers")
    try_it.add_argument("pack", help="a pack folder with exercise.json")
    try_it.add_argument("--seed", type=int, default=1)
    try_it.add_argument("--out", help="also write the capture here")
    try_it.set_defaults(run=cmd_try)
    kit = sub.add_parser("export-kit", help="copy the capture engine to the learn repo (tools/pcapkit)")
    kit.add_argument("folder")
    kit.set_defaults(run=cmd_export_kit)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
