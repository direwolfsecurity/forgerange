#!/usr/bin/env python3
"""
Render a lab without a ForgeRange server (docs/design/lab_renderer.md).

The generic copy: example values and example flags. Safe to print or share.

    python scripts/render_lab.py config/labs/pcap_basic_auth --step 1 --out /tmp/lab

One copy per student, from a class list CSV. The CSV needs a "student"
column (an alias, never a real name) plus a column for every class_list
value the lab uses (for example "seat" and "seat_ip"). The secret comes from
the FORGERANGE_LAB_SECRET environment variable (16 characters or more), so
students can't work out each other's flags.

    export FORGERANGE_LAB_SECRET='...'
    python scripts/render_lab.py config/labs/pcap_basic_auth --level novice \\
        --class-list class.csv --event lab4 --out /tmp/lab4

That writes OUT/<student>/ for each student, plus OUT/answer-key.json.
The answer key holds every flag: keep it away from students and out of git.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.services.lab_render import LabError, load_lab, render, render_example, step_for_level  # noqa: E402
from app.services.lab_seed import SeedError, SeedKey  # noqa: E402

SCALES = REPO_ROOT / "config" / "difficulty" / "scales.json"
_STUDENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,40}$")


def write_copy(folder: Path, rendered) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "handout.md").write_text(rendered.handout, encoding="utf-8")
    for name, data in rendered.files.items():
        (folder / name).write_bytes(data)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("lab", help="the lab folder (holds lab.json and lab.md)")
    which = ap.add_mutually_exclusive_group()
    which.add_argument("--step", type=int, help="instruction step, 1 (exact commands) to 5 (outcome only)")
    which.add_argument("--level", help="Dreyfus level, for example novice or expert")
    ap.add_argument("--class-list", help="CSV with a 'student' column: one copy per student")
    ap.add_argument("--event", help="a name for this class or exercise (needed with --class-list)")
    ap.add_argument("--out", required=True, help="folder to write into")
    args = ap.parse_args(argv)

    try:
        lab = load_lab(args.lab)
        if args.level:
            step = step_for_level(args.level, json.loads(SCALES.read_text(encoding="utf-8")))
        else:
            step = args.step or 1
        out = Path(args.out)

        if not args.class_list:
            write_copy(out, render_example(lab, step))
            print(f"Wrote the generic copy of {lab.key} (step {step}) to {out}")
            return 0

        if not args.event:
            ap.error("--class-list needs --event")
        secret = os.environ.get("FORGERANGE_LAB_SECRET", "").encode("utf-8")
        if len(secret) < 16:
            ap.error("set FORGERANGE_LAB_SECRET (16 characters or more) to render per-student copies")

        with open(args.class_list, newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
        if not rows or "student" not in rows[0]:
            ap.error("the class list needs a 'student' column")

        key_out = {}
        for row in rows:
            student = (row.get("student") or "").strip()
            if not _STUDENT.match(student):
                ap.error(f"bad student name {student!r}: use an alias of letters, digits, . _ or -")
            key = SeedKey(event=args.event, participant=student, lab_key=lab.key)
            context = {"class_list": {k.strip(): (v or "").strip() for k, v in row.items() if k}}
            rendered = render(lab, step, key, secret, context)
            write_copy(out / student, rendered)
            key_out[student] = rendered.answer_key
        (out / "answer-key.json").write_text(json.dumps(key_out, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {len(rows)} copies of {lab.key} (step {step}) to {out}")
        print(f"The answer key is {out / 'answer-key.json'}. Keep it away from students.")
        return 0
    except (LabError, SeedError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
