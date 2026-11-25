param(
    [string]$Image = "quantum-inspired-event-scheduling-qaoa",
    [string]$InstancesDir = "results/raw/local_qubo_solver_instances",
    [string]$OutputDir = "results/raw/qaoa_resource_benchmark"
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$dockerfile = Join-Path $repoRoot "analysis/qaoa_validation/Dockerfile"

function Assert-LastExitCode([string]$Message) {
    if ($LASTEXITCODE -ne 0) { throw $Message }
}

Push-Location $repoRoot
try {
    docker build -t $Image -f $dockerfile $repoRoot
    Assert-LastExitCode "Failed to build the QAOA resource image."
    docker run --rm -v "${repoRoot}:/workspace" -w /workspace $Image `
        python analysis/qaoa_resource_benchmark/qaoa_resource_benchmark.py `
        --instances "/workspace/$InstancesDir" `
        --out "/workspace/$OutputDir" `
        --reps 1,2 `
        --seeds 7301,7302,7303 `
        --topologies logical,full,line,heavy_hex `
        --expected-instances 120
    Assert-LastExitCode "Complete QAOA resource benchmark failed."
}
finally {
    Pop-Location
}
