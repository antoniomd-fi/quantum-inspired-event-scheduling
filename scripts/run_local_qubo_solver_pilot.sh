#!/usr/bin/env bash
set -euo pipefail

ELIXIR_IMAGE="${ELIXIR_IMAGE:-quantum-inspired-event-scheduling-sim}"
SOLVER_IMAGE="${SOLVER_IMAGE:-quantum-inspired-event-scheduling-solver}"
INSTANCES_DIR="${INSTANCES_DIR:-results/raw/local_qubo_solver_instances}"
PILOT_DIR="${PILOT_DIR:-results/raw/local_qubo_solver_pilot}"

usage() {
  cat <<'EOF'
Usage: bash scripts/run_local_qubo_solver_pilot.sh [options]

Options:
  --elixir-image NAME    Elixir simulator image.
  --solver-image NAME    Local Ocean solver image.
  --instances DIR        Exported solver-instance directory.
  --pilot DIR            Pilot output directory.
  -h, --help             Show this help message.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --elixir-image) ELIXIR_IMAGE="${2:?Missing value for --elixir-image}"; shift 2 ;;
    --solver-image) SOLVER_IMAGE="${2:?Missing value for --solver-image}"; shift 2 ;;
    --instances) INSTANCES_DIR="${2:?Missing value for --instances}"; shift 2 ;;
    --pilot) PILOT_DIR="${2:?Missing value for --pilot}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 1 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PROJECT_ROOT="$REPO_ROOT/code/event_scheduler_sim"
SOLVER_CONTEXT="$REPO_ROOT/analysis/solver_benchmark"
SOLVER_DOCKERFILE="$SOLVER_CONTEXT/Dockerfile"

cd "$REPO_ROOT"

docker build -t "$ELIXIR_IMAGE" "$PROJECT_ROOT"
docker run --rm \
  -v "$REPO_ROOT:/workspace" \
  -w /workspace/code/event_scheduler_sim \
  "$ELIXIR_IMAGE" \
  mix test

docker run --rm \
  -v "$REPO_ROOT:/workspace" \
  -w /workspace/code/event_scheduler_sim \
  "$ELIXIR_IMAGE" \
  mix sim.solver.export \
  --out "/workspace/$INSTANCES_DIR"

docker build -t "$SOLVER_IMAGE" -f "$SOLVER_DOCKERFILE" "$SOLVER_CONTEXT"
docker run --rm \
  -v "$REPO_ROOT:/workspace" \
  -w /workspace \
  "$SOLVER_IMAGE" \
  python -m unittest discover \
  -s analysis/solver_benchmark \
  -p "test_*.py"

for run_name in run_a run_b; do
  docker run --rm \
    -v "$REPO_ROOT:/workspace" \
    -w /workspace \
    "$SOLVER_IMAGE" \
    python analysis/solver_benchmark/solver_benchmark.py \
    --instances "/workspace/$INSTANCES_DIR" \
    --out "/workspace/$PILOT_DIR/$run_name" \
    --seeds 7001 \
    --reads 10 \
    --sweeps 100 \
    --one-per-variable-count \
    --expected-instances 5
done

docker run --rm \
  -v "$REPO_ROOT:/workspace" \
  -w /workspace \
  "$SOLVER_IMAGE" \
  python analysis/solver_benchmark/audit_solver_pilot.py \
  --first "/workspace/$PILOT_DIR/run_a/attempts.json" \
  --second "/workspace/$PILOT_DIR/run_b/attempts.json" \
  --output "/workspace/$PILOT_DIR/pilot_validation.json"
