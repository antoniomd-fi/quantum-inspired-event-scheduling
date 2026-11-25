#!/usr/bin/env bash
set -euo pipefail

IMAGE="${IMAGE:-quantum-inspired-event-scheduling-qaoa}"
INSTANCES_DIR="${INSTANCES_DIR:-results/raw/local_qubo_solver_instances}"
PILOT_DIR="${PILOT_DIR:-results/raw/qaoa_resource_pilot}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DOCKERFILE="$REPO_ROOT/analysis/qaoa_validation/Dockerfile"

cd "$REPO_ROOT"
docker build -t "$IMAGE" -f "$DOCKERFILE" "$REPO_ROOT"
docker run --rm -v "$REPO_ROOT:/workspace" -w /workspace "$IMAGE" \
  python -m unittest discover \
  -s analysis/qaoa_resource_benchmark \
  -p "test_*.py"

for run_name in run_a run_b; do
  docker run --rm -v "$REPO_ROOT:/workspace" -w /workspace "$IMAGE" \
    python analysis/qaoa_resource_benchmark/qaoa_resource_benchmark.py \
    --instances "/workspace/$INSTANCES_DIR" \
    --out "/workspace/$PILOT_DIR/$run_name" \
    --reps 1,2 \
    --seeds 7300 \
    --topologies logical,full,line,heavy_hex \
    --one-per-variable-count \
    --expected-instances 5
done

docker run --rm -v "$REPO_ROOT:/workspace" -w /workspace "$IMAGE" \
  python analysis/qaoa_resource_benchmark/audit_qaoa_resource_pilot.py \
  --first "/workspace/$PILOT_DIR/run_a/resource_rows.json" \
  --second "/workspace/$PILOT_DIR/run_b/resource_rows.json" \
  --first-manifest "/workspace/$PILOT_DIR/run_a/manifest.json" \
  --second-manifest "/workspace/$PILOT_DIR/run_b/manifest.json" \
  --instances "/workspace/$INSTANCES_DIR" \
  --output "/workspace/$PILOT_DIR/pilot_validation.json"
