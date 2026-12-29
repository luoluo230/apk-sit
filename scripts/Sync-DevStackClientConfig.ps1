#Requires -Version 5.1
<#
.SYNOPSIS
  Bind the Development client to one Portal project, without rewriting other environment presets.
.EXAMPLE
  .\scripts\Sync-DevStackClientConfig.ps1 -MaclientRoot E:\maclient -ProjectId GomeKu
#>
param(
    [ValidateSet("topology", "baas")][string]$Mode = "topology",
    [string]$MaclientRoot = "",
    [string]$PortalBaseUrl = "",
    [string]$GatewayWs = "ws://127.0.0.1:15050/ws",
    [ValidateSet("Development", "dev")][string]$Profile = "Development",
    [string]$Channel = "wechat",
    [string]$ProjectId = "GomeKu",
    [string]$GameId = "",
    [string]$GameKey = "",
    [string]$BaasApiKey = "",
    [string]$BaasEnvKey = "development",
    [switch]$UseUnity
)
$ErrorActionPreference = "Stop"
$hotPath = "Assets\Content\Resources\HotUpdateConfig.asset"
$netPath = "Assets\Resources\Protocol\ProtocolNetworkSettings.asset"

function Resolve-MaclientRoot([string]$Candidate) {
    $roots = @($env:UNITY_PROJECT_PATH, $env:MACLIENT_ROOT, "E:\maclient")
    if ($Candidate) { $roots = @($Candidate) }
    foreach ($root in $roots) {
        if (!$root) { continue }
        foreach ($path in @((Join-Path $root "Client"), $root)) {
            if (Test-Path -LiteralPath (Join-Path $path $hotPath) -PathType Leaf) {
                return (Resolve-Path -LiteralPath $path).Path
            }
        }
    }
    throw "No Unity project with $hotPath at the requested root."
}

function Resolve-DevIdentity {
    if (!$ProjectId.Trim() -or [string]::IsNullOrWhiteSpace($GameId) -ne [string]::IsNullOrWhiteSpace($GameKey)) {
        throw "Select one project and provide GameId and GameKey together, or omit both."
    }
    $dataPath = Join-Path (Split-Path -Parent $PSScriptRoot) "data\projects.json"
    $record = $null
    if (Test-Path -LiteralPath $dataPath) {
        $projects = Get-Content -LiteralPath $dataPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($projects.PSObject.Properties.Name -ccontains $ProjectId) { $record = $projects.$ProjectId }
    }
    if ($record) {
        if ($GameId -and ($GameId -cne $record.game_id -or $GameKey -cne $record.game_key)) {
            throw "Credentials do not match the selected project."
        }
        $GameId = [string]$record.game_id
        $GameKey = [string]$record.game_key
    }
    if ([string]::IsNullOrWhiteSpace($GameId) -or [string]::IsNullOrWhiteSpace($GameKey)) {
        throw "Missing credentials for the selected project. Select again or supply a complete pair."
    }
    return @{Id = $GameId.Trim(); Key = $GameKey.Trim()}
}

function Set-UnityFields([string]$Text, [System.Collections.IDictionary]$Fields) {
    if ($Text -notmatch '(?m)^MonoBehaviour:[ \t]*\r?$' -or [regex]::Matches($Text, '(?m)^--- ').Count -gt 1) {
        throw "Expected a single Unity MonoBehaviour."
    }
    $newline = if ($Text.Contains([char]13)) { [Environment]::NewLine } else { [string][char]10 }
    foreach ($name in $Fields.Keys) {
        $value = [string]$Fields[$name]
        if ($value -match '[\x00-\x1F]' -or $value -match '^[!&*#|>@%''"{}\[\],]|:\s|\s#') {
            throw "Invalid scalar for $name."
        }
        $found = [regex]::Matches($Text, '(?m)^  ' + [regex]::Escape($name) + ':[^\r\n]*')
        if ($found.Count -gt 1) { throw "Ambiguous Unity field $name." }
        $line = "  " + $name + ": " + $value
        if ($found.Count) {
            $Text = $Text.Remove($found[0].Index, $found[0].Length).Insert($found[0].Index, $line)
        } else {
            if (!$Text.EndsWith($newline)) { $Text += $newline }
            $Text += $line + $newline
        }
    }
    return $Text
}

function Set-DevGateway([string]$Text, [string]$Endpoint) {
    $presets = [regex]::Matches($Text, '(?m)^  - EnvironmentId: dev[ \t]*\r?\n(?:^    [^\r\n]*(?:\r?\n|$))+')
    if ($presets.Count -ne 1) { throw "Expected exactly one dev network preset." }
    $preset = $presets[0]
    $urls = [regex]::Matches($preset.Value, '(?m)^    EndpointUrl:[^\r\n]*')
    if ($urls.Count -ne 1) { throw "Expected one dev EndpointUrl." }
    $index = $preset.Index + $urls[0].Index
    return $Text.Remove($index, $urls[0].Length).Insert($index, "    EndpointUrl: " + $Endpoint)
}

function Assert-Endpoint([string]$Value, [string[]]$Schemes) {
    $uri = $null
    if (![uri]::TryCreate($Value, [UriKind]::Absolute, [ref]$uri) -or !$uri.Host -or
        $uri.Scheme -notin $Schemes -or $uri.UserInfo -or $uri.Fragment -or $Value -match '[\s"]') {
        throw "Invalid endpoint. Expected a URL using $($Schemes -join ' or ')."
    }
}


function Invoke-UnitySync {
    $unity = $env:UNITY_PATH
    if (!$unity) { $unity = $env:UNITY_EDITOR }
    if (!$unity) {
        $version = Get-Content -LiteralPath (Join-Path $maclient "ProjectSettings\ProjectVersion.txt") -First 1
        $version = ($version -split ': ')[1]
        $unity = Join-Path $env:ProgramFiles "Unity\Hub\Editor\$version\Editor\Unity.exe"
    }
    if (!(Test-Path -LiteralPath $unity -PathType Leaf)) { throw "Set UNITY_PATH to a matching Unity editor." }
    $log = Join-Path $maclient "Temp\DevStackConfigSync.log"
    New-Item -ItemType Directory -Path (Split-Path -Parent $log) -Force | Out-Null
    $params = @("-batchmode", "-nographics", "-quit", "-projectPath", $maclient, "-logFile", $log,
        "-executeMethod", "HotUpdateConfigSyncCli.ExecuteFromCommandLine", "-releaseEnvironment", "Development",
        "-projectId", $ProjectId, "-gameId", $identity.Id, "-releaseChannel", $Channel,
        "-portalBaseUrl", $portal, "-serverMode", $Mode)
    if ($Mode -eq "topology") { $params += @("-gatewayWs", $GatewayWs) }
    $version = [regex]::Match($beforeHot, '(?m)^  CurrentClientVersion:[ \t]*([0-9A-Za-z_.-]+)')
    if ($version.Success) { $params += @("-releaseVersion", $version.Groups[1].Value) }
    $quoted = foreach ($arg in $params) {
        if ($arg -match '["\r\n]') { throw "Invalid Unity argument." }
        '"' + $arg + '"'
    }
    $previousKey = $env:GAME_KEY
    try {
        $env:GAME_KEY = $identity.Key
        $child = Start-Process -FilePath $unity -WindowStyle Hidden -ArgumentList $quoted -PassThru -Wait
        if ($child.ExitCode -ne 0) { throw "Unity client sync failed. See $log." }
    } finally {
        $env:GAME_KEY = $previousKey
    }
}

$maclient = Resolve-MaclientRoot $MaclientRoot
$ProjectId = $ProjectId.Trim()
$identity = Resolve-DevIdentity
$portal = $PortalBaseUrl.Trim().TrimEnd("/")
if (!$portal) {
    $portal = if ($Mode -eq "baas") { "http://127.0.0.1:5004" } else { "http://127.0.0.1:5003" }
}
Assert-Endpoint $portal @("http", "https")
if (([uri]$portal).Query) { throw "Portal base URL cannot include a query." }
$Channel = $Channel.Trim()
if (!$Channel) { throw "Channel must not be empty." }
if ($Channel -eq "1001") { $Channel = "wechat" }
if ($Channel -eq "1002") { $Channel = "douyin" }
$hot = Join-Path $maclient $hotPath
$net = Join-Path $maclient $netPath
$beforeHot = [IO.File]::ReadAllText($hot)
$fields = [ordered]@{
    ProjectId = $ProjectId; GameId = $identity.Id; GameKey = $identity.Key
    Profile = "Development"; Channel = $Channel; ExpectedUploadEnvironment = "Development"
    RuntimeBootstrapUrl = $portal; VersionResolveUrl = $portal; RuntimeChannel = $Channel
    PreferUnifiedBootstrap = 1; PreferWebVersionResolve = 0; AllowOssMetadataFallback = 0
    BlockStartupOnConfigSyncFailure = 0; RequireConfigPatchManifestSignature = 0
    RequireCodePatchManifestSignature = 0; ArtifactGateStrictMode = 0
    ServerMode = $(if ($Mode -eq "baas") { 2 } else { 1 })
}
if ($Mode -eq "baas") {
    $fields.BaasEnvKey = $BaasEnvKey
    $fields.BaasApiKey = $BaasApiKey
} else {
    Assert-Endpoint $GatewayWs @("ws", "wss")
    $beforeNet = [IO.File]::ReadAllText($net)
    $netFields = [ordered]@{
        ProjectId = $ProjectId; GameId = $identity.Id; EndpointUrl = $GatewayWs; ActiveEnvironmentId = "dev"
    }
    $afterNet = Set-DevGateway (Set-UnityFields $beforeNet $netFields) $GatewayWs
}
$afterHot = Set-UnityFields $beforeHot $fields
if ($Mode -eq "baas") {
    $importScript = Join-Path (Split-Path -Parent $PSScriptRoot) "Import-ClientNetworkModule.ps1"
    if (Test-Path -LiteralPath $importScript) {
        & powershell -NoProfile -File $importScript -Module baas -MaclientRoot $maclient
        if ($LASTEXITCODE -ne 0) { throw "BaaS network import failed." }
    }
}

# Check both documents before writing either one and keep original bytes until Unity exits.
$backups = @{}
foreach ($asset in @($hot, $net)) {
    if (Test-Path -LiteralPath $asset) { $backups[$asset] = [IO.File]::ReadAllBytes($asset) }
}
try {
    if ($afterHot -cne $beforeHot) { [IO.File]::WriteAllText($hot, $afterHot) }
    if ($Mode -eq "topology" -and $afterNet -cne $beforeNet) { [IO.File]::WriteAllText($net, $afterNet) }
    if ($UseUnity) { Invoke-UnitySync }
} catch {
    foreach ($path in $backups.Keys) {
        if (![Linq.Enumerable]::SequenceEqual([IO.File]::ReadAllBytes($path), $backups[$path])) {
            [IO.File]::WriteAllBytes($path, $backups[$path])
        }
    }
    throw
}
Write-Host "[sync] Development project=$ProjectId mode=$Mode channel=$Channel root=$maclient"
