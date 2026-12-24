#!/usr/bin/env python3
"""Compare the verdict column of numbers_dec.tex with and without the gate-failed runs; print one macro."""
import re, sys


def verdicts(path):
    s = open(path, encoding="utf-8").read()
    body = s.split("\\newcommand{\\ndTableVerdicts}{%")[1].split("\n}")[0]
    rows = [r for r in body.split("\\\\") if "&" in r]
    return [r.split("&")[-1].strip() for r in rows]


a, b = verdicts(sys.argv[1]), verdicts(sys.argv[2])
changed = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
txt = "no verdict" if not changed else f"{len(changed)} verdict{'s' if len(changed) > 1 else ''} (rows {', '.join(str(i + 1) for i in changed)})"
print(f"\\newcommand{{\\ndGateExclChanges}}{{{txt}}}")
