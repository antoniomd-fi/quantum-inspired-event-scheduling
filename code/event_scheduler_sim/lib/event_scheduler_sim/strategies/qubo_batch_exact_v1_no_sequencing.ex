defmodule EventSchedulerSim.Strategies.QuboBatchExactV1NoSequencing do
  alias EventSchedulerSim.Strategies.QuboBatchExact

  def name, do: "qubo_batch_exact_v1_no_sequencing"
  def schedule(scenario), do: QuboBatchExact.schedule(scenario, :v1_no_sequencing)
end
