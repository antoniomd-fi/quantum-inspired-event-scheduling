# Local QUBO solver benchmark: key findings

- All 600 attempts and 30000 reads returned feasible assignments.
- Exact recovery occurred in 329/600 attempts (54.83%).
- At least one exact recovery occurred in 101/120 instances (84.17%).
- At 18 variables, the best-of-five median energy gap was 0.045%, while the maximum was 37.96%.
- Instance-level exact recovery was highest for `flooding_critical` (27/30) and lowest for `heterogeneous_pressure` (23/30).
- Runtime comparisons are descriptive because exact enumeration and simulated annealing use different implementations and execution environments.
