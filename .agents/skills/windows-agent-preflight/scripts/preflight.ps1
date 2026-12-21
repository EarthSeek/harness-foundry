# Strictly passive, zero-write, zero-credential-leak Windows AI Agent preflight audit.
# Compatible with Windows PowerShell 5.1, PowerShell 7+, and ConstrainedLanguage mode.
# Self-contained: works from any working directory (does not require repository cwd).
param(
    [ValidateSet('text', 'kv')]
    [string]$Format = 'text'
)

$ErrorActionPreference = 'Continue'

function Redact-Path {
    param([string]$Text)
    if (-not $Text) { return $Text }
    $r = $Text
    if ($env:USERPROFILE) {
        $r = $r.Replace($env:USERPROFILE, '%USERPROFILE%').Replace($env:USERPROFILE.Replace('\', '/'), '%USERPROFILE%')
    }
    if ($env:COMPUTERNAME) {
        $r = $r.Replace($env:COMPUTERNAME, '<HOST>')
    }
    return $r
}

function Get-RegEnvValue {
    param(
        [ValidateSet('Machine', 'User')]
        [string]$Scope,
        [string]$Name
    )
    $regPath = if ($Scope -eq 'Machine') {
        'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment'
    } else {
        'HKCU:\Environment'
    }
    try {
        $item = Get-ItemProperty -Path $regPath -Name $Name -ErrorAction SilentlyContinue
        if ($null -ne $item) {
            return [string]$item.$Name
        }
    } catch {}
    return ''
}

function Resolve-InPathString {
    param(
        [string]$CommandName,
        [string]$PathString
    )
    if (-not $PathString) { return '' }
    $exts = @('.exe', '.cmd', '.bat', '.ps1', '.com')
    $dirs = $PathString -split ';'
    foreach ($d in $dirs) {
        $trimmed = $d.Trim().Trim('"')
        if (-not $trimmed) { continue }
        foreach ($ext in $exts) {
            $cand = Join-Path $trimmed ($CommandName + $ext)
            if (Test-Path -LiteralPath $cand -PathType Leaf -ErrorAction SilentlyContinue) {
                return $cand
            }
        }
    }
    return ''
}

function Emit-Line {
    param(
        [string]$Key,
        [string]$Value,
        [string]$TextLine
    )
    if ($Format -eq 'kv') {
        Write-Output ($Key + '=' + $Value)
    } else {
        Write-Output $TextLine
    }
}

$langMode = [string]$ExecutionContext.SessionState.LanguageMode
$mPath = Get-RegEnvValue -Scope 'Machine' -Name 'Path'
$uPath = Get-RegEnvValue -Scope 'User' -Name 'Path'
$regCombinedPath = ($mPath, $uPath | Where-Object { $_ }) -join ';'
$hostPath = [string]$env:Path

if ($Format -eq 'text') { Write-Output '=== [1] OS & Sandbox Eligibility ===' }
$cv = Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction SilentlyContinue
$build = "$($cv.CurrentBuildNumber).$($cv.UBR)"
$lp = (Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name 'LongPathsEnabled' -ErrorAction SilentlyContinue).LongPathsEnabled
$devMode = (Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock' -Name 'AllowDevelopmentWithoutDevLicense' -ErrorAction SilentlyContinue).AllowDevelopmentWithoutDevLicense
$devModeStr = if ($null -eq $devMode) { 'unset' } else { [string]$devMode }
Emit-Line 'os_display_version' ([string]$cv.DisplayVersion) ("  OS: {0} | Build: {1} | LongPathsEnabled: {2} | DevMode: {3} | LangMode: {4}" -f $cv.DisplayVersion, $build, $lp, $devModeStr, $langMode)
if ($Format -eq 'kv') {
    Write-Output "os_build=$build"
    Write-Output "long_paths_enabled=$lp"
    Write-Output "dev_mode=$devModeStr"
    Write-Output "language_mode=$langMode"
}

if ($Format -eq 'text') { Write-Output '=== [2] PowerShell Discovery, Packaging & Profiles (No Profile Execution) ===' }
$pwshCmds = @(Get-Command pwsh, powershell -All -ErrorAction SilentlyContinue)
$psIdx = 0
foreach ($c in $pwshCmds) {
    $src = Redact-Path ([string]$c.Source)
    $form = if ($src -like '*WindowsApps*') { 'msix_alias_or_pkg' } elseif ($src -like '*Program Files\PowerShell*') { 'msi_or_system_dir' } elseif ($src -like '*WindowsPowerShell*') { 'builtin_ps51' } else { 'other' }
    Emit-Line ("ps_cmd_" + $psIdx) ("$($c.Name)|$src|$($c.Version)|$form") ("  {0}: {1} (FileVer={2}, Form={3})" -f $c.Name, $src, $c.Version, $form)
    $psIdx++
}
$psAppx = @()
try { $psAppx = @(Get-AppxPackage -Name '*PowerShell*' -ErrorAction SilentlyContinue) } catch {}
$appxStr = if ($psAppx.Count -eq 0) { 'none' } else { ($psAppx | ForEach-Object { "$($_.Name) $($_.Version)" }) -join '; ' }
Emit-Line 'ps_msix_packages' $appxStr ("  PowerShell MSIX packages: {0}" -f $appxStr)
$execCur = 'unavailable_access_denied'
try {
    $epVal = Get-ExecutionPolicy -Scope CurrentUser -ErrorAction Stop
    if ($null -ne $epVal -and [string]$epVal -ne '') {
        $execCur = [string]$epVal
    } else {
        $execCur = 'Undefined'
    }
} catch [System.Security.SecurityException] {
    $execCur = 'unavailable_access_denied'
} catch {
    $execCur = 'unavailable_error'
}
Emit-Line 'execution_policy_current_user' $execCur ("  ExecutionPolicy [CurrentUser]: {0}" -f $execCur)
$profileCandidates = @(
    $PROFILE.AllUsersAllHosts, $PROFILE.AllUsersCurrentHost,
    $PROFILE.CurrentUserAllHosts, $PROFILE.CurrentUserCurrentHost,
    (Join-Path $env:USERPROFILE 'Documents\PowerShell\Microsoft.PowerShell_profile.ps1')
) | Select-Object -Unique
$existingProfiles = @($profileCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_ -ErrorAction SilentlyContinue) })
Emit-Line 'existing_ps_profiles' ([string]$existingProfiles.Count) ("  Existing PowerShell profiles: {0}" -f $existingProfiles.Count)

if ($Format -eq 'text') { Write-Output '=== [3] Dual-View CLI Tools (Host PATH vs Machine+User Registry PATH) ===' }
$asciiOnly = ($env:USERPROFILE -notmatch '[^\x00-\x7F]')
Emit-Line 'userprofile_ascii_only' ([string]$asciiOnly) ("  USERPROFILE_ASCII_ONLY: {0}" -f $asciiOnly)
foreach ($tool in @('rg', 'fd', 'uv', 'jq', 'gh', 'git', 'python', 'python3', 'pip', 'node')) {
    $hostHit = Get-Command $tool -ErrorAction SilentlyContinue | Select-Object -First 1
    $hostSrc = if ($hostHit) { Redact-Path ([string]$hostHit.Source) } else { 'not_installed' }
    $regRaw = Resolve-InPathString -CommandName $tool -PathString $regCombinedPath
    $regSrc = if ($regRaw) { Redact-Path $regRaw } else { 'not_installed' }
    $diverged = ($hostSrc -ne $regSrc)
    if ($Format -eq 'kv') {
        Write-Output ("host_tool_{0}={1}" -f $tool, $hostSrc)
        Write-Output ("reg_tool_{0}={1}" -f $tool, $regSrc)
        if ($diverged) { Write-Output ("path_drift_{0}=true" -f $tool) }
    } else {
        if ($diverged) {
            Write-Output ("  {0}: host={1} | reg={2} [PATH_DRIFT]" -f $tool, $hostSrc, $regSrc)
        } else {
            Write-Output ("  {0}: {1}" -f $tool, $hostSrc)
        }
    }
}
$bashes = @(& where.exe bash 2>$null)
$bashStr = if ($bashes.Count -eq 0) { 'none' } else { (($bashes | ForEach-Object { Redact-Path $_ }) -join ' ; ') }
Emit-Line 'where_bash' $bashStr ("  where.exe bash: {0}" -f $bashStr)

try {
    $vols = @(Get-Volume -ErrorAction SilentlyContinue | Where-Object { $_.DriveLetter -and $_.DriveType -eq 'Fixed' } | Sort-Object DriveLetter)
    foreach ($v in $vols) {
        $freeGb = "{0:N1}" -f ($v.SizeRemaining / 1GB)
        Emit-Line ("volume_" + $v.DriveLetter) ("$($v.FileSystem)|${freeGb}GB") ("  Volume {0}: FS={1} Free={2}GB" -f $v.DriveLetter, $v.FileSystem, $freeGb)
    }
} catch {
    Emit-Line 'volumes_probe' 'restricted' '  Volumes: restricted in sandbox'
}

if (Get-Command uv -ErrorAction SilentlyContinue) {
    $uvCacheOut = (& uv cache dir 2>$null) -join ''
    Emit-Line 'uv_cache_dir' (Redact-Path $uvCacheOut) ("  uv cache dir: {0}" -f (Redact-Path $uvCacheOut))
}

if ($Format -eq 'text') { Write-Output '=== [4] Whitelisted Environment Variables & Git Keys (No Secrets) ===' }
foreach ($v in @('PYTHONUTF8', 'PYTHONIOENCODING', 'RIPGREP_CONFIG_PATH', 'UV_CACHE_DIR', 'CLAUDE_CODE_GIT_BASH_PATH', 'CLAUDE_CODE_USE_POWERSHELL_TOOL', 'DSH_PERMISSION_MODE')) {
    $val = Get-RegEnvValue -Scope 'User' -Name $v
    $show = if ($val) { Redact-Path $val } else { 'unset' }
    Emit-Line ("user_env_" + $v.ToLower()) $show ("  User {0}: {1}" -f $v, $show)
}
foreach ($pv in @('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY')) {
    $u = Get-RegEnvValue -Scope 'User' -Name $pv
    $m = Get-RegEnvValue -Scope 'Machine' -Name $pv
    $state = if ($u -or $m) { 'set_redacted' } else { 'unset' }
    Emit-Line ("proxy_" + $pv.ToLower()) $state ("  Proxy {0}: {1}" -f $pv, $state)
}
$rgUserExists = Test-Path -LiteralPath (Join-Path $env:USERPROFILE '.ripgreprc') -ErrorAction SilentlyContinue
$rgMachineExists = Test-Path -LiteralPath 'C:\ProgramData\ripgrep\ripgreprc' -ErrorAction SilentlyContinue
Emit-Line 'ripgreprc_user_exists' ([string]$rgUserExists) ("  .ripgreprc (user) exists: {0} | C:\ProgramData\ripgrep\ripgreprc exists: {1}" -f $rgUserExists, $rgMachineExists)
if ($Format -eq 'kv') { Write-Output "ripgreprc_machine_exists=$rgMachineExists" }

if (Get-Command git -ErrorAction SilentlyContinue) {
    foreach ($k in @('core.fsmonitor', 'core.untrackedCache', 'core.fscache', 'core.longpaths', 'core.quotepath')) {
        $gv = (& git config --show-origin --get-all $k 2>$null) -join '; '
        $show = if ($gv) { Redact-Path $gv } else { 'unset' }
        Emit-Line ("git_" + $k.Replace('.', '_')) $show ("  git {0}: {1}" -f $k, $show)
    }
}

if ($Format -eq 'text') { Write-Output '=== [5] CC Switch & WSL2 Static Metadata (Zero Service Launch) ===' }
$ccPath = Join-Path $env:USERPROFILE '.cc-switch\settings.json'
if (Test-Path -LiteralPath $ccPath -ErrorAction SilentlyContinue) {
    try {
        $cc = Get-Content -LiteralPath $ccPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $isWsl = ([string]$cc.claudeConfigDir -like '*wsl.localhost*')
        Emit-Line 'cc_switch_auto_sync' ([string]$cc.sessionAutoSyncEnabled) ("  CC Switch: sessionAutoSyncEnabled={0} | claudeConfigDir_is_wsl={1}" -f $cc.sessionAutoSyncEnabled, $isWsl)
        if ($Format -eq 'kv') { Write-Output "cc_switch_claude_dir_is_wsl=$isWsl" }
    } catch {
        Emit-Line 'cc_switch_status' 'unreadable' '  CC Switch: settings.json unreadable'
    }
} else {
    Emit-Line 'cc_switch_status' 'not_found' '  CC Switch: not_found'
}

$lxssPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
if (Test-Path $lxssPath -ErrorAction SilentlyContinue) {
    $distros = @(Get-ChildItem $lxssPath -ErrorAction SilentlyContinue | ForEach-Object {
        $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
        if ($p.DistributionName) { "$($p.DistributionName)(v$($p.Version))" }
    })
    $dStr = if ($distros.Count -gt 0) { $distros -join ', ' } else { 'none' }
    Emit-Line 'wsl_registry_distros' $dStr ("  WSL Registry Distros: {0}" -f $dStr)
} else {
    Emit-Line 'wsl_registry_distros' 'none' '  WSL Registry Distros: none'
}
$wslCfgExists = Test-Path -LiteralPath (Join-Path $env:USERPROFILE '.wslconfig') -ErrorAction SilentlyContinue
Emit-Line 'wslconfig_exists' ([string]$wslCfgExists) ("  .wslconfig exists: {0}" -f $wslCfgExists)
