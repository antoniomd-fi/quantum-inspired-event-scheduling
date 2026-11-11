# QUBO Operating-Frontier Analysis

## Scope

- Validation seeds: 31 through 60.
- Each non-baseline point changes one declared factor.
- Negative objective gaps favor QUBO v1.
- The best classical strategy is selected retrospectively per seed and is not an online policy.
- Bootstrap intervals describe seed-to-seed uncertainty; no sensitivity point is promoted through post-hoc hypothesis testing.

## Operating Frontier

| design | factor | value | W/L/T | within 5% | mean gap % | 95% bootstrap CI | critical deadline delta | p99 improvement % |
| --- | --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| baseline | baseline | baseline | 23/7/0 | 30/30 | -1.4131 | [-1.9987, -0.8300] | 0.1676 | 0.9078 |
| critical_ratio_0p16 | critical_ratio | 0.16 | 27/3/0 | 30/30 | -2.3606 | [-3.0428, -1.7089] | 0.2592 | 1.3363 |
| critical_ratio_0p24 | critical_ratio | 0.24 | 26/4/0 | 30/30 | -1.8705 | [-2.4326, -1.3222] | 0.2220 | 0.8423 |
| critical_ratio_0p40 | critical_ratio | 0.4 | 18/12/0 | 30/30 | -0.2471 | [-0.8901, 0.3812] | 0.1237 | -0.7179 |
| burst_size_6 | burst_size | 6 | 0/30/0 | 3/30 | 10.6513 | [8.9911, 12.3012] | 0.0192 | -15.3249 |
| burst_size_9 | burst_size | 9 | 0/30/0 | 10/30 | 8.8024 | [6.9509, 10.9762] | 0.0543 | -10.0764 |
| burst_size_15 | burst_size | 15 | 4/26/0 | 22/30 | 3.3901 | [2.4223, 4.3173] | 0.1029 | -1.5267 |
| target_utilization_0p85 | target_utilization | 0.85 | 18/12/0 | 30/30 | 0.0066 | [-0.4418, 0.4979] | 0.1708 | 0.8154 |
| target_utilization_1p05 | target_utilization | 1.05 | 22/8/0 | 29/30 | -0.9800 | [-1.7078, -0.1895] | 0.0502 | 0.3759 |
| target_utilization_1p15 | target_utilization | 1.15 | 2/28/0 | 30/30 | 2.6644 | [2.0141, 3.2525] | 0.0384 | 1.1979 |
| batch_size_2 | batch_size | 2 | 1/29/0 | 23/30 | 3.2899 | [2.5380, 4.0775] | 0.0207 | -0.4291 |
| batch_size_3 | batch_size | 3 | 12/18/0 | 30/30 | 0.6011 | [-0.0758, 1.2343] | 0.0726 | 2.7211 |

## Direct QUBO Batch-Size Comparison

Batch-size comparisons reuse identical workload seeds and compare QUBO directly against the declared batch-size 4 reference.

| candidate batch | W/L/T vs 4 | mean improvement % | 95% bootstrap CI | critical deadline delta | p99 improvement % |
| ---: | ---: | ---: | --- | ---: | ---: |
| 2 | 0/30/0 | -4.7899 | [-5.6905, -3.9643] | -0.1469 | -1.3784 |
| 3 | 6/24/0 | -2.0605 | [-2.8096, -1.3315] | -0.0949 | 1.8179 |

## Interpretation Boundaries

- Differences across workload factors locate an operating region; they do not isolate a universal causal threshold.
- Only the batch-size sweep holds the generated workload fixed and supports a direct paired QUBO comparison.
- These results evaluate a QUBO formulation solved exactly, not quantum hardware or quantum advantage.
