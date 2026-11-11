# QUBO v1 Component Ablation Analysis

## Scope

- Validation seeds: 31 through 60.
- Primary metric: objective average cost per event.
- Primary family: 24 paired sign tests with Holm correction.
- Positive improvement percentages favor complete QUBO v1.
- Secondary metrics are effect estimates with bootstrap intervals, not additional hypothesis tests.
- Holm-adjusted rejections at 0.05: 5/24.

## Primary Contrasts

| profile | load | ablation | W/L/T | mean improvement % | 95% bootstrap CI | raw p | Holm p | reject |
| --- | --- | --- | ---: | ---: | --- | ---: | ---: | --- |
| burst_critical | high | qubo_batch_exact_v1_arrival | 30/0/0 | 15.6425 | [14.7094, 16.6097] | 1.863e-09 | 4.000e-08 | yes |
| burst_critical | high | qubo_batch_exact_v1_no_sequencing | 30/0/0 | 6.6358 | [5.7523, 7.6133] | 1.863e-09 | 4.000e-08 | yes |
| burst_critical | high | qubo_batch_exact_v1_no_critical_pair | 16/13/1 | 0.3458 | [-0.1617, 0.9555] | 0.711071 | 1.000000 | no |
| burst_critical | overload | qubo_batch_exact_v1_arrival | 11/19/0 | -0.4486 | [-0.8595, -0.0261] | 0.200488 | 1.000000 | no |
| burst_critical | overload | qubo_batch_exact_v1_no_sequencing | 30/0/0 | 1.9086 | [1.4317, 2.4142] | 1.863e-09 | 4.000e-08 | yes |
| burst_critical | overload | qubo_batch_exact_v1_no_critical_pair | 10/20/0 | -0.0214 | [-0.1038, 0.0644] | 0.098737 | 1.000000 | no |
| flooding_critical | high | qubo_batch_exact_v1_arrival | 30/0/0 | 8.5438 | [7.5496, 9.5519] | 1.863e-09 | 4.000e-08 | yes |
| flooding_critical | high | qubo_batch_exact_v1_no_sequencing | 19/11/0 | 0.8204 | [-0.0162, 1.6343] | 0.200488 | 1.000000 | no |
| flooding_critical | high | qubo_batch_exact_v1_no_critical_pair | 9/9/12 | -0.0902 | [-0.5571, 0.3621] | 1.000000 | 1.000000 | no |
| flooding_critical | overload | qubo_batch_exact_v1_arrival | 16/14/0 | -0.0851 | [-0.6930, 0.5048] | 0.855536 | 1.000000 | no |
| flooding_critical | overload | qubo_batch_exact_v1_no_sequencing | 28/2/0 | 1.5225 | [1.1825, 1.9081] | 8.680e-07 | 0.000017 | yes |
| flooding_critical | overload | qubo_batch_exact_v1_no_critical_pair | 5/15/10 | -0.0391 | [-0.0818, 0.0033] | 0.041389 | 0.786400 | no |
| heterogeneous_pressure | high | qubo_batch_exact_v1_arrival | 0/0/30 | 0.0000 | [0.0000, 0.0000] | 1.000000 | 1.000000 | no |
| heterogeneous_pressure | high | qubo_batch_exact_v1_no_sequencing | 13/17/0 | -0.7687 | [-2.3082, 0.6380] | 0.584665 | 1.000000 | no |
| heterogeneous_pressure | high | qubo_batch_exact_v1_no_critical_pair | 13/17/0 | -1.5906 | [-3.2152, -0.1255] | 0.584665 | 1.000000 | no |
| heterogeneous_pressure | overload | qubo_batch_exact_v1_arrival | 0/0/30 | 0.0000 | [0.0000, 0.0000] | 1.000000 | 1.000000 | no |
| heterogeneous_pressure | overload | qubo_batch_exact_v1_no_sequencing | 18/12/0 | 0.6481 | [-0.6129, 1.8846] | 0.361595 | 1.000000 | no |
| heterogeneous_pressure | overload | qubo_batch_exact_v1_no_critical_pair | 11/19/0 | -0.9341 | [-2.3671, 0.6833] | 0.200488 | 1.000000 | no |
| fairness_starvation | high | qubo_batch_exact_v1_arrival | 0/0/30 | 0.0000 | [0.0000, 0.0000] | 1.000000 | 1.000000 | no |
| fairness_starvation | high | qubo_batch_exact_v1_no_sequencing | 13/17/0 | -0.5181 | [-2.4139, 1.4263] | 0.584665 | 1.000000 | no |
| fairness_starvation | high | qubo_batch_exact_v1_no_critical_pair | 9/21/0 | -2.0731 | [-3.7176, -0.3590] | 0.042774 | 0.786400 | no |
| fairness_starvation | overload | qubo_batch_exact_v1_arrival | 0/0/30 | 0.0000 | [0.0000, 0.0000] | 1.000000 | 1.000000 | no |
| fairness_starvation | overload | qubo_batch_exact_v1_no_sequencing | 20/10/0 | 1.0096 | [-0.0461, 2.0019] | 0.098737 | 1.000000 | no |
| fairness_starvation | overload | qubo_batch_exact_v1_no_critical_pair | 9/21/0 | -1.5955 | [-2.5853, -0.6396] | 0.042774 | 0.786400 | no |

## Descriptive References

The best classical strategy is selected retrospectively for each seed and is therefore a demanding descriptive reference, not an online policy.

| profile | load | wins vs v0 | improvement vs v0 % | wins vs best classical | within 5% | mean classical gap % |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| burst_critical | high | 30/30 | 16.7923 | 23/30 | 30/30 | -1.4131 |
| burst_critical | overload | 18/30 | 0.5012 | 2/30 | 30/30 | 2.6644 |
| flooding_critical | high | 30/30 | 8.5941 | 2/30 | 21/30 | 3.4875 |
| flooding_critical | overload | 19/30 | 0.7988 | 0/30 | 13/30 | 5.5751 |
| heterogeneous_pressure | high | 16/30 | 0.1226 | 2/30 | 15/30 | 6.3404 |
| heterogeneous_pressure | overload | 17/30 | 0.3452 | 4/30 | 15/30 | 4.9276 |
| fairness_starvation | high | 13/30 | -0.7742 | 0/30 | 4/30 | 12.5448 |
| fairness_starvation | overload | 17/30 | 0.4815 | 0/30 | 9/30 | 5.8264 |

## Interpretation Boundaries

- A non-significant sign test does not establish equality or absence of an effect.
- Ablations identify the contribution of implemented components within this simulator; they do not establish quantum advantage.
- Bootstrap intervals quantify seed-to-seed uncertainty for the generated workload family.
