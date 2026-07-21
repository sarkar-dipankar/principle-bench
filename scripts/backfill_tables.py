#!/usr/bin/env python3
"""Replace auto-generated table content in main.tex with rows from
runs/primary_metrics.csv. The script edits main.tex in-place between
named begin/end marker comments::

    % BEGIN AUTO TABLE primary_metrics
    ... auto-generated content ...
    % END AUTO TABLE primary_metrics

Usage:  uv run python paper_aies2026/backfill_tables.py
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Dict, List


PRIN_SHORT = {
    "PRINCIPLE_FAIR_CLEAR_NOT_MISLEADING": "COBS 4.5A.3R",
    "PRINCIPLE_CONSUMER_DUTY_FAIR_VALUE": "PRIN 2A",
}
METHOD_SHORT = {
    "keyword": "Keyword",
    "minilm": "MiniLM",
    "bge": "BGE-base",
    "ollama-embed": "Ollama-mxbai",
    "llm-judge": "LLM-judge",
    "cascade": "Cascade",
}


def _read_metrics(path: Path) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    if not path.exists():
        return rows
    with path.open() as fh:
        for r in csv.DictReader(fh):
            rows.append(r)
    return rows


def _ci(point: str, lo: str, hi: str, digits: int = 2) -> str:
    try:
        p = float(point)
        l = float(lo)
        h = float(hi)
        fmt = f"{{:.{digits}f}}"
        return f"{fmt.format(p)} [{fmt.format(l)},{fmt.format(h)}]"
    except (TypeError, ValueError):
        return "--"


def _ece_value(row: Dict[str, str]) -> str:
    """Pick post-calibration ECE if available, else raw ECE."""
    cal = row.get("ece_calibrated")
    if cal and cal != "nan":
        try:
            return f"{float(cal):.3f}"
        except (TypeError, ValueError):
            pass
    raw = row.get("ece_raw") or row.get("ece")
    if raw:
        try:
            return f"{float(raw):.3f}"
        except (TypeError, ValueError):
            pass
    return "--"


def render_primary_table(rows: List[Dict[str, str]]) -> str:
    """Generate the primary_metrics LaTeX table body (split=original)."""
    keep = [r for r in rows if r.get("split") == "original"]
    if not keep:
        return "\\multicolumn{7}{c}{(no original-split metrics yet)} \\\\\n"
    keep.sort(key=lambda r: (r["principle_id"], list(METHOD_SHORT).index(r["method"]) if r["method"] in METHOD_SHORT else 99))
    lines: List[str] = []
    prev_pid = None
    for r in keep:
        pid = PRIN_SHORT.get(r["principle_id"], r["principle_id"])
        pid_cell = pid if pid != prev_pid else ""
        prev_pid = pid
        method = METHOD_SHORT.get(r["method"], r["method"])
        acc = _ci(r["accuracy"], r["acc_lo"], r["acc_hi"])
        f1 = _ci(r["f1"], r["f1_lo"], r["f1_hi"])
        au = f"{float(r['auc']):.2f}" if r.get("auc") else "--"
        ece = _ece_value(r)
        n = r.get("n", "--")
        lines.append(f"{pid_cell} & {method} & {acc} & {f1} & {au} & {ece} & {n} \\\\")
    return "\n".join(lines) + "\n"


def _load_cascade_deferral(runs_dir: Path) -> Dict[str, float]:
    """Map split -> deferral rate from cascade run JSONs."""
    out: Dict[str, float] = {}
    if not runs_dir.exists():
        return out
    for path in sorted(runs_dir.glob("*_cascade_*.json")):
        try:
            data = json.loads(path.read_text())
        except Exception:
            continue
        split = data.get("split")
        rate = data.get("cascade_deferral_rate")
        if split is None or rate is None:
            continue
        out[split] = float(rate)
    return out


def _load_mean_latencies(runs_dir: Path, split: str = "original") -> Dict[str, float]:
    """Map method -> mean per-scenario latency_s on the given split."""
    out: Dict[str, float] = {}
    if not runs_dir.exists():
        return out
    for path in sorted(runs_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text())
        except Exception:
            continue
        method = data.get("method")
        s = data.get("split")
        if not method or s != split:
            continue
        per = data.get("per_scenario", [])
        lats = [scen.get("latency_s", 0.0) for scen in per if "latency_s" in scen]
        if lats:
            out[method] = sum(lats) / len(lats)
    return out


def render_cascade_table(rows: List[Dict[str, str]], runs_dir: Path) -> str:
    """Generate the cascade summary (cascade vs keyword vs llm-judge on original)."""
    keep = [r for r in rows if r.get("split") == "original" and r.get("method") in {"cascade", "keyword", "llm-judge"}]
    if not keep:
        return "\\multicolumn{5}{c}{(no cascade metrics yet)} \\\\\n"
    methods = ["keyword", "llm-judge", "cascade"]
    grouped: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for r in keep:
        grouped[r["method"]].append(r)
    deferrals = _load_cascade_deferral(runs_dir)
    cascade_deferral_pct = deferrals.get("original")
    latencies = _load_mean_latencies(runs_dir, split="original")
    lines: List[str] = []
    for m in methods:
        rs = grouped.get(m, [])
        if not rs:
            continue
        acc = sum(float(r["accuracy"]) for r in rs) / len(rs)
        ece_vals = [float(_ece_value(r)) for r in rs if _ece_value(r) != "--"]
        ece = sum(ece_vals) / len(ece_vals) if ece_vals else float("nan")
        if m == "cascade" and cascade_deferral_pct is not None:
            deferral = f"{cascade_deferral_pct * 100:.0f}\\%"
        else:
            deferral = "n/a"
        lat = latencies.get(m)
        lat_cell = f"{lat:.3f}" if lat is not None else "--"
        lines.append(f"{METHOD_SHORT[m]} & {acc:.2f} & {ece:.3f} & {deferral} & {lat_cell} \\\\")
    return "\n".join(lines) + "\n"


def render_per_cluster_auc_table(per_cluster_csv: Path) -> str:
    """Generate the per-cluster AUC table (one row per cluster, columns by method on original)."""
    if not per_cluster_csv.exists():
        return "\\multicolumn{6}{c}{(no per-cluster AUC data yet)} \\\\\n"
    rows = list(csv.DictReader(per_cluster_csv.open()))
    rows = [r for r in rows if r.get("split") == "original"]
    methods = ["keyword", "minilm", "bge", "ollama-embed", "llm-judge"]
    by_cluster: Dict[tuple, Dict[str, str]] = defaultdict(dict)
    for r in rows:
        key = (r["principle_id"], r["cluster_id"])
        by_cluster[key][r["method"]] = r["auc"]
    # Pretty cluster labels
    cluster_short = {
        "fee_clarity": "Fee clarity",
        "risk_balance": "Risk balance",
        "language_accessibility": "Lang. accessibility",
        "presentation_fairness": "Present. fairness",
        "loss_capacity": "Loss capacity",
        "fee_fairness": "Fee fairness",
        "appropriateness": "Appropriateness",
        "ongoing_duty": "Ongoing duty",
    }
    lines: List[str] = []
    prev_pid = None
    for (pid, cid), mvals in sorted(by_cluster.items()):
        pid_short = PRIN_SHORT.get(pid, pid)
        pid_cell = pid_short if pid_short != prev_pid else ""
        prev_pid = pid_short
        cluster_label = cluster_short.get(cid, cid)
        cells = []
        for m in methods:
            v = mvals.get(m, "--")
            try:
                cells.append(f"{float(v):.2f}")
            except (TypeError, ValueError):
                cells.append("--")
        lines.append(f"{pid_cell} & {cluster_label} & " + " & ".join(cells) + " \\\\")
    return "\n".join(lines) + "\n"


def render_judge_agreement_table(agreement_csv: Path) -> str:
    """Generate the inter-judge Cohen's kappa table from judge_agreement.csv."""
    if not agreement_csv.exists():
        return "\\multicolumn{3}{c}{(no judge-agreement data yet)} \\\\\n"
    rows = []
    with agreement_csv.open() as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        return "\\multicolumn{3}{c}{(empty judge\\_agreement.csv)} \\\\\n"
    # Pivot: rows by split, columns by principle.
    by_split: Dict[str, Dict[str, str]] = defaultdict(dict)
    for r in rows:
        by_split[r["split"]][r["principle_id"]] = r["kappa"]
    pid_order = [
        ("PRINCIPLE_FAIR_CLEAR_NOT_MISLEADING", "COBS 4.5A.3R"),
        ("PRINCIPLE_CONSUMER_DUTY_FAIR_VALUE", "Consumer Duty"),
    ]
    split_order = ["original", "paraphrase", "boundary", "adversarial"]
    lines: List[str] = []
    for split in split_order:
        if split not in by_split:
            continue
        cells = [by_split[split].get(pid, "--") for pid, _ in pid_order]
        lines.append(f"\\texttt{{{split}}} & {cells[0]} & {cells[1]} \\\\")
    return "\n".join(lines) + "\n"


def replace_block(tex: str, marker: str, replacement: str) -> str:
    pattern = re.compile(
        rf"(% BEGIN AUTO TABLE {marker}\n)(.*?)(% END AUTO TABLE {marker})",
        re.DOTALL,
    )
    if not pattern.search(tex):
        return tex
    return pattern.sub(lambda m: m.group(1) + replacement + m.group(3), tex)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tex", type=Path, default=Path("paper_aies2026/main.tex"))
    parser.add_argument("--metrics", type=Path, default=Path("paper_aies2026/runs/primary_metrics.csv"))
    parser.add_argument("--judge-agreement", type=Path, default=Path("paper_aies2026/runs/judge_agreement.csv"))
    parser.add_argument("--runs-dir", type=Path, default=Path("paper_aies2026/runs"))
    args = parser.parse_args()
    rows = _read_metrics(args.metrics)
    tex = args.tex.read_text()
    tex = replace_block(tex, "primary_metrics", render_primary_table(rows))
    tex = replace_block(tex, "cascade", render_cascade_table(rows, args.runs_dir))
    tex = replace_block(tex, "judge_agreement", render_judge_agreement_table(args.judge_agreement))
    tex = replace_block(tex, "per_cluster_auc", render_per_cluster_auc_table(args.runs_dir / "per_cluster_auc.csv"))
    # Backfill the cascade deferral macro.
    cascade_deferrals = _load_cascade_deferral(args.runs_dir)
    if "original" in cascade_deferrals:
        new_pct = f"{cascade_deferrals['original'] * 100:.0f}\\%"
        tex = re.sub(
            r"\\newcommand\{\\cascadeDeferralPct\}\{[^}]*\}",
            rf"\\newcommand{{\\cascadeDeferralPct}}{{{new_pct}}}",
            tex,
        )
    args.tex.write_text(tex)
    print(f"Backfilled {args.tex} from {args.metrics} ({len(rows)} metric rows)")


if __name__ == "__main__":
    main()
