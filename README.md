# Quantum-Inspired Event Scheduling

Experimental artifact for evaluating quantum-inspired scheduling strategies in
event-driven distributed systems.

The project models event batches, worker queues, deadlines, critical-event
priority, starvation pressure, fairness, and heterogeneous worker capacity. It
then compares classical dispatching heuristics against exact QUBO batch
optimizers, with small-instance QAOA validation through Qiskit.

The goal is deliberately modest:

```text
Can QUBO-based scheduling act as a useful specialist optimizer in selected
multi-objective pressure windows?
```

The experiments do not claim scalable quantum advantage. They support a hybrid
interpretation: classical heuristics remain the default path, while QUBO-based
optimization can be activated for selected high-pressure windows.

## What Is In This Repository

- Elixir/Docker simulator for event-driven scheduling scenarios.
- Classical scheduling baselines.
- Exact QUBO batch strategies used as quantum-inspired optimizers.
- Python analysis scripts for processed tables and SVG figures.
- Qiskit/QAOA validation for small exported QUBO instances.
- Local D-Wave Ocean `SimulatedAnnealingSampler` validation on CPU.
- Curated raw and processed experiment outputs.
- Frozen experimental protocols and independent result audits.
- English and Spanish Livebooks for reproducible result inspection.

## Headline Result

The broad experiment shows that QUBO v1 is not a universal replacement for
classical heuristics. The targeted stress experiment shows a stronger and more
useful pattern: QUBO v1 becomes competitive in scenarios where several
operational pressures overlap.

In the targeted stress matrix:

| Metric | Result |
| --- | ---: |
| Paired comparisons | 240 |
| QUBO v1 wins vs best classical objective baseline | 44/240 |
| QUBO v1 within 5% of the best classical objective baseline | 147/240 |
| QUBO v1 improves over QUBO v0 | 167/240 |
| Hybrid activation signal | 120/240 |

The strongest case was `burst_critical/high`:

| Metric | Result |
| --- | ---: |
| QUBO v1 objective win rate | 90% |
| QUBO v1 within 5% of best classical | 100% |
| Hybrid activation signal | 100% |
| Mean objective gap vs best classical | -1.61% |
| Mean improvement vs QUBO v0 | 17.35% |
| Critical-deadline hit-rate delta | +0.1649 |

The main negative result is also useful: `fairness_starvation` does not favor
the current QUBO formulation as an objective-cost strategy. This bounds the
claim and keeps the architecture argument realistic.

## Extended Experimental Validation

The extended experiments use unseen workload seeds 31 through 60 and extend
the initial scenario analysis in three directions.

### Component Ablation

The ablation matrix separates priority-aware batch construction, pairwise
sequencing, and critical-event reinforcement. Five of the 24 predeclared
paired sign tests remained significant after Holm correction. The clearest
effects were local:

- priority-aware batch construction improved the complete model by `15.64%`
  over arrival-order batching in `burst_critical/high`;
- removing pairwise sequencing degraded the objective by `6.64%` in
  `burst_critical/high` and by `1.91%` in `burst_critical/overload`;
- the isolated critical-pair contribution was smaller and was not significant
  after family-wise correction.

These results support the interaction-aware formulation in critical bursts,
but do not make it a universal scheduler.

### Sensitivity Frontier

The one-factor sensitivity matrix shows that the favorable region is bounded.
QUBO v1 remained competitive around the declared baseline and at target
utilization `1.05`, but its mean objective gap changed to `+2.66%` at target
utilization `1.15`, favoring the retrospective best classical result. Reducing
the QUBO batch size from four events to two or three also degraded its paired
objective result by `4.79%` and `2.06%`, respectively.

### Local Solver Benchmark

The local solver benchmark evaluates 120 frozen QUBO instances with 6 to 18
binary variables. Five solver seeds and 50 reads per seed produce 600 attempts
and 30,000 local CPU reads.

| Metric | Result |
| --- | ---: |
| Feasible reads | 30,000/30,000 |
| Exact recovery per attempt | 329/600 (54.83%) |
| Exact recovery per instance, best of five | 101/120 (84.17%) |
| Exact instance recovery at 18 variables | 12/24 (50%) |
| Best-of-five median energy gap at 18 variables | 0.045% |
| Maximum energy gap at 18 variables | 37.96% |

`SimulatedAnnealingSampler` is a classical stochastic solver. This benchmark
does not use D-Wave Leap, quantum hardware, or a quantum annealer.

## Key Figures

### Hybrid Activation Signal

This chart marks the profile/load groups where QUBO v1 looks plausible as a
specialist optimizer.

![Hybrid activation signal](results/figures/targeted_stress_matrix/hybrid_activation_signal_en.svg)

### Objective Gap Against The Best Classical Baseline

Negative values mean QUBO v1 outperformed the best classical strategy under the
shared objective function.

![Objective gap](results/figures/targeted_stress_matrix/objective_gap_ci_en.svg)

### Critical Deadline Hit-Rate Delta

QUBO v1 often trades global latency for better protection of critical events.
This figure shows that effect directly.

![Critical deadline delta](results/figures/targeted_stress_matrix/critical_deadline_delta_ci_en.svg)

### QAOA Small-Instance Validation

QAOA is used here as a validation layer for tiny exported QUBO instances, not as
a scalability claim.

![QAOA exact match rate](results/figures/qaoa_validation_small_matrix/exact_match_rate_by_depth_en.svg)

### QAOA Circuit Resources

We compiled QAOA circuits for 120 scheduling QUBOs, covering 6 to 18 logical
qubits, two QAOA depths, and four connectivity models. All 2,400 compilations
succeeded locally. At 18 logical qubits and `p=2`, the median two-qubit gate
count was 252 with unrestricted connectivity, 571 with generic heavy-hex,
and 864 with a line. These are compilation counts, not hardware timings or
evidence of quantum advantage.

- [Benchmark protocol](docs/qaoa_resource_benchmark_protocol.md)
- [Results by size, depth, and topology](results/processed/qaoa_resource_benchmark/by_size_depth_topology.csv)
- [Paired comparisons](results/processed/qaoa_resource_benchmark/paired_comparisons.csv)
- [Reproduction commands](scripts/README.md#qaoa-circuit-resource-benchmark)

### Local Solver Exact Recovery

The gap between attempt-level and best-of-five recovery illustrates the value
of repeated stochastic reads as the reduced instance size grows.

![Local solver exact recovery](results/processed/local_qubo_solver_benchmark/figures/en/solver_exact_recovery_by_size.svg)

### Local Solver Runtime Scaling

Runtime values are descriptive because exact enumeration and simulated
annealing use different implementations and execution environments.

![Local solver runtime scaling](results/processed/local_qubo_solver_benchmark/figures/en/solver_runtime_scaling.svg)

## Repository Layout

```text
code/event_scheduler_sim/     Elixir simulator and scheduling strategies
analysis/                     Python analysis and QAOA validation scripts
scripts/                      Reproducible Bash and PowerShell commands
notebooks/livebook/           English and Spanish Livebooks
docs/                         Experimental designs and model documentation
results/raw/                  Curated raw experiment outputs
results/processed/            Processed CSV summaries
results/figures/              Generated SVG figures
```

## Run The Simulator

Build the Docker image:

```bash
docker build -t quantum-inspired-event-scheduling-sim ./code/event_scheduler_sim
```

PowerShell equivalent:

```powershell
docker build -t quantum-inspired-event-scheduling-sim .\code\event_scheduler_sim
```

Run tests:

```bash
docker run --rm -v "${PWD}:/workspace" -w /workspace/code/event_scheduler_sim quantum-inspired-event-scheduling-sim mix test
```

Run the targeted stress matrix:

```bash
bash scripts/run_targeted_stress_matrix.sh
```

Windows PowerShell equivalent:

```powershell
.\scripts\run_targeted_stress_matrix.ps1
```

Process targeted results:

```bash
bash scripts/run_targeted_stress_analysis.sh
```

Windows PowerShell equivalent:

```powershell
.\scripts\run_targeted_stress_analysis.ps1
```

## Reproduce The Extended Experimental Validation

The full validation is split into independently reproducible stages:

```bash
bash scripts/run_qubo_component_ablation_matrix.sh
bash scripts/run_qubo_component_ablation_analysis.sh
bash scripts/run_qubo_operating_frontier_matrix.sh
bash scripts/run_qubo_operating_frontier_analysis.sh
bash scripts/run_local_qubo_solver_pilot.sh
bash scripts/run_local_qubo_solver_benchmark.sh
bash scripts/run_local_qubo_solver_analysis.sh
```

PowerShell equivalents use the same filenames with the `.ps1` extension.
The solver scripts build a CPU-only Ocean container from
`analysis/solver_benchmark/Dockerfile`.

The frozen protocols are available at:

- [`docs/qubo_validation_protocol.md`](docs/qubo_validation_protocol.md)
- [`docs/local_qubo_solver_benchmark_protocol.md`](docs/local_qubo_solver_benchmark_protocol.md)

## Open The Livebooks

Start Livebook with Docker:

```bash
docker run --rm -p 8080:8080 -v "${PWD}:/workspace" ghcr.io/livebook-dev/livebook:latest
```

Then open:

```text
http://localhost:8080
```

Available notebooks:

- `/workspace/notebooks/livebook/results_exploration_en.livemd`
- `/workspace/notebooks/livebook/results_exploration_es.livemd`

The Livebooks render summary tables from the checked-in result files, so they
can be used as a lightweight result browser without extra visualization dependencies.

## Reproduce Processed Outputs

```bash
bash scripts/run_extended_event_driven_matrix.sh
bash scripts/run_qaoa_validation_analysis.sh
bash scripts/run_targeted_stress_matrix.sh
bash scripts/run_targeted_stress_analysis.sh
```

Windows PowerShell equivalents:

```powershell
.\scripts\run_extended_event_driven_matrix.ps1
.\scripts\run_qaoa_validation_analysis.ps1
.\scripts\run_targeted_stress_matrix.ps1
.\scripts\run_targeted_stress_analysis.ps1
```

The QAOA validation dependencies are isolated in:

```text
analysis/qaoa_validation/
```

## Interpretation Boundary

This artifact supports an experimental, quantum-inspired scheduling study. It
does not demonstrate scalable quantum advantage and should not be interpreted as
a production scheduler.

The intended interpretation is a hybrid architecture:

- classical heuristics as the default low-latency path;
- QUBO-based optimization for selected high-pressure windows;
- QAOA as small-instance validation of the QUBO-to-quantum-optimizer path.

## Citation

Use [`CITATION.cff`](CITATION.cff) to cite the repository and include the commit
you used. The thesis references the
[experimental snapshot at `6728cae`](https://github.com/antoniomd-fi/quantum-inspired-event-scheduling/commit/6728cae56aaf54f61074fcdc435c8f0b89d71130).

## License

- **Software and accompanying documentation:** The original code, scripts,
  notebooks, and documentation are available under the [MIT License](LICENSE).
  The MIT identifier in `CITATION.cff` refers to the software.
- **Experimental outputs:** The original synthetic data, results, and figures
  under [`results/`](results/) are available under
  [CC BY 4.0](results/LICENSE.md).

Third-party dependencies and materials remain subject to their respective
licenses.
