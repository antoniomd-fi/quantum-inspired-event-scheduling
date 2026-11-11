defmodule EventSchedulerSim.QuboAblationTest do
  use ExUnit.Case

  alias EventSchedulerSim.Event
  alias EventSchedulerSim.Qubo.Builder
  alias EventSchedulerSim.Qubo.Profile
  alias EventSchedulerSim.Scenario
  alias EventSchedulerSim.Scheduler
  alias EventSchedulerSim.Strategies.QuboBatchExact
  alias EventSchedulerSim.Worker

  test "registers each QUBO v1 ablation as an experimental strategy" do
    expected_names = [
      "qubo_batch_exact_v1_arrival",
      "qubo_batch_exact_v1_no_critical_pair",
      "qubo_batch_exact_v1_no_sequencing"
    ]

    assert Enum.all?(expected_names, &(&1 in EventSchedulerSim.Strategy.experimental_names()))

    for name <- expected_names do
      assert EventSchedulerSim.Strategy.resolve!(name).name() == name
    end
  end

  test "keeps QUBO v1 coefficients fixed in the arrival-only ablation" do
    full_opts = Profile.builder_opts(:sequencing)
    arrival_opts = Profile.builder_opts(:v1_arrival)

    assert Keyword.delete(full_opts, :qubo_profile) ==
             Keyword.delete(arrival_opts, :qubo_profile)

    assert Profile.get!(:sequencing).batch_size == Profile.get!(:v1_arrival).batch_size
    assert Profile.get!(:sequencing).batch_order == :priority_arrival
    assert Profile.get!(:v1_arrival).batch_order == :arrival
  end

  test "exports complete effective QUBO metadata and validates a repeated pilot" do
    primary_dir = Path.join(System.tmp_dir!(), "event_scheduler_sim_qubo_pilot_primary")
    repeat_dir = Path.join(System.tmp_dir!(), "event_scheduler_sim_qubo_pilot_repeat")
    File.rm_rf!(primary_dir)
    File.rm_rf!(repeat_dir)

    opts = [
      profiles: ["burst_critical"],
      load_levels: ["high"],
      seeds: [31],
      strategies: ["qubo_batch_exact_sequencing", "qubo_batch_exact_v1_no_sequencing"]
    ]

    EventSchedulerSim.Experiment.Runner.run(Keyword.put(opts, :output_dir, primary_dir))

    EventSchedulerSim.Experiment.Runner.run(Keyword.put(opts, :output_dir, repeat_dir))

    report =
      EventSchedulerSim.Experiment.PilotValidator.validate!(primary_dir, repeat_dir, 2)

    output_report =
      EventSchedulerSim.Experiment.OutputValidator.validate!(primary_dir, 2)

    runs_csv = File.read!(Path.join(primary_dir, "runs.csv"))

    assert report.actual_run_count == 2
    assert report.qubo_run_count == 2
    assert report.deterministic_repeat
    assert report.unique_experiment_keys
    assert report.qubo_metadata_complete
    assert output_report.actual_run_count == 2
    assert output_report.qubo_run_count == 2
    assert File.exists?(Path.join(primary_dir, "pilot_validation.json"))
    assert runs_csv =~ "qubo_objective_latency_weight"
    assert runs_csv =~ "burst_critical|high|31|qubo_batch_exact_sequencing"
    assert runs_csv =~ "sequencing,priority_arrival,4,1.0e5,0.01,0.8,8.0,4.0"
  end

  test "changes only the intended pairwise coefficients across sequencing ablations" do
    worker = %Worker{id: "w1", speed: 1.0, weight: 1}

    events = [
      %Event{
        id: "standard",
        type: "standard",
        arrival_time: 0,
        duration_ms: 20,
        priority: 1,
        deadline_ms: 60
      },
      %Event{
        id: "critical",
        type: "critical",
        arrival_time: 1,
        duration_ms: 20,
        priority: 10,
        deadline_ms: 25
      }
    ]

    scenario = %Scenario{
      name: "qubo_ablation_coefficients",
      starvation_threshold_ms: 50,
      workers: [worker],
      events: events
    }

    state = Scheduler.initial_state(scenario.workers)
    full_model = build_model(scenario, state, :sequencing)
    no_critical_model = build_model(scenario, state, :v1_no_critical_pair)
    no_sequencing_model = build_model(scenario, state, :v1_no_sequencing)

    assert full_model.constant == no_critical_model.constant
    assert full_model.constant == no_sequencing_model.constant
    assert full_model.linear == no_critical_model.linear
    assert full_model.linear == no_sequencing_model.linear

    full_pair = Map.fetch!(full_model.quadratic, {0, 1})
    no_critical_pair = Map.fetch!(no_critical_model.quadratic, {0, 1})
    no_sequencing_pair = Map.fetch!(no_sequencing_model.quadratic, {0, 1})

    assert full_pair > no_critical_pair
    assert no_critical_pair > no_sequencing_pair
    assert_in_delta full_pair - no_critical_pair, 80.0, 1.0e-9
    assert_in_delta no_critical_pair - no_sequencing_pair, 136.0, 1.0e-9
  end

  test "isolates arrival batching from priority-aware batching" do
    scenario = ordering_scenario()

    priority_order =
      scenario
      |> QuboBatchExact.schedule(:sequencing)
      |> Enum.map(& &1.event_id)

    arrival_order =
      scenario
      |> QuboBatchExact.schedule(:v1_arrival)
      |> Enum.map(& &1.event_id)

    assert priority_order == ["e5", "e6", "e4", "e3", "e2", "e1"]
    assert arrival_order == ["e4", "e3", "e2", "e1", "e5", "e6"]
  end

  test "allows controlled batch-size sensitivity runs" do
    event_order =
      ordering_scenario()
      |> QuboBatchExact.schedule(:v1_arrival, batch_size: 2)
      |> Enum.map(& &1.event_id)

    assert event_order == ["e2", "e1", "e4", "e3", "e5", "e6"]

    assert_raise ArgumentError, ~r/batch_size must be a positive integer/, fn ->
      QuboBatchExact.schedule(ordering_scenario(), :sequencing, batch_size: 0)
    end
  end

  defp build_model(scenario, state, profile) do
    Builder.build(
      scenario,
      scenario.events,
      scenario.workers,
      state,
      Profile.builder_opts(profile)
    )
  end

  defp ordering_scenario do
    priorities = [1, 2, 3, 4, 10, 9]

    events =
      priorities
      |> Enum.with_index(1)
      |> Enum.map(fn {priority, index} ->
        %Event{
          id: "e#{index}",
          type: if(priority >= 8, do: "critical", else: "standard"),
          arrival_time: 0,
          duration_ms: 1,
          priority: priority,
          deadline_ms: 100
        }
      end)

    %Scenario{
      name: "qubo_ablation_batch_order",
      starvation_threshold_ms: 100,
      workers: [%Worker{id: "w1", speed: 1.0, weight: 1}],
      events: events
    }
  end
end
