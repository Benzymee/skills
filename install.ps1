#Requires -Version 5.1
<#
.SYNOPSIS
  Install, list or remove skills from Benzymee/skills.

.EXAMPLE
  .\install.ps1 list

.EXAMPLE
  .\install.ps1 install osrs-wiki

.EXAMPLE
  .\install.ps1 install microbot-script-gui -Force

.EXAMPLE
  .\install.ps1 remove osrs-wiki
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('list', 'install', 'remove', 'where')]
    [string]$Action = 'list',

    [Parameter(Position = 1)]
    [string]$Name,

    # Skills directory to install into. Defaults to the OpenCode skills folder in use.
    [string]$Target,

    # Overwrite an existing copy of the skill.
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$RepoRoot = $PSScriptRoot
$CatalogueFile = Join-Path $RepoRoot 'catalogue.json'
$RepoSlug = 'Benzymee/skills'

function Get-Catalogue {
    if (-not (Test-Path $CatalogueFile)) {
        throw "catalogue.json is missing. Run: node scripts/build-catalogue.mjs"
    }
    Get-Content $CatalogueFile -Raw | ConvertFrom-Json
}

function Resolve-SkillsDir {
    if ($Target) {
        if (-not (Test-Path $Target)) { New-Item -ItemType Directory -Path $Target -Force | Out-Null }
        return (Resolve-Path $Target).Path
    }
    $candidates = @(
        (Join-Path $env:USERPROFILE '.config\opencode\skills'),
        (Join-Path $env:USERPROFILE '.opencode\skills')
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) { return $candidate }
    }
    $fallback = $candidates[0]
    New-Item -ItemType Directory -Path $fallback -Force | Out-Null
    return $fallback
}

function Get-SkillSource([string]$SkillName) {
    $local = Join-Path $RepoRoot "skills\$SkillName"
    if (Test-Path $local) { return $local }

    # Not a checkout: fetch a shallow copy of the repository.
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        throw "Skill '$SkillName' is not in this folder and git is not installed, so it cannot be downloaded."
    }
    $temp = Join-Path ([IO.Path]::GetTempPath()) ("skills-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
    Write-Host "Downloading $RepoSlug ..." -ForegroundColor Cyan
    git clone --depth 1 --quiet "https://github.com/$RepoSlug.git" $temp
    if ($LASTEXITCODE -ne 0) { throw "git clone failed for https://github.com/$RepoSlug.git" }
    $fetched = Join-Path $temp "skills\$SkillName"
    if (-not (Test-Path $fetched)) { throw "No skill named '$SkillName' in $RepoSlug." }
    return $fetched
}

function Test-Skill([string]$Path, [string]$ExpectedName) {
    $file = Join-Path $Path 'SKILL.md'
    if (-not (Test-Path $file)) { throw "SKILL.md is missing from $Path" }
    $first = Get-Content $file -TotalCount 10
    $declared = ($first | Where-Object { $_ -match '^name:\s*(.+)$' }) -replace '^name:\s*', ''
    if ($declared -and $declared.Trim() -ne $ExpectedName) {
        throw "SKILL.md declares '$($declared.Trim())' but the folder is '$ExpectedName'."
    }
}

switch ($Action) {
    'list' {
        $catalogue = Get-Catalogue
        $catalogue.skills | ForEach-Object {
            $line = "  {0,-24} {1}" -f $_.name, $_.description
            [pscustomobject]@{
                Skill       = $_.name
                Version     = $_.version
                Category    = $_.category
                SizeKB      = $_.sizeKB
                Description = $_.description
            }
        } | Format-Table -AutoSize -Wrap
        Write-Host "$($catalogue.skills.Count) skill(s). Install with: .\install.ps1 install <name>" -ForegroundColor Cyan
    }

    'where' {
        Write-Host (Resolve-SkillsDir)
    }

    'install' {
        if (-not $Name) { throw "Usage: .\install.ps1 install <name>" }
        $catalogue = Get-Catalogue
        $entry = $catalogue.skills | Where-Object { $_.name -eq $Name }
        if (-not $entry) {
            throw "Unknown skill '$Name'. Known: $($catalogue.skills.name -join ', ')"
        }
        $source = Get-SkillSource $Name
        Test-Skill $source $Name

        $skillsDir = Resolve-SkillsDir
        $destination = Join-Path $skillsDir $Name
        if (Test-Path $destination) {
            if (-not $Force) {
                throw "'$Name' is already installed at $destination. Re-run with -Force to overwrite."
            }
            Remove-Item $destination -Recurse -Force
        }
        Copy-Item $source $destination -Recurse -Force
        Test-Skill $destination $Name

        Write-Host "Installed $Name $($entry.version) -> $destination" -ForegroundColor Green
        if ($entry.resources.Count -gt 0) {
            Write-Host "  Includes: $($entry.resources -join ', ')"
        }
        Write-Host "Restart the OpenCode session (or reload skills) for it to appear." -ForegroundColor DarkGray
    }

    'remove' {
        if (-not $Name) { throw "Usage: .\install.ps1 remove <name>" }
        $skillsDir = Resolve-SkillsDir
        $destination = Join-Path $skillsDir $Name
        if (-not (Test-Path $destination)) { throw "'$Name' is not installed in $skillsDir." }
        Remove-Item $destination -Recurse -Force
        Write-Host "Removed $destination" -ForegroundColor Green
    }
}
