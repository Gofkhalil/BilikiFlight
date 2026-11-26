$ErrorActionPreference = 'Stop'
$backendScript = Join-Path $PSScriptRoot 'start_backend.ps1'
$frontendScript = Join-Path $PSScriptRoot 'start_frontend.ps1'
Start-Process powershell.exe -ArgumentList @('-NoExit','-File',('"{0}"' -f $backendScript))
Start-Process powershell.exe -ArgumentList @('-NoExit','-File',('"{0}"' -f $frontendScript))
