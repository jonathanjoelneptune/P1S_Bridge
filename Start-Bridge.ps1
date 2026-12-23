param([switch]$Printer,[switch]$CaptureStudio,[switch]$WriteSettings,[string]$SharedFolder="")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    py -3 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Install Python 3.11 or 3.12 from python.org, then try again." }
}
$Python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
& $Python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
$BridgeArgs = @("bridge.py")
if ($Printer) { $BridgeArgs += "--printer" }
if ($CaptureStudio) { $BridgeArgs += "--capture-studio" }
if ($WriteSettings) { $BridgeArgs += "--write-settings" }
if ($SharedFolder) { $BridgeArgs += @("--shared", $SharedFolder) }
& $Python @BridgeArgs
