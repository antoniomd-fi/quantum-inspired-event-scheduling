defmodule EventSchedulerSim.SensitivityTest do
  use ExUnit.Case

  alias EventSchedulerSim.Experiment.OutputValidator
  alias EventSchedulerSim.Experiment.ScenarioGenerator
  alias EventSchedulerSim.Experiment.SensitivityMatrix
  alias EventSchedulerSim.Experiment.SensitivityRunner
  alias EventSchedulerSim.Experiment.StrategyMetadata

  @configuration_keys [:critical_ratio, :burst_size, :target_utilization, :batch_size]

  test "defines one baseline and eleven one-factor sensitivity points" do
    baseline = SensitivityMatrix.baseline()
    design_points = SensitivityMatrix.design_points()

    assert length(design_points) == 12
    assert design_points |> Enum.map(& &1.design_id) |> Enum.uniq() |> length() == 12
    assert Enum.count(design_points, &(&1.design_id == "baseline")) == 1

    design_points
    |> Enum.reject(&(&1.design_id == "baseline"))
    |> Enum.each(fn point ->
      changed_keys =
        Enum.filter(@configuration_keys, fn key ->
          Map.fetch!(point, key) != Map.fetch!(baseline, key)
        end)

      assert changed_keys == [String.to_existing_atom(point.varied_factor)]
      assert point.factor_value == Map.fetch!(point, hd(changed_keys))
    end)
  end

  test "builds deterministic scenarios with explicit sensitivity overrides" do
    opts = [
      profile: "burst_critical",
      load_level: "high",
      seed: 31,
      critical_ratio: 0.16,
      burst_size: 6,
      target_utilization: 1.05,
      scenario_name: "sensitivity_override_test"
    ]

    first = ScenarioGenerator.build(opts)
    second = ScenarioGenerator.build(opts)

    assert first.name == "sensitivity_override_test"
    assert first.events == second.events
    assert first.metadata.configured_critical_ratio == 0.16
    assert first.metadata.configured_burst_size == 6
    assert first.metadata.target_utilization == 1.05
  end

  test "exports the effective QUBO batch-size override" do
    metadata = StrategyMetadata.for("qubo_batch_exact_sequencing", batch_size: 2)

    assert metadata.qubo_profile == "sequencing"
    assert metadata.qubo_batch_size == 2
    assert metadata.qubo_sequencing_wait_weight == 0.8
  end

  test "runs and validates a reduced sensitivity matrix" do
    output_dir = Path.join(System.tmp_dir!(), "event_scheduler_sim_sensitivity_test")
    File.rm_rf!(output_dir)

    design_points =
      SensitivityMatrix.design_points()
      |> Enum.filter(&(&1.design_id in ["baseline", "batch_size_2"]))

    result =
      SensitivityRunner.run(
        design_points: design_points,
        seeds: [31],
        strategies: ["qubo_batch_exact_sequencing", "priority_aware"],
        output_dir: output_dir
      )

    report = OutputValidator.validate!(output_dir, 4)
    runs_csv = File.read!(Path.join(output_dir, "runs.csv"))

    assert result.run_count == 4
    assert result.aggregate_count == 4
    assert length(result.manifest.design_points) == 2
    assert report.qubo_run_count == 2
    assert runs_csv =~ "batch_size_2|31|qubo_batch_exact_sequencing"
    assert runs_csv =~ "batch_size_2,batch_size,2,31"
  end
end
