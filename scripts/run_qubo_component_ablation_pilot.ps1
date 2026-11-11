param(
    [string]$Profiles = "burst_critical,fairness_starvation",
    [string]$Loads = "high",
    [string]$Seeds = "31..33",
    [string]$Strategies = "qubo_batch_exact_sequencing,qubo_batch_exact_v1_arrival,qubo_batch_exact_v1_no_sequencing,qubo_batch_exact_v1_no_critical_pair,qubo_batch_exact,priority_aware,deadline_aware_dispatch,duration_aware_dispatch,shortest_queue,min_cost_greedy",
    [string]$OutDir = "/workspace/results/raw/qubo_component_ablation_pilot",
    [string]$RepeatOutDir = "/workspace/results/raw/qubo_component_ablation_pilot_repeat",
    [int]$ExpectedRuns = 60,
    [string]$ImageName = "quantum-inspired-event-scheduling-sim"
)

$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$projectRoot = (Resolve-Path (Join-Path $repoRoot "code\event_scheduler_sim")).Path

docker build -t $ImageName $projectRoot
docker run --rm -v "${repoRoot}:/workspace" -w /workspace/code/event_scheduler_sim $ImageName mix deps.get

docker run --rm -v "${repoRoot}:/workspace" -w /workspace/code/event_scheduler_sim $ImageName mix sim.experiment `
    --profiles $Profiles `
    --loads $Loads `
    --seeds $Seeds `
    --strategies $Strategies `
    --out $OutDir

docker run --rm -v "${repoRoot}:/workspace" -w /workspace/code/event_scheduler_sim $ImageName mix sim.experiment `
    --profiles $Profiles `
    --loads $Loads `
    --seeds $Seeds `
    --strategies $Strategies `
    --out $RepeatOutDir

docker run --rm -v "${repoRoot}:/workspace" -w /workspace/code/event_scheduler_sim $ImageName mix sim.pilot.validate `
    --primary $OutDir `
    --repeat $RepeatOutDir `
    --expected-runs $ExpectedRuns
