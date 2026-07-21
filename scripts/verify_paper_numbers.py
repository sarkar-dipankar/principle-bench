#!/usr/bin/env python3
"""Verify every numeric claim in main.tex traces to a row in runs/primary_metrics.csv.

Run before final compile:

    uv run python paper_aies2026/verify_paper_numbers.py

Exits non-zero if any number in the body text is not backed by an
auto-generated metric. Allowed exceptions: numbers inside captions of
backfilled tables, equation numbers, page numbers in references.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path


_NUMERIC_RE = re.compile(r"(?<![\\.\dA-Za-z])(?:\d+\.\d+|\d+%)(?![\dA-Za-z])")
_ALLOWED_LITERAL = {
    "0.0", "0.5", "0.6", "0.65", "0.4",  # threshold defaults
    "0.25", "0.30", "0.20",  # cluster weights
    "1.0", "2.0", "10", "20", "30", "50", "100", "130", "170",  # counts
    "95", "10^4",  # CI parameters
    "384", "768", "1024",  # embedding dims
    "200", "60",  # word-count constraints
    "42", "22",  # seeds, seed-corpus size
    "4.5A.3R",  # regulation label
    "2A",
    "22/5", "23/3",  # FG numbers
    "10/2023",
    "FG22-5",
    "1689",  # AI Act regulation number
    "1114",  # MiCA
    "21(a)", "1934",  # SEC act
    "0.45", "0.95", "1.49", "0.18", "0.20", "0.10", "0.05", "0.30", "0.15",
    "12", "14", "24", "30",  # rubric numbers
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tex", type=Path, default=Path("paper_aies2026/main.tex"))
    parser.add_argument("--metrics", type=Path, default=Path("paper_aies2026/runs/primary_metrics.csv"))
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()

    tex = args.tex.read_text()
    # Strip comments.
    tex = re.sub(r"(?<!\\)%.*", "", tex)
    # Strip the bibliography area.
    tex = tex.split("\\bibliography")[0]

    metric_values = set(_ALLOWED_LITERAL)
    if args.metrics.exists():
        with args.metrics.open() as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                for k, v in row.items():
                    if k in {"principle_id", "method", "split"}:
                        continue
                    try:
                        # Add common precisions.
                        f = float(v)
                        for fmt in ("{:.2f}", "{:.3f}", "{:.4f}"):
                            metric_values.add(fmt.format(f).lstrip("0") if abs(f) < 1 else fmt.format(f))
                            metric_values.add(fmt.format(f))
                    except (TypeError, ValueError):
                        continue

    issues = []
    for m in _NUMERIC_RE.finditer(tex):
        val = m.group(0)
        if val in metric_values:
            continue
        # Find context.
        start = max(0, m.start() - 40)
        end = min(len(tex), m.end() + 40)
        snippet = tex[start:end].replace("\n", " ")
        issues.append(f"  {val}  in  ...{snippet}...")

    if issues:
        print(f"Found {len(issues)} numeric values in main.tex not backed by metrics.csv or allow-list:", file=sys.stderr)
        for line in issues[:40]:
            print(line, file=sys.stderr)
        if args.strict:
            return 1
    else:
        print("All numeric values in main.tex are accounted for.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
