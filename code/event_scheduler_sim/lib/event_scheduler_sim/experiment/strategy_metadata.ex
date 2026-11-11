defmodule EventSchedulerSim.Experiment.StrategyMetadata do
  alias EventSchedulerSim.Qubo.Profile

  def for(strategy_name, overrides \\ []) do
    if strategy_name in Profile.strategy_names() do
      qubo_metadata(strategy_name, overrides)
    else
      classical_metadata()
    end
  end

  defp qubo_metadata(strategy_name, overrides) do
    config = Profile.effective_config(strategy_name)
    weights = config.objective_weights

    %{
      strategy_family: "qubo",
      qubo_profile: config.profile,
      qubo_batch_order: Atom.to_string(config.batch_order),
      qubo_batch_size: Keyword.get(overrides, :batch_size, config.batch_size),
      qubo_assignment_penalty: config.assignment_penalty,
      qubo_balance_weight: config.balance_weight,
      qubo_sequencing_wait_weight: config.sequencing_wait_weight,
      qubo_sequencing_deadline_weight: config.sequencing_deadline_weight,
      qubo_sequencing_critical_weight: config.sequencing_critical_weight,
      qubo_objective_latency_weight: weights.latency_ms,
      qubo_objective_waiting_weight: weights.waiting_time_ms,
      qubo_objective_deadline_weight: weights.deadline_overrun_ms,
      qubo_objective_critical_waiting_weight: weights.critical_waiting_time_ms,
      qubo_objective_starvation_weight: weights.starvation_overrun_ms,
      qubo_objective_imbalance_weight: weights.utilization_imbalance
    }
  end

  defp classical_metadata do
    %{
      strategy_family: "classical",
      qubo_profile: nil,
      qubo_batch_order: nil,
      qubo_batch_size: nil,
      qubo_assignment_penalty: nil,
      qubo_balance_weight: nil,
      qubo_sequencing_wait_weight: nil,
      qubo_sequencing_deadline_weight: nil,
      qubo_sequencing_critical_weight: nil,
      qubo_objective_latency_weight: nil,
      qubo_objective_waiting_weight: nil,
      qubo_objective_deadline_weight: nil,
      qubo_objective_critical_waiting_weight: nil,
      qubo_objective_starvation_weight: nil,
      qubo_objective_imbalance_weight: nil
    }
  end
end
