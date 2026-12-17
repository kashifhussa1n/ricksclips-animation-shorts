# Set up the kit on Windows: venv + packages, config.json with your Blender path, then verify (renders one test still).
# usage: .\setup.ps1 -Blender "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe"
param([string]$Blender = "")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt
if ($Blender -ne "") {
    $cfg = @{ blender = $Blender } | ConvertTo-Json
    [System.IO.File]::WriteAllText((Join-Path $PSScriptRoot "config.json"), $cfg)
}
.\.venv\Scripts\python tools\verify.py
