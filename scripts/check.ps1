# Runs every backend and frontend check. The database must be running.
$root = Split-Path $PSScriptRoot -Parent
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
$failed = @()

function Invoke-Check($name, $folder, $exe, $arguments) {
    Write-Host "`n== $name"
    Push-Location (Join-Path $root $folder)
    try { & $exe @arguments | Out-Host; if ($LASTEXITCODE -ne 0) { $script:failed += $name } }
    finally { Pop-Location }
}

Invoke-Check 'Django check' 'backend' $python @('manage.py', 'check')
Invoke-Check 'Migrations up to date' 'backend' $python @('manage.py', 'makemigrations', '--check', '--dry-run')
Invoke-Check 'Backend tests' 'backend' $python @('manage.py', 'test', '--noinput')
Invoke-Check 'Frontend lint' 'frontend' 'npm.cmd' @('run', 'lint')
Invoke-Check 'Frontend build' 'frontend' 'npm.cmd' @('run', 'build')

if ($failed) { Write-Host "`nFAILED: $($failed -join ', ')"; exit 1 }
Write-Host "`nAll checks passed."
