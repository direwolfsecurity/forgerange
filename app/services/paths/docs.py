"""Shape a path's Markdown for the person reading it."""

from __future__ import annotations

import re

# Sections only teachers see. A heading line like "## Instructor notes" starts
# one; the next heading of the same or a higher level ends it.
TEACHER_HEADINGS = {"instructor notes", "teacher notes"}
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")


def for_students(markdown: str) -> str:
    """The Markdown without its teacher-only sections."""
    out: list[str] = []
    skipping_level = 0
    in_code = False
    for line in markdown.splitlines():
        if FENCE.match(line):
            in_code = not in_code
        heading = None if in_code else HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            if skipping_level and level <= skipping_level:
                skipping_level = 0
            if not skipping_level and heading.group(2).strip().lower() in TEACHER_HEADINGS:
                skipping_level = level
        if not skipping_level:
            out.append(line)
    text = "\n".join(out).rstrip()
    return text + "\n" if text else ""
