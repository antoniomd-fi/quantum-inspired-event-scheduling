param(
    [string]$SolverImage = "quantum-inspired-event-scheduling-solver",
    [string]$InstancesDir = "results/raw/local_qubo_solver_instances",
    [string]$OutputDir = "results/raw/local_qubo_solver_benchmark"
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$solverContext = Join-Path $repoRoot "analysis/solver_benchmark"
$solverDockerfile = Join-Path $solverContext "Dockerfile"

function Assert-LastExitCode([string]$Message) {
    if ($LASTEXITCODE -ne 0) {
        throw $Message
    }
}

Push-Location $repoRoot

try {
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

    docker run --rm `
        -v "${repoRoot}:/workspace" `
        -w /workspace `
        $SolverImage `
        python analysis/solver_benchmark/solver_benchmark.py `
        --instances "/workspace/$InstancesDir" `
        --out "/workspace/$OutputDir" `
        --seeds 7101,7102,7103,7104,7105 `
        --reads 50 `
        --sweeps 1000 `
        --expected-instances 120
    Assert-LastExitCode "Complete local solver benchmark failed."

    docker run --rm `
        -v "${repoRoot}:/workspace" `
        -w /workspace `
        $SolverImage `
        python analysis/solver_benchmark/audit_solver_benchmark.py `
        --attempts "/workspace/$OutputDir/attempts.csv" `
        --summary "/workspace/$OutputDir/summary.csv" `
        --instance-summary "/workspace/$OutputDir/instance_summary.csv" `
        --manifest "/workspace/$OutputDir/manifest.json" `
        --output "/workspace/$OutputDir/independent_audit.json"
    Assert-LastExitCode "Independent local solver benchmark audit failed."
}
finally {
    Pop-Location
}
