defmodule Mix.Tasks.Sim.Pilot.Validate do
  use Mix.Task

  alias EventSchedulerSim.Experiment.PilotValidator

  @shortdoc "Validates a repeated experimental pilot"

  @impl Mix.Task
  def run(args) do
    Mix.Task.run("app.start")

    {opts, _rest, invalid} =
      OptionParser.parse(args,
        strict: [
          primary: :string,
          repeat: :string,
          expected_runs: :integer
        ]
      )

    if invalid != [] do
      Mix.raise("Invalid options: #{inspect(invalid)}")
    end

    primary_dir = Keyword.fetch!(opts, :primary)
    repeat_dir = Keyword.fetch!(opts, :repeat)
    expected_runs = Keyword.fetch!(opts, :expected_runs)

    report = PilotValidator.validate!(primary_dir, repeat_dir, expected_runs)

    Mix.shell().info("Pilot runs: #{report.actual_run_count}")
    Mix.shell().info("QUBO runs with complete metadata: #{report.qubo_run_count}")
    Mix.shell().info("Deterministic repeat: #{report.deterministic_repeat}")
    Mix.shell().info("Unique experiment keys: #{report.unique_experiment_keys}")
    Mix.shell().info("Validation: #{Path.join(primary_dir, "pilot_validation.json")}")
  end
end
