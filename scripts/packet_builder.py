#!/usr/bin/env python3
"""
Packet builder without a ForgeRange server (docs/design/packet_builder.md).

Write the list of layers, fields and choices for authors (the learn repo
keeps a copy as schema/packet-builder.json; run this after changing
app/services/learn/packets/fields.py):

    python scripts/packet_builder.py reference > ../learn/schema/packet-builder.json

Try out a pack from a learn repo checkout: check it and print one try,
answers included. Every --seed gives different values, like every student try.

    python scripts/packet_builder.py try ../learn/packs/packets/packets-tcp-handshake --seed 7

Copy the engine (app/services/learn/packets, standard library only) to the
learn repo, so authors and their AI run the same checks without ForgeRange.
Run it after any change to the engine, and commit both:

    python scripts/packet_builder.py export-kit ../learn/tools/packetkit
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

from app.services.learn.packets import builder as pb  # noqa: E402
from app.services.learn.packets.fields import reference  # noqa: E402
from app.services.learn.packs import _refs  # noqa: E402


def cmd_reference(_: argparse.Namespace) -> int:
    print(json.dumps({"engine": pb.TAG, **reference()}, indent=2))
    return 0


def cmd_try(args: argparse.Namespace) -> int:
    folder = Path(args.pack)
    doc = json.loads((folder / "builder.json").read_text(encoding="utf-8"))
    settings, puzzles, errors = pb.check_builder(doc, folder.name, _refs)
    if errors:
        for error in errors:
            print(f"ERROR {error}")
        return 1
    print(pb.text_view(pb.make_try(settings, puzzles, args.seed)))
    return 0


KIT_NOTE = """# packetkit: ForgeRange's packet builder engine (a copy)

Copied from ForgeRange (`app/services/learn/packets/`) by
`scripts/packet_builder.py export-kit`. Don't edit these files here: change
them in ForgeRange and copy them again, so the checks authors run are the
ones ForgeRange runs.

Standard library only (Python 3.10+). See `tools/packets.py` and
PACKET-BUILDER-AUTHORING.md.
"""


def cmd_export_kit(args: argparse.Namespace) -> int:
    source = REPO_ROOT / "app" / "services" / "learn" / "packets"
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
    sub.add_parser("reference", help="print the layers and fields for authors").set_defaults(run=cmd_reference)
    try_it = sub.add_parser("try", help="check a pack and show one try with its answers")
    try_it.add_argument("pack", help="a pack folder with builder.json")
    try_it.add_argument("--seed", type=int, default=1)
    try_it.set_defaults(run=cmd_try)
    kit = sub.add_parser("export-kit", help="copy the engine to the learn repo (tools/packetkit)")
    kit.add_argument("folder")
    kit.set_defaults(run=cmd_export_kit)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
