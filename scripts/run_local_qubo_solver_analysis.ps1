param(
    [string]$Attempts = "results/raw/local_qubo_solver_benchmark/attempts.csv",
    [string]$Output = "results/processed/local_qubo_solver_benchmark"
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot

Push-Location $repoRoot
try {
    python -m unittest discover -s analysis -p "test_local_qubo_solver_analysis.py"
    if ($LASTEXITCODE -ne 0) {
        throw "Local QUBO solver analysis unit tests failed."
    }

    python analysis/local_qubo_solver_analysis.py --attempts $Attempts --output $Output
    if ($LASTEXITCODE -ne 0) {
        throw "Local QUBO solver analysis failed."
    }

    python analysis/audit_local_qubo_solver_analysis.py --attempts $Attempts --processed $Output
    if ($LASTEXITCODE -ne 0) {
        throw "Independent Local QUBO solver analysis audit failed."
    }
}
finally {
    Pop-Location
}
