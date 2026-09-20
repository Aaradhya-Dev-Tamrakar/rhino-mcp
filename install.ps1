<#
.SYNOPSIS
    Installer for Rhinoceros 3D & Grasshopper MCP Bridge.

.DESCRIPTION
    install.ps1 copies the rhino_mcp package into your Rhinoceros scripts directory:
    %APPDATA%\McNeel\Rhinoceros\scripts\
#>

[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$RhinoScriptsDir = Join-Path $env:APPDATA "McNeel\Rhinoceros\scripts"
$SourceDir = Join-Path $PSScriptRoot "rhino_mcp"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " Rhinoceros 3D & Grasshopper MCP Installer" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

if (-not (Test-Path $RhinoScriptsDir)) {
    Write-Host "Creating Rhino scripts directory: $RhinoScriptsDir" -ForegroundColor Yellow
    New-Item -ItemType Directory -Path $RhinoScriptsDir -Force | Out-Null
}

$TargetModuleDir = Join-Path $RhinoScriptsDir "rhino_mcp"
Write-Host "Installing rhino_mcp to: $TargetModuleDir" -ForegroundColor Cyan
Copy-Item -Path $SourceDir -Destination $TargetModuleDir -Recurse -Force

Write-Host "`nInstallation successful!" -ForegroundColor Green
Write-Host "To run the bridge inside Rhino, run this command in Rhino's command bar:" -ForegroundColor Yellow
Write-Host "    _-RunPythonScript `"$TargetModuleDir\startup.py`"" -ForegroundColor White
