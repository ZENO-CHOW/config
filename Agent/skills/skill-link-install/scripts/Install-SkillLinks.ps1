[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string[]] $SourceDirectories,

    [Parameter(Mandatory)]
    [string] $DestinationRoot,

    [ValidateSet('codex', 'claude-code', 'deepseek-harness', 'opencode', 'agy')]
    [string] $Agent
)

$ErrorActionPreference = 'Stop'

function Test-SkillLink {
    param($Item, [string] $SourcePath, [string] $ParentPath)

    if ($Item.LinkType -ne 'SymbolicLink') { return $false }

    $target = [string] $Item.Target
    if (-not $target) { return $false }
    if (-not [IO.Path]::IsPathRooted($target)) {
        $target = Join-Path $ParentPath $target
    }

    return [IO.Path]::GetFullPath($target) -eq $SourcePath
}

$destinationPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($DestinationRoot)
$destinationExists = Test-Path -LiteralPath $destinationPath -PathType Container
if (-not $destinationExists -and (Test-Path -LiteralPath $destinationPath)) {
    throw "Install directory is not a directory: $destinationPath"
}

$existingItems = @{}
if ($destinationExists) {
    foreach ($item in Get-ChildItem -LiteralPath $destinationPath -Force) {
        $existingItems[$item.Name] = $item
    }
}

$skillNames = @{}
$links = foreach ($sourceDirectory in $SourceDirectories) {
    $source = Get-Item -LiteralPath $sourceDirectory -Force
    $manifest = Join-Path $source.FullName 'SKILL.md'
    if (-not $source.PSIsContainer -or -not (Test-Path -LiteralPath $manifest -PathType Leaf)) {
        throw "Skill directory has no SKILL.md: $sourceDirectory"
    }
    if ($skillNames.ContainsKey($source.Name)) {
        throw "Duplicate skill directory name: $($source.Name)"
    }
    $skillNames[$source.Name] = $true

    $separator = [IO.Path]::DirectorySeparatorChar
    $sourcePrefix = $source.FullName.TrimEnd($separator) + $separator
    if ($destinationPath -eq $source.FullName -or $destinationPath.StartsWith($sourcePrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Install directory is inside the skill source: $($source.FullName)"
    }

    $existing = $existingItems[$source.Name]
    if ($existing -and -not (Test-SkillLink $existing $source.FullName $destinationPath)) {
        throw "A different entry already exists: $($existing.FullName)"
    }

    [pscustomobject]@{
        Path = Join-Path $destinationPath $source.Name
        Source = $source.FullName
        Manifest = $manifest
        Existing = $existing
    }
}

if (-not $destinationExists) {
    New-Item -ItemType Directory -Path $destinationPath | Out-Null
}

$python = Get-Command -Name py, python3, python -CommandType Application -ErrorAction SilentlyContinue |
    Select-Object -First 1
$registerArgs = @()
if ($python.Name -eq 'py.exe') { $registerArgs += '-3' }
$registerArgs += @('-I', (Join-Path $PSScriptRoot 'register-link.py'))
if ($Agent) { $registerArgs += @('--agent', $Agent.ToLowerInvariant()) }
$registrationFailed = $false
foreach ($link in $links) {
    $status = 'Reused'
    if (-not $link.Existing) {
        New-Item -ItemType SymbolicLink -Path $link.Path -Target $link.Source | Out-Null
        $status = 'Created'
    }

    $item = Get-Item -LiteralPath $link.Path -Force
    if (-not (Test-SkillLink $item $link.Source $destinationPath)) {
        throw "Link verification failed: $($link.Path)"
    }

    $sourceHash = Get-FileHash -LiteralPath $link.Manifest
    $installedHash = Get-FileHash -LiteralPath (Join-Path $link.Path 'SKILL.md')
    if ($sourceHash.Hash -ne $installedHash.Hash) {
        throw "Skill manifest verification failed: $($link.Path)"
    }

    [pscustomobject]@{
        Status = $status
        Path = $item.FullName
        Target = $link.Source
    }

    try {
        if (-not $python) { throw 'Python 3 is required for registration' }
        & $python.Source @registerArgs $link.Source $item.FullName
        if ($LASTEXITCODE -ne 0) { throw "Registrar exited with code $LASTEXITCODE" }
    } catch {
        $registrationFailed = $true
        Write-Warning "Link verified but registration failed for $($item.FullName): $_"
    }
}
if ($registrationFailed) { throw 'One or more verified links could not be registered' }
