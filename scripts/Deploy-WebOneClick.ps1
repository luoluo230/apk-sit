#Requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateSet('Deploy','Check','Status','Stop','Restart','Update','Logs','Autostart','Disable-Autostart')]
    [string]$Action = 'Deploy',
    [ValidateSet('admin','player','forum','all')]
    [string]$Mode,
    [ValidateSet('local','lan','remote')]
    [string]$Access,
    [string]$IP,
    [string]$Domain,
    [switch]$ClearDomain,
    [string]$Cert,
    [string]$Key,
    [switch]$Http,
    [switch]$AtBoot,
    [int]$AdminPort,
    [int]$PlayerPort,
    [int]$ForumPort,
    [string]$InstallDir,
    [string]$Wheelhouse
)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$entry = Join-Path $PSScriptRoot 'deploy_web.py'
if (!(Test-Path -LiteralPath $entry -PathType Leaf)) { throw "Missing $entry" }

function Find-PortalPython {
    $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
    $paths = @()
    foreach ($version in '3.11','3.12','3.13','3.14') {
        if ($launcher) {
            try {
                $exe = & $launcher.Source "-$version" -I -c "import sys;print(sys.executable)" 2>$null
                if ($LASTEXITCODE -eq 0 -and $exe) { $paths += $exe }
            } catch {}
        }
        $name = 'Python' + $version.Replace('.', '')
        $paths += "$env:LOCALAPPDATA\Programs\Python\$name\python.exe", "$env:ProgramFiles\$name\python.exe"
    }
    $paths += @(Get-Command python.exe -All -CommandType Application -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notlike '*\WindowsApps\*' } | ForEach-Object { $_.Source })
    foreach ($path in ($paths | Select-Object -Unique)) {
        if (Test-Path -LiteralPath $path -PathType Leaf) {
            try {
                & $path -I -c "import sys, venv, ensurepip; sys.exit(not (3,11) <= sys.version_info[:2] <= (3,14))" 2>$null
                if ($LASTEXITCODE -eq 0) { return $path }
            } catch {}
        }
    }
}

$python = Find-PortalPython
if (!$python) {
    if ($Action -notin 'Deploy','Restart','Update' -or $Wheelhouse) {
        throw 'Python 3.11-3.14 with venv is missing. Install Python 3.11 before continuing.'
    }
    if (!(Get-Command winget.exe -ErrorAction SilentlyContinue)) {
        throw 'Install Python 3.11 (including pip and venv) from python.org or install Windows App Installer, then retry.'
    }
    Write-Host 'Installing Python 3.11 for this Windows user ...'
    & winget.exe install --id Python.Python.3.11 --exact --source winget --scope user --silent --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE -ne 0) { throw "Python installation failed ($LASTEXITCODE)." }
    $python = Find-PortalPython
    if (!$python) { throw 'Python is still unavailable. Reopen the terminal and retry.' }
}
$options = @($entry, $Action.ToLowerInvariant())
if ($Mode) { $options += @('--mode', $Mode.ToLowerInvariant()) }
if ($Access) { $options += @('--access', $Access.ToLowerInvariant()) }
if ($IP) { $options += @('--ip', $IP) }
if ($Domain) { $options += @('--domain', $Domain) }
if ($ClearDomain) { $options += '--clear-domain' }
if ($Cert) { $options += @('--cert', $Cert) }
if ($Key) { $options += @('--key', $Key) }
if ($Http) { $options += '--http' }
if ($AtBoot) { $options += '--at-boot' }
foreach ($role in 'admin','player','forum') {
    if ($PSBoundParameters.ContainsKey($role + 'Port')) {
        $options += @("--$role-port", $PSBoundParameters[$role + 'Port'])
    }
}
if ($InstallDir) { $options += @('--install-dir', $InstallDir) }
if ($Wheelhouse) { $options += @('--wheelhouse', $Wheelhouse) }
& $python -I -X utf8 @options
exit $LASTEXITCODE
