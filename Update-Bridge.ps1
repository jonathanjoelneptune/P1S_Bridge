$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
Write-Host "Stop the running bridge before updating (Ctrl+C in its window)."
git pull --ff-only
if ($LASTEXITCODE -ne 0) { throw "Update failed. Resolve local changes or merge conflicts without discarding your files." }
Write-Host "Update complete. Run Start-Bridge.ps1 again with the same options."
