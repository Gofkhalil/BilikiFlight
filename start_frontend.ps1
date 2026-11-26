$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot 'frontend')
if (!(Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'Installer Node.js 22.12+ avec npm.' }
npm.cmd ci --no-audit --no-fund
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host 'Ouvrez http://localhost:5173 dans votre navigateur.'
npm.cmd run dev
exit $LASTEXITCODE
