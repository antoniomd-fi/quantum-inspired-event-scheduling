defmodule EventSchedulerSim.Strategies.QuboBatchExactV1NoCriticalPair do
  alias EventSchedulerSim.Strategies.QuboBatchExact

  def name, do: "qubo_batch_exact_v1_no_critical_pair"
  def schedule(scenario), do: QuboBatchExact.schedule(scenario, :v1_no_critical_pair)
end
