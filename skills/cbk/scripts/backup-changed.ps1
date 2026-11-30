[CmdletBinding()]
param(
    [string]$RepoRoot = "",
    [string]$BaseRef = "",
    [string]$BackupParent = "",
    [string]$OutputDirectory = "",
    [switch]$ExcludeTests,
    [switch]$IncludeBuildArtifacts,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$script:GitExe = (Get-Command git -ErrorAction Stop).Source

function Invoke-GitLines {
    param(
        [string]$Root,
        [string[]]$GitArgs
    )

    $previousErrorAction = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $output = & $script:GitExe -C $Root -c core.quotepath=false @GitArgs 2>$null
        $exitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousErrorAction
    }
    if ($exitCode -ne 0) {
        throw "git $($GitArgs -join ' ') failed in '$Root'."
    }

    @(
        $output |
            ForEach-Object { $_.ToString().TrimEnd("`r", "`n") } |
            Where-Object { $_ }
    )
}

function Test-GitCommitRef {
    param(
        [string]$Root,
        [string]$Ref
    )

    & $script:GitExe -C $Root -c core.quotepath=false `
        rev-parse --verify --quiet "$Ref^{commit}" 2>$null | Out-Null
    return $LASTEXITCODE -eq 0
}

function Get-DefaultBaseRef {
    param([string]$Root)

    $candidates = @()
    try {
        $originHead = & $script:GitExe -C $Root symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>$null
        if ($LASTEXITCODE -eq 0 -and $originHead) {
            $candidates += ([string]$originHead).Trim()
        }
    }
    catch {
        # The remote HEAD may not exist in local-only repositories.
    }

    $candidates += @("origin/main", "origin/master", "main", "master")
    foreach ($candidate in $candidates) {
        if (Test-GitCommitRef -Root $Root -Ref $candidate) {
            return $candidate
        }
    }

    throw "Could not determine a base ref. Pass -BaseRef explicitly."
}

function Normalize-GitPath {
    param([string]$Path)

    return $Path.Replace("\", "/").TrimStart("./")
}

function Get-ExclusionReason {
    param([string]$RelativePath)

    $parts = @($RelativePath -split "/")
    $fileName = $parts[-1]

    if (-not $IncludeBuildArtifacts) {
        foreach ($part in $parts) {
            if ($part -iin @("bin", "obj", ".vs")) {
                return "build-artifact"
            }
        }
    }

    if ($ExcludeTests) {
        foreach ($part in $parts) {
            if ($part -imatch "^(test|tests|testing)$") {
                return "test"
            }
        }
        if ($fileName -imatch "^(test_.*|.*_test\..*|.*\.test\..*|.*\.spec\..*)$") {
            return "test"
        }
    }

    return $null
}

function Get-UniqueDestination {
    param(
        [string]$Parent,
        [string]$BaseName
    )

    $candidate = Join-Path $Parent $BaseName
    $suffix = 2
    while (Test-Path -LiteralPath $candidate) {
        $candidate = Join-Path $Parent "$BaseName-$suffix"
        $suffix++
    }
    return $candidate
}

if ([string]::IsNullOrWhiteSpace($RepoRoot)) {
    $RepoRoot = (Get-Location).ProviderPath
}
$RepoRoot = (Resolve-Path -LiteralPath $RepoRoot).Path

try {
    $topLevel = (& $script:GitExe -C $RepoRoot rev-parse --show-toplevel 2>$null)
    if ($LASTEXITCODE -ne 0 -or -not $topLevel) {
        throw "Not a Git worktree: $RepoRoot"
    }
    $RepoRoot = [IO.Path]::GetFullPath(([string]$topLevel).Trim())
}
catch {
    throw "Not a Git worktree: $RepoRoot"
}

if ($BaseRef) {
    if (-not (Test-GitCommitRef -Root $RepoRoot -Ref $BaseRef)) {
        throw "Base ref not found: $BaseRef"
    }
}
else {
    $BaseRef = Get-DefaultBaseRef -Root $RepoRoot
}

$baseCommit = @(Invoke-GitLines -Root $RepoRoot -GitArgs @(
    "rev-parse",
    "$BaseRef^{commit}"
))[-1]
$headCommit = @(Invoke-GitLines -Root $RepoRoot -GitArgs @("rev-parse", "HEAD"))[-1]

$trackedPaths = Invoke-GitLines -Root $RepoRoot -GitArgs @(
    "diff",
    "--name-only",
    "--diff-filter=ACMRTUXB",
    $BaseRef,
    "--"
)
$untrackedPaths = Invoke-GitLines -Root $RepoRoot -GitArgs @(
    "ls-files",
    "--others",
    "--exclude-standard"
)
$deletedPaths = Invoke-GitLines -Root $RepoRoot -GitArgs @(
    "diff",
    "--name-only",
    "--diff-filter=D",
    $BaseRef,
    "--"
)

$seen = @{}
$changedPaths = @()
foreach ($pathValue in @($trackedPaths) + @($untrackedPaths)) {
    if ([string]::IsNullOrWhiteSpace($pathValue)) {
        continue
    }
    $relative = Normalize-GitPath $pathValue
    if (-not $seen.ContainsKey($relative)) {
        $seen[$relative] = $true
        $changedPaths += $relative
    }
}
$changedPaths = @($changedPaths | Sort-Object)

$deleted = @()
$skipped = @()
$copyItems = @()
$rootPrefix = $RepoRoot.TrimEnd("\", "/") + [IO.Path]::DirectorySeparatorChar

foreach ($relative in $changedPaths) {
    $reason = Get-ExclusionReason -RelativePath $relative
    if ($reason) {
        $skipped += [pscustomobject]@{ Path = $relative; Reason = $reason }
        continue
    }

    $fullPath = [IO.Path]::GetFullPath(
        (Join-Path $RepoRoot $relative.Replace("/", "\"))
    )
    if (-not $fullPath.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) {
        $skipped += [pscustomobject]@{ Path = $relative; Reason = "outside-repository" }
        continue
    }
    if (-not (Test-Path -LiteralPath $fullPath -PathType Leaf)) {
        $skipped += [pscustomobject]@{ Path = $relative; Reason = "missing-or-directory" }
        continue
    }

    $copyItems += [pscustomobject]@{
        RelativePath = $relative
        FullPath     = $fullPath
    }
}

foreach ($pathValue in $deletedPaths) {
    if ([string]::IsNullOrWhiteSpace($pathValue)) {
        continue
    }
    $relative = Normalize-GitPath $pathValue
    $reason = Get-ExclusionReason -RelativePath $relative
    if ($reason) {
        $skipped += [pscustomobject]@{ Path = $relative; Reason = "$reason-deleted" }
        continue
    }
    $deleted += $relative
}
$deleted = @($deleted | Sort-Object -Unique)

if ($copyItems.Count -eq 0 -and $deleted.Count -eq 0) {
    return [pscustomobject]@{
        PSTypeName  = "Cbk.Result"
        Created     = $false
        DryRun      = [bool]$DryRun
        RepoRoot    = $RepoRoot
        BaseRef     = $BaseRef
        BaseCommit  = $baseCommit
        BackupDir   = $null
        Manifest    = $null
        CopiedFiles = 0
        Deleted     = $deleted.Count
        Skipped     = $skipped.Count
        Details     = @($skipped)
    }
}

$repoName = Split-Path $RepoRoot -Leaf
$baseLabel = ($BaseRef -replace "^origin/", "" -replace "[^A-Za-z0-9._-]", "-" -replace "-+", "-" -replace "^-|-$", "")
if (-not $baseLabel) {
    $baseLabel = "base"
}
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$folderName = "backup-$repoName-vs-$baseLabel-$timestamp"

if ($OutputDirectory) {
    $destinationRoot = [IO.Path]::GetFullPath($OutputDirectory)
}
else {
    $parent = if ($BackupParent) {
        [IO.Path]::GetFullPath($BackupParent)
    }
    else {
        Split-Path $RepoRoot -Parent
    }
    if (-not (Test-Path -LiteralPath $parent -PathType Container)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    $destinationRoot = Get-UniqueDestination -Parent $parent -BaseName $folderName
}

if ($DryRun) {
    return [pscustomobject]@{
        PSTypeName  = "Cbk.Result"
        Created     = $false
        DryRun      = $true
        RepoRoot    = $RepoRoot
        BaseRef     = $BaseRef
        BaseCommit  = $baseCommit
        BackupDir   = $destinationRoot
        Manifest    = Join-Path $destinationRoot "MANIFEST.txt"
        CopiedFiles = $copyItems.Count
        Deleted     = $deleted.Count
        Skipped     = $skipped.Count
        Files       = @($copyItems.RelativePath)
        Details     = @($skipped)
    }
}

if (Test-Path -LiteralPath $destinationRoot) {
    throw "Backup directory already exists: $destinationRoot"
}
New-Item -ItemType Directory -Path $destinationRoot -Force | Out-Null

$copied = @()
foreach ($item in $copyItems) {
    $destinationFile = Join-Path $destinationRoot ($item.RelativePath.Replace("/", "\"))
    $destinationParent = Split-Path $destinationFile -Parent
    if (-not (Test-Path -LiteralPath $destinationParent -PathType Container)) {
        New-Item -ItemType Directory -Path $destinationParent -Force | Out-Null
    }

    try {
        Copy-Item -LiteralPath $item.FullPath -Destination $destinationFile -Force
        $copied += $item.RelativePath
    }
    catch {
        $skipped += [pscustomobject]@{
            Path   = $item.RelativePath
            Reason = "copy-error: $($_.Exception.Message)"
        }
    }
}

$manifestPath = Join-Path $destinationRoot "MANIFEST.txt"
$manifest = New-Object System.Collections.Generic.List[string]
$manifest.Add("base_ref=$BaseRef")
$manifest.Add("base_commit=$baseCommit")
$manifest.Add("head_commit=$headCommit")
$manifest.Add("created=$((Get-Date).ToString('yyyy-MM-dd HH:mm:ss zzz'))")
$manifest.Add("repo_root=$RepoRoot")
$manifest.Add("backup_dir=$destinationRoot")
$manifest.Add("file_count=$($copied.Count)")
$manifest.Add("deleted_count=$($deleted.Count)")
$manifest.Add("skipped_count=$($skipped.Count)")
$excludedTestsText = if ($ExcludeTests) { "true" } else { "false" }
$excludeBuildArtifactsText = if ($IncludeBuildArtifacts) { "false" } else { "true" }
$manifest.Add("excluded_tests=$excludedTestsText")
$manifest.Add("exclude_build_artifacts=$excludeBuildArtifactsText")
$manifest.Add("")
$manifest.Add("files:")
foreach ($pathValue in $copied) {
    $manifest.Add($pathValue)
}
$manifest.Add("")
$manifest.Add("deleted:")
foreach ($pathValue in $deleted) {
    $manifest.Add($pathValue)
}
$manifest.Add("")
$manifest.Add("skipped:")
foreach ($item in $skipped) {
    $manifest.Add("$($item.Path) | $($item.Reason)")
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[IO.File]::WriteAllLines($manifestPath, $manifest.ToArray(), $utf8NoBom)

[pscustomobject]@{
    PSTypeName  = "Cbk.Result"
    Created     = $true
    DryRun      = $false
    RepoRoot    = $RepoRoot
    BaseRef     = $BaseRef
    BaseCommit  = $baseCommit
    BackupDir   = $destinationRoot
    Manifest    = $manifestPath
    CopiedFiles = $copied.Count
    Deleted     = $deleted.Count
    Skipped     = $skipped.Count
    Details     = @($skipped)
}
