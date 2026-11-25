param(
    [string]$Image = "quantum-inspired-event-scheduling-qaoa",
    [string]$InstancesDir = "results/raw/local_qubo_solver_instances",
    [string]$PilotDir = "results/raw/qaoa_resource_pilot"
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
        python -m unittest discover `
        -s analysis/qaoa_resource_benchmark `
        -p "test_*.py"
    Assert-LastExitCode "QAOA resource unit tests failed."

    foreach ($runName in @("run_a", "run_b")) {
        docker run --rm -v "${repoRoot}:/workspace" -w /workspace $Image `
            python analysis/qaoa_resource_benchmark/qaoa_resource_benchmark.py `
            --instances "/workspace/$InstancesDir" `
            --out "/workspace/$PilotDir/$runName" `
            --reps 1,2 `
            --seeds 7300 `
            --topologies logical,full,line,heavy_hex `
            --one-per-variable-count `
            --expected-instances 5
        Assert-LastExitCode "QAOA resource pilot $runName failed."
    }

    docker run --rm -v "${repoRoot}:/workspace" -w /workspace $Image `
        python analysis/qaoa_resource_benchmark/audit_qaoa_resource_pilot.py `
        --first "/workspace/$PilotDir/run_a/resource_rows.json" `
        --second "/workspace/$PilotDir/run_b/resource_rows.json" `
        --first-manifest "/workspace/$PilotDir/run_a/manifest.json" `
        --second-manifest "/workspace/$PilotDir/run_b/manifest.json" `
        --instances "/workspace/$InstancesDir" `
        --output "/workspace/$PilotDir/pilot_validation.json"
    Assert-LastExitCode "Independent QAOA resource pilot audit failed."
}
finally {
    Pop-Location
}
