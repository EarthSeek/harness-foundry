# Strictly zero-write, zero-secret-leak Windows multi-Harness toolchain audit.
# Outputs ConstrainedLanguage-safe line-oriented k=v pairs (no [pscustomobject], no restricted .NET calls).
# Compatible with Windows PowerShell 5.1, PowerShell 7+, and Codex ConstrainedLanguage sandbox.
param(
    [string]$ToolsDir = 'C:\Tools\bin',
    [string]$RipgrepConfigPath = 'C:\ProgramData\ripgrep\ripgreprc',
    [switch]$StrictExit
)

$ErrorActionPreference = 'Continue'

function Redact-Text {
    param([string]$Text)
    if (-not $Text) { return '' }
    $r = $Text
    if ($env:USERPROFILE) {
        $r = $r.Replace($env:USERPROFILE, '%USERPROFILE%').Replace($env:USERPROFILE.Replace('\', '/'), '%USERPROFILE%')
    }
    if ($env:COMPUTERNAME) {
        $r = $r.Replace($env:COMPUTERNAME, '<HOST>')
    }
    return $r
}

function Get-RegEnv {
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
        if ($null -ne $item) { return [string]$item.$Name }
    } catch {}
    return ''
}

function Resolve-InPath {
    param([string]$CmdName, [string]$PathValue)
    if (-not $PathValue) { return '' }
    $exts = @('.exe', '.cmd', '.bat', '.ps1', '.com')
    foreach ($entry in ($PathValue -split ';')) {
        $dir = $entry.Trim().Trim('"')
        if (-not $dir) { continue }
        foreach ($ext in $exts) {
            $cand = Join-Path $dir ($CmdName + $ext)
            if (Test-Path -LiteralPath $cand -PathType Leaf -ErrorAction SilentlyContinue) {
                return $cand
            }
        }
    }
    return ''
}

function Test-HasDriveRootInPath {
    param([string]$PathValue)
    if (-not $PathValue) { return $false }
    foreach ($entry in ($PathValue -split ';')) {
        $e = $entry.Trim().Trim('"')
        if ($e -match '^[A-Za-z]:\\?$') { return $true }
    }
    return $false
}

function Find-WinGetBinaries {
    param([string]$ExeName)
    if (-not $env:LOCALAPPDATA) { return @() }
    $pkgs = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'
    if (-not (Test-Path -LiteralPath $pkgs -ErrorAction SilentlyContinue)) { return @() }
    $hits = @(Get-ChildItem -LiteralPath $pkgs -Filter $ExeName -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object { [string]$_.FullName })
    return $hits
}

function Get-SafeHash {
    param([string]$FilePath)
    if (-not $FilePath -or -not (Test-Path -LiteralPath $FilePath -PathType Leaf -ErrorAction SilentlyContinue)) { return '' }
    try {
        $h = Get-FileHash -LiteralPath $FilePath -Algorithm SHA256 -ErrorAction Stop
        if ($h -and $h.Hash) { return [string]$h.Hash }
    } catch {}
    return ''
}

function Invoke-NativeVersionProbe {
    param([string]$CmdPath)
    if (-not $CmdPath) { return 'MISSING' }
    $global:LASTEXITCODE = 0
    try {
        $null = & $CmdPath --version 2>&1
        return [string]$LASTEXITCODE
    } catch {
        return 'EXEC_ERROR'
    }
}

$findingsArr = @()
function Add-Finding {
    param([string]$Code)
    if ($script:findingsArr -notcontains $Code) {
        $script:findingsArr += $Code
    }
}

$langMode = [string]$ExecutionContext.SessionState.LanguageMode
$cv = Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction SilentlyContinue
$osBuild = "$($cv.CurrentBuildNumber).$($cv.UBR)"

Write-Output 'schema=windows-agent-toolchain-audit/v1'
Write-Output ("ps_version={0}" -f [string]$PSVersionTable.PSVersion)
Write-Output ("ps_edition={0}" -f [string]$PSVersionTable.PSEdition)
Write-Output ("language_mode={0}" -f $langMode)
Write-Output ("os_build={0}" -f $osBuild)

$mPath = Get-RegEnv -Scope 'Machine' -Name 'Path'
$uPath = Get-RegEnv -Scope 'User' -Name 'Path'
$regPath = ($mPath, $uPath | Where-Object { $_ }) -join ';'

$mHasRoot = Test-HasDriveRootInPath -PathValue $mPath
$uHasRoot = Test-HasDriveRootInPath -PathValue $uPath
Write-Output ("path_machine_has_drive_root={0}" -f ([string]$mHasRoot).ToLower())
Write-Output ("path_user_has_drive_root={0}" -f ([string]$uHasRoot).ToLower())
if ($mHasRoot -or $uHasRoot) { Add-Finding 'PATH_DRIVE_ROOT' }

$toolsDirInPath = $false
foreach ($e in (($regPath + ';' + $env:Path) -split ';')) {
    if ($e.Trim().Trim('"').TrimEnd('\').ToLower() -eq $ToolsDir.TrimEnd('\').ToLower()) {
        $toolsDirInPath = $true
        break
    }
}
Write-Output ("tools_dir_path={0}" -f (Redact-Text $ToolsDir))
Write-Output ("tools_dir_in_path={0}" -f ([string]$toolsDirInPath).ToLower())

# Dual-view tool resolution (Host PATH vs Machine+User Registry PATH)
$wingetTools = @()
foreach ($t in @('pwsh', 'python', 'python3', 'pip', 'uv', 'node', 'git', 'rg', 'fd', 'jq', 'gh', 'bash')) {
    $hostCmd = Get-Command $t -ErrorAction SilentlyContinue | Select-Object -First 1
    $hostSrc = if ($hostCmd) { [string]$hostCmd.Source } else { '' }
    $regSrc = Resolve-InPath -CmdName $t -PathValue $regPath
    $hostShow = if ($hostSrc) { Redact-Text $hostSrc } else { 'MISSING' }
    $regShow = if ($regSrc) { Redact-Text $regSrc } else { 'MISSING' }
    $drift = ($hostShow -ne $regShow)
    Write-Output ("host_tool_{0}={1}" -f $t, $hostShow)
    Write-Output ("reg_tool_{0}={1}" -f $t, $regShow)
    Write-Output ("drift_tool_{0}={1}" -f $t, ([string]$drift).ToLower())
    if ($hostSrc -like '*Microsoft\WinGet\Packages*' -or $regSrc -like '*Microsoft\WinGet\Packages*') {
        $wingetTools += $t
    }
}

$wingetCsv = if ($wingetTools.Count -gt 0) { $wingetTools -join ',' } else { 'NONE' }
Write-Output ("winget_per_user_tools={0}" -f $wingetCsv)
if ($wingetTools.Count -gt 0 -and -not (Test-Path -LiteralPath $ToolsDir -ErrorAction SilentlyContinue)) {
    Add-Finding 'WINGET_PER_USER_ACL'
}

# Check bash first hit
$bashHits = @(& where.exe bash 2>$null)
$bashFirst = if ($bashHits.Count -gt 0) { Redact-Text ([string]$bashHits[0]) } else { 'MISSING' }
Write-Output ("bash_first_hit={0}" -f $bashFirst)
if ($bashFirst -like '*System32\bash.exe*') { Add-Finding 'BASH_WSL_FIRST' }

# Check jq presence
if (-not (Get-Command jq -ErrorAction SilentlyContinue)) { Add-Finding 'JQ_MISSING' }

# Python / Scripts broken stubs (read-only exit code probes; explicitly distinguishes launch failures from rc=0)
$pyCmd = Get-Command python -ErrorAction SilentlyContinue | Select-Object -First 1
$pyExit = Invoke-NativeVersionProbe -CmdPath $(if ($pyCmd) { [string]$pyCmd.Source } else { '' })
if ($pyExit -ne 'MISSING' -and $pyExit -ne '0') { Add-Finding 'PYTHON_BROKEN_STUBS' }

$py3Cmd = Get-Command python3 -ErrorAction SilentlyContinue | Select-Object -First 1
$py3Exit = Invoke-NativeVersionProbe -CmdPath $(if ($py3Cmd) { [string]$py3Cmd.Source } else { '' })
if ($py3Exit -ne 'MISSING' -and $py3Exit -ne '0') { Add-Finding 'PYTHON_BROKEN_STUBS' }

$pipCmd = Get-Command pip -ErrorAction SilentlyContinue | Select-Object -First 1
$pipExit = Invoke-NativeVersionProbe -CmdPath $(if ($pipCmd) { [string]$pipCmd.Source } else { '' })
if ($pipExit -ne 'MISSING' -and $pipExit -ne '0') { Add-Finding 'PYTHON_BROKEN_STUBS' }

Write-Output ("probe_python_exit={0}" -f $pyExit)
Write-Output ("probe_python3_exit={0}" -f $py3Exit)
Write-Output ("probe_pip_exit={0}" -f $pipExit)

$uvWarn = 'na'
$uvCmd = Get-Command uv -ErrorAction SilentlyContinue | Select-Object -First 1
if ($uvCmd) {
    try {
        $global:LASTEXITCODE = 0
        $uvOut = (& $uvCmd.Source python list --only-installed 2>&1) -join ' '
        if ($LASTEXITCODE -ne 0 -and $uvOut -match 'Access is denied|os error 5|PermissionDenied|failed to open file.*cache') {
            $uvWarn = 'cache_access_denied'
            Add-Finding 'UV_CACHE_ACCESS_DENIED'
        } elseif ($LASTEXITCODE -ne 0 -or $uvOut -match 'warning:|failed to locate pyvenv\.cfg|exit code: 106') {
            $uvWarn = 'true'
            Add-Finding 'PYTHON_BROKEN_STUBS'
        } else {
            $uvWarn = 'false'
        }
    } catch {
        $uvWarn = 'exec_error'
        Add-Finding 'PYTHON_BROKEN_STUBS'
    }
}
Write-Output ("probe_uv_python_warning={0}" -f $uvWarn)

# Machine tool directory ACL (require effective ALLOW RX ignoring DENY & IO inherit-only; forbid non-admin write/delete/WDAC/WO)
function Test-AclHasAllowRx {
    param([string]$AclText, [string[]]$PrincipalPatterns)
    if (-not $AclText) { return $false }
    foreach ($ln in ($AclText -split "`r?`n")) {
        $s = $ln.Trim()
        if (-not $s -or $s -match '\(\s*(DENY|N)\s*\)' -or $s -match '\(\s*IO\s*\)') { continue }
        foreach ($pat in $PrincipalPatterns) {
            if ($s -match ($pat + ':[^\r\n]*\((?:[^()\r\n]*,)?(RX|F|M)(?:,[^()\r\n]*)?\)')) { return $true }
        }
    }
    return $false
}

function Test-AclHasNonAdminWrite {
    param([string]$AclText)
    if (-not $AclText) { return $false }
    foreach ($ln in ($AclText -split "`r?`n")) {
        $s = $ln.Trim()
        if (-not $s -or $s -match '\(\s*(DENY|N)\s*\)') { continue }
        if ($s -notmatch '([^:\r\n]+):(\([^()\r\n]+\)(?:\([^()\r\n]+\))*)\s*$') { continue }
        $principal = $Matches[1].ToUpperInvariant()
        $rights = $Matches[2]
        if (
            $principal.Contains('NT AUTHORITY\SYSTEM') -or
            $principal.Contains('BUILTIN\ADMINISTRATORS') -or
            $principal.Contains('TRUSTEDINSTALLER') -or
            $principal.TrimEnd().EndsWith('S-1-5-18') -or
            $principal.TrimEnd().EndsWith('S-1-5-32-544')
        ) { continue }
        if ($principal.Contains('CREATOR OWNER') -and ($rights -match '\(\s*IO\s*\)')) { continue }
        if ($rights -match '\((?:[^()\r\n]*,)?(F|M|W|D|DE|WD|AD|WA|WEA|DC|WDAC|WO|GW|GA)(?:,[^()\r\n]*)?\)') {
            return $true
        }
    }
    return $false
}

$toolsExists = Test-Path -LiteralPath $ToolsDir -PathType Container -ErrorAction SilentlyContinue
Write-Output ("tools_dir_exists={0}" -f ([string]$toolsExists).ToLower())
$aclUsersRx = 'unknown'
$aclCodexRx = 'unknown'
$aclAppPkgRx = 'unknown'
$aclNonAdminWrite = 'unknown'
if ($toolsExists) {
    $global:LASTEXITCODE = 0
    $aclLines = (& icacls.exe $ToolsDir 2>$null) -join "`n"
    if ($LASTEXITCODE -eq 0 -and $aclLines) {
        $aclUsersRx = ([string](Test-AclHasAllowRx -AclText $aclLines -PrincipalPatterns @('BUILTIN\\Users', 'S-1-5-32-545'))).ToLower()
        $aclCodexRx = ([string](Test-AclHasAllowRx -AclText $aclLines -PrincipalPatterns @('CodexSandboxUsers'))).ToLower()
        $aclAppPkgRx = ([string](Test-AclHasAllowRx -AclText $aclLines -PrincipalPatterns @('ALL APPLICATION PACKAGES', 'S-1-15-2-1'))).ToLower()
        $hasBadWrite = Test-AclHasNonAdminWrite -AclText $aclLines
        $aclNonAdminWrite = ([string]$hasBadWrite).ToLower()
        if ($hasBadWrite) { Add-Finding 'ACL_NON_ADMIN_WRITABLE' }
    }
    foreach ($mt in @('rg', 'fd', 'uv', 'jq')) {
        $mir = Join-Path $ToolsDir ($mt + '.exe')
        if (-not (Test-Path -LiteralPath $mir -PathType Leaf -ErrorAction SilentlyContinue)) {
            Write-Output ("mirror_status_{0}=missing" -f $mt)
            if ($wingetTools -contains $mt) { Add-Finding 'WINGET_PER_USER_ACL' }
        } else {
            $wgHits = @(Find-WinGetBinaries -ExeName ($mt + '.exe'))
            if ($wgHits.Count -eq 0) {
                Write-Output ("mirror_status_{0}=present_no_winget_src" -f $mt)
            } elseif ($wgHits.Count -gt 1) {
                Write-Output ("mirror_status_{0}=ambiguous_winget_src" -f $mt)
                Add-Finding 'TOOLS_MIRROR_DRIFT'
            } else {
                $hMir = Get-SafeHash -FilePath $mir
                $hWg = Get-SafeHash -FilePath $wgHits[0]
                if (-not $hMir -or -not $hWg) {
                    Write-Output ("mirror_status_{0}=unreadable_hash" -f $mt)
                    Add-Finding 'TOOLS_MIRROR_DRIFT'
                } elseif ($hMir -ne $hWg) {
                    Write-Output ("mirror_status_{0}=drifted" -f $mt)
                    Add-Finding 'TOOLS_MIRROR_DRIFT'
                } else {
                    Write-Output ("mirror_status_{0}=synced" -f $mt)
                }
            }
        }
    }
} else {
    foreach ($mt in @('rg', 'fd', 'uv', 'jq')) {
        Write-Output ("mirror_status_{0}=dir_missing" -f $mt)
    }
}
Write-Output ("tools_dir_acl_users_rx={0}" -f $aclUsersRx)
Write-Output ("tools_dir_acl_codex_rx={0}" -f $aclCodexRx)
Write-Output ("tools_dir_acl_appcontainer_rx={0}" -f $aclAppPkgRx)
Write-Output ("tools_dir_acl_non_admin_writable={0}" -f $aclNonAdminWrite)

# Check Ripgrep config dir for non-admin write ACEs (additive-ACL pitfall check)
$rgParentDir = Split-Path -Parent $RipgrepConfigPath
$rgDirWritable = 'unknown'
if ($rgParentDir -and (Test-Path -LiteralPath $rgParentDir -PathType Container -ErrorAction SilentlyContinue)) {
    $global:LASTEXITCODE = 0
    $rgAcl = (& icacls.exe $rgParentDir 2>$null) -join "`n"
    if ($LASTEXITCODE -eq 0 -and $rgAcl) {
        $rgBad = Test-AclHasNonAdminWrite -AclText $rgAcl
        $rgDirWritable = ([string]$rgBad).ToLower()
        if ($rgBad) { Add-Finding 'ACL_NON_ADMIN_WRITABLE' }
    }
}
Write-Output ("ripgrep_dir_acl_non_admin_writable={0}" -f $rgDirWritable)

# Ripgrep config visibility
$rgMachineExists = Test-Path -LiteralPath $RipgrepConfigPath -PathType Leaf -ErrorAction SilentlyContinue
$rgUserPath = Join-Path $env:USERPROFILE '.ripgreprc'
$rgUserExists = Test-Path -LiteralPath $rgUserPath -PathType Leaf -ErrorAction SilentlyContinue
$rgEnvUser = Get-RegEnv -Scope 'User' -Name 'RIPGREP_CONFIG_PATH'
$rgEnvMachine = Get-RegEnv -Scope 'Machine' -Name 'RIPGREP_CONFIG_PATH'
Write-Output ("ripgrep_cfg_machine_exists={0}" -f ([string]$rgMachineExists).ToLower())
Write-Output ("ripgrep_cfg_user_exists={0}" -f ([string]$rgUserExists).ToLower())
Write-Output ("ripgrep_cfg_env_user={0}" -f $(if ($rgEnvUser) { Redact-Text $rgEnvUser } else { 'UNSET' }))
Write-Output ("ripgrep_cfg_env_machine={0}" -f $(if ($rgEnvMachine) { Redact-Text $rgEnvMachine } else { 'UNSET' }))

# Cross-Harness security boundary & host config booleans (NEVER print token values)
$envTokenNames = @(Get-ChildItem Env: -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '(^|_)(TOKEN|API_KEY|SECRET)$' })
Write-Output ("proc_env_has_token_vars={0}" -f ([string]($envTokenNames.Count -gt 0)).ToLower())
Write-Output ("proc_env_token_var_count={0}" -f $envTokenNames.Count)

$hasPathShim = ($env:Path -like '*.desktop-bin*' -or $env:Path -like '*.workbuddy*' -or $env:Path -like '*PortableGit*')
Write-Output ("proc_path_has_harness_shim={0}" -f ([string]$hasPathShim).ToLower())
$hasVfsFlag = [bool]$env:SANDBOX_SESSION_VFS_ENABLED
Write-Output ("proc_env_has_vfs_flag={0}" -f ([string]$hasVfsFlag).ToLower())

# WorkBuddy settings check (aligned with audit.py & reconcile.py: track managed Harness Foundry skillOverrides)
$wbSettings = Join-Path $env:USERPROFILE '.workbuddy\settings.json'
$wbExists = Test-Path -LiteralPath $wbSettings -PathType Leaf -ErrorAction SilentlyContinue
Write-Output ("harness_workbuddy_settings_exists={0}" -f ([string]$wbExists).ToLower())
$wbManagedSkills = @(
    'windows-agent-preflight',
    'wsl2-agent-preflight',
    'windows-wsl-dual-track-routing',
    'windows-agent-toolchain-remediation'
)
$wbOverrideCount = -1
$wbManagedOverrideCount = -1
if ($wbExists) {
    try {
        $wbObj = Get-Content -LiteralPath $wbSettings -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($null -ne $wbObj.skillOverrides) {
            $props = @($wbObj.skillOverrides.PSObject.Properties)
            $wbOverrideCount = $props.Count
            $wbManagedOverrideCount = @($props | Where-Object { $wbManagedSkills -contains $_.Name }).Count
        } else {
            $wbOverrideCount = 0
            $wbManagedOverrideCount = 0
        }
        if ($wbManagedOverrideCount -gt 0) { Add-Finding 'WORKBUDDY_SKILL_OVERRIDES' }
    } catch {
        $wbOverrideCount = -1
        $wbManagedOverrideCount = -1
        Add-Finding 'WORKBUDDY_SKILL_OVERRIDES'
    }
}
Write-Output ("harness_workbuddy_skill_overrides_count={0}" -f $wbManagedOverrideCount)
Write-Output ("harness_workbuddy_skill_overrides_total={0}" -f $wbOverrideCount)

# DSH non-secret boundary flags (normalized enum; never echoes arbitrary raw env strings)
$dshPermUser = Get-RegEnv -Scope 'User' -Name 'DSH_PERMISSION_MODE'
$dshPermNorm = if (-not $dshPermUser) {
    'UNSET'
} elseif ($dshPermUser.Trim().ToLower() -in @('workspace-write', 'read-only', 'strict', 'danger-full-access')) {
    $dshPermUser.Trim().ToLower()
} else {
    'custom_non_danger'
}
$dshDesktopHome = if ($env:APPDATA) { Join-Path $env:APPDATA 'dsh-desktop\harness' } else { '' }
$dshDesktopExists = [bool]($dshDesktopHome -and (Test-Path -LiteralPath $dshDesktopHome -ErrorAction SilentlyContinue))
$dshHooksExists = Test-Path -LiteralPath (Join-Path $env:USERPROFILE '.dsh\hooks\hooks.json') -ErrorAction SilentlyContinue
Write-Output ("harness_dsh_env_permission_mode={0}" -f $dshPermNorm)
Write-Output ("harness_dsh_desktop_home_exists={0}" -f ([string]$dshDesktopExists).ToLower())
Write-Output ("harness_dsh_hooks_exists={0}" -f ([string]$dshHooksExists).ToLower())

# Codex / Antigravity / ZCode presence
$codexCfg = Join-Path $env:USERPROFILE '.codex\config.toml'
$codexExists = Test-Path -LiteralPath $codexCfg -PathType Leaf -ErrorAction SilentlyContinue
Write-Output ("harness_codex_config_exists={0}" -f ([string]$codexExists).ToLower())
$agySkills = Join-Path $env:USERPROFILE '.gemini\config\skills'
Write-Output ("harness_antigravity_skills_exists={0}" -f ([string](Test-Path -LiteralPath $agySkills -ErrorAction SilentlyContinue)).ToLower())
$zcodeDir = Join-Path $env:USERPROFILE '.zcode'
Write-Output ("harness_zcode_dir_exists={0}" -f ([string](Test-Path -LiteralPath $zcodeDir -ErrorAction SilentlyContinue)).ToLower())
Write-Output 'harness_zcode_runtime_status=unverified_gui_only'

$findingsCsv = if ($findingsArr.Count -gt 0) { $findingsArr -join ',' } else { 'NONE' }
Write-Output ("findings_count={0}" -f $findingsArr.Count)
Write-Output ("findings_codes={0}" -f $findingsCsv)

if ($StrictExit -and $findingsArr.Count -gt 0) {
    exit 2
}
exit 0
