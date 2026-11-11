param(
    [string]$Python = "python",
    [string]$InputPath = "results/raw/qubo_component_ablation_matrix/runs.csv",
    [string]$OutputDir = "results/processed/qubo_component_ablation",
    [int]$BootstrapResamples = 10000,
    [int]$AnalysisSeed = 20261110
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $repoRoot

try {
    & $Python -m unittest discover -s analysis -p "test_qubo_component_ablation_analysis.py"
    if ($LASTEXITCODE -ne 0) {
        throw "QUBO component-ablation analysis unit tests failed."
    }

    & $Python analysis\qubo_component_ablation_analysis.py `
        --input $InputPath `
        --output $OutputDir `
        --bootstrap-resamples $BootstrapResamples `
        --analysis-seed $AnalysisSeed
    if ($LASTEXITCODE -ne 0) {
        throw "QUBO component-ablation analysis failed."
    }

    & $Python analysis\audit_qubo_component_ablation.py `
        --runs $InputPath `
        --contrasts (Join-Path $OutputDir "primary_contrasts.csv") `
        --output (Join-Path $OutputDir "independent_audit.json")
    if ($LASTEXITCODE -ne 0) {
        throw "Independent QUBO component-ablation analysis audit failed."
    }
}
finally {
    Pop-Location
}
