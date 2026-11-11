#!/usr/bin/env bash
set -euo pipefail

SOLVER_IMAGE="${SOLVER_IMAGE:-quantum-inspired-event-scheduling-solver}"
INSTANCES_DIR="${INSTANCES_DIR:-results/raw/local_qubo_solver_instances}"
OUTPUT_DIR="${OUTPUT_DIR:-results/raw/local_qubo_solver_benchmark}"

usage() {
  cat <<'EOF'
Usage: bash scripts/run_local_qubo_solver_benchmark.sh [options]

Options:
  --solver-image NAME    Local Ocean solver image.
  --instances DIR        Exported solver-instance directory.
  --output DIR           Complete benchmark output directory.
  -h, --help             Show this help message.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --solver-image) SOLVER_IMAGE="${2:?Missing value for --solver-image}"; shift 2 ;;
    --instances) INSTANCES_DIR="${2:?Missing value for --instances}"; shift 2 ;;
    --output) OUTPUT_DIR="${2:?Missing value for --output}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 1 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SOLVER_CONTEXT="$REPO_ROOT/analysis/solver_benchmark"
SOLVER_DOCKERFILE="$SOLVER_CONTEXT/Dockerfile"

cd "$REPO_ROOT"

docker build -t "$SOLVER_IMAGE" -f "$SOLVER_DOCKERFILE" "$SOLVER_CONTEXT"
docker run --rm \
  -v "$REPO_ROOT:/workspace" \
  -w /workspace \
  "$SOLVER_IMAGE" \
  python -m unittest discover \
  -s analysis/solver_benchmark \
  -p "test_*.py"

docker run --rm \
  -v "$REPO_ROOT:/workspace" \
  -w /workspace \
  "$SOLVER_IMAGE" \
  python analysis/solver_benchmark/solver_benchmark.py \
  --instances "/workspace/$INSTANCES_DIR" \
  --out "/workspace/$OUTPUT_DIR" \
  --seeds 7101,7102,7103,7104,7105 \
  --reads 50 \
  --sweeps 1000 \
  --expected-instances 120

docker run --rm \
  -v "$REPO_ROOT:/workspace" \
  -w /workspace \
  "$SOLVER_IMAGE" \
  python analysis/solver_benchmark/audit_solver_benchmark.py \
  --attempts "/workspace/$OUTPUT_DIR/attempts.csv" \
  --summary "/workspace/$OUTPUT_DIR/summary.csv" \
  --instance-summary "/workspace/$OUTPUT_DIR/instance_summary.csv" \
  --manifest "/workspace/$OUTPUT_DIR/manifest.json" \
  --output "/workspace/$OUTPUT_DIR/independent_audit.json"
