<#
.SYNOPSIS
    Automated Git synchronization and secret scanner for rhino-mcp.

.DESCRIPTION
    sync.ps1 - Central synchronization script for the Rhinoceros 3D & Grasshopper MCP Bridge repository:
    https://github.com/Aaradhya-Dev-Tamrakar/rhino-mcp

    Capabilities:
    1. Pre-Commit Secret Scanner Guard.
    2. Intelligent Conventional Commits.
    3. Safe Rebase & Push to origin/main.
    4. Rhino Scripts Deployment (-Install / -Deploy).
    5. Dry-Run Mode (-WhatIf).
#>

[CmdletBinding()]
param (
    [Alias("m")]
    [string]$Message,

    [switch]$PullOnly,
    [switch]$PushOnly,
    [switch]$NoPush,

    [Alias("Deploy")]
    [switch]$Install,

    [switch]$WhatIf
)

$ErrorActionPreference = "Continue"

function Write-Status {
    param([string]$Text, [string]$Color = "Cyan")
    Write-Host "[sync.ps1] $Text" -ForegroundColor $Color
}

function Write-Fatal {
    param([string]$Text)
    Write-Host "`n[FATAL] $Text" -ForegroundColor Red
    exit 1
}

$RepoRoot = $PSScriptRoot
Set-Location $RepoRoot

# 1. Deployment Mode
if ($Install) {
    Write-Status "Executing install.ps1..." "Green"
    & "$RepoRoot\install.ps1"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

# 2. Check Git Status
$gitStatus = git status --porcelain 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Fatal "Not a valid git repository or git command failed."
}

# 3. Pull Only Mode
if ($PullOnly) {
    Write-Status "Pulling latest changes with --rebase --autostash..." "Yellow"
    git pull origin main --rebase --autostash
    exit $LASTEXITCODE
}

# 4. Secret Scanner Guard
Write-Status "Scanning for secrets and sensitive tokens..." "Cyan"
$SecretPatterns = @(
    "ghp_[a-zA-Z0-9]{36}",
    "gho_[a-zA-Z0-9]{36}",
    "github_pat_[a-zA-Z0-9_]{82}",
    "AKIA[0-9A-Z]{16}",
    "AIza[0-9A-Za-z\-_]{35}",
    "-----BEGIN (RSA|EC|OPENSSH|PRIVATE) KEY-----"
)

$SuspiciousFiles = @()
$StagedOrModified = git status --porcelain | ForEach-Object { $_.Substring(3).Trim() }

foreach ($relPath in $StagedOrModified) {
    $fullPath = Join-Path $RepoRoot $relPath
    if (Test-Path -Path $fullPath -PathType Leaf) {
        $content = Get-Content -Path $fullPath -Raw -ErrorAction SilentlyContinue
        if ($content) {
            foreach ($pattern in $SecretPatterns) {
                if ($content -match $pattern) {
                    $SuspiciousFiles += "$relPath (matched pattern: $pattern)"
                }
            }
        }
    }
}

if ($SuspiciousFiles.Count -gt 0) {
    Write-Fatal "Secret scanner blocked sync! Potential secrets found:`n$($SuspiciousFiles -join "`n")"
}
Write-Status "Secret scan passed: 0 vulnerabilities found." "Green"

if ($WhatIf) {
    Write-Status "Dry-run mode active. No changes staged, committed, or pushed." "Yellow"
    exit 0
}

# 5. Push Only Mode
if ($PushOnly) {
    Write-Status "Pushing existing commits to origin/main..." "Cyan"
    git push origin main
    exit $LASTEXITCODE
}

# 6. Commit and Sync
if ([string]::IsNullOrWhiteSpace($gitStatus)) {
    Write-Status "Working tree clean. Checking remote updates..." "Green"
    git pull origin main --rebase --autostash
    exit 0
}

Write-Status "Staging changes..." "Cyan"
git add -A

if ([string]::IsNullOrWhiteSpace($Message)) {
    $Message = "feat(rhino): initialize rhino-mcp parametric bridge for Rhino 3D & Grasshopper"
}

Write-Status "Committing: $Message" "Cyan"
git commit -m $Message

if ($NoPush) {
    Write-Status "Committed locally (-NoPush set)." "Yellow"
    exit 0
}

Write-Status "Pushing to origin/main..." "Green"
git branch -M main
git push -u origin main
Write-Status "Sync complete!" "Green"
