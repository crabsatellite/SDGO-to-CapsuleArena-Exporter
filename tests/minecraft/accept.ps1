param(
    [Parameter(Mandatory)][string]$Stage,
    [Parameter(Mandatory)][string]$Evidence,
    [Parameter(Mandatory)][string]$ContentPacks
)
$ErrorActionPreference = 'Stop'
if ($env:MINECRAFT_MOD_TEST_SINGLE_INSTANCE -ne '1') { throw 'The managed run-directory lease is required' }
$stagePath = (Resolve-Path -LiteralPath $Stage).Path
$fixture = 'src/main/java/dev/capsulearena/test/ExporterPackClientTest.java'
$batch = 'src/main/java/dev/capsulearena/test/ArenaBareMetalBatchSession.java'
$zip = 'run/resourcepacks/exporter-live.zip'
if ((Test-Path -LiteralPath $Evidence) -or (Test-Path -LiteralPath $fixture) -or (Test-Path -LiteralPath $zip)) {
    throw 'Acceptance destinations must be unused'
}
New-Item -ItemType Directory -Path $Evidence | Out-Null
$evidencePath = (Resolve-Path -LiteralPath $Evidence).Path
$identity = 'content/original/content-identity.json'
$utf8 = [Text.UTF8Encoding]::new($false)
$backups = @{}
$protected = @($batch,'run/options.txt','run/config/fml.toml',$identity)
foreach ($file in $protected) {
    $backups[$file] = if (Test-Path -LiteralPath $file) { ,([IO.File]::ReadAllBytes((Join-Path (Get-Location) $file))) } else { $null }
}
$resourceParentExisted = Test-Path -LiteralPath 'run/resourcepacks'
function Write-Text([string]$File, [string]$Text) {
    [IO.File]::WriteAllText((Join-Path (Get-Location) $File), $Text, $utf8)
}
function Insert-After([string]$Text,[string]$Anchor,[string]$Line) {
    $regex = [regex]::Escape($Anchor)
    if ([regex]::Matches($Text,$regex).Count -ne 1) { throw "Framework test hook changed: $Anchor" }
    return $Text.Replace($Anchor,$Anchor + [Environment]::NewLine + $Line)
}
try {
    if ($null -eq $backups[$identity]) {
        $roots = $ContentPacks -split [IO.Path]::PathSeparator
        Copy-Item -LiteralPath (Join-Path $roots[0] 'content-identity.json') -Destination $identity
    }
    $research = (Get-Content -Raw -LiteralPath $identity | ConvertFrom-Json).researchPrefix
    $records = @(
        ($research + 'status/client-session-harness.json')
        ($research + 'status/run-client-smoke.json')
        ($research + 'status/run-client-smoke.runtime_render_exporter_pack.json')
    )
    foreach ($file in $records) {
        $protected += $file
        $backups[$file] = if (Test-Path -LiteralPath $file) { ,([IO.File]::ReadAllBytes((Join-Path (Get-Location) $file))) } else { $null }
    }
    $config = 'run/config/fml.toml'
    $body = $utf8.GetString([byte[]]$backups[$config])
    if ($body -match '(?m)^[ \t]*earlyWindowControl\s*=.*$') {
        $body = $body -replace '(?m)^[ \t]*earlyWindowControl\s*=.*$','earlyWindowControl = false'
    } else { $body += [Environment]::NewLine + 'earlyWindowControl = false' + [Environment]::NewLine }
    Write-Text $config $body
    $options = 'run/options.txt'
    $text = if ($null -ne $backups[$options]) { $utf8.GetString([byte[]]$backups[$options]) } else { '' }
    $pattern = '(?m)^resourcePacks:(.*)$'
    $selected = @('vanilla')
    if ($text -match $pattern) { $selected = @($Matches[1] | ConvertFrom-Json) }
    if ($selected -contains 'file/exporter-live.zip') { throw 'The test pack is already selected' }
    $providedRoots = @($ContentPacks -split [IO.Path]::PathSeparator) + (Join-Path $stagePath 'folder-root')
    $contentIds = foreach ($root in $providedRoots) {
        Get-ChildItem -LiteralPath $root -Directory | Where-Object {
            Test-Path -LiteralPath (Join-Path $_.FullName 'pack.mcmeta') -PathType Leaf
        } | ForEach-Object { 'capsulearena/content/' + $_.Name.ToLowerInvariant() }
    }
    # The right-hand resource pack menu stores the highest priority last.
    $priority = @((@($selected) + @('mod_resources') + @($contentIds)) | Select-Object -Unique)
    $line = 'resourcePacks:' + (ConvertTo-Json -InputObject @($priority + 'file/exporter-live.zip') -Compress)
    if ($text -match $pattern) { $text = $text -replace $pattern,$line }
    else { $text += [Environment]::NewLine + $line + [Environment]::NewLine }
    Write-Text $options $text
    if (!$resourceParentExisted) { New-Item -ItemType Directory -Path 'run/resourcepacks' | Out-Null }
    New-Item -ItemType HardLink -Path $zip -Target (Join-Path $stagePath 'exporter-live.zip') | Out-Null

    $body = $utf8.GetString([byte[]]$backups[$batch])
    $body = Insert-After $body '    private static void beginReset(Minecraft minecraft) {' '        ExporterPackClientTest.cleanup();'
    $body = Insert-After $body '    private static Integer tickScenario(String scenario) {' '        if (ExporterPackClientTest.SCENARIO.equals(scenario)) return ExporterPackClientTest.tick();'
    $body = Insert-After $body '        JsonArray artifacts = new JsonArray();' '        if (ExporterPackClientTest.SCENARIO.equals(result.scenario())) ExporterPackClientTest.artifacts().forEach(artifacts::add);'
    Write-Text $batch $body
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'ExporterPackClientTest.java') -Destination $fixture
    $env:CAPSULE_EXPORT_TEST_SPEC = Join-Path $stagePath 'probe-assets.json'
    $augmentedRoots = $ContentPacks + [IO.Path]::PathSeparator + (Join-Path $stagePath 'folder-root')
    & ./scripts/run_client_smoke.ps1 -AutoLoad -Scenarios runtime_render_exporter_pack -ContentPacks $augmentedRoots -MaxSeconds 360 *> "$evidencePath/launcher.log"
    $code = $LASTEXITCODE
    foreach ($file in $records) {
        if (Test-Path -LiteralPath $file) { Copy-Item -LiteralPath $file -Destination $evidencePath }
    }
    foreach ($name in @('stdout','stderr')) {
        $log = "build/run-client-smoke/runtime_render_exporter_pack.$name.log"
        if (Test-Path -LiteralPath $log) { Copy-Item -LiteralPath $log -Destination "$evidencePath/$name.log" }
    }
    $witness = "run/exporter-pack-proof-$env:MINECRAFT_MOD_TEST_SESSION_ID.json"
    if (Test-Path -LiteralPath $witness) { Copy-Item -LiteralPath $witness -Destination "$evidencePath/client-proof.json" }
    Get-Content "$evidencePath/launcher.log" -Tail 14
    exit $code
} finally {
    foreach ($file in $protected) {
        $absolute = Join-Path (Get-Location) $file
        if ($null -ne $backups[$file]) { [IO.File]::WriteAllBytes($absolute,[byte[]]$backups[$file]) }
        elseif (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file }
    }
    foreach ($file in @($fixture,$zip)) {
        if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file }
    }
    if (!$resourceParentExisted -and (Test-Path -LiteralPath 'run/resourcepacks') -and
            -not (Get-ChildItem -LiteralPath 'run/resourcepacks' -Force)) {
        Remove-Item -LiteralPath 'run/resourcepacks'
    }
}
