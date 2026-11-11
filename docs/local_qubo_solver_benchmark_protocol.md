# Local QUBO solver benchmark protocol

## Status and scope

- Protocol version: 1.1
- Frozen on: 2026-11-11
- Frozen before implementation, pilot execution, or inspection of solver results
- Parent protocol: `docs/qubo_validation_protocol.md`, Phase C

This amendment fixes the corpus, solver settings, metrics, and interpretation
rules for the local QUBO solver benchmark. Its purpose is to compare exact
enumeration with simulated annealing while keeping the QUBO formulation
unchanged. It does not evaluate D-Wave hardware, a quantum annealer, a cloud
service, or quantum advantage.

Any implementation change required to make this protocol executable must be
recorded before validation results are inspected. Unfavorable results must not
trigger parameter tuning on the validation corpus.

## Research question and hypothesis

The benchmark addresses the following question:

> Can local simulated annealing recover feasible, low-energy assignments for
> the QUBO v1 formulation as the reduced instance size grows, and how does its
> solution quality compare with the exact reference?

The predeclared hypothesis is that simulated annealing will recover the exact
optimum, or a small feasible energy gap, for a useful fraction of reduced
instances while avoiding exhaustive enumeration. A low recovery rate or a
large gap remains a valid result.

## Frozen instance corpus

All instances use the `sequencing` QUBO profile without changing its weights or
penalties.

- Generated profiles:
  - `burst_critical`
  - `flooding_critical`
  - `heterogeneous_pressure`
  - `fairness_starvation`
- Load level: `high`
- Scenario seeds: `31`, `45`, and `60`
- QUBO batch sizes: `2`, `3`, `4`, `5`, and `6` events
- Batches per generated scenario: first `2`
- Workers per profile: `3`
- Variable counts: `6`, `9`, `12`, `15`, and `18`
- Expected instances: 4 profiles x 3 seeds x 5 batch sizes x 2 batches = 120
- Exact variable limit: `18`
- Exact wall-time limit: `60` seconds per instance

The scenario seeds belong to the existing validation range. They are selected
at fixed positions in that range rather than in response to solver behavior.
Batch sizes 5 and 6 are solver-scaling diagnostics: they use the same QUBO
formulation but do not alter the operational conclusion that the current
scheduler uses batches of 4 events.

Each exported instance must contain:

- the original events, workers, state, and starvation threshold;
- QUBO constant, linear coefficients, and quadratic coefficients;
- effective profile metadata;
- exact assignment and exact QUBO energy;
- exact-solver elapsed time;
- enough information to decode a feasible assignment into the deterministic
  batch execution order.

## Frozen simulated-annealing configuration

The local CPU implementation will use D-Wave Ocean's optimized
`dwave.samplers.SimulatedAnnealingSampler` through the common `dimod` binary
quadratic model representation.

- Python: `3.11`
- `dwave-samplers`: `1.8.0`
- `dimod`: `0.12.23`
- Solver seeds: `7101`, `7102`, `7103`, `7104`, and `7105`
- Reads per solver seed and instance: `50`
- Sweeps per read: `1000`
- Beta schedule: `geometric`
- Beta range: automatic, derived by the sampler from the model biases
- Variable update order: randomized
- Acceptance criterion: `Metropolis`
- Initial states: random
- Coefficient scaling: none; the original exported QUBO is sampled
- Postprocessing: none

The five solver seeds provide independent repeated attempts. Together they
produce 250 reads per instance. Parameters will not be optimized against the
120-instance validation corpus.

## Candidate selection and tolerances

For each instance and solver seed, two candidates are recorded:

1. the lowest-energy sample returned by the sampler;
2. the lowest-energy feasible sample, if at least one feasible sample exists.

Feasibility requires exactly one selected worker for every event. Ties are
broken deterministically by the binary assignment vector.

An energy is treated as equal to the exact optimum when
`math.isclose(candidate, exact, rel_tol=1e-9, abs_tol=1e-4)` is true. Tiny
negative gaps within this tolerance are reported as zero rather than as an
improvement over the exact reference.

Version 1.1 changed the absolute tolerance from `1e-6` to `1e-4` before the
pilot was run. The Elixir model serializes its evaluated objective rounded to
four decimal places, whereas Ocean recomputes energy in double precision; the
new tolerance matches the precision of the exported reference and was not
chosen after inspecting solver performance.

## Required outputs and metrics

The attempt-level output must include:

- instance id, profile, scenario seed, batch index, batch size, and variable
  count;
- solver seed, reads, sweeps, and effective sampler settings;
- fraction of feasible reads;
- whether at least one feasible sample was obtained;
- whether the exact optimum was recovered;
- best raw energy and best feasible energy;
- absolute and relative feasible-energy gap;
- decoded scheduling-objective value and gap against the decoded exact
  assignment;
- preprocessing, sampling, and decoding time.

The aggregate analysis must report these quantities by variable count and by
profile:

- feasible-attempt rate;
- mean feasible-read rate;
- exact-optimum recovery rate;
- median and 95th-percentile absolute and relative gaps;
- decoded-objective gap;
- median and 95th-percentile solver time.

Runtime comparisons between exact Elixir enumeration and Python simulated
annealing are descriptive only. They must not be presented as a language- or
algorithm-independent speedup.

The decoded scheduling objective uses the simulator's shared default weights,
which are also used for the operational results reported in the experimental
matrix. It remains separate from the internal QUBO energy: candidates are
selected by QUBO energy and evaluated afterward without changing their
assignment.

## Pilot gate

Before running the complete corpus, a pilot will use one instance at each
variable count and settings that are deliberately separate from validation:

- solver seed: `7001`;
- reads: `10`;
- sweeps: `100`.

The validation run is allowed only if the pilot confirms:

- all QUBO energies recomputed by `dimod` match the exported energy function;
- the exported exact assignment is feasible;
- decoded exact assignments reproduce deterministically;
- attempt keys are unique;
- timing fields are finite and non-negative;
- repeated pilot execution returns identical solution fields, excluding wall
  times.

## Reproducibility and output locations

- Exported corpus: `results/raw/local_qubo_solver_instances`
- Pilot results: `results/raw/local_qubo_solver_pilot`
- Validation results: `results/raw/local_qubo_solver_benchmark`
- Processed analysis: `results/processed/local_qubo_solver_benchmark`
- Docker is the canonical environment.
- PowerShell and Bash entry points must expose equivalent defaults.
- Raw validation results become immutable after a successful full run.

## Interpretation boundaries

- Simulated annealing is a classical stochastic optimizer.
- Using a D-Wave software package does not imply that D-Wave quantum hardware
  was used.
- Exact recovery validates solver quality for the exported QUBO; it does not
  demonstrate that QUBO is the best scheduling policy.
- A decoded scheduling gap describes the selected batch under the simulator's
  objective and must not be generalized to a complete production system.
- QAOA remains a separate small-instance compatibility check and is not pooled
  with the simulated-annealing benchmark.
