#!/usr/bin/env python3
"""Compare the verdict column of two numbers_dec.tex files (e.g. with and without gate-flagged runs).
Prints one LaTeX macro naming the verdicts that change. Usage: gate_check.py <a.tex> <b.tex> [macro]"""
import sys


def table(path):
    s = open(path, encoding="utf-8").read()
    body = s.split("\\newcommand{\\ndTableVerdicts}{%")[1].split("\n}")[0]
    return [r for r in body.split("\\\\") if "&" in r]


def lab(row, x, y):
    blk, crit = row.split("&")[0].strip(), row.split("&")[1].strip()
    if crit[:2] in ("F1", "F2", "F3", "F4", "F5", "G1"):
        cid = crit.split(":")[0]
    else:
        cid = " ".join(crit.split()[:3]).rstrip(",:")
    return f"{blk} {cid.replace(chr(92), '')}: {x.split(' ')[0].lower()} to {y.split(' ')[0].lower()}"


ra, rb = table(sys.argv[1]), table(sys.argv[2])
assert len(ra) == len(rb), "verdict tables differ in length"
a = [r.split("&")[-1].strip() for r in ra]
b = [r.split("&")[-1].strip() for r in rb]
name = sys.argv[3] if len(sys.argv) > 3 else "ndGateExclChanges"
changed = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
txt = "no verdict" if not changed else f"{len(changed)} verdict{'s' if len(changed) > 1 else ''} ({'; '.join(lab(ra[i], a[i], b[i]) for i in changed)})"
print(f"\\newcommand{{\\{name}}}{{{txt}}}")
