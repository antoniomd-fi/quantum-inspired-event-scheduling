defmodule EventSchedulerSim.Experiment.OutputValidator do
  @moduledoc """
  Validates the structural integrity of an exported experimental matrix.
  """

  @required_files [
    "runs.csv",
    "runs.json",
    "aggregated.csv",
    "aggregated.json",
    "manifest.json"
  ]

  @qubo_metadata_columns [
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
    "qubo_objective_imbalance_weight"
  ]

  def validate!(output_dir, expected_runs)
      when is_binary(output_dir) and is_integer(expected_runs) and expected_runs > 0 do
    validate_required_files!(output_dir)
    rows = read_runs!(Path.join(output_dir, "runs.csv"))
    validate_run_count!(rows, expected_runs)
    validate_unique_keys!(rows)
    qubo_run_count = validate_qubo_metadata!(rows)

    %{
      schema_version: "experiment-output-validation-v1",
      expected_run_count: expected_runs,
      actual_run_count: length(rows),
      unique_experiment_keys: true,
      qubo_metadata_complete: true,
      qubo_run_count: qubo_run_count
    }
  end

  def validate!(_output_dir, expected_runs) do
    raise ArgumentError,
          "expected_runs must be a positive integer, got: #{inspect(expected_runs)}"
  end

  defp validate_required_files!(output_dir) do
    Enum.each(@required_files, fn filename ->
      path = Path.join(output_dir, filename)

      unless File.regular?(path) do
        raise ArgumentError, "required experiment output is missing: #{path}"
      end
    end)
  end

  defp read_runs!(path) do
    [header | data_rows] =
      path
      |> File.read!()
      |> String.split(~r/\R/, trim: true)

    headers = String.split(header, ",")

    Enum.map(data_rows, fn row ->
      values = String.split(row, ",")

      if length(values) != length(headers) do
        raise ArgumentError, "malformed experiment CSV row in #{path}"
      end

      headers
      |> Enum.zip(values)
      |> Map.new()
    end)
  end

  defp validate_run_count!(rows, expected_runs) do
    if length(rows) != expected_runs do
      raise ArgumentError,
            "experiment run count mismatch: expected #{expected_runs}, got #{length(rows)}"
    end
  end

  defp validate_unique_keys!(rows) do
    keys = Enum.map(rows, &Map.fetch!(&1, "experiment_key"))

    if Enum.any?(keys, &(&1 == "")) or MapSet.size(MapSet.new(keys)) != length(keys) do
      raise ArgumentError, "experiment contains blank or duplicate experiment keys"
    end
  end

  defp validate_qubo_metadata!(rows) do
    qubo_rows = Enum.filter(rows, &(Map.fetch!(&1, "strategy_family") == "qubo"))

    if qubo_rows == [] do
      raise ArgumentError, "experiment does not contain QUBO runs"
    end

    incomplete? =
      Enum.any?(qubo_rows, fn row ->
        Enum.any?(@qubo_metadata_columns, fn column -> Map.fetch!(row, column) == "" end)
      end)

    if incomplete? do
      raise ArgumentError, "experiment contains incomplete QUBO metadata"
    end

    length(qubo_rows)
  end
end
