# Strictly passive, zero-write, zero-credential-leak Windows AI Agent preflight audit.
# Compatible with Windows PowerShell 5.1 and PowerShell 7+.
$ErrorActionPreference = 'Continue'

function Redact-Path {
    param([string]$Text)
    if ([string]::IsNullOrEmpty($Text)) { return $Text }
    $r = $Text
    if ($env:USERPROFILE) {
        $r = $r.Replace($env:USERPROFILE, '%USERPROFILE%').Replace($env:USERPROFILE.Replace('\', '/'), '%USERPROFILE%')
    }
    if ($env:COMPUTERNAME) {
        $r = $r.Replace($env:COMPUTERNAME, '<HOST>')
    }
    return $r
}

# Refresh PATH in-process from Machine + User without mutating host state
$mPath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
$uPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if ($mPath -or $uPath) { $env:Path = "$mPath;$uPath" }

Write-Output '=== [1] OS & Sandbox Eligibility ==='
$cv = Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction SilentlyContinue
$build = "$($cv.CurrentBuildNumber).$($cv.UBR)"
$lp = (Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name 'LongPathsEnabled' -ErrorAction SilentlyContinue).LongPathsEnabled
$devMode = (Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock' -Name 'AllowDevelopmentWithoutDevLicense' -ErrorAction SilentlyContinue).AllowDevelopmentWithoutDevLicense
Write-Output ("  OS: {0} | Build: {1} | LongPathsEnabled: {2} | DevMode: {3}" -f $cv.DisplayVersion, $build, $lp, $(if ($null -eq $devMode) { 'unset' } else { $devMode }))

Write-Output '=== [2] PowerShell Discovery, Packaging & Profiles (No Profile Execution) ==='
$pwshCmds = @(Get-Command pwsh, powershell -All -ErrorAction SilentlyContinue)
foreach ($c in $pwshCmds) {
    $src = Redact-Path $c.Source
    $form = if ($src -like '*WindowsApps*') { 'msix_alias_or_pkg' } elseif ($src -like '*Program Files\PowerShell*') { 'msi_or_system_dir' } elseif ($src -like '*WindowsPowerShell*') { 'builtin_ps51' } else { 'other' }
    Write-Output ("  {0}: {1} (FileVer={2}, Form={3})" -f $c.Name, $src, $c.Version, $form)
}
$psAppx = @(Get-AppxPackage -Name '*PowerShell*' -ErrorAction SilentlyContinue)
Write-Output ("  PowerShell MSIX packages: {0}" -f $(if ($psAppx.Count -eq 0) { 'none' } else { ($psAppx | ForEach-Object { "$($_.Name) $($_.Version)" }) -join '; ' }))
$execCur = Get-ExecutionPolicy -Scope CurrentUser -ErrorAction SilentlyContinue
Write-Output ("  ExecutionPolicy [CurrentUser]: {0}" -f $execCur)
$profileCandidates = @(
    $PROFILE.AllUsersAllHosts, $PROFILE.AllUsersCurrentHost,
    $PROFILE.CurrentUserAllHosts, $PROFILE.CurrentUserCurrentHost,
    (Join-Path $env:USERPROFILE 'Documents\PowerShell\Microsoft.PowerShell_profile.ps1')
) | Select-Object -Unique
$existingProfiles = @($profileCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) })
Write-Output ("  Existing PowerShell profiles: {0}" -f $existingProfiles.Count)

Write-Output '=== [3] Core CLI Tools, Volumes & Bash Order ==='
Write-Output ("  USERPROFILE_ASCII_ONLY: {0}" -f ($env:USERPROFILE -notmatch '[^\x00-\x7F]'))
foreach ($tool in @('rg', 'fd', 'uv', 'git', 'python', 'node')) {
    $cmd = Get-Command $tool -ErrorAction SilentlyContinue | Select-Object -First 1
    Write-Output ("  {0}: {1}" -f $tool, $(if ($cmd) { Redact-Path $cmd.Source } else { 'not_installed' }))
}
$bashes = @(& where.exe bash 2>$null)
Write-Output ("  where.exe bash: {0}" -f $(if ($bashes.Count -eq 0) { 'none' } else { (($bashes | ForEach-Object { Redact-Path $_ }) -join ' ; ') }))
Get-Volume | Where-Object { $_.DriveLetter -and $_.DriveType -eq 'Fixed' } | Sort-Object DriveLetter | ForEach-Object {
    Write-Output ("  Volume {0}: FS={1} Free={2}GB" -f $_.DriveLetter, $_.FileSystem, [math]::Round($_.SizeRemaining / 1GB, 1))
}
if (Get-Command uv -ErrorAction SilentlyContinue) {
    $uUvCache = [Environment]::GetEnvironmentVariable('UV_CACHE_DIR', 'User')
    if ($uUvCache -and -not $env:UV_CACHE_DIR) { $env:UV_CACHE_DIR = $uUvCache }
    Write-Output ("  uv cache dir: {0}" -f (Redact-Path ((& uv cache dir 2>$null) -join '')))
}

Write-Output '=== [4] Whitelisted Environment Variables & Git Keys (No Secrets) ==='
foreach ($v in @('PYTHONUTF8', 'PYTHONIOENCODING', 'RIPGREP_CONFIG_PATH', 'UV_CACHE_DIR', 'CLAUDE_CODE_GIT_BASH_PATH', 'CLAUDE_CODE_USE_POWERSHELL_TOOL')) {
    $val = [Environment]::GetEnvironmentVariable($v, 'User')
    Write-Output ("  User {0}: {1}" -f $v, $(if ($val) { Redact-Path $val } else { 'unset' }))
}
foreach ($pv in @('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY')) {
    $u = [Environment]::GetEnvironmentVariable($pv, 'User')
    $m = [Environment]::GetEnvironmentVariable($pv, 'Machine')
    $state = if ($u -or $m) { 'set (redacted)' } else { 'unset' }
    Write-Output ("  Proxy {0}: {1}" -f $pv, $state)
}
Write-Output ("  .ripgreprc exists: {0}" -f (Test-Path -LiteralPath (Join-Path $env:USERPROFILE '.ripgreprc')))
if (Get-Command git -ErrorAction SilentlyContinue) {
    foreach ($k in @('core.fsmonitor', 'core.untrackedCache', 'core.fscache', 'core.longpaths', 'core.quotepath')) {
        $gv = (& git config --show-origin --get-all $k 2>$null) -join '; '
        Write-Output ("  git {0}: {1}" -f $k, $(if ($gv) { Redact-Path $gv } else { 'unset' }))
    }
}

Write-Output '=== [5] CC Switch & WSL2 Static Metadata (Zero Service Launch) ==='
$ccPath = Join-Path $env:USERPROFILE '.cc-switch\settings.json'
if (Test-Path -LiteralPath $ccPath) {
    try {
        $cc = Get-Content -LiteralPath $ccPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $isWsl = ([string]$cc.claudeConfigDir -like '*wsl.localhost*')
        Write-Output ("  CC Switch: sessionAutoSyncEnabled={0} | claudeConfigDir_is_wsl={1}" -f $cc.sessionAutoSyncEnabled, $isWsl)
    } catch {
        Write-Output '  CC Switch: settings.json unreadable'
    }
} else {
    Write-Output '  CC Switch: not_found'
}
$lxssPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
if (Test-Path $lxssPath) {
    $distros = @(Get-ChildItem $lxssPath -ErrorAction SilentlyContinue | ForEach-Object {
        $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
        if ($p.DistributionName) { "$($p.DistributionName)(v$($p.Version))" }
    })
    Write-Output ("  WSL Registry Distros: {0}" -f $(if ($distros.Count -gt 0) { $distros -join ', ' } else { 'none' }))
} else {
    Write-Output '  WSL Registry Distros: none'
}
Write-Output ("  .wslconfig exists: {0}" -f (Test-Path -LiteralPath (Join-Path $env:USERPROFILE '.wslconfig')))
