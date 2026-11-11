defmodule EventSchedulerSim.Strategies.QuboBatchExactV1Arrival do
  alias EventSchedulerSim.Strategies.QuboBatchExact

  def name, do: "qubo_batch_exact_v1_arrival"
  def schedule(scenario), do: QuboBatchExact.schedule(scenario, :v1_arrival)
end
