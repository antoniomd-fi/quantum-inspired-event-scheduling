#!/usr/bin/env bash
set -euo pipefail

ATTEMPTS="${ATTEMPTS:-results/raw/local_qubo_solver_benchmark/attempts.csv}"
OUTPUT="${OUTPUT:-results/processed/local_qubo_solver_benchmark}"

cd "$(dirname "$0")/.."

python -m unittest discover -s analysis -p "test_local_qubo_solver_analysis.py"
python analysis/local_qubo_solver_analysis.py --attempts "$ATTEMPTS" --output "$OUTPUT"
python analysis/audit_local_qubo_solver_analysis.py --attempts "$ATTEMPTS" --processed "$OUTPUT"
