defmodule EventSchedulerSim.SolverCorpusTest do
  use ExUnit.Case

  alias EventSchedulerSim.Experiment.SolverCorpus

  test "exports generated instances with exact references and decoding metadata" do
    opts = [
      profiles: ["burst_critical"],
      seeds: [31],
      batch_sizes: [2],
      batches: 1,
      max_variables: 6,
      exact_timeout_ms: 10_000
    ]

    assert SolverCorpus.expected_count(opts) == 1
    assert [instance] = SolverCorpus.build(opts)
    assert instance.variable_count == 6
    assert instance.batch_size == 2
    assert instance.starvation_threshold_ms == 900
    assert instance.scenario_metadata.profile == "burst_critical"
    assert instance.scenario_metadata.seed == 31
    assert instance.exact_solution.constraint_violations == 0
    assert instance.exact_solution.solver_time_ms >= 0
    assert instance.instance_id =~ "events_2"
  end

  test "uses unique ids across frozen batch sizes" do
    instances =
      SolverCorpus.build(
        profiles: ["burst_critical"],
        seeds: [31],
        batch_sizes: [2, 3],
        batches: 1,
        max_variables: 9,
        exact_timeout_ms: 10_000
      )

    ids = Enum.map(instances, & &1.instance_id)

    assert length(instances) == 2
    assert length(Enum.uniq(ids)) == 2
  end
end
