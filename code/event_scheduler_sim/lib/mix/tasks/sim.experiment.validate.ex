defmodule Mix.Tasks.Sim.Experiment.Validate do
  use Mix.Task

  alias EventSchedulerSim.Experiment.OutputValidator
  alias EventSchedulerSim.Json

  @shortdoc "Validates an exported experimental matrix"

  @impl Mix.Task
  def run(args) do
    Mix.Task.run("app.start")

    {opts, _rest, invalid} =
      OptionParser.parse(args,
        strict: [
          dir: :string,
          expected_runs: :integer
        ]
      )

    if invalid != [] do
      Mix.raise("Invalid options: #{inspect(invalid)}")
    end

    output_dir = Keyword.fetch!(opts, :dir)
    expected_runs = Keyword.fetch!(opts, :expected_runs)
    report = OutputValidator.validate!(output_dir, expected_runs)
    report_path = Path.join(output_dir, "matrix_validation.json")

    File.write!(report_path, Json.encode(report) <> "\n")

    Mix.shell().info("Matrix runs: #{report.actual_run_count}")
    Mix.shell().info("QUBO runs with complete metadata: #{report.qubo_run_count}")
    Mix.shell().info("Unique experiment keys: #{report.unique_experiment_keys}")
    Mix.shell().info("Validation: #{report_path}")
  end
end
