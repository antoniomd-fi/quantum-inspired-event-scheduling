param(
    [string]$ElixirImage = "quantum-inspired-event-scheduling-sim",
    [string]$SolverImage = "quantum-inspired-event-scheduling-solver",
    [string]$InstancesDir = "results/raw/local_qubo_solver_instances",
    [string]$PilotDir = "results/raw/local_qubo_solver_pilot"
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$projectRoot = Join-Path $repoRoot "code/event_scheduler_sim"
$solverContext = Join-Path $repoRoot "analysis/solver_benchmark"
$solverDockerfile = Join-Path $solverContext "Dockerfile"

function Assert-LastExitCode([string]$Message) {
    if ($LASTEXITCODE -ne 0) {
        throw $Message
    }
}

Push-Location $repoRoot

try {
    docker build -t $ElixirImage $projectRoot
    Assert-LastExitCode "Failed to build the Elixir simulator image."

    docker run --rm `
        -v "${repoRoot}:/workspace" `
        -w /workspace/code/event_scheduler_sim `
        $ElixirImage `
        mix test
    Assert-LastExitCode "Elixir tests failed."

    docker run --rm `
        -v "${repoRoot}:/workspace" `
        -w /workspace/code/event_scheduler_sim `
        $ElixirImage `
        mix sim.solver.export `
        --out "/workspace/$InstancesDir"
    Assert-LastExitCode "Failed to export the frozen solver corpus."

    docker build -t $SolverImage -f $solverDockerfile $solverContext
    Assert-LastExitCode "Failed to build the local Ocean solver image."

    docker run --rm `
        -v "${repoRoot}:/workspace" `
        -w /workspace `
        $SolverImage `
        python -m unittest discover `
        -s analysis/solver_benchmark `
        -p "test_*.py"
    Assert-LastExitCode "Local solver unit tests failed."

    foreach ($runName in @("run_a", "run_b")) {
        docker run --rm `
            -v "${repoRoot}:/workspace" `
            -w /workspace `
            $SolverImage `
            python analysis/solver_benchmark/solver_benchmark.py `
            --instances "/workspace/$InstancesDir" `
            --out "/workspace/$PilotDir/$runName" `
            --seeds 7001 `
            --reads 10 `
            --sweeps 100 `
            --one-per-variable-count `
            --expected-instances 5
        Assert-LastExitCode "Local solver pilot $runName failed."
    }

    docker run --rm `
        -v "${repoRoot}:/workspace" `
        -w /workspace `
        $SolverImage `
        python analysis/solver_benchmark/audit_solver_pilot.py `
        --first "/workspace/$PilotDir/run_a/attempts.json" `
        --second "/workspace/$PilotDir/run_b/attempts.json" `
        --output "/workspace/$PilotDir/pilot_validation.json"
    Assert-LastExitCode "Independent local solver pilot audit failed."
}
finally {
    Pop-Location
}
