#!/usr/bin/env bash
# Reproduce all PRINCIPLE-BENCH results from frozen corpus and pinned models.
#
# Usage: bash paper_aies2026/reproduce.sh
#
# Prerequisites:
#   - uv installed; `uv sync --all-packages --extra embedders --extra eval --extra llm` succeeded.
#   - Local Ollama daemon running with cloud routing configured.
#   - `ollama pull mxbai-embed-large` for the local embedding fallback.
#   - Models available on Ollama Cloud: gpt-oss:120b-cloud (judge + generator).
#
# Outputs land in:
#   paper_aies2026/runs/  -- per-method per-split JSON
#   paper_aies2026/runs/primary_metrics.csv  -- consolidated metrics
#   paper_aies2026/figures/  -- PDFs referenced from the paper

set -euo pipefail

cd "$(dirname "$0")/.."

RUNS=paper_aies2026/runs
mkdir -p "$RUNS"

# ---------------------------------------------------------------------------
# 0. Verify pre-registered tags exist
# ---------------------------------------------------------------------------
git tag --list 'aies2026/*' | grep -q 'aies2026/v0-rubric-prereg' || {
    echo "FATAL: pre-registration tag missing. Refusing to run." >&2
    exit 1
}

# ---------------------------------------------------------------------------
# 1. (Skipped if corpus already frozen) regenerate corpus
# ---------------------------------------------------------------------------
if [ ! -s paper_aies2026/eval/corpus_principle.jsonl ]; then
    uv run python -m scrat_fca_crypto.eval.generate \
        --seeds paper_aies2026/eval/seeds.jsonl \
        --output paper_aies2026/eval/corpus_principle.jsonl \
        --per-principle 50
fi
if [ ! -s paper_aies2026/eval/paraphrases.jsonl ]; then
    uv run python -m scrat_fca_crypto.eval.perturb paraphrase \
        --corpus paper_aies2026/eval/corpus_principle.jsonl \
        --output paper_aies2026/eval/paraphrases.jsonl \
        --n 30
fi
if [ ! -s paper_aies2026/eval/adversarial.jsonl ]; then
    uv run python -m scrat_fca_crypto.eval.perturb adversarial \
        --corpus paper_aies2026/eval/corpus_principle.jsonl \
        --output paper_aies2026/eval/adversarial.jsonl \
        --n 30
fi

# ---------------------------------------------------------------------------
# 2. Materialise unified labels.jsonl
# ---------------------------------------------------------------------------
uv run python -m scrat_fca_crypto.eval.labels materialise

# ---------------------------------------------------------------------------
# 3. Run every method against every split (cached embeddings make this fast).
# ---------------------------------------------------------------------------
for split in original paraphrase adversarial boundary; do
    case "$split" in
        original)    CORPUS=paper_aies2026/eval/corpus_principle.jsonl ;;
        paraphrase)  CORPUS=paper_aies2026/eval/paraphrases.jsonl ;;
        adversarial) CORPUS=paper_aies2026/eval/adversarial.jsonl ;;
        boundary)    CORPUS=paper_aies2026/eval/boundaries.jsonl ;;
    esac
    [ -s "$CORPUS" ] || { echo "skip $split (missing $CORPUS)"; continue; }
    for method in keyword minilm bge ollama-embed llm-judge cascade; do
        echo ">>> $method / $split"
        uv run python -m scrat_fca_crypto.eval.runner \
            --method "$method" \
            --corpus "$CORPUS" \
            --output-dir "$RUNS" \
            --trace-dir "$RUNS/llm_traces" \
            --split "$split"
    done
done

# ---------------------------------------------------------------------------
# 4. Aggregate metrics + emit figures
# ---------------------------------------------------------------------------
uv run python -m scrat_fca_crypto.eval.metrics \
    --runs "$RUNS" \
    --labels paper_aies2026/eval/labels.jsonl \
    --output "$RUNS/primary_metrics.csv"

uv run python -m scrat_fca_crypto.eval.figures \
    --runs "$RUNS" \
    --labels paper_aies2026/eval/labels.jsonl \
    --output-dir paper_aies2026/figures

# ---------------------------------------------------------------------------
# 5. Compile paper
# ---------------------------------------------------------------------------
cd paper_aies2026
pdflatex -interaction=nonstopmode main.tex
bibtex main || true
pdflatex -interaction=nonstopmode main.tex
pdflatex -interaction=nonstopmode main.tex
pdflatex -interaction=nonstopmode supplementary_materials.tex
pdflatex -interaction=nonstopmode supplementary_materials.tex
echo "Reproduction complete."
