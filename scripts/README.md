# Script Entry Points

This folder contains reproducible entry points for the simulator, analysis
pipeline, and QAOA validation.

Both shells are supported:

- `*.ps1` for Windows PowerShell.
- `*.sh` for Bash on Linux, macOS, WSL, or Git Bash.

The Bash scripts mirror the PowerShell defaults. Run them from the repository
root with `bash`:

```bash
bash scripts/run_targeted_stress_matrix.sh
bash scripts/run_targeted_stress_analysis.sh
bash scripts/run_qaoa_validation_analysis.sh
bash scripts/run_qubo_component_ablation_pilot.sh
bash scripts/run_qubo_component_ablation_matrix.sh
bash scripts/run_qubo_component_ablation_analysis.sh
bash scripts/run_qubo_operating_frontier_matrix.sh
bash scripts/run_qubo_operating_frontier_analysis.sh
bash scripts/run_local_qubo_solver_pilot.sh
bash scripts/run_local_qubo_solver_benchmark.sh
bash scripts/run_local_qubo_solver_analysis.sh
```

On Unix-like systems you can optionally mark them as executable:

```bash
chmod +x scripts/*.sh
./scripts/run_targeted_stress_matrix.sh
```

Most scripts accept long options. For example:

```bash
bash scripts/run_targeted_stress_matrix.sh \
  --profiles burst_critical,flooding_critical \
  --loads high,overload \
  --seeds 1..30
```

Environment variables with matching uppercase names can also override defaults,
for example:

```bash
IMAGE_NAME=quantum-inspired-event-scheduling-sim \
  bash scripts/run_extended_event_driven_matrix.sh
```

The QUBO component-ablation pilot executes its frozen 60-run matrix twice and rejects
the result if the outputs differ, experiment keys are duplicated, or effective
QUBO metadata is incomplete:

```powershell
.\scripts\run_qubo_component_ablation_pilot.ps1
```

The QUBO operating-frontier analysis validates the complete 2,160-run matrix,
compares QUBO v1 with the retrospective best classical result for each seed,
builds one-factor operating-frontier tables, and independently audits the
processed summaries:

```powershell
.\scripts\run_qubo_operating_frontier_analysis.ps1
```

The local QUBO solver pilot exports the frozen 120-instance corpus, builds a
CPU-only D-Wave Ocean image, executes one instance at each variable count
twice, and audits deterministic solution fields:

```powershell
.\scripts\run_local_qubo_solver_pilot.ps1
```

This script does not use D-Wave Leap or quantum hardware. The only D-Wave
components are the local `dimod` model representation and the classical
`SimulatedAnnealingSampler` implementation.

After the pilot passes, the complete frozen benchmark runs all 120 instances
with five solver seeds, 50 reads, and 1,000 sweeps, then performs an independent
audit of its grouped results:

```powershell
.\scripts\run_local_qubo_solver_benchmark.ps1
```

The processed solver analysis recalculates instance- and attempt-level
recovery, energy gaps, decoded objective gaps, and runtime summaries directly
from the raw attempts. It also creates Spanish and English SVG figures and
runs an independent audit of every reported value:

```powershell
.\scripts\run_local_qubo_solver_analysis.ps1
```

### QAOA Circuit Resource Benchmark

Run the repeated pilot before regenerating the full compilation matrix.
Both scripts use the archived `results/raw/local_qubo_solver_instances`
corpus and a local Qiskit Docker image. No cloud account or quantum hardware
is required.

```bash
bash scripts/run_qaoa_resource_pilot.sh
bash scripts/run_qaoa_resource_benchmark.sh
python analysis/qaoa_resource_benchmark/analyze_qaoa_resources.py
```

```powershell
.\scripts\run_qaoa_resource_pilot.ps1
.\scripts\run_qaoa_resource_benchmark.ps1
python analysis/qaoa_resource_benchmark/analyze_qaoa_resources.py
```

The final command can also be run on its own to audit the archived outputs
and regenerate the summaries with standard-library Python. Raw output
includes diagnostic wall times, which are expected to vary on reruns.
