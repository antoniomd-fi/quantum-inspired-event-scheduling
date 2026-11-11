defmodule EventSchedulerSim.Experiment.SensitivityRunner do
  alias EventSchedulerSim.Csv
  alias EventSchedulerSim.Experiment.ScenarioGenerator
  alias EventSchedulerSim.Experiment.SensitivityMatrix
  alias EventSchedulerSim.Experiment.StrategyMetadata
  alias EventSchedulerSim.Json
  alias EventSchedulerSim.Simulator
  alias EventSchedulerSim.Stats
  alias EventSchedulerSim.Strategies.QuboBatchExact
  alias EventSchedulerSim.Strategy

  @qubo_strategy "qubo_batch_exact_sequencing"

  @run_headers [
    "experiment_key",
    "design_id",
    "varied_factor",
    "factor_value",
    "seed",
    "scenario",
    "strategy",
    "strategy_family",
    "critical_ratio",
    "burst_size",
    "target_utilization",
    "batch_size",
    "qubo_profile",
    "qubo_batch_order",
    "qubo_batch_size",
    "qubo_assignment_penalty",
    "qubo_balance_weight",
    "qubo_sequencing_wait_weight",
    "qubo_sequencing_deadline_weight",
    "qubo_sequencing_critical_weight",
    "qubo_objective_latency_weight",
    "qubo_objective_waiting_weight",
    "qubo_objective_deadline_weight",
    "qubo_objective_critical_waiting_weight",
    "qubo_objective_starvation_weight",
    "qubo_objective_imbalance_weight",
    "actual_critical_ratio",
    "estimated_interarrival_ms",
    "total_events",
    "makespan_ms",
    "throughput_events_per_second",
    "average_latency_ms",
    "p95_latency_ms",
    "p99_latency_ms",
    "max_latency_ms",
    "average_waiting_time_ms",
    "max_waiting_time_ms",
    "deadline_hit_rate",
    "critical_deadline_hit_rate",
    "starvation_count",
    "event_count_fairness_jain_index",
    "worker_utilization_fairness_jain_index",
    "objective_total_cost",
    "objective_average_cost_per_event"
  ]

  @aggregate_metrics [
    :actual_critical_ratio,
    :estimated_interarrival_ms,
    :makespan_ms,
    :throughput_events_per_second,
    :average_latency_ms,
    :p95_latency_ms,
    :p99_latency_ms,
    :max_latency_ms,
    :average_waiting_time_ms,
    :max_waiting_time_ms,
    :deadline_hit_rate,
    :critical_deadline_hit_rate,
    :starvation_count,
    :event_count_fairness_jain_index,
    :worker_utilization_fairness_jain_index,
    :objective_total_cost,
    :objective_average_cost_per_event
  ]

  def run(opts \\ []) do
    matrix = SensitivityMatrix.build(opts)
    output_dir = Keyword.get(opts, :output_dir, "results/sensitivity_matrix")
    File.mkdir_p!(output_dir)

    runs = Enum.map(matrix, &run_one/1)
    validate_runs!(matrix, runs)
    aggregates = aggregate(runs)
    manifest = build_manifest(runs, aggregates)

    File.write!(Path.join(output_dir, "runs.csv"), runs_csv(runs))
    File.write!(Path.join(output_dir, "runs.json"), Json.encode(runs_json(runs)) <> "\n")
    File.write!(Path.join(output_dir, "aggregated.csv"), aggregated_csv(aggregates))
    File.write!(Path.join(output_dir, "aggregated.json"), Json.encode(aggregates) <> "\n")
    File.write!(Path.join(output_dir, "manifest.json"), Json.encode(manifest) <> "\n")

    %{
      output_dir: output_dir,
      run_count: length(runs),
      aggregate_count: length(aggregates),
      manifest: manifest
    }
  end

  defp run_one(experiment) do
    scenario =
      ScenarioGenerator.build(
        profile: "burst_critical",
        load_level: "high",
        seed: experiment.seed,
        critical_ratio: experiment.critical_ratio,
        burst_size: experiment.burst_size,
        target_utilization: experiment.target_utilization,
        scenario_name: "burst_critical_#{experiment.design_id}_seed_#{experiment.seed}"
      )

    result = run_strategy(scenario, experiment.strategy, experiment.batch_size)
    metadata = StrategyMetadata.for(experiment.strategy, batch_size: experiment.batch_size)

    Map.merge(experiment, %{
      experiment_key: experiment_key(experiment),
      scenario: scenario.name,
      strategy_metadata: metadata,
      workload_metadata: scenario.metadata,
      metrics: result.metrics
    })
  end

  defp run_strategy(scenario, @qubo_strategy, batch_size) do
    Simulator.run_with(scenario, @qubo_strategy, fn candidate ->
      QuboBatchExact.schedule(candidate, :sequencing, batch_size: batch_size)
    end)
  end

  defp run_strategy(scenario, strategy_name, _batch_size) do
    Simulator.run(scenario, Strategy.resolve!(strategy_name))
  end

  defp aggregate(runs) do
    runs
    |> Enum.group_by(&{&1.design_id, &1.strategy})
    |> Enum.map(fn {{_design_id, strategy}, group} ->
      exemplar = hd(group)

      metric_summary =
        @aggregate_metrics
        |> Enum.flat_map(fn metric ->
          summary = group |> Enum.map(&metric_value(&1, metric)) |> Stats.summary()

          [
            {:"#{metric}_mean", summary.mean},
            {:"#{metric}_stddev", summary.stddev},
            {:"#{metric}_min", summary.min},
            {:"#{metric}_max", summary.max}
          ]
        end)
        |> Map.new()

      %{
        design_id: exemplar.design_id,
        varied_factor: exemplar.varied_factor,
        factor_value: exemplar.factor_value,
        critical_ratio: exemplar.critical_ratio,
        burst_size: exemplar.burst_size,
        target_utilization: exemplar.target_utilization,
        batch_size: exemplar.batch_size,
        strategy: strategy,
        repetitions: length(group)
      }
      |> Map.merge(metric_summary)
    end)
    |> Enum.sort_by(&{design_index(&1.design_id), strategy_index(&1.strategy)})
  end

  defp runs_csv(runs) do
    rows = Enum.map(runs, &run_csv_row/1)
    Csv.encode_rows(@run_headers, rows)
  end

  defp run_csv_row(run) do
    metadata = run.strategy_metadata
    workload = run.workload_metadata
    metrics = run.metrics

    [
      run.experiment_key,
      run.design_id,
      run.varied_factor,
      run.factor_value,
      run.seed,
      run.scenario,
      run.strategy,
      metadata.strategy_family,
      run.critical_ratio,
      run.burst_size,
      run.target_utilization,
      run.batch_size,
      metadata.qubo_profile,
      metadata.qubo_batch_order,
      metadata.qubo_batch_size,
      metadata.qubo_assignment_penalty,
      metadata.qubo_balance_weight,
      metadata.qubo_sequencing_wait_weight,
      metadata.qubo_sequencing_deadline_weight,
      metadata.qubo_sequencing_critical_weight,
      metadata.qubo_objective_latency_weight,
      metadata.qubo_objective_waiting_weight,
      metadata.qubo_objective_deadline_weight,
      metadata.qubo_objective_critical_waiting_weight,
      metadata.qubo_objective_starvation_weight,
      metadata.qubo_objective_imbalance_weight,
      workload.actual_critical_ratio,
      workload.estimated_interarrival_ms,
      metrics.total_events,
      metrics.makespan_ms,
      metrics.throughput_events_per_second,
      metrics.average_latency_ms,
      metrics.p95_latency_ms,
      metrics.p99_latency_ms,
      metrics.max_latency_ms,
      metrics.average_waiting_time_ms,
      metrics.max_waiting_time_ms,
      metrics.deadline_hit_rate,
      metrics.critical_deadline_hit_rate,
      metrics.starvation_count,
      metrics.event_count_fairness_jain_index,
      metrics.worker_utilization_fairness_jain_index,
      metrics.objective_total_cost,
      metrics.objective_average_cost_per_event
    ]
  end

  defp runs_json(runs) do
    Enum.map(runs, fn run ->
      %{
        experiment_key: run.experiment_key,
        design_id: run.design_id,
        varied_factor: run.varied_factor,
        factor_value: run.factor_value,
        seed: run.seed,
        scenario: run.scenario,
        strategy: run.strategy,
        configuration: %{
          critical_ratio: run.critical_ratio,
          burst_size: run.burst_size,
          target_utilization: run.target_utilization,
          batch_size: run.batch_size
        },
        strategy_metadata: run.strategy_metadata,
        workload_metadata: run.workload_metadata,
        metrics: run.metrics
      }
    end)
  end

  defp aggregated_csv(aggregates) do
    headers = aggregate_headers()

    rows =
      Enum.map(aggregates, fn row -> Enum.map(headers, &Map.fetch!(row, String.to_atom(&1))) end)

    Csv.encode_rows(headers, rows)
  end

  defp aggregate_headers do
    base = [
      "design_id",
      "varied_factor",
      "factor_value",
      "critical_ratio",
      "burst_size",
      "target_utilization",
      "batch_size",
      "strategy",
      "repetitions"
    ]

    metrics =
      Enum.flat_map(@aggregate_metrics, fn metric ->
        [
          "#{metric}_mean",
          "#{metric}_stddev",
          "#{metric}_min",
          "#{metric}_max"
        ]
      end)

    base ++ metrics
  end

  defp metric_value(run, metric) do
    case Map.fetch(run.metrics, metric) do
      {:ok, value} -> value
      :error -> Map.fetch!(run.workload_metadata, metric)
    end
  end

  defp validate_runs!(matrix, runs) do
    if length(matrix) != length(runs) do
      raise ArgumentError, "sensitivity run count does not match the matrix"
    end

    keys = Enum.map(runs, & &1.experiment_key)

    if MapSet.size(MapSet.new(keys)) != length(keys) do
      raise ArgumentError, "sensitivity matrix contains duplicate experiment keys"
    end
  end

  defp build_manifest(runs, aggregates) do
    executed_design_ids = runs |> Enum.map(& &1.design_id) |> MapSet.new()

    executed_design_points =
      SensitivityMatrix.design_points()
      |> Enum.filter(&MapSet.member?(executed_design_ids, &1.design_id))

    %{
      schema_version: "sensitivity-matrix-v1",
      run_count: length(runs),
      aggregate_count: length(aggregates),
      unique_experiment_keys: true,
      design_points: executed_design_points,
      seeds: runs |> Enum.map(& &1.seed) |> Enum.uniq() |> Enum.sort(),
      strategies: runs |> Enum.map(& &1.strategy) |> Enum.uniq() |> Enum.sort()
    }
  end

  defp experiment_key(experiment) do
    Enum.join([experiment.design_id, experiment.seed, experiment.strategy], "|")
  end

  defp design_index(design_id) do
    SensitivityMatrix.design_points()
    |> Enum.find_index(&(&1.design_id == design_id))
  end

  defp strategy_index(strategy) do
    SensitivityMatrix.strategies()
    |> Enum.find_index(&(&1 == strategy))
  end
end
