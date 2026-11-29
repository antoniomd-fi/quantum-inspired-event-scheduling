# Quantum-Inspired Event Scheduling

An Elixir simulator and reproducible experiment suite for studying task assignment
in event-driven distributed systems. The question is whether a small-batch QUBO
optimizer is useful when urgent events compete for workers with different speeds.

**The short answer:** QUBO v1 beat the best classical heuristic in **9 of 120**
general scenarios and **44 of 240** targeted stress scenarios. Its clearest
result was **high-load critical bursts**: it won **27 of 30** comparisons and
improved critical deadline compliance by **16.49 percentage points** on
average. Across the full stress matrix, however, its objective cost was higher
and its p99 latency was worse on average. This supports studying a specialist
alongside classical dispatchers, not replacing them or claiming quantum advantage.

[How it works](#how-the-experiment-works) · [Scheduling results](#scheduling-results) ·
[Follow-up benchmarks](#follow-up-benchmarks) · [Run it](#run-it-locally) ·
[Citation and licenses](#citation-and-licenses)

## How the Experiment Works

Synthetic events arrive with deadlines, priorities, and processing requirements.
The simulator assigns them to workers that can differ in capacity. Each
strategy sees the same generated workload and worker configuration for that
scenario and seed. The classical baselines include shortest-queue,
priority-aware, deadline-aware, and greedy dispatch; the exact set depends on
the experiment.

**QUBO** (quadratic unconstrained binary optimization) represents each
event-to-worker assignment as a binary variable. v0 provides the initial batch
assignment baseline. v1 gives priority and deadlines a role in forming batches
and adds pairwise costs that account for the extra wait when two events in a
batch share a worker. It evaluates these assignments together without solving
a full sequencing problem. Both QUBO versions in the scheduling matrices use
**classical exact enumeration**. Qiskit and D-Wave Ocean are used in separate
experiments, not inside the simulated dispatcher.

The primary comparison is [average objective cost per event](code/event_scheduler_sim/lib/event_scheduler_sim/objective.ex),
a weighted score combining latency, waiting, deadline overrun, critical waiting,
starvation, and worker utilization imbalance. Lower is better. Critical
deadline compliance, p99 latency, fairness, and starvation are also reported
separately. In the tables below, the *best classical* baseline is selected
**after the run**, separately for each workload. It is a comparison reference,
not an online policy; negative objective gaps favor QUBO v1.

## Scheduling Results

| Result | General matrix | Targeted stress matrix |
| --- | ---: | ---: |
| Paired workload instances | 120 | 240 |
| v1 beats the best classical heuristic | 9/120 | 44/240 |
| v1 costs at most 5% more than the best classical heuristic | 50/120 | 147/240 |
| v1 improves over v0 | 97/120 | 167/240 |
| Mean objective gap vs. best classical | +8.27% | +4.81% |

v1 improved on the proof-of-concept v0 in most general scenarios, but that did
not make it better than the classical dispatchers overall.

![QUBO v1 objective improvement over v0 by workload profile and load](results/figures/extended_event_driven_matrix/qubo_v1_improvement_vs_v0_by_profile_load_en.svg)

The targeted experiment covered critical bursts, critical flooding,
heterogeneous worker pressure, and fairness/starvation at high load and
overload. Each profile/load combination used 30 seeds. At high load,
critical bursts gave v1 a **−1.61%** mean objective gap; under overload the gap
became **+2.06%**. In the fairness/starvation profile, v1 won **0 of 60**
objective comparisons. A better placement decision can protect urgent events,
but it cannot create processing capacity or guarantee lower latency for the
rest of the queue. Across the stress matrix, critical deadline compliance
improved by **6.82 percentage points** on average, while p99 latency was
**1.73% higher** on average.

![Mean QUBO v1 objective gap versus the best classical baseline with confidence intervals](results/figures/targeted_stress_matrix/objective_gap_ci_en.svg)

The **retrospective hybrid signal** flagged **120 of 240** stress workloads. It
flags a run if v1 wins on cost, or if it costs at most 5% more and clears a
threshold on at least one operational metric: critical deadline compliance,
p99 latency, starvation, or worker utilization fairness. The signal requires
results from both sides of the comparison. It shows where a selector may be
worth investigating; it does not measure an implemented selector.

<details>
<summary>Show hybrid-signal, deadline, and p99 plots</summary>

![Retrospective hybrid signal by workload profile and load](results/figures/targeted_stress_matrix/hybrid_activation_signal_en.svg)

![Change in critical deadline compliance versus the best classical baseline](results/figures/targeted_stress_matrix/critical_deadline_delta_ci_en.svg)

![Relative p99 latency improvement; negative values indicate worse latency](results/figures/targeted_stress_matrix/p99_latency_improvement_ci_en.svg)

</details>

[General matrix results](results/processed/extended_event_driven_matrix/key_findings.md) ·
[Stress matrix results and Holm-adjusted sign tests](results/processed/targeted_stress_matrix/key_findings.md) ·
[Mechanism diagnostics](results/processed/targeted_stress_matrix/mechanism_diagnostics.md)

## Follow-up Benchmarks

### What Changed in v1?

The ablation and sensitivity studies used separate workload seeds (31–60).
Ablation changes one component at a time. In high-load critical bursts, the
complete model had **15.64% lower mean paired objective cost** relative to the
arrival-order variant and **6.64% lower** relative to the variant without
pairwise sequencing. **5 of 24** paired sign tests remained significant after
Holm correction; the extra critical-pair reinforcement did not show a clear
isolated effect. These contrasts are separate comparisons, not additive
shares of the improvement over v0.

The one-factor sensitivity study found a favorable region, not a universal
threshold. The mean objective gap moved from **−0.98%** at target utilization
1.05 to **+2.66%** at 1.15. Target utilization is a workload-generator input,
not observed worker occupancy. In the separate batch-size comparison, reducing
the batch from four events to two or three increased v1's cost by **4.79%** and
**2.06%**, respectively, on the matched workloads. A larger burst did not
consistently favor v1.

[Ablation results](results/processed/qubo_component_ablation/key_findings.md) ·
[Sensitivity results](results/processed/qubo_operating_frontier/key_findings.md) ·
[Validation protocol](docs/qubo_validation_protocol.md)

### Can an Approximate Classical Solver Replace Enumeration?

The local CPU benchmark solved **120 QUBO instances** with 6–18 binary
variables using D-Wave Ocean's classical **simulated annealing**. It used five
attempts per instance and 50 reads per attempt. All **30,000** reads yielded
feasible assignments in this corpus. An attempt counts as exact when its best
feasible assignment matches the minimum QUBO energy from enumeration, within
numerical tolerance; it need not return the same assignment in the case of a tie.

| Metric | Observed result |
| --- | ---: |
| Exact recovery per attempt | 329/600 (54.83%) |
| Instances with at least one exact result in five attempts | 101/120 (84.17%) |
| Exact recovery at 18 variables | 14/120 attempts; 12/24 instances |
| Best-of-five energy gap at 18 variables | 0.045% median; 37.96% worst case |

![Exact recovery per attempt and per instance by problem size](results/processed/local_qubo_solver_benchmark/figures/en/solver_exact_recovery_by_size.svg)

The exact reference took longer as the instances grew, while the approximate
solver sampled within a narrower time range. The timing chart compares
**sampling time** with **exact solve time** from different implementations.
It is not a like-for-like measure of end-to-end dispatch latency.

<details>
<summary>Show the local solver timing plot</summary>

![Median sampling and exact solve times on a logarithmic scale](results/processed/local_qubo_solver_benchmark/figures/en/solver_runtime_scaling.svg)

</details>

[Solver results](results/processed/local_qubo_solver_benchmark/key_findings.md) ·
[Local solver protocol](docs/local_qubo_solver_benchmark_protocol.md)

### Does Simulated QAOA Recover the Optimum?

A separate Qiskit experiment ran QAOA on **five small QUBOs** with 6 or 8
variables. All **50** attempts were feasible and **49** recovered the exact
objective value. Each instance reached the optimum at least once. The single
miss occurred at depth p=1. These ideal simulations check the QUBO-to-QAOA
workflow on small inputs; they do not measure noisy-device performance.

![Exact match rate for simulated QAOA by depth](results/figures/qaoa_validation_small_matrix/exact_match_rate_by_depth_en.svg)

[Small-instance QAOA results](results/processed/qaoa_validation_small_matrix/key_findings.md)

### What Would It Cost to Compile a Larger QAOA Circuit?

Qiskit compiled **120 QUBOs** of 6–18 logical qubits at p=1 and p=2 across four
connectivity settings. All **2,400** compilations succeeded. They used the
same gate basis (`rz`, `sx`, `x`, `cx`) and fixed placeholder parameters. The
circuits were compiled, not executed or variationally optimized in this benchmark.

An Ising interaction between two qubits can be implemented as
**CNOT → Z rotation → CNOT**. For the representative six-qubit, two-event
instance, nine such interactions yielded 18 CNOTs at p=1 without routing
constraints. Sparse maps can add gates to route interactions between pairs
that are not directly connected.

| Connectivity for 18 qubits | p=1 two-qubit gates | p=1 two-qubit depth | p=2 two-qubit gates | p=2 two-qubit depth |
| --- | ---: | ---: | ---: | ---: |
| No map or full connectivity | 126 | 46 | 252 | 62 |
| Generic heavy-hex | 208 | 90 | 571 | 188 |
| Line | 290 | 99 | 864 | 303 |

These are medians for 24 instances. Heavy-hex used fewer two-qubit gates
and less two-qubit depth than the line in all 24 instances at both depths
when compared by per-instance compilation median. A sensible first test would
use a small batch, p=1, and a layout that reduces routing. Fitting the logical
qubits is not enough: circuit depth is a layer count, not a duration. Choosing
a real device would also require calibrated gate durations and errors,
coherence and readout data, solution quality, and end-to-end decision time.

[Compilation protocol](docs/qaoa_resource_benchmark_protocol.md) ·
[Resource table](results/processed/qaoa_resource_benchmark/by_size_depth_topology.csv) ·
[Per-instance data](results/processed/qaoa_resource_benchmark/by_instance.csv)

## Run It Locally

No cloud account or quantum hardware is required. From the repository root
with Docker running, try a single baseline scenario first:

```bash
bash scripts/run_event_scheduler.sh
```

On Windows, run the equivalent in PowerShell:

```powershell
.\scripts\run_event_scheduler.ps1
```

The scripts build the simulator image and write CSV/JSON output under
`results/raw/baseline_round_robin/` by default. Once the image is built, run
the simulator tests with:

```text
docker run --rm -v "${PWD}:/workspace" -w /workspace/code/event_scheduler_sim quantum-inspired-event-scheduling-sim mix test
```

To reproduce the targeted matrix and its analysis:

```bash
bash scripts/run_targeted_stress_matrix.sh
bash scripts/run_targeted_stress_analysis.sh
```

See the [script guide](scripts/README.md) for PowerShell equivalents, simulator
options, and the ablation, sensitivity, local solver, and QAOA workflows.
You can review the [archived raw results](results/raw/) and
[processed outputs](results/processed/) without rerunning anything.

### Explore with Livebook

The [English Livebook](notebooks/livebook/results_exploration_en.livemd) and
[Spanish Livebook](notebooks/livebook/results_exploration_es.livemd) render
tables from the archived outputs. From the repo root, use PowerShell on
Windows, or a native shell on Linux/macOS, to start Livebook:

```text
docker run --rm -p 8080:8080 -v "${PWD}:/workspace" ghcr.io/livebook-dev/livebook:latest
```

Open the local URL printed by Docker and select the notebook under
`/workspace/notebooks/livebook/`. On Windows, PowerShell avoids Git Bash
rewriting the container path in the mount.

### Where Things Live

| Path | Contents |
| --- | --- |
| [code/event_scheduler_sim/](code/event_scheduler_sim/) | Elixir simulator, strategies, scenarios, and tests |
| [analysis/](analysis/) | Python analysis, audit scripts, and Qiskit/Ocean experiments |
| [scripts/](scripts/) | Bash and PowerShell entry points |
| [docs/](docs/) | Experimental protocols |
| [results/](results/) | Raw outputs, processed summaries, and figures |

## Citation and Licenses

Use [`CITATION.cff`](CITATION.cff) to cite this artifact and include the commit
you used. The thesis references the
[experimental snapshot at `6728cae`](https://github.com/antoniomd-fi/quantum-inspired-event-scheduling/commit/6728cae56aaf54f61074fcdc435c8f0b89d71130).

- **Software and accompanying documentation:** Original code, scripts,
  notebooks, and documentation use the [MIT License](LICENSE). The MIT
  identifier in `CITATION.cff` refers to the software.
- **Experimental outputs:** Original synthetic data, results, and figures
  under [`results/`](results/) use [CC BY 4.0](results/LICENSE.md).

Third-party dependencies and materials remain subject to their respective
licenses.
