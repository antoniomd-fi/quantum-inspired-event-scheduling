defmodule EventSchedulerSim.Simulator do
  alias EventSchedulerSim.Metrics
  alias EventSchedulerSim.Result
  alias EventSchedulerSim.Scenario

  def run(%Scenario{} = scenario, strategy) do
    run_with(scenario, strategy.name(), &strategy.schedule/1)
  end

  def run_with(%Scenario{} = scenario, strategy_name, scheduler)
      when is_binary(strategy_name) and is_function(scheduler, 1) do
    assignments = scheduler.(scenario)
    metrics = Metrics.compute(scenario, assignments)

    %Result{
      scenario: scenario,
      strategy: strategy_name,
      assignments: assignments,
      metrics: metrics
    }
  end
end
