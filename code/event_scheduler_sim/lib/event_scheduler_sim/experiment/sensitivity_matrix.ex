defmodule EventSchedulerSim.Experiment.SensitivityMatrix do
  @baseline %{
    critical_ratio: 0.32,
    burst_size: 12,
    target_utilization: 0.95,
    batch_size: 4
  }

  @design_points [
    Map.merge(@baseline, %{
      design_id: "baseline",
      varied_factor: "baseline",
      factor_value: "baseline"
    }),
    Map.merge(@baseline, %{
      design_id: "critical_ratio_0p16",
      varied_factor: "critical_ratio",
      factor_value: 0.16,
      critical_ratio: 0.16
    }),
    Map.merge(@baseline, %{
      design_id: "critical_ratio_0p24",
      varied_factor: "critical_ratio",
      factor_value: 0.24,
      critical_ratio: 0.24
    }),
    Map.merge(@baseline, %{
      design_id: "critical_ratio_0p40",
      varied_factor: "critical_ratio",
      factor_value: 0.40,
      critical_ratio: 0.40
    }),
    Map.merge(@baseline, %{
      design_id: "burst_size_6",
      varied_factor: "burst_size",
      factor_value: 6,
      burst_size: 6
    }),
    Map.merge(@baseline, %{
      design_id: "burst_size_9",
      varied_factor: "burst_size",
      factor_value: 9,
      burst_size: 9
    }),
    Map.merge(@baseline, %{
      design_id: "burst_size_15",
      varied_factor: "burst_size",
      factor_value: 15,
      burst_size: 15
    }),
    Map.merge(@baseline, %{
      design_id: "target_utilization_0p85",
      varied_factor: "target_utilization",
      factor_value: 0.85,
      target_utilization: 0.85
    }),
    Map.merge(@baseline, %{
      design_id: "target_utilization_1p05",
      varied_factor: "target_utilization",
      factor_value: 1.05,
      target_utilization: 1.05
    }),
    Map.merge(@baseline, %{
      design_id: "target_utilization_1p15",
      varied_factor: "target_utilization",
      factor_value: 1.15,
      target_utilization: 1.15
    }),
    Map.merge(@baseline, %{
      design_id: "batch_size_2",
      varied_factor: "batch_size",
      factor_value: 2,
      batch_size: 2
    }),
    Map.merge(@baseline, %{
      design_id: "batch_size_3",
      varied_factor: "batch_size",
      factor_value: 3,
      batch_size: 3
    })
  ]

  @strategies [
    "qubo_batch_exact_sequencing",
    "priority_aware",
    "deadline_aware_dispatch",
    "duration_aware_dispatch",
    "shortest_queue",
    "min_cost_greedy"
  ]

  def baseline, do: @baseline
  def design_points, do: @design_points
  def strategies, do: @strategies
  def seeds, do: Enum.to_list(31..60)

  def build(opts \\ []) do
    design_points = Keyword.get(opts, :design_points, design_points())
    seeds = Keyword.get(opts, :seeds, seeds())
    strategies = Keyword.get(opts, :strategies, strategies())

    for design <- design_points,
        seed <- seeds,
        strategy <- strategies do
      design
      |> Map.put(:seed, seed)
      |> Map.put(:strategy, strategy)
    end
  end
end
