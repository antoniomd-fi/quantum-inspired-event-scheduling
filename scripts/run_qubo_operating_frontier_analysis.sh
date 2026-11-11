#!/usr/bin/env bash
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-python3}"
INPUT_PATH="${INPUT_PATH:-results/raw/qubo_operating_frontier_matrix/runs.csv}"
OUTPUT_DIR="${OUTPUT_DIR:-results/processed/qubo_operating_frontier}"
BOOTSTRAP_RESAMPLES="${BOOTSTRAP_RESAMPLES:-10000}"
ANALYSIS_SEED="${ANALYSIS_SEED:-20261111}"

usage() {
  cat <<'EOF'
Usage: bash scripts/run_qubo_operating_frontier_analysis.sh [options]

Options:
  --python COMMAND       Python executable to use.
  --input FILE           Raw sensitivity runs CSV.
  --output DIR           Processed output directory.
  --bootstrap N          Bootstrap resample count.
  --analysis-seed N      Deterministic analysis seed.
  -h, --help             Show this help message.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --python) PYTHON_BIN="${2:?Missing value for --python}"; shift 2 ;;
    --input) INPUT_PATH="${2:?Missing value for --input}"; shift 2 ;;
    --output) OUTPUT_DIR="${2:?Missing value for --output}"; shift 2 ;;
    --bootstrap) BOOTSTRAP_RESAMPLES="${2:?Missing value for --bootstrap}"; shift 2 ;;
    --analysis-seed) ANALYSIS_SEED="${2:?Missing value for --analysis-seed}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 1 ;;
  esac
done

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  if [[ "$PYTHON_BIN" == "python3" ]] && command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
  else
    echo "Python executable not found: $PYTHON_BIN" >&2
    exit 1
  fi
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

"$PYTHON_BIN" -m unittest discover -s analysis -p "test_qubo_operating_frontier_analysis.py"
"$PYTHON_BIN" analysis/qubo_operating_frontier_analysis.py \
  --input "$INPUT_PATH" \
  --output "$OUTPUT_DIR" \
  --bootstrap-resamples "$BOOTSTRAP_RESAMPLES" \
  --analysis-seed "$ANALYSIS_SEED"
"$PYTHON_BIN" analysis/audit_qubo_operating_frontier.py \
  --runs "$INPUT_PATH" \
  --summary "$OUTPUT_DIR/design_summary.csv" \
  --selections "$OUTPUT_DIR/classical_strategy_selection.csv" \
  --output "$OUTPUT_DIR/independent_audit.json"
