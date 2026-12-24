#!/usr/bin/env python3
"""Compare the verdict column of numbers_dec.tex with and without the gate-failed runs; print one macro."""
import re, sys


def verdicts(path):
    s = open(path, encoding="utf-8").read()
    body = s.split("\\newcommand{\\ndTableVerdicts}{%")[1].split("\n}")[0]
    rows = [r for r in body.split("\\\\") if "&" in r]
    return [r.split("&")[-1].strip() for r in rows]


a, b = verdicts(sys.argv[1]), verdicts(sys.argv[2])
name = sys.argv[3] if len(sys.argv) > 3 else "ndGateExclChanges"
changed = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
rows = [r for r in open(sys.argv[1], encoding="utf-8").read().split("\\newcommand{\\ndTableVerdicts}{%")[1].split("\n}")[0].split("\\\\") if "&" in r]
txt = "no verdict" if not changed else f"{len(changed)} verdict{'s' if len(changed) > 1 else ''} ({'; '.join(rows[i].split('&')[0].strip() + ' ' + rows[i].split('&')[1].strip()[:40] for i in changed)})"
print(f"\\newcommand{{\\{name}}}{{{txt}}}")
