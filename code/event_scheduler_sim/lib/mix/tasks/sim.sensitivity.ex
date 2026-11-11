defmodule Mix.Tasks.Sim.Sensitivity do
  use Mix.Task

  alias EventSchedulerSim.Experiment.SensitivityMatrix
  alias EventSchedulerSim.Experiment.SensitivityRunner

  @shortdoc "Runs the one-factor-at-a-time sensitivity matrix"

  @impl Mix.Task
  def run(args) do
    Mix.Task.run("app.start")

    {opts, _rest, invalid} =
      OptionParser.parse(args,
        strict: [
          seeds: :string,
          out: :string
        ]
      )

    if invalid != [] do
      Mix.raise("Invalid options: #{inspect(invalid)}")
    end

    result =
      SensitivityRunner.run(
        seeds: parse_seeds(Keyword.get(opts, :seeds), SensitivityMatrix.seeds()),
        output_dir: Keyword.get(opts, :out, "results/sensitivity_matrix")
      )

    Mix.shell().info("Sensitivity runs: #{result.run_count}")
    Mix.shell().info("Aggregate rows: #{result.aggregate_count}")
    Mix.shell().info("Output: #{result.output_dir}")
  end

  defp parse_seeds(nil, default), do: default

  defp parse_seeds(value, _default) do
    case String.split(value, "..", parts: 2) do
      [first, last] -> Enum.to_list(String.to_integer(first)..String.to_integer(last))
      [_single] -> value |> String.split(",", trim: true) |> Enum.map(&String.to_integer/1)
    end
  end
end
