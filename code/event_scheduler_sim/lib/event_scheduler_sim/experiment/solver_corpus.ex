defmodule EventSchedulerSim.Experiment.SolverCorpus do
  @moduledoc """
  Builds the frozen local QUBO solver corpus for the local QUBO solver benchmark.
  """

  alias EventSchedulerSim.Experiment.ScenarioGenerator
  alias EventSchedulerSim.Qubo.Export

  @default_profiles [
    "burst_critical",
    "flooding_critical",
    "heterogeneous_pressure",
    "fairness_starvation"
  ]
  @default_seeds [31, 45, 60]
  @default_batch_sizes [2, 3, 4, 5, 6]

  def defaults do
    %{
      profiles: @default_profiles,
      seeds: @default_seeds,
      batch_sizes: @default_batch_sizes,
      load_level: "high",
      batches: 2,
      profile: "sequencing",
      max_variables: 18,
      exact_timeout_ms: 60_000
    }
  end

  def build(opts \\ []) do
    config = Map.merge(defaults(), Map.new(opts))

    for profile_name <- config.profiles,
        seed <- config.seeds,
        batch_size <- config.batch_sizes,
        instance <- build_configuration(profile_name, seed, batch_size, config) do
      instance
    end
  end

  def expected_count(opts \\ []) do
    config = Map.merge(defaults(), Map.new(opts))

    length(config.profiles) * length(config.seeds) * length(config.batch_sizes) *
      config.batches
  end

  defp build_configuration(profile_name, seed, batch_size, config) do
    scenario =
      ScenarioGenerator.build(
        profile: profile_name,
        load_level: config.load_level,
        seed: seed
      )

    Export.build_for_scenario(
      scenario,
      "generated:#{profile_name}:#{config.load_level}:seed_#{seed}",
      profile: config.profile,
      batch_size: batch_size,
      batch_limit: config.batches,
      max_variables: config.max_variables,
      exact_timeout_ms: config.exact_timeout_ms
    )
  end
end
