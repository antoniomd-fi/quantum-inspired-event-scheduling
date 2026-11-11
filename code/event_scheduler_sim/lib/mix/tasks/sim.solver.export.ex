defmodule Mix.Tasks.Sim.Solver.Export do
  use Mix.Task

  @shortdoc "Exports the frozen local-solver QUBO corpus"

  @impl Mix.Task
  def run(args) do
    Mix.Task.run("app.start")

    {opts, _rest, invalid} =
      OptionParser.parse(args,
        strict: [
          profiles: :string,
          seeds: :string,
          batch_sizes: :string,
          load: :string,
          batches: :integer,
          profile: :string,
          max_variables: :integer,
          exact_timeout_ms: :integer,
          out: :string
        ]
      )

    if invalid != [] do
      Mix.raise("Invalid options: #{inspect(invalid)}")
    end

    defaults = EventSchedulerSim.Experiment.SolverCorpus.defaults()

    corpus_opts = [
      profiles: split_strings(opts[:profiles], defaults.profiles),
      seeds: split_integers(opts[:seeds], defaults.seeds),
      batch_sizes: split_integers(opts[:batch_sizes], defaults.batch_sizes),
      load_level: Keyword.get(opts, :load, defaults.load_level),
      batches: Keyword.get(opts, :batches, defaults.batches),
      profile: Keyword.get(opts, :profile, defaults.profile),
      max_variables: Keyword.get(opts, :max_variables, defaults.max_variables),
      exact_timeout_ms: Keyword.get(opts, :exact_timeout_ms, defaults.exact_timeout_ms)
    ]

    output_dir =
      Keyword.get(opts, :out, "../../results/raw/local_qubo_solver_instances")

    instances = EventSchedulerSim.Experiment.SolverCorpus.build(corpus_opts)
    expected = EventSchedulerSim.Experiment.SolverCorpus.expected_count(corpus_opts)

    if length(instances) != expected do
      Mix.raise("Expected #{expected} solver instances, built #{length(instances)}")
    end

    instance_ids = Enum.map(instances, & &1.instance_id)

    if length(instance_ids) != length(Enum.uniq(instance_ids)) do
      Mix.raise("Solver corpus contains duplicate instance ids")
    end

    EventSchedulerSim.Qubo.Export.write!(instances, output_dir)

    Mix.shell().info("QUBO solver instances: #{length(instances)}")
    Mix.shell().info("Profiles: #{Enum.join(corpus_opts[:profiles], ",")}")
    Mix.shell().info("Seeds: #{Enum.join(corpus_opts[:seeds], ",")}")
    Mix.shell().info("Batch sizes: #{Enum.join(corpus_opts[:batch_sizes], ",")}")
    Mix.shell().info("Output: #{output_dir}")
  end

  defp split_strings(nil, defaults), do: defaults

  defp split_strings(value, _defaults) do
    value
    |> String.split(",", trim: true)
    |> Enum.map(&String.trim/1)
    |> Enum.reject(&(&1 == ""))
  end

  defp split_integers(nil, defaults), do: defaults

  defp split_integers(value, _defaults) do
    value
    |> split_strings([])
    |> Enum.map(&String.to_integer/1)
  end
end
