defmodule EventSchedulerSim.Experiment.PilotValidator do
  @moduledoc """
  Validates the reproducibility gate for a repeated experimental pilot.
  """

  alias EventSchedulerSim.Experiment.OutputValidator
  alias EventSchedulerSim.Json

  @compared_files [
    "runs.csv",
    "runs.json",
    "aggregated.csv",
    "aggregated.json",
    "manifest.json"
  ]

  def validate!(primary_dir, repeat_dir, expected_runs)
      when is_binary(primary_dir) and is_binary(repeat_dir) and is_integer(expected_runs) and
             expected_runs > 0 do
    primary_report = OutputValidator.validate!(primary_dir, expected_runs)
    OutputValidator.validate!(repeat_dir, expected_runs)
    hashes = compare_outputs!(primary_dir, repeat_dir)

    report = %{
      schema_version: "experiment-pilot-validation-v1",
      expected_run_count: expected_runs,
      actual_run_count: primary_report.actual_run_count,
      deterministic_repeat: true,
      unique_experiment_keys: primary_report.unique_experiment_keys,
      qubo_metadata_complete: primary_report.qubo_metadata_complete,
      qubo_run_count: primary_report.qubo_run_count,
      compared_file_sha256: hashes
    }

    File.write!(
      Path.join(primary_dir, "pilot_validation.json"),
      Json.encode(report) <> "\n"
    )

    report
  end

  def validate!(_primary_dir, _repeat_dir, expected_runs) do
    raise ArgumentError,
          "expected_runs must be a positive integer, got: #{inspect(expected_runs)}"
  end

  defp compare_outputs!(primary_dir, repeat_dir) do
    Map.new(@compared_files, fn filename ->
      primary = read_required!(Path.join(primary_dir, filename))
      repeated = read_required!(Path.join(repeat_dir, filename))

      if primary != repeated do
        raise ArgumentError, "pilot repeat differs for #{filename}"
      end

      {filename, sha256(primary)}
    end)
  end

  defp read_required!(path) do
    case File.read(path) do
      {:ok, content} -> content
      {:error, reason} -> raise File.Error, reason: reason, action: "read file", path: path
    end
  end

  defp sha256(content) do
    :sha256
    |> :crypto.hash(content)
    |> Base.encode16(case: :lower)
  end
end
