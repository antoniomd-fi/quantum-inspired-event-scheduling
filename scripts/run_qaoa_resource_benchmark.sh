#!/usr/bin/env bash
set -euo pipefail

IMAGE="${IMAGE:-quantum-inspired-event-scheduling-qaoa}"
INSTANCES_DIR="${INSTANCES_DIR:-results/raw/local_qubo_solver_instances}"
OUTPUT_DIR="${OUTPUT_DIR:-results/raw/qaoa_resource_benchmark}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DOCKERFILE="$REPO_ROOT/analysis/qaoa_validation/Dockerfile"

cd "$REPO_ROOT"
docker build -t "$IMAGE" -f "$DOCKERFILE" "$REPO_ROOT"
docker run --rm -v "$REPO_ROOT:/workspace" -w /workspace "$IMAGE" \
  python analysis/qaoa_resource_benchmark/qaoa_resource_benchmark.py \
  --instances "/workspace/$INSTANCES_DIR" \
  --out "/workspace/$OUTPUT_DIR" \
  --reps 1,2 \
  --seeds 7301,7302,7303 \
  --topologies logical,full,line,heavy_hex \
  --expected-instances 120
