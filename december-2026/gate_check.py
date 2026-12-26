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
if name == "ndSixtyFlips":
    # reader-facing names for the manuscript sentence; fails if a verdict changes that has no name here
    NAMES = {"E8 SHED p99 at": "the E8 prediction on SHED's tail", "E9 Duty floor 0.4": "the E9 floor prediction",
             "F F4": "F4", "F F5": "F5", "H H3: DVFS+DROP completes": "H3"}
    def nm(i):
        key = lab(ra[i], a[i], b[i]).rsplit(": ", 1)[0]
        if key == "F F3":
            return "F3 in cells (a) and (b)" if "cells (a), (b)" in ra[i] else "F3 in cell (c)"
        return NAMES[key]
    def join(v):
        return v[0] if len(v) == 1 else ", ".join(v[:-1]) + " and " + v[-1]
    fail = [nm(i) for i in changed if b[i].startswith("FAILED")]
    conf = [nm(i) for i in changed if b[i].startswith("CONFIRMED")]
    assert len(fail) + len(conf) == len(changed)
    W = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    txt = f"{W[len(changed)]} verdict{'s' if len(changed) != 1 else ''}"
    parts = ([f"{join(fail)} becomes failed" if len(fail) == 1 else f"{join(fail)} become failed"] if fail else []) + \
            ([f"{join(conf)} becomes confirmed" if len(conf) == 1 else f"{join(conf)} become confirmed"] if conf else [])
    print(f"\\newcommand{{\\{name}}}{{{txt}{': ' if parts else ''}{', and '.join(parts)}}}")
    sys.exit()
txt = "no verdict" if not changed else f"{len(changed)} verdict{'s' if len(changed) > 1 else ''} ({'; '.join(lab(ra[i], a[i], b[i]) for i in changed)})"
print(f"\\newcommand{{\\{name}}}{{{txt}}}")
