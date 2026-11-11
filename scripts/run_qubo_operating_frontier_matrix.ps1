param(
    [string]$Seeds = "31..60",
    [string]$OutDir = "/workspace/results/raw/qubo_operating_frontier_matrix",
    [int]$ExpectedRuns = 2160,
    [string]$ImageName = "quantum-inspired-event-scheduling-sim"
)

$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$projectRoot = (Resolve-Path (Join-Path $repoRoot "code\event_scheduler_sim")).Path

docker build -t $ImageName $projectRoot
docker run --rm -v "${repoRoot}:/workspace" -w /workspace/code/event_scheduler_sim $ImageName mix deps.get

docker run --rm -v "${repoRoot}:/workspace" -w /workspace/code/event_scheduler_sim $ImageName mix sim.sensitivity `
    --seeds $Seeds `
    --out $OutDir

docker run --rm -v "${repoRoot}:/workspace" -w /workspace/code/event_scheduler_sim $ImageName mix sim.experiment.validate `
    --dir $OutDir `
    --expected-runs $ExpectedRuns
