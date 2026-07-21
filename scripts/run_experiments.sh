#!/usr/bin/env bash
# Runs the full experimental pipeline once the corpus is frozen.
# Outputs land in paper_aies2026/runs/.

set -euo pipefail

cd "$(dirname "$0")/.."

RUNS=paper_aies2026/runs
mkdir -p "$RUNS" "$RUNS/llm_traces"

# Determine which splits exist.
declare -A SPLIT_CORPUS=(
    [original]=paper_aies2026/eval/corpus_principle.jsonl
    [paraphrase]=paper_aies2026/eval/paraphrases.jsonl
    [adversarial]=paper_aies2026/eval/adversarial.jsonl
    [boundary]=paper_aies2026/eval/boundaries.jsonl
)

# Phase A: cheap embedder methods (sequential, but each completes in seconds with cache).
for split in original paraphrase adversarial boundary; do
    corpus="${SPLIT_CORPUS[$split]}"
    if [ ! -s "$corpus" ]; then
        echo "[skip] $split corpus missing: $corpus"
        continue
    fi
    for method in keyword minilm bge ollama-embed; do
        echo ">>> embedder $method on $split"
        uv run python -m scrat_fca_crypto.eval.runner \
            --method "$method" \
            --corpus "$corpus" \
            --output-dir "$RUNS" \
            --split "$split" 2>&1 | tail -1
    done
done

# Phase B: LLM-judge (slower, sequential per call). Run after embedders complete.
for split in original paraphrase adversarial boundary; do
    corpus="${SPLIT_CORPUS[$split]}"
    if [ ! -s "$corpus" ]; then continue; fi
    echo ">>> llm-judge on $split"
    uv run python -m scrat_fca_crypto.eval.runner \
        --method llm-judge \
        --corpus "$corpus" \
        --output-dir "$RUNS" \
        --trace-dir "$RUNS/llm_traces" \
        --split "$split" 2>&1 | tail -1
done

# Phase C: cascade (uses minilm + llm-judge fallback).
for split in original paraphrase adversarial boundary; do
    corpus="${SPLIT_CORPUS[$split]}"
    if [ ! -s "$corpus" ]; then continue; fi
    echo ">>> cascade on $split"
    uv run python -m scrat_fca_crypto.eval.runner \
        --method cascade \
        --corpus "$corpus" \
        --output-dir "$RUNS" \
        --trace-dir "$RUNS/llm_traces" \
        --split "$split" 2>&1 | tail -1
done

# Phase D: aggregate.
uv run python -m scrat_fca_crypto.eval.labels materialise --output paper_aies2026/eval/labels.jsonl
uv run python -m scrat_fca_crypto.eval.calibrate \
    --runs "$RUNS" \
    --labels paper_aies2026/eval/labels.jsonl \
    --output "$RUNS/calibrators"
uv run python -m scrat_fca_crypto.eval.metrics \
    --runs "$RUNS" \
    --labels paper_aies2026/eval/labels.jsonl \
    --output "$RUNS/primary_metrics.csv"
uv run python -m scrat_fca_crypto.eval.figures \
    --runs "$RUNS" \
    --labels paper_aies2026/eval/labels.jsonl \
    --output-dir paper_aies2026/figures

# Phase E: backfill paper tables and compile.
uv run python paper_aies2026/backfill_tables.py

cd paper_aies2026
pdflatex -interaction=nonstopmode main.tex >/dev/null 2>&1
bibtex main >/dev/null 2>&1 || true
pdflatex -interaction=nonstopmode main.tex >/dev/null 2>&1
pdflatex -interaction=nonstopmode main.tex >/dev/null 2>&1
pdflatex -interaction=nonstopmode supplementary_materials.tex >/dev/null 2>&1
pdflatex -interaction=nonstopmode supplementary_materials.tex >/dev/null 2>&1

echo
echo "=== Experiments complete ==="
echo "Main PDF: $(pdfinfo main.pdf | grep Pages)"
echo "Supplementary PDF: $(pdfinfo supplementary_materials.pdf | grep Pages)"
