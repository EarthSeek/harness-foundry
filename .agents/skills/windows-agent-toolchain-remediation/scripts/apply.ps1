# Controlled, reversible remediation helper for Windows multi-Harness AI coding agents.
# STRICT DRY-RUN unless -Approve is explicitly passed.
# Backs up every modified target before writing and prints exact rollback commands.
# Never deletes WinGet original installs, Defender, OS sandboxes, PowerShell 5.1, or DSH hooks.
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
        'windows-wsl-dual-track-routing'
    ),
    [switch]$AddToolsDirToMachinePath,
    [switch]$SetUserRipgrepConfigPath,
    [switch]$Approve
)

$ErrorActionPreference = 'Stop'

if (-not $BackupDir) {
    $BackupDir = Join-Path $env:TEMP 'windows-agent-remediation-backups'
}
$timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'

function Test-IsAdmin {
    try {
        $id = [Security.Principal.WindowsIdentity]::GetCurrent()
        $pr = New-Object Security.Principal.WindowsPrincipal($id)
        return $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    } catch {
        return $false
    }
}

function Find-ToolSource {
    param([string]$ToolName)
    $exe = $ToolName + '.exe'
    if ($env:LOCALAPPDATA) {
        $wgRoot = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'
        if (Test-Path -LiteralPath $wgRoot -ErrorAction SilentlyContinue) {
            $hit = Get-ChildItem -LiteralPath $wgRoot -Filter $exe -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($hit) { return [string]$hit.FullName }
        }
    }
    $cmd = Get-Command $ToolName -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd -and $cmd.Source -and ($cmd.Source -like '*.exe')) {
        if ($cmd.Source.TrimEnd('\').ToLower() -notlike ($ToolsDir.TrimEnd('\').ToLower() + '\*')) {
            return [string]$cmd.Source
        }
    }
    return ''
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

$needsAdmin = $false
if ($Action -in @('MachineToolMirror', 'SyncToolMirror')) {
    if ($ToolsDir -like 'C:\*' -or $AddToolsDirToMachinePath) { $needsAdmin = $true }
}
if ($Action -eq 'RipgrepConfig' -and $RipgrepConfigPath -like 'C:\ProgramData\*') {
    $needsAdmin = $true
}

Write-Output ("mode={0}" -f $(if ($Approve) { 'apply' } else { 'dry_run' }))
Write-Output ("action={0}" -f $Action)
Write-Output ("requires_admin={0}" -f ([string]$needsAdmin).ToLower())
Write-Output ("backup_dir={0}" -f $BackupDir)

if ($Approve -and $needsAdmin -and -not (Test-IsAdmin)) {
    Write-Output 'error=admin_elevation_required'
    Write-Output 'hint=Re-run from an elevated PowerShell prompt after reviewing the dry-run plan.'
    exit 5
}

switch ($Action) {
    'WorkBuddySkillOverrides' {
        $target = Join-Path $env:USERPROFILE '.workbuddy\settings.json'
        Write-Output ("target={0}" -f $target)
        if (-not (Test-Path -LiteralPath $target -PathType Leaf)) {
            Write-Output 'status=target_not_found'
            exit 1
        }
        $plannedBak = Join-Path $BackupDir ("settings.json.{0}.bak" -f $timestamp)
        Write-Output ("planned_backup={0}" -f $plannedBak)
        Write-Output ("keys_to_remove={0}" -f ($RemoveWorkBuddySkillOverrides -join ','))
        Write-Output ("rollback_cmd=Copy-Item -LiteralPath '{0}' -Destination '{1}' -Force" -f $plannedBak, $target)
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
        Write-Output ("backup_created={0}" -f $bak)
        Write-Output ("removed_keys={0}" -f $(if ($removed.Count -gt 0) { $removed -join ',' } else { 'NONE' }))
        Write-Output 'status=applied'
    }

    'MachineToolMirror' {
        Write-Output ("target_dir={0}" -f $ToolsDir)
        $plan = @()
        foreach ($t in $Tools) {
            $src = Find-ToolSource -ToolName $t
            $dst = Join-Path $ToolsDir ($t + '.exe')
            Write-Output ("plan_tool_{0}_src={1}" -f $t, $(if ($src) { $src } else { 'MISSING' }))
            Write-Output ("plan_tool_{0}_dst={1}" -f $t, $dst)
            if ($src) { $plan += ,@($t, $src, $dst) }
        }
        Write-Output 'plan_acl=BUILTIN\Users:(OI)(CI)RX; CodexSandboxUsers:(OI)(CI)RX (if group exists)'
        Write-Output ("plan_add_machine_path={0}" -f ([string][bool]$AddToolsDirToMachinePath).ToLower())
        Write-Output 'note=WinGet original packages are preserved (read-only copy).'
        if (-not $Approve) {
            Write-Output 'dry_run_complete=true'
            exit 0
        }
        if (-not (Test-Path -LiteralPath $ToolsDir -PathType Container)) {
            New-Item -ItemType Directory -Path $ToolsDir -Force | Out-Null
        }
        foreach ($row in $plan) {
            $tName = $row[0]; $src = $row[1]; $dst = $row[2]
            $bak = Backup-FileIfPresent -PathToBackup $dst
            if ($bak) { Write-Output ("backup_{0}={1}" -f $tName, $bak) }
            Copy-Item -LiteralPath $src -Destination $dst -Force
            Write-Output ("mirrored_{0}=ok" -f $tName)
        }
        & icacls.exe $ToolsDir /save (Join-Path $BackupDir ("tools-dir.{0}.acl" -f $timestamp)) /T /C /Q | Out-Null
        # Break inheritance & apply hardened C:\Program Files\ ACE template (ZERO Authenticated Users write!)
        & icacls.exe $ToolsDir /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-32-545:(OI)(CI)RX' '*S-1-15-2-1:(OI)(CI)RX' '*S-1-15-2-2:(OI)(CI)RX' /Q | Out-Null
        $codexGrp = & net.exe localgroup CodexSandboxUsers 2>$null
        if ($LASTEXITCODE -eq 0) {
            & icacls.exe $ToolsDir /grant 'CodexSandboxUsers:(OI)(CI)RX' /Q | Out-Null
            Write-Output 'acl_codex_sandbox_users=granted_rx_hardened'
        } else {
            Write-Output 'acl_codex_sandbox_users=group_not_present'
        }
        foreach ($ch in (Get-ChildItem -LiteralPath $ToolsDir -Force -ErrorAction SilentlyContinue)) {
            & icacls.exe $ch.FullName /reset /T /C /Q | Out-Null
        }
        if ($AddToolsDirToMachinePath) {
            $mPath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
            $bakPathFile = Join-Path $BackupDir ("machine-path.{0}.txt" -f $timestamp)
            Ensure-BackupDir
            [System.IO.File]::WriteAllText($bakPathFile, $mPath, (New-Object System.Text.UTF8Encoding($false)))
            $entries = @($mPath -split ';' | Where-Object { $_ })
            $exists = $false
            foreach ($e in $entries) {
                if ($e.Trim().TrimEnd('\').ToLower() -eq $ToolsDir.TrimEnd('\').ToLower()) { $exists = $true; break }
            }
            if (-not $exists) {
                $newPath = ($ToolsDir + ';' + $mPath)
                [Environment]::SetEnvironmentVariable('Path', $newPath, 'Machine')
                Write-Output ("machine_path_backup={0}" -f $bakPathFile)
                Write-Output 'machine_path_updated=true'
            } else {
                Write-Output 'machine_path_updated=already_present'
            }
        }
        Write-Output 'status=applied'
    }

    'RipgrepConfig' {
        $userRg = Join-Path $env:USERPROFILE '.ripgreprc'
        Write-Output ("target={0}" -f $RipgrepConfigPath)
        Write-Output ("source_user_ripgreprc_exists={0}" -f ([string](Test-Path -LiteralPath $userRg -PathType Leaf)).ToLower())
        Write-Output ("plan_set_user_env={0}" -f ([string][bool]$SetUserRipgrepConfigPath).ToLower())
        if (-not $Approve) {
            Write-Output 'dry_run_complete=true'
            exit 0
        }
        $parent = Split-Path -Parent $RipgrepConfigPath
        if (-not (Test-Path -LiteralPath $parent -PathType Container)) {
            New-Item -ItemType Directory -Path $parent -Force | Out-Null
        }
        $bak = Backup-FileIfPresent -PathToBackup $RipgrepConfigPath
        if ($bak) { Write-Output ("backup_ripgreprc={0}" -f $bak) }
        if (Test-Path -LiteralPath $userRg -PathType Leaf) {
            Copy-Item -LiteralPath $userRg -Destination $RipgrepConfigPath -Force
        } else {
            $defaultCfg = "--max-columns=150`n--max-columns-preview`n--smart-case`n"
            [System.IO.File]::WriteAllText($RipgrepConfigPath, $defaultCfg, (New-Object System.Text.UTF8Encoding($false)))
        }
        Ensure-BackupDir
        & icacls.exe $parent /save (Join-Path $BackupDir ("ripgrep-dir.{0}.acl" -f $timestamp)) /T /C /Q | Out-Null
        & icacls.exe $parent /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-32-545:(OI)(CI)RX' '*S-1-15-2-1:(OI)(CI)RX' '*S-1-15-2-2:(OI)(CI)RX' /Q | Out-Null
        $null = & net.exe localgroup CodexSandboxUsers 2>$null
        if ($LASTEXITCODE -eq 0) {
            & icacls.exe $parent /grant 'CodexSandboxUsers:(OI)(CI)RX' /Q | Out-Null
        }
        foreach ($ch in (Get-ChildItem -LiteralPath $parent -Force -ErrorAction SilentlyContinue)) {
            & icacls.exe $ch.FullName /reset /T /C /Q | Out-Null
        }
        if ($SetUserRipgrepConfigPath) {
            $prevEnv = [Environment]::GetEnvironmentVariable('RIPGREP_CONFIG_PATH', 'User')
            Ensure-BackupDir
            $envBak = Join-Path $BackupDir ("RIPGREP_CONFIG_PATH.{0}.txt" -f $timestamp)
            [System.IO.File]::WriteAllText($envBak, [string]$prevEnv, (New-Object System.Text.UTF8Encoding($false)))
            [Environment]::SetEnvironmentVariable('RIPGREP_CONFIG_PATH', $RipgrepConfigPath, 'User')
            Write-Output ("backup_env={0}" -f $envBak)
            Write-Output ("rollback_env=[Environment]::SetEnvironmentVariable('RIPGREP_CONFIG_PATH', '{0}', 'User')" -f $prevEnv)
        }
        Write-Output 'status=applied'
    }

    'SyncToolMirror' {
        Write-Output ("target_dir={0}" -f $ToolsDir)
        if (-not (Test-Path -LiteralPath $ToolsDir -PathType Container)) {
            Write-Output 'status=tools_dir_missing'
            exit 1
        }
        $drifted = @()
        foreach ($t in $Tools) {
            $dst = Join-Path $ToolsDir ($t + '.exe')
            $src = Find-ToolSource -ToolName $t
            if (-not $src -or -not (Test-Path -LiteralPath $dst -PathType Leaf)) {
                Write-Output ("sync_{0}=skipped" -f $t)
                continue
            }
            $hSrc = (Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash
            $hDst = (Get-FileHash -LiteralPath $dst -Algorithm SHA256).Hash
            if ($hSrc -ne $hDst) {
                Write-Output ("sync_{0}=drifted" -f $t)
                $drifted += ,@($t, $src, $dst)
            } else {
                Write-Output ("sync_{0}=up_to_date" -f $t)
            }
        }
        if (-not $Approve) {
            Write-Output ("drifted_count={0}" -f $drifted.Count)
            Write-Output 'dry_run_complete=true'
            exit 0
        }
        foreach ($row in $drifted) {
            $tName = $row[0]; $src = $row[1]; $dst = $row[2]
            $bak = Backup-FileIfPresent -PathToBackup $dst
            Copy-Item -LiteralPath $src -Destination $dst -Force
            Write-Output ("backup_{0}={1}" -f $tName, $bak)
            Write-Output ("synced_{0}=ok" -f $tName)
        }
        Write-Output 'status=applied'
    }
}
exit 0
