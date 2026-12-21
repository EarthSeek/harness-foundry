# Controlled, reversible remediation helper for Windows multi-Harness AI coding agents (v2.2).
# STRICT DRY-RUN unless -Approve is explicitly passed.
# Captures pre-mutation ACL & file snapshots BEFORE the first write, enforces expected WinGet
# package prefixes (requiring -AllowNonWinGetPath for unknown tools), checks every icacls exit
# code, verifies zero non-admin writes post-apply, writes a runnable local rollback script,
# and redacts all personal paths from stdout.
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('WorkBuddySkillOverrides', 'MachineToolMirror', 'RipgrepConfig', 'SyncToolMirror')]
    [string]$Action,

    [string]$ToolsDir = 'C:\Tools\bin',
    [string]$RipgrepConfigPath = 'C:\ProgramData\ripgrep\ripgreprc',
    [string]$BackupDir = '',
    [string[]]$Tools = @('rg', 'fd', 'uv', 'jq'),
    [string[]]$RemoveWorkBuddySkillOverrides = @(
        'windows-agent-preflight',
        'wsl2-agent-preflight',
        'windows-wsl-dual-track-routing',
        'windows-agent-toolchain-remediation'
    ),
    [switch]$AddToolsDirToMachinePath,
    [switch]$SetMachineRipgrepConfigPath,
    [switch]$SetUserRipgrepConfigPath,
    [switch]$AllowNonWinGetPath,
    [switch]$Approve
)

$ErrorActionPreference = 'Stop'

if (-not $BackupDir) {
    $BackupDir = Join-Path $env:TEMP 'windows-agent-remediation-backups'
}
$timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'

# Expected WinGet package directory prefixes per tool to prevent mirroring untrusted/ambiguous binaries
$ExpectedWinGetPrefixes = @{
    'rg' = 'BurntSushi.ripgrep*'
    'fd' = 'sharkdp.fd*'
    'uv' = 'astral-sh.uv*'
    'jq' = 'jqlang.jq*'
}

function Redact-Text {
    param([string]$Text)
    if (-not $Text) { return $Text }
    $out = $Text
    if ($env:USERPROFILE) {
        $out = $out.Replace($env:USERPROFILE, '%USERPROFILE%')
        $out = $out.Replace(($env:USERPROFILE -replace '\\', '/'), '%USERPROFILE%')
    }
    if ($env:COMPUTERNAME) { $out = $out.Replace($env:COMPUTERNAME, '<HOST>') }
    return $out
}

function Test-IsAdmin {
    try {
        $id = [Security.Principal.WindowsIdentity]::GetCurrent()
        $pr = New-Object Security.Principal.WindowsPrincipal($id)
        return $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    } catch {
        return $false
    }
}

function Test-IsUnderUserProfile {
    param([string]$PathToCheck)
    if (-not $env:USERPROFILE -or -not $PathToCheck) { return $false }
    $normP = $PathToCheck.TrimEnd('\').ToLower()
    $normU = $env:USERPROFILE.TrimEnd('\').ToLower()
    return ($normP -eq $normU -or $normP.StartsWith($normU + '\'))
}

function Assert-NotReparsePoint {
    param([string]$DirPath)
    if (Test-Path -LiteralPath $DirPath -ErrorAction SilentlyContinue) {
        $item = Get-Item -LiteralPath $DirPath -Force
        if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw "Refusing to modify ACLs on reparse point: $(Redact-Text $DirPath)"
        }
    }
}

function Invoke-CheckedIcacls {
    param([string[]]$IcaclsArgs)
    $global:LASTEXITCODE = 0
    $out = & icacls.exe @IcaclsArgs 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "icacls failed (rc=$LASTEXITCODE): $(Redact-Text ($out -join ' '))"
    }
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

function Find-TrustedToolSource {
    param([string]$ToolName)
    $exe = $ToolName + '.exe'
    $pkgPrefix = $ExpectedWinGetPrefixes[$ToolName]
    if (-not $pkgPrefix -and -not $AllowNonWinGetPath) {
        return @{ status = 'unknown_tool_requires_opt_in'; path = ''; count = 0 }
    }
    if ($pkgPrefix -and $env:LOCALAPPDATA) {
        $wgRoot = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'
        if (Test-Path -LiteralPath $wgRoot -ErrorAction SilentlyContinue) {
            $pkgDirs = @(Get-ChildItem -LiteralPath $wgRoot -Directory -Filter $pkgPrefix -ErrorAction SilentlyContinue)
            $hits = @()
            foreach ($pd in $pkgDirs) {
                $hits += @(Get-ChildItem -LiteralPath $pd.FullName -Filter $exe -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object { [string]$_.FullName })
            }
            if ($hits.Count -gt 1) {
                return @{ status = 'ambiguous'; path = ''; count = $hits.Count }
            }
            if ($hits.Count -eq 1) {
                return @{ status = 'winget_verified'; path = $hits[0]; count = 1 }
            }
        }
    }
    if ($AllowNonWinGetPath) {
        $cmd = Get-Command $ToolName -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($cmd -and $cmd.Source -and ($cmd.Source -like '*.exe')) {
            if ($cmd.Source.TrimEnd('\').ToLower() -notlike ($ToolsDir.TrimEnd('\').ToLower() + '\*')) {
                return @{ status = 'path_opt_in'; path = [string]$cmd.Source; count = 1 }
            }
        }
    }
    return @{ status = 'missing'; path = ''; count = 0 }
}

function Ensure-BackupDir {
    if (-not (Test-Path -LiteralPath $BackupDir -PathType Container)) {
        New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
    }
}

function Backup-FileIfPresent {
    param([string]$PathToBackup)
    if (Test-Path -LiteralPath $PathToBackup -PathType Leaf) {
        Ensure-BackupDir
        $leaf = Split-Path -Leaf $PathToBackup
        $bak = Join-Path $BackupDir ("{0}.{1}.bak" -f $leaf, $timestamp)
        Copy-Item -LiteralPath $PathToBackup -Destination $bak -Force
        return $bak
    }
    return ''
}

function Save-PreMutationAcl {
    param(
        [string]$TargetDir,
        [string]$AclBackupName
    )
    if (-not (Test-Path -LiteralPath $TargetDir -PathType Container)) {
        return ''
    }
    Assert-NotReparsePoint -DirPath $TargetDir
    Ensure-BackupDir
    $aclBak = Join-Path $BackupDir ("{0}.{1}.pre-mutation.acl" -f $AclBackupName, $timestamp)
    Invoke-CheckedIcacls -IcaclsArgs @($TargetDir, '/save', $aclBak, '/T', '/C', '/Q')
    Write-Output ("acl_backup={0}" -f (Redact-Text $aclBak))
    Write-Output ("rollback_acl_cmd=icacls.exe '{0}' /restore '{1}'" -f (Redact-Text (Split-Path -Parent $TargetDir)), (Redact-Text $aclBak))
    return $aclBak
}

function Apply-HardenedAcl {
    param(
        [string]$TargetDir,
        [string[]]$ManagedFiles
    )
    Assert-NotReparsePoint -DirPath $TargetDir

    # Break inheritance, remove common non-admin explicit Allow ACEs, and apply hardened C:\Program Files\ template
    Invoke-CheckedIcacls -IcaclsArgs @($TargetDir, '/inheritance:r', '/Q')
    foreach ($rmSid in @('*S-1-5-11', '*S-1-1-0', '*S-1-5-32-545')) {
        Invoke-CheckedIcacls -IcaclsArgs @($TargetDir, '/remove:g', $rmSid, '/Q')
    }
    Invoke-CheckedIcacls -IcaclsArgs @(
        $TargetDir,
        '/grant:r', '*S-1-5-18:(OI)(CI)F', '*S-1-5-32-544:(OI)(CI)F',
        '*S-1-5-32-545:(OI)(CI)RX', '*S-1-15-2-1:(OI)(CI)RX', '*S-1-15-2-2:(OI)(CI)RX', '/Q'
    )
    $global:LASTEXITCODE = 0
    $null = & net.exe localgroup CodexSandboxUsers 2>$null
    if ($LASTEXITCODE -eq 0) {
        Invoke-CheckedIcacls -IcaclsArgs @($TargetDir, '/grant:r', 'CodexSandboxUsers:(OI)(CI)RX', '/Q')
        Write-Output 'acl_codex_sandbox_users=granted_rx_hardened'
    } else {
        Write-Output 'acl_codex_sandbox_users=group_not_present'
    }
    # Reset ACL inheritance ONLY on files managed by this script
    foreach ($mf in $ManagedFiles) {
        if ($mf -and (Test-Path -LiteralPath $mf -PathType Leaf)) {
            Invoke-CheckedIcacls -IcaclsArgs @($mf, '/reset', '/Q')
        }
    }
    # Post-apply read-back verification: assert zero non-admin write ACEs remain on target dir
    $global:LASTEXITCODE = 0
    $postAcl = (& icacls.exe $TargetDir 2>$null) -join "`n"
    if ($LASTEXITCODE -ne 0 -or (Test-AclHasNonAdminWrite -AclText $postAcl)) {
        throw "Post-apply ACL verification failed on $(Redact-Text $TargetDir): unexpected non-admin write ACE remains"
    }
    Write-Output 'acl_post_verify=passed_zero_non_admin_write'
}

function Initialize-RollbackScript {
    param([string]$ActionName)
    Ensure-BackupDir
    $rbPath = Join-Path $BackupDir ("rollback-{0}-{1}.ps1" -f $ActionName, $timestamp)
    $header = @(
        "# Auto-generated local rollback script for $ActionName ($timestamp)",
        '$ErrorActionPreference = ''Stop'''
    )
    [System.IO.File]::WriteAllText($rbPath, ($header -join "`n") + "`n", (New-Object System.Text.UTF8Encoding($false)))
    Write-Output ("rollback_script={0}" -f (Redact-Text $rbPath))
    return $rbPath
}

function Add-RollbackLine {
    param([string]$RollbackPath, [string]$Line)
    if ($RollbackPath -and $Line) {
        [System.IO.File]::AppendAllText($RollbackPath, $Line + "`n", (New-Object System.Text.UTF8Encoding($false)))
    }
}

function Write-RollbackScript {
    param(
        [string]$ActionName,
        [string[]]$Lines
    )
    $rbPath = Initialize-RollbackScript -ActionName $ActionName
    foreach ($ln in $Lines) {
        Add-RollbackLine -RollbackPath $rbPath -Line $ln
    }
    return $rbPath
}

$needsAdmin = $false
if ($Action -in @('MachineToolMirror', 'SyncToolMirror')) {
    if (-not (Test-IsUnderUserProfile $ToolsDir) -or $AddToolsDirToMachinePath) { $needsAdmin = $true }
}
if ($Action -eq 'RipgrepConfig') {
    if (-not (Test-IsUnderUserProfile $RipgrepConfigPath) -or $SetMachineRipgrepConfigPath) { $needsAdmin = $true }
}

Write-Output ("mode={0}" -f $(if ($Approve) { 'apply' } else { 'dry_run' }))
Write-Output ("action={0}" -f $Action)
Write-Output ("requires_admin={0}" -f ([string]$needsAdmin).ToLower())
Write-Output ("backup_dir={0}" -f (Redact-Text $BackupDir))

if ($Approve -and $needsAdmin -and -not (Test-IsAdmin)) {
    Write-Output 'error=admin_elevation_required'
    Write-Output 'hint=Re-run from an elevated PowerShell prompt after reviewing the dry-run plan.'
    exit 5
}

switch ($Action) {
    'WorkBuddySkillOverrides' {
        $target = Join-Path $env:USERPROFILE '.workbuddy\settings.json'
        Write-Output ("target={0}" -f (Redact-Text $target))
        if (-not (Test-Path -LiteralPath $target -PathType Leaf)) {
            Write-Output 'status=target_not_found'
            exit 1
        }
        $plannedBak = Join-Path $BackupDir ("settings.json.{0}.bak" -f $timestamp)
        Write-Output ("planned_backup={0}" -f (Redact-Text $plannedBak))
        Write-Output ("keys_to_remove={0}" -f ($RemoveWorkBuddySkillOverrides -join ','))
        if (-not $Approve) {
            Write-Output 'dry_run_complete=true'
            exit 0
        }
        $bak = Backup-FileIfPresent -PathToBackup $target
        $raw = Get-Content -LiteralPath $target -Raw -Encoding UTF8
        $obj = $raw | ConvertFrom-Json
        $removed = @()
        if ($null -ne $obj.skillOverrides) {
            foreach ($k in $RemoveWorkBuddySkillOverrides) {
                if ($obj.skillOverrides.PSObject.Properties.Name -contains $k) {
                    $obj.skillOverrides.PSObject.Properties.Remove($k)
                    $removed += $k
                }
            }
        }
        $jsonOut = $obj | ConvertTo-Json -Depth 32
        [System.IO.File]::WriteAllText($target, $jsonOut + "`n", (New-Object System.Text.UTF8Encoding($false)))
        $null = Write-RollbackScript -ActionName $Action -Lines @(
            ("Copy-Item -LiteralPath '{0}' -Destination '{1}' -Force" -f $bak, $target)
        )
        Write-Output ("backup_created={0}" -f (Redact-Text $bak))
        Write-Output ("removed_keys={0}" -f $(if ($removed.Count -gt 0) { $removed -join ',' } else { 'NONE' }))
        Write-Output 'status=applied'
    }

    'MachineToolMirror' {
        Write-Output ("target_dir={0}" -f (Redact-Text $ToolsDir))
        $plan = @()
        $hasAmbiguous = $false
        $hasUnknownTool = $false
        foreach ($t in $Tools) {
            $res = Find-TrustedToolSource -ToolName $t
            $dst = Join-Path $ToolsDir ($t + '.exe')
            Write-Output ("plan_tool_{0}_status={1}" -f $t, $res.status)
            Write-Output ("plan_tool_{0}_src={1}" -f $t, $(if ($res.path) { Redact-Text $res.path } else { 'MISSING' }))
            Write-Output ("plan_tool_{0}_dst={1}" -f $t, (Redact-Text $dst))
            if ($res.status -eq 'ambiguous') { $hasAmbiguous = $true }
            elseif ($res.status -eq 'unknown_tool_requires_opt_in') { $hasUnknownTool = $true }
            elseif ($res.path) { $plan += ,@($t, $res.path, $dst) }
        }
        Write-Output 'plan_acl=SYSTEM/Admins:F; Users/CodexSandboxUsers/AppContainer:RX (inheritance broken + post-verified)'
        Write-Output ("plan_add_machine_path={0}" -f ([string][bool]$AddToolsDirToMachinePath).ToLower())
        Write-Output 'note=WinGet original packages are preserved; pass -AllowNonWinGetPath only if explicitly trusting PATH.'
        if ($hasAmbiguous) {
            Write-Output 'error=ambiguous_winget_source'
            exit 2
        }
        if ($hasUnknownTool) {
            Write-Output 'error=unknown_tool_requires_allow_non_winget_path'
            exit 2
        }
        if (-not $Approve) {
            Write-Output 'dry_run_complete=true'
            exit 0
        }
        if ($plan.Count -eq 0) {
            Write-Output 'status=no_trusted_sources'
            exit 2
        }
        $dirExisted = Test-Path -LiteralPath $ToolsDir -PathType Container
        $rbPath = Initialize-RollbackScript -ActionName $Action
        # Capture pre-mutation ACL snapshot BEFORE creating/copying any files and record rollback immediately
        $aclBak = ''
        if ($dirExisted) {
            $aclBak = Save-PreMutationAcl -TargetDir $ToolsDir -AclBackupName 'tools-dir'
            if ($aclBak) {
                Add-RollbackLine -RollbackPath $rbPath -Line ("& icacls.exe '{0}' /restore '{1}'" -f (Split-Path -Parent $ToolsDir), $aclBak)
            }
        } else {
            New-Item -ItemType Directory -Path $ToolsDir -Force | Out-Null
            Add-RollbackLine -RollbackPath $rbPath -Line ("# Directory '{0}' did not exist before remediation (created by script)" -f $ToolsDir)
        }
        Assert-NotReparsePoint -DirPath $ToolsDir
        Ensure-BackupDir
        $managedFiles = @()
        foreach ($row in $plan) {
            $tName = $row[0]; $src = $row[1]; $dst = $row[2]
            $existedBefore = Test-Path -LiteralPath $dst -PathType Leaf
            $bak = Backup-FileIfPresent -PathToBackup $dst
            if ($bak) {
                Write-Output ("backup_{0}={1}" -f $tName, (Redact-Text $bak))
                Add-RollbackLine -RollbackPath $rbPath -Line ("Copy-Item -LiteralPath '{0}' -Destination '{1}' -Force" -f $bak, $dst)
            } elseif (-not $existedBefore) {
                Add-RollbackLine -RollbackPath $rbPath -Line ("Remove-Item -LiteralPath '{0}' -ErrorAction SilentlyContinue" -f $dst)
            }
            Copy-Item -LiteralPath $src -Destination $dst -Force
            $managedFiles += $dst
            Write-Output ("mirrored_{0}=ok" -f $tName)
        }
        Apply-HardenedAcl -TargetDir $ToolsDir -ManagedFiles $managedFiles
        if ($AddToolsDirToMachinePath) {
            $mPath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
            $bakPathFile = Join-Path $BackupDir ("machine-path.{0}.txt" -f $timestamp)
            Ensure-BackupDir
            [System.IO.File]::WriteAllText($bakPathFile, $mPath, (New-Object System.Text.UTF8Encoding($false)))
            $entries = @($mPath -split ';' | Where-Object { $_ })
            $exists = $false
            foreach ($e in $entries) {
                if ($e.Trim().Trim('"').TrimEnd('\').ToLower() -eq $ToolsDir.TrimEnd('\').ToLower()) { $exists = $true; break }
            }
            if (-not $exists) {
                Add-RollbackLine -RollbackPath $rbPath -Line ("`$origPath = Get-Content -LiteralPath '{0}' -Raw; [Environment]::SetEnvironmentVariable('Path', `$origPath, 'Machine')" -f $bakPathFile)
                $newPath = ($ToolsDir + ';' + $mPath)
                [Environment]::SetEnvironmentVariable('Path', $newPath, 'Machine')
                Write-Output ("machine_path_backup={0}" -f (Redact-Text $bakPathFile))
                Write-Output 'machine_path_updated=true'
            } else {
                Write-Output 'machine_path_updated=already_present'
            }
        }
        Write-Output 'status=applied'
    }

    'RipgrepConfig' {
        $userRg = Join-Path $env:USERPROFILE '.ripgreprc'
        Write-Output ("target={0}" -f (Redact-Text $RipgrepConfigPath))
        Write-Output ("source_user_ripgreprc_exists={0}" -f ([string](Test-Path -LiteralPath $userRg -PathType Leaf)).ToLower())
        Write-Output ("plan_set_machine_env={0}" -f ([string][bool]$SetMachineRipgrepConfigPath).ToLower())
        Write-Output ("plan_set_user_env={0}" -f ([string][bool]$SetUserRipgrepConfigPath).ToLower())
        if (-not $Approve) {
            Write-Output 'dry_run_complete=true'
            exit 0
        }
        $parent = Split-Path -Parent $RipgrepConfigPath
        $parentExisted = Test-Path -LiteralPath $parent -PathType Container
        $rbPath = Initialize-RollbackScript -ActionName $Action
        # Capture pre-mutation ACL snapshot BEFORE writing config file and record rollback immediately
        $aclBak = ''
        if ($parentExisted) {
            $aclBak = Save-PreMutationAcl -TargetDir $parent -AclBackupName 'ripgrep-dir'
            if ($aclBak) {
                Add-RollbackLine -RollbackPath $rbPath -Line ("& icacls.exe '{0}' /restore '{1}'" -f (Split-Path -Parent $parent), $aclBak)
            }
        } else {
            New-Item -ItemType Directory -Path $parent -Force | Out-Null
            Add-RollbackLine -RollbackPath $rbPath -Line ("# Directory '{0}' did not exist before remediation" -f $parent)
        }
        Assert-NotReparsePoint -DirPath $parent
        $existedBefore = Test-Path -LiteralPath $RipgrepConfigPath -PathType Leaf
        $bak = Backup-FileIfPresent -PathToBackup $RipgrepConfigPath
        if ($bak) {
            Write-Output ("backup_ripgreprc={0}" -f (Redact-Text $bak))
            Add-RollbackLine -RollbackPath $rbPath -Line ("Copy-Item -LiteralPath '{0}' -Destination '{1}' -Force" -f $bak, $RipgrepConfigPath)
        } elseif (-not $existedBefore) {
            Add-RollbackLine -RollbackPath $rbPath -Line ("Remove-Item -LiteralPath '{0}' -ErrorAction SilentlyContinue" -f $RipgrepConfigPath)
        }
        if (Test-Path -LiteralPath $userRg -PathType Leaf) {
            Copy-Item -LiteralPath $userRg -Destination $RipgrepConfigPath -Force
        } else {
            $defaultCfg = "--max-columns=150`n--max-columns-preview`n--smart-case`n"
            [System.IO.File]::WriteAllText($RipgrepConfigPath, $defaultCfg, (New-Object System.Text.UTF8Encoding($false)))
        }
        Apply-HardenedAcl -TargetDir $parent -ManagedFiles @($RipgrepConfigPath)
        if ($SetMachineRipgrepConfigPath) {
            $prevM = [Environment]::GetEnvironmentVariable('RIPGREP_CONFIG_PATH', 'Machine')
            Ensure-BackupDir
            $mBak = Join-Path $BackupDir ("RIPGREP_CONFIG_PATH.machine.{0}.txt" -f $timestamp)
            [System.IO.File]::WriteAllText($mBak, [string]$prevM, (New-Object System.Text.UTF8Encoding($false)))
            Add-RollbackLine -RollbackPath $rbPath -Line ("`$v = Get-Content -LiteralPath '{0}' -Raw; [Environment]::SetEnvironmentVariable('RIPGREP_CONFIG_PATH', `$(if (`$v) {{ `$v }} else {{ `$null }}), 'Machine')" -f $mBak)
            [Environment]::SetEnvironmentVariable('RIPGREP_CONFIG_PATH', $RipgrepConfigPath, 'Machine')
            Write-Output ("backup_machine_env={0}" -f (Redact-Text $mBak))
        }
        if ($SetUserRipgrepConfigPath) {
            $prevU = [Environment]::GetEnvironmentVariable('RIPGREP_CONFIG_PATH', 'User')
            Ensure-BackupDir
            $uBak = Join-Path $BackupDir ("RIPGREP_CONFIG_PATH.user.{0}.txt" -f $timestamp)
            [System.IO.File]::WriteAllText($uBak, [string]$prevU, (New-Object System.Text.UTF8Encoding($false)))
            Add-RollbackLine -RollbackPath $rbPath -Line ("`$v = Get-Content -LiteralPath '{0}' -Raw; [Environment]::SetEnvironmentVariable('RIPGREP_CONFIG_PATH', `$(if (`$v) {{ `$v }} else {{ `$null }}), 'User')" -f $uBak)
            [Environment]::SetEnvironmentVariable('RIPGREP_CONFIG_PATH', $RipgrepConfigPath, 'User')
            Write-Output ("backup_user_env={0}" -f (Redact-Text $uBak))
        }
        Write-Output 'status=applied'
    }

    'SyncToolMirror' {
        Write-Output ("target_dir={0}" -f (Redact-Text $ToolsDir))
        if (-not (Test-Path -LiteralPath $ToolsDir -PathType Container)) {
            Write-Output 'status=tools_dir_missing'
            exit 1
        }
        Assert-NotReparsePoint -DirPath $ToolsDir
        $drifted = @()
        $checkedCount = 0
        $skippedCount = 0
        foreach ($t in $Tools) {
            $dst = Join-Path $ToolsDir ($t + '.exe')
            $res = Find-TrustedToolSource -ToolName $t
            if ($res.status -eq 'ambiguous') {
                Write-Output ("sync_{0}=ambiguous_source" -f $t)
                exit 2
            }
            if ($res.status -eq 'unknown_tool_requires_opt_in') {
                Write-Output ("sync_{0}=unknown_tool_requires_opt_in" -f $t)
                exit 2
            }
            if (-not $res.path -or -not (Test-Path -LiteralPath $dst -PathType Leaf)) {
                Write-Output ("sync_{0}=skipped" -f $t)
                $skippedCount++
                continue
            }
            $checkedCount++
            $hSrc = (Get-FileHash -LiteralPath $res.path -Algorithm SHA256).Hash
            $hDst = (Get-FileHash -LiteralPath $dst -Algorithm SHA256).Hash
            if ($hSrc -ne $hDst) {
                Write-Output ("sync_{0}=drifted" -f $t)
                $drifted += ,@($t, $res.path, $dst)
            } else {
                Write-Output ("sync_{0}=up_to_date" -f $t)
            }
        }
        Write-Output ("checked_count={0}" -f $checkedCount)
        Write-Output ("skipped_count={0}" -f $skippedCount)
        if (-not $Approve) {
            Write-Output ("drifted_count={0}" -f $drifted.Count)
            Write-Output 'dry_run_complete=true'
            exit 0
        }
        if ($checkedCount -eq 0) {
            Write-Output 'status=all_skipped_nothing_verified'
            exit 2
        }
        if ($drifted.Count -eq 0) {
            Write-Output ("status={0}" -f $(if ($skippedCount -gt 0) { 'already_synced_partial' } else { 'already_synced' }))
            exit 0
        }
        $rbPath = Initialize-RollbackScript -ActionName $Action
        # Capture pre-mutation ACL snapshot BEFORE syncing any drifted binary
        $aclBak = Save-PreMutationAcl -TargetDir $ToolsDir -AclBackupName 'tools-dir-sync'
        if ($aclBak) {
            Add-RollbackLine -RollbackPath $rbPath -Line ("& icacls.exe '{0}' /restore '{1}'" -f (Split-Path -Parent $ToolsDir), $aclBak)
        }
        foreach ($row in $drifted) {
            $tName = $row[0]; $src = $row[1]; $dst = $row[2]
            $bak = Backup-FileIfPresent -PathToBackup $dst
            Add-RollbackLine -RollbackPath $rbPath -Line ("Copy-Item -LiteralPath '{0}' -Destination '{1}' -Force" -f $bak, $dst)
            Copy-Item -LiteralPath $src -Destination $dst -Force
            Invoke-CheckedIcacls -IcaclsArgs @($dst, '/reset', '/Q')
            Write-Output ("backup_{0}={1}" -f $tName, (Redact-Text $bak))
            Write-Output ("synced_{0}=ok" -f $tName)
        }
        Write-Output 'status=applied'
    }
}
exit 0
