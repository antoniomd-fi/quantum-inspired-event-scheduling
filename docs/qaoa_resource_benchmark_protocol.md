# QAOA circuit resource benchmark protocol

## Status and scope

- Protocol version: 1.0
- Frozen on: 2026-11-23
- Frozen before implementation, pilot execution, or inspection of resource
  results
- Source corpus: `results/raw/local_qubo_solver_instances`

This protocol defines a local circuit-compilation benchmark for the QUBO v1
instances already used by the solver benchmark. Its purpose is to estimate the
logical circuit resources required to represent the exported scheduling QUBOs
with QAOA. It does not execute a quantum processor, model a specific current
device, estimate quantum speedup, or claim quantum advantage.

Any implementation change required to make the protocol executable must be
recorded before validation results are inspected. Unfavorable scaling or large
routing overheads remain valid results and must not trigger corpus filtering or
topology changes.

## Research questions

The benchmark addresses four questions:

1. How many logical qubits and pairwise interactions are required by the
   current event--worker encoding?
2. How do circuit size, two-qubit gates, and depth change between `p=1` and
   `p=2`?
3. How much routing overhead appears when the same problem graph is compiled
   for restricted connectivity?
4. Which resource is the first practical constraint for this formulation:
   logical width, interaction density, two-qubit gates, or circuit depth?

The predeclared expectation is that logical width will grow as
`event_count * worker_count`, while the two-qubit gate count will also depend on
the number and arrangement of nonzero quadratic terms. Increasing `p` should
approximately repeat the cost and mixer layers. Restricted connectivity is
expected to add routing overhead, especially for dense QUBO interaction graphs.

## Frozen instance corpus

The benchmark reuses all 120 immutable instances from
`results/raw/local_qubo_solver_instances`.

- Profiles: `burst_critical`, `flooding_critical`,
  `heterogeneous_pressure`, and `fairness_starvation`
- Scenario seeds: `31`, `45`, and `60`
- Batch sizes: `2`, `3`, `4`, `5`, and `6` events
- Workers: `3`
- Batches per generated scenario: first `2`
- Variable counts: `6`, `9`, `12`, `15`, and `18`
- Instances per variable count: `24`
- Total instances: `120`
- QUBO profile: `sequencing`

No coefficient, penalty, variable, or quadratic interaction may be removed for
the circuit benchmark. The original coefficient scale is irrelevant to circuit
topology, but the nonzero term structure must be preserved exactly.

## Frozen QAOA construction

- Python: `3.11`
- Qiskit: `2.4.x`
- Qiskit Optimization: `0.7.x`
- QAOA repetitions: `p=1` and `p=2`
- Mixer: standard X mixer
- Initial state: default QAOA initial state
- Cost operator: Ising operator produced from the complete exported QUBO
- Measurement operations: excluded from structural gate and depth metrics
- Parameter values: fixed deterministic placeholder values after construction;
  no variational optimization is run

Each binary variable maps to one logical qubit. The benchmark records the
constant offset separately but does not treat it as a circuit operation.

## Frozen connectivity models

The benchmark uses generic connectivity classes rather than named commercial
processors. This keeps the result reproducible and prevents current hardware
availability from changing the experiment.

1. **Logical circuit.** Decomposed QAOA ansatz before device routing.
2. **Full connectivity.** A complete coupling map with exactly `n` physical
   positions for an `n`-qubit instance.
3. **Linear connectivity.** A nearest-neighbor line with exactly `n` physical
   positions.
4. **Heavy-hex connectivity.** Qiskit's generic distance-3 heavy-hex coupling
   map, which provides 19 positions and covers every frozen instance.

The transpiled targets use the generic basis gates `rz`, `sx`, `x`, and `cx`.
The transpiler optimization level is fixed at `3`.

## Transpilation repetitions

Routing and layout heuristics can depend on their random seed. The complete
benchmark therefore uses three predeclared seeds:

- `7301`
- `7302`
- `7303`

Every instance, QAOA depth, and restricted-connectivity model is compiled with
all three seeds. Results are retained individually; aggregate tables report the
median and range. The benchmark must not select only the best seed.

Full-connectivity results may be repeated for schema consistency, but duplicate
structural outputs must not be interpreted as independent observations.

## Analytical reference counts

For each instance, let:

- `n` be the number of binary variables and logical qubits;
- `m` be the number of nonzero off-diagonal quadratic interactions;
- `p` be the QAOA repetition count.

The benchmark records the direct two-body cost-layer estimate `2 * m * p` for
CNOT gates before routing. This quantity is an analytical reference, not a
guarantee about the final optimized circuit. Compiler cancellation, basis
translation, and routing can change the resulting count.

The interaction-graph density is calculated as `2m / (n * (n - 1))` for
`n > 1`. Mean degree, maximum degree, and connected-component count are also
recorded.

## Required raw metrics

Each resource row must include:

- instance id, profile, scenario seed, batch index, batch size, event count,
  worker count, and variable count;
- linear-term count, quadratic-term count, interaction density, mean degree,
  maximum degree, and connected-component count;
- QAOA repetitions, connectivity model, and transpiler seed;
- circuit width, size, total depth, and two-qubit depth;
- operation counts by gate;
- number of `cx` gates and any surviving `swap` gates;
- analytical `2mp` CNOT reference;
- absolute and relative two-qubit routing overhead against the analytical
  reference;
- transpilation wall time as a reproducibility diagnostic only;
- Qiskit and Python versions.

If the compiler emits a two-qubit gate other than `cx`, the analysis must count
all two-qubit operations and retain the gate-specific columns. A failed
transpilation is recorded with its error and is not silently removed.

## Aggregate analysis

The processed analysis reports results by variable count, QAOA depth, and
connectivity model:

- instance count and transpilation success rate;
- median, minimum, maximum, and 95th percentile of quadratic-term count and
  interaction density;
- median, minimum, maximum, and 95th percentile of circuit depth;
- median, minimum, maximum, and 95th percentile of two-qubit depth;
- median, minimum, maximum, and 95th percentile of two-qubit gate count;
- median and maximum routing-overhead ratio;
- profile-level summaries as a secondary diagnostic.

Comparisons across `p` and connectivity are paired by instance. No statistical
significance test is required because this is a deterministic resource
characterization with repeated compiler seeds, not a stochastic performance
claim.

## Pilot gate

Before running the complete corpus, the pilot uses one lexicographically first
instance for each variable count.

- QAOA repetitions: `1` and `2`
- Connectivity models: logical, full, linear, and heavy-hex
- Pilot transpiler seed: `7300`

The pilot must confirm:

- QUBO-to-Ising conversion preserves the number of logical variables;
- interaction counts recomputed from JSON match the generated cost operator;
- the analytical `2mp` reference is finite and non-negative;
- every topology has enough physical positions;
- operation counts and depths are finite non-negative integers;
- attempt keys are unique;
- repeated pilot execution produces identical structural fields, excluding
  wall times;
- output files include package versions and a corpus hash.

The complete benchmark is allowed only after the pilot checks pass.

## Reproducibility and output locations

- Protocol: `docs/qaoa_resource_benchmark_protocol.md`
- Pilot results: `results/raw/qaoa_resource_pilot`
- Complete results: `results/raw/qaoa_resource_benchmark`
- Processed analysis: `results/processed/qaoa_resource_benchmark`
- Canonical environment: Docker image derived from
  `analysis/qaoa_validation/Dockerfile`
- Entry points: equivalent PowerShell and Bash scripts

The archived raw results record the validated run. To reproduce the summaries
from those results, run
`python analysis/qaoa_resource_benchmark/analyze_qaoa_resources.py`.

## Interpretation boundaries

- Circuit-resource counts are not execution times on quantum hardware.
- Logical qubits are not equivalent to fault-tolerant physical qubits.
- No physical-qubit estimate will be reported without fixing an error-correcting
  code, physical error model, target logical error rate, and execution length.
- Transpilation against a generic topology is not a benchmark of a commercial
  processor.
- A shallow circuit is not evidence of solution quality or quantum advantage.
- The benchmark does not include variational optimization, shots, queueing,
  network latency, or classical--quantum communication overhead.
- Resource growth may identify a plausible hardware bottleneck, but cannot show
  that QAOA outperforms exact enumeration, simulated annealing, or classical
  scheduling heuristics.
