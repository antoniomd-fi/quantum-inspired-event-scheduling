param(
    [string]$Python = "python",
    [string]$InputPath = "results/raw/qubo_operating_frontier_matrix/runs.csv",
    [string]$OutputDir = "results/processed/qubo_operating_frontier",
    [int]$BootstrapResamples = 10000,
    [int]$AnalysisSeed = 20261111
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $repoRoot

try {
    & $Python -m unittest discover -s analysis -p "test_qubo_operating_frontier_analysis.py"
    if ($LASTEXITCODE -ne 0) { throw "QUBO operating-frontier analysis unit tests failed." }

    & $Python analysis\qubo_operating_frontier_analysis.py `
        --input $InputPath `
        --output $OutputDir `
        --bootstrap-resamples $BootstrapResamples `
        --analysis-seed $AnalysisSeed
    if ($LASTEXITCODE -ne 0) { throw "QUBO operating-frontier analysis failed." }

    & $Python analysis\audit_qubo_operating_frontier.py `
        --runs $InputPath `
        --summary (Join-Path $OutputDir "design_summary.csv") `
        --selections (Join-Path $OutputDir "classical_strategy_selection.csv") `
        --output (Join-Path $OutputDir "independent_audit.json")
    if ($LASTEXITCODE -ne 0) { throw "Independent QUBO operating-frontier audit failed." }
}
finally {
    Pop-Location
}
