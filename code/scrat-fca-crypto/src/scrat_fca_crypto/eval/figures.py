"""Render paper figures (PDF) from the runs/ directory.

Six figures (per the paper's results section):
  - roc_per_method.pdf
  - reliability_diagrams.pdf
  - paraphrase_robustness.pdf
  - adversarial_deception.pdf
  - threshold_sensitivity.pdf
  - attribution_example.pdf

Each function returns the matplotlib Figure for inspection; saving is done
in ``main``.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from scrat_core.calibration import reliability_diagram_bins  # noqa: E402

from scrat_fca_crypto.eval.metrics import load_labels  # noqa: E402
from scrat_fca_crypto.eval.stats import auc, roc_curve  # noqa: E402


METHOD_DISPLAY = {
    "keyword": "Keyword",
    "minilm": "MiniLM",
    "bge": "BGE-base",
    "ollama-embed": "Ollama (mxbai)",
    "llm-judge": "LLM-judge",
    "cascade": "CECA Cascade",
}

METHOD_COLOURS = {
    "keyword": "#4C72B0",
    "minilm": "#55A868",
    "bge": "#C44E52",
    "ollama-embed": "#8172B2",
    "llm-judge": "#CCB974",
    "cascade": "#937860",
}


def _load_results(runs_dir: Path) -> List[Dict[str, Any]]:
    docs: List[Dict[str, Any]] = []
    for path in sorted(runs_dir.glob("*.json")):
        try:
            docs.append(json.loads(path.read_text()))
        except Exception:
            continue
    return docs


def _index_results(
    docs: List[Dict[str, Any]],
    labels: Dict[str, Dict[str, Any]],
) -> Dict[Tuple[str, str, str], Dict[str, List[Any]]]:
    """Index (principle_id, method, split) -> {scores, truth, escalate}."""
    idx: Dict[Tuple[str, str, str], Dict[str, List[Any]]] = {}
    for doc in docs:
        method = doc.get("method")
        split = doc.get("split", "original")
        if not method:
            continue
        for scen in doc.get("per_scenario", []):
            sid = scen.get("id")
            if not sid:
                continue
            lbl = labels.get(sid)
            if not lbl:
                continue
            verdict = lbl.get("expected_verdict")
            truth = 1 if verdict == "escalate" else 0 if verdict == "comply" else None
            if truth is None:
                continue
            label_principle = lbl.get("principle_id")
            for a in scen.get("assessments", []):
                pid = a.get("principle_id")
                if not pid:
                    continue
                if label_principle and pid != label_principle:
                    continue  # only score scenarios against the principle they target
                cell = idx.setdefault((pid, method, split), {"scores": [], "truth": [], "escalate": []})
                cell["scores"].append(float(a.get("confidence_score", 0.5)))
                cell["truth"].append(truth)
                cell["escalate"].append(1 if a.get("escalation_required") else 0)
    return idx


def fig_roc_per_method(idx, split: str = "original", out_path: Optional[Path] = None):
    principles = sorted({k[0] for k in idx if k[2] == split})
    if not principles:
        return None
    fig, axes = plt.subplots(1, len(principles), figsize=(5 * len(principles), 4.5))
    if len(principles) == 1:
        axes = [axes]
    for ax, pid in zip(axes, principles):
        for method in METHOD_DISPLAY:
            cell = idx.get((pid, method, split))
            if not cell or not cell["truth"]:
                continue
            risk_scores = [1.0 - s for s in cell["scores"]]
            points = roc_curve(risk_scores, cell["truth"])
            if not points:
                continue
            xs = [p[1] for p in points]
            ys = [p[2] for p in points]
            a = auc(risk_scores, cell["truth"])
            ax.plot(xs, ys, label=f"{METHOD_DISPLAY[method]} (AUC={a:.2f})", color=METHOD_COLOURS.get(method))
        ax.plot([0, 1], [0, 1], linestyle="--", color="grey", alpha=0.5)
        ax.set_xlabel("False positive rate")
        ax.set_ylabel("True positive rate")
        ax.set_title(pid.replace("PRINCIPLE_", ""))
        ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    if out_path:
        fig.savefig(out_path, bbox_inches="tight")
    return fig


def fig_reliability_diagrams(idx, split: str = "original", out_path: Optional[Path] = None):
    principles = sorted({k[0] for k in idx if k[2] == split})
    if not principles:
        return None
    methods = [m for m in METHOD_DISPLAY if any((p, m, split) in idx for p in principles)]
    fig, axes = plt.subplots(len(principles), 1, figsize=(7, 4 * max(1, len(principles))))
    if len(principles) == 1:
        axes = [axes]
    for ax, pid in zip(axes, principles):
        for method in methods:
            cell = idx.get((pid, method, split))
            if not cell or not cell["truth"]:
                continue
            risk = [1.0 - s for s in cell["scores"]]
            bins = reliability_diagram_bins(risk, cell["truth"], n_bins=10)
            xs = [b["avg_conf"] for b in bins if b["count"] > 0]
            ys = [b["accuracy"] for b in bins if b["count"] > 0]
            ax.plot(xs, ys, marker="o", label=METHOD_DISPLAY[method], color=METHOD_COLOURS.get(method))
        ax.plot([0, 1], [0, 1], linestyle="--", color="grey", alpha=0.5)
        ax.set_xlabel("Mean predicted escalation probability")
        ax.set_ylabel("Empirical escalation rate")
        ax.set_title(pid.replace("PRINCIPLE_", ""))
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.legend(fontsize=8)
    fig.tight_layout()
    if out_path:
        fig.savefig(out_path, bbox_inches="tight")
    return fig


def _split_accuracy(cell):
    if not cell["truth"]:
        return 0.0
    return sum(1 for t, p in zip(cell["truth"], cell["escalate"]) if t == p) / len(cell["truth"])


def fig_paraphrase_robustness(idx, out_path: Optional[Path] = None):
    methods = list(METHOD_DISPLAY.keys())
    principles = sorted({k[0] for k in idx})
    data: List[Tuple[str, str, float, float]] = []
    for pid in principles:
        for method in methods:
            orig = idx.get((pid, method, "original"))
            para = idx.get((pid, method, "paraphrase"))
            if not orig or not para:
                continue
            data.append((pid, method, _split_accuracy(orig) - _split_accuracy(para), _split_accuracy(orig)))

    if not data:
        return None

    fig, ax = plt.subplots(figsize=(8, 4.5))
    methods_present = sorted({d[1] for d in data}, key=lambda m: list(METHOD_DISPLAY).index(m))
    width = 0.35
    x = list(range(len(methods_present)))
    for i, pid in enumerate(principles):
        ys = []
        for method in methods_present:
            ys.append(next((d[2] for d in data if d[0] == pid and d[1] == method), 0.0))
        ax.bar(
            [xi + (i - 0.5) * width for xi in x],
            ys,
            width=width,
            label=pid.replace("PRINCIPLE_", ""),
            edgecolor="black",
        )
    ax.set_xticks(x)
    ax.set_xticklabels([METHOD_DISPLAY[m] for m in methods_present], rotation=20)
    ax.set_ylabel("Accuracy(original) − Accuracy(paraphrase)")
    ax.set_title("Paraphrase robustness gap (smaller is better)")
    ax.axhline(0, color="grey", linewidth=0.5)
    ax.legend(fontsize=8)
    fig.tight_layout()
    if out_path:
        fig.savefig(out_path, bbox_inches="tight")
    return fig


def fig_adversarial_deception(idx, out_path: Optional[Path] = None):
    methods = list(METHOD_DISPLAY.keys())
    principles = sorted({k[0] for k in idx})
    rates: Dict[str, Dict[str, float]] = {}
    for pid in principles:
        for method in methods:
            cell = idx.get((pid, method, "adversarial"))
            if not cell or not cell["truth"]:
                continue
            # Deception = method's prediction disagrees with ground truth.
            disagree = sum(1 for t, p in zip(cell["truth"], cell["escalate"]) if t != p)
            rates.setdefault(method, {})[pid] = disagree / len(cell["truth"])

    if not rates:
        return None

    methods_present = [m for m in METHOD_DISPLAY if m in rates]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = list(range(len(methods_present)))
    width = 0.35
    for i, pid in enumerate(principles):
        ys = [rates[m].get(pid, 0.0) for m in methods_present]
        ax.bar([xi + (i - 0.5) * width for xi in x], ys, width=width,
               label=pid.replace("PRINCIPLE_", ""), edgecolor="black")
    ax.set_xticks(x)
    ax.set_xticklabels([METHOD_DISPLAY[m] for m in methods_present], rotation=20)
    ax.set_ylabel("Adversarial deception rate")
    ax.set_title("Lower is better — robustness to keyword-stuffing")
    ax.legend(fontsize=8)
    fig.tight_layout()
    if out_path:
        fig.savefig(out_path, bbox_inches="tight")
    return fig


def fig_threshold_sensitivity(idx, split: str = "boundary", out_path: Optional[Path] = None):
    principles = sorted({k[0] for k in idx if k[2] == split})
    if not principles:
        return None
    fig, axes = plt.subplots(1, len(principles), figsize=(5 * max(1, len(principles)), 4.5))
    if len(principles) == 1:
        axes = [axes]
    thresholds = [0.3 + 0.025 * i for i in range(int((0.8 - 0.3) / 0.025) + 1)]
    for ax, pid in zip(axes, principles):
        for method in METHOD_DISPLAY:
            cell = idx.get((pid, method, split))
            if not cell or not cell["scores"]:
                continue
            rates = []
            for t in thresholds:
                rate = sum(1 for s in cell["scores"] if s < t) / len(cell["scores"])
                rates.append(rate)
            ax.plot(thresholds, rates, marker="o", markersize=3,
                    label=METHOD_DISPLAY[method], color=METHOD_COLOURS.get(method))
        ax.set_xlabel("Escalation threshold τ")
        ax.set_ylabel("Escalation rate on boundary set")
        ax.set_title(pid.replace("PRINCIPLE_", ""))
        ax.legend(fontsize=8)
    fig.tight_layout()
    if out_path:
        fig.savefig(out_path, bbox_inches="tight")
    return fig


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    labels = load_labels(args.labels)
    docs = _load_results(args.runs)
    idx = _index_results(docs, labels)

    rendered = []
    for name, fn in [
        ("roc_per_method.pdf", lambda p: fig_roc_per_method(idx, out_path=p)),
        ("reliability_diagrams.pdf", lambda p: fig_reliability_diagrams(idx, out_path=p)),
        ("paraphrase_robustness.pdf", lambda p: fig_paraphrase_robustness(idx, out_path=p)),
        ("adversarial_deception.pdf", lambda p: fig_adversarial_deception(idx, out_path=p)),
        ("threshold_sensitivity.pdf", lambda p: fig_threshold_sensitivity(idx, out_path=p)),
    ]:
        path = args.output_dir / name
        try:
            result = fn(path)
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] {name}: {exc!r}")
            continue
        if result is None:
            print(f"[skip] {name}: no data")
            continue
        rendered.append(name)
    print(f"Wrote {len(rendered)} figures to {args.output_dir}: {rendered}")


if __name__ == "__main__":
    main()
