# QUBO validation protocol

## Status and purpose

- Protocol version: 1.0
- Frozen on: 2026-11-10
- Previous evidence: targeted stress matrix v3, seeds 1 through 30
- Validation evidence: new seeds 31 through 60

This protocol defines the experiments that follow the scenario-level analysis
from the earlier targeted stress matrix. Its purpose is to separate the contribution
of the components introduced together in QUBO v1, test whether the observed
behavior generalizes to unseen workloads, and determine where the favorable
operating region begins and ends.

The protocol must be updated before looking at validation results if an
implementation detail makes any item impossible. Any such amendment must state
the reason and must not be chosen in response to a favorable or unfavorable
result.

## Research questions

1. Which component of QUBO v1 contributes to the improvement observed in local
   critical bursts?
2. Does the same direction of effect remain under unseen seeds?
3. Under which critical pressure, burst intensity, utilization, and batch-size
   conditions does QUBO v1 remain competitive with the best classical result?
4. Can a local approximate QUBO solver recover sufficiently good feasible
   solutions without exhaustive enumeration?

## Hypotheses

- **H1:** Pairwise sequencing terms reduce objective cost and improve critical
  deadline compliance in `burst_critical/high` relative to an otherwise
  equivalent formulation without pairwise sequencing.
- **H2:** The pairwise critical reinforcement contributes locally under critical
  bursts, but its effect is smaller or unfavorable when sustained overload,
  fairness, or starvation dominates the result.
- **H3:** Priority-aware batch construction contributes under simultaneous
  arrivals, but cannot by itself explain the complete difference between QUBO
  v0 and QUBO v1.
- **H4:** Simulated annealing can recover the exact optimum, or a small objective
  gap, for a useful fraction of reduced instances while avoiding exhaustive
  enumeration. This is a solver hypothesis, not evidence of quantum advantage.

The null or opposite result for any hypothesis remains a valid experimental
outcome and must not trigger post-hoc weight tuning on seeds 31 through 60.

## Phase A: controlled ablation

### Strategies

| Experimental id | Controlled configuration | Interpretation |
| --- | --- | --- |
| `qubo_v1_full` | Current sequencing profile, priority-aware batch construction, all pairwise terms | Reference formulation |
| `qubo_v1_arrival_batches` | Same objective and pairwise terms as full v1, but batches ordered only by arrival and event id | Isolates batch construction |
| `qubo_v1_no_pair_sequencing` | Same batch construction, linear objective, and balance term as full v1, but all sequencing pair weights are zero | Isolates the complete pairwise sequencing contribution |
| `qubo_v1_no_critical_pair` | Same as full v1, but `sequencing_critical_weight` is zero | Isolates pairwise critical reinforcement; the linear critical waiting term remains active |
| `qubo_v0` | Existing default QUBO profile | Historical reference only; it changes several components and is not an individual ablation |

The implementation names may retain the existing `qubo_batch_exact_*` prefix,
but every exported row must include an unambiguous strategy id and enough
metadata to reconstruct the effective profile.

### Matrix

- Profiles:
  - `burst_critical`
  - `flooding_critical`
  - `heterogeneous_pressure`
  - `fairness_starvation`
- Load levels: `high`, `overload`
- Validation seeds: `31..60`
- QUBO strategies: the five configurations above
- Classical comparators:
  - `priority_aware`
  - `deadline_aware_dispatch`
  - `duration_aware_dispatch`
  - `shortest_queue`
  - `min_cost_greedy`
- Expected executions: 4 profiles x 2 loads x 30 seeds x 10 strategies = 2400

Seeds 1 through 30 remain discovery evidence. They may be used for development
smoke tests, but not to replace or extend the validation set after results are
known.

### Primary and secondary outcomes

The primary outcome is `objective_average_cost_per_event` because it is the
common optimization criterion used to compare strategies.

Secondary operational outcomes are:

- `critical_deadline_hit_rate`;
- `p99_latency_ms`;
- `starvation_count`;
- `worker_utilization_fairness_jain_index`;
- feasibility or constraint violations;
- solver runtime measured separately from full simulation runtime.

Throughput, mean latency, general deadline compliance, and event-count fairness
remain diagnostic outcomes and must not be promoted to primary outcomes after
the results are observed.

### Primary contrasts and statistical analysis

For each profile and load level, QUBO v1 full will be paired by seed against:

1. QUBO v1 with arrival-only batches;
2. QUBO v1 without pairwise sequencing;
3. QUBO v1 without pairwise critical reinforcement.

This produces 8 strata x 3 ablations = 24 primary paired contrasts. The primary
analysis will report:

- wins, losses, and ties;
- mean and median paired differences;
- relative objective gap;
- approximate or bootstrap 95% confidence intervals;
- two-sided paired sign tests;
- Holm-adjusted p-values across the family of 24 primary tests.

Secondary metrics will be reported as effect estimates with confidence
intervals. If inferential tests are added for a secondary metric, each metric
must form a separate predeclared family with its own multiplicity correction.
A non-significant result must not be described as proof of equality or absence
of effect.

The best classical result is selected retrospectively for each profile, load,
and seed. It is an intentionally demanding reference and does not represent a
policy that can be selected in advance during live operation.

### Pilot gate

Before the complete matrix is executed, a pilot will use:

- profiles: `burst_critical`, `fairness_starvation`;
- load: `high`;
- seeds: `31..33`;
- all ablation variants and the classical comparators.

The full run is allowed only if the pilot confirms:

- deterministic reproduction for a repeated seed;
- expected row counts and unique experiment keys;
- zero silent failures and no unreported infeasible QUBO solutions;
- each ablation changes only its declared configuration;
- raw CSV and JSON contain the effective QUBO metadata;
- processed results can be regenerated without editing raw files.

## Phase B: one-factor-at-a-time sensitivity

Sensitivity analysis will focus on `burst_critical` and vary one factor while
the others remain at the current baseline:

| Factor | Planned values | Current baseline |
| --- | --- | --- |
| Critical-event ratio | 0.16, 0.24, 0.32, 0.40 | 0.32 |
| Burst size | 6, 9, 12, 15 | 12 |
| Target utilization | 0.85, 0.95, 1.05, 1.15 | 0.95 |
| QUBO batch size | 2, 3, 4 | 4 |

The baseline combination must be generated once, not duplicated for every
sweep. Seeds 31 through 60 will be reused to preserve pairing. The first goal is
to locate a transition region, not to optimize QUBO weights or exhaustively
search the parameter space.

The sensitivity run will compare QUBO v1 full with the five classical
comparators. Ablation variants will not be included in every sensitivity point
unless Phase A reveals a specific interaction that requires confirmation.

## Phase C: local solver benchmark

The solver benchmark will use QUBO instances exported from the same formulation
and will separate model quality from solver quality.

The complete corpus, solver parameters, pilot gate, metrics, and interpretation
rules were frozen before execution in
`docs/local_qubo_solver_benchmark_protocol.md`.

- Exact enumeration remains the reference wherever it completes within the
  declared time limit.
- Simulated annealing will run locally on CPU.
- Existing simulated QAOA results remain a bounded compatibility check for small
  instances and are not part of the primary solver comparison.
- Solver parameters, time limits, reads, sweeps, and random seeds must be frozen
  in a protocol amendment before validation runs begin.

Required solver metrics are:

- feasible-solution rate;
- exact-optimum recovery rate where the optimum is known;
- absolute and relative energy gap;
- objective gap after decoding to a scheduling assignment;
- preprocessing, solver, and decoding time when available.

Cross-language runtime comparisons are descriptive because implementation and
runtime overhead differ between Elixir and Python.

## Reproducibility and data handling

- Raw outputs are immutable once a successful full run finishes.
- Analysis scripts must generate every processed CSV, table, and figure.
- Raw and processed directories must use a new versioned name and must not
  overwrite v3 evidence.
- PowerShell and Bash entry points must expose equivalent parameters.
- Docker is the canonical execution environment.
- A run manifest must record the Git commit, container image or dependency
  versions, profiles, loads, seeds, strategies, and timestamps.
- No numerical result may be copied manually into a processed file or report.

## Scope boundary

Broadway/GenStage validation is optional and can begin only after Phases A
through C are complete and reviewed. Quantum hardware, quantum cloud services,
PennyLane duplication, noisy QAOA, Kafka, RabbitMQ, and a multinode BEAM cluster
are outside the committed scope of this delivery.

## Completion criteria

This experimental round is ready for writing only when:

1. implementation tests and the pilot gate pass;
2. the validation matrix is reproducible from scripts;
3. primary contrasts and Holm correction are independently checked;
4. conclusions distinguish observed effects from causal claims;
5. negative and non-significant results remain visible;
6. the public experimental repository can reproduce the curated evidence used
   by the memory.
