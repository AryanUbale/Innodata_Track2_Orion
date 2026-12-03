[CmdletBinding()]
param(
    [int]$Port = 3000,
    [string]$TunnelToken = $env:SITEGUARD_TUNNEL_TOKEN,
    [string]$PublicUrl = $env:SITEGUARD_PUBLIC_URL,
    [switch]$Supervise,
    [switch]$InstallTask,
    [switch]$UninstallTask,
    [string]$TaskName = "SiteGuardPublicDemo"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$DataDir = Join-Path $RepoRoot "data"
$LogDir = Join-Path $DataDir "logs"
$ToolsDir = Join-Path $RepoRoot "tools"
$Cloudflared = Join-Path $ToolsDir "cloudflared.exe"
$CloudflaredLog = Join-Path $LogDir "cloudflared.log"
$SupervisorLog = Join-Path $LogDir "public-demo.log"
$UrlFile = Join-Path $DataDir "public-url.txt"
$PidFile = Join-Path $DataDir "public-demo.pid"
$HealthUrl = "http://127.0.0.1:$Port/api/health"

New-Item -ItemType Directory -Force -Path $DataDir, $LogDir, $ToolsDir | Out-Null

function Write-Log {
    param([string]$Message)
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $Message"
    Write-Host $line
    Add-Content -Path $SupervisorLog -Value $line -Encoding utf8
}

function Get-Cloudflared {
    if (Test-Path $Cloudflared) { return }
    $cached = Join-Path $env:TEMP "cloudflared.exe"
    if (Test-Path $cached) {
        Copy-Item $cached $Cloudflared
        return
    }
    Write-Log "Downloading cloudflared..."
    Invoke-WebRequest -UseBasicParsing `
        "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" `
        -OutFile $Cloudflared
}

function Ensure-Docker {
    $previous = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        docker info *> $null
        if ($LASTEXITCODE -eq 0) { return }
    } finally {
        $ErrorActionPreference = $previous
    }

    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\DockerDesktop\Docker Desktop.exe"),
        (Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe")
    )
    $desktop = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($desktop) {
        Write-Log "Starting Docker Desktop..."
        Start-Process -FilePath $desktop | Out-Null
    }

    for ($i = 0; $i -lt 90; $i++) {
        try {
            $previous = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            docker info *> $null
            if ($LASTEXITCODE -eq 0) { return }
        } finally {
            $ErrorActionPreference = $previous
        }
        Start-Sleep -Seconds 2
    }
    throw "Docker is not available. Start Docker Desktop and retry."
}

function Wait-ForStack {
    Write-Log "Ensuring Docker Compose stack is running..."
    Push-Location $RepoRoot
    $previous = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        docker compose up -d 2>&1 | Out-Null
    } finally {
        $ErrorActionPreference = $previous
        Pop-Location
    }
    for ($i = 0; $i -lt 60; $i++) {
        try {
            $response = Invoke-WebRequest -UseBasicParsing $HealthUrl -TimeoutSec 5
            if ($response.StatusCode -eq 200) {
                Write-Log "Stack is healthy on port $Port."
                return
            }
        } catch { }
        Start-Sleep -Seconds 2
    }
    throw "Docker stack did not become healthy at $HealthUrl"
}

function Get-PublicUrlFromLog {
    for ($i = 0; $i -lt 60; $i++) {
        if (Test-Path $CloudflaredLog) {
            $match = Select-String -Path $CloudflaredLog -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" -AllMatches |
                ForEach-Object { $_.Matches.Value } | Select-Object -Last 1
            if ($match) { return $match }
        }
        Start-Sleep -Seconds 1
    }
    return $null
}

function Start-TunnelProcess {
    Remove-Item $CloudflaredLog -Force -ErrorAction SilentlyContinue
    if ($TunnelToken) {
        Write-Log "Starting named Cloudflare tunnel..."
        return Start-Process -FilePath $Cloudflared `
            -ArgumentList @("tunnel", "--no-autoupdate", "run", "--token", $TunnelToken) `
            -RedirectStandardError $CloudflaredLog `
            -RedirectStandardOutput (Join-Path $LogDir "cloudflared.out") `
            -PassThru -WindowStyle Hidden
    }
    Write-Log "Starting Cloudflare quick tunnel..."
    return Start-Process -FilePath $Cloudflared `
        -ArgumentList @("tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:$Port") `
        -RedirectStandardError $CloudflaredLog `
        -RedirectStandardOutput (Join-Path $LogDir "cloudflared.out") `
        -PassThru -WindowStyle Hidden
}

function Save-PublicUrl {
    param([string]$Url)
    if ($Url) {
        Set-Content -Path $UrlFile -Value $Url -NoNewline -Encoding ascii
        Write-Log "Public URL: $Url"
    }
}

function Test-SupervisorAlive {
    param([int]$ProcessId)
    return [bool](Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)
}

function Get-HealthTarget {
    if ($PublicUrl) { return "$($PublicUrl.TrimEnd('/'))/api/health" }
    return $HealthUrl
}

function Invoke-Supervisor {
    if (Test-Path $PidFile) {
        $existing = Get-Content $PidFile -ErrorAction SilentlyContinue
        if ($existing -and (Test-SupervisorAlive -ProcessId ([int]$existing))) {
            $url = if (Test-Path $UrlFile) { Get-Content $UrlFile -Raw } else { "(starting)" }
            Write-Log "Supervisor already running (PID $existing). URL: $url"
            return
        }
    }

    Set-Content -Path $PidFile -Value $PID -NoNewline -Encoding ascii
    Write-Log "Supervisor started (PID $PID)."
    $tunnel = $null
    $url = $null
    $failures = 0

    try {
        while ($true) {
            if (-not $tunnel -or $tunnel.HasExited) {
                if ($tunnel) {
                    Write-Log "cloudflared exited (code $($tunnel.ExitCode)); restarting in 5 seconds."
                    Start-Sleep -Seconds 5
                }
                $tunnel = Start-TunnelProcess
                if ($TunnelToken) {
                    $url = $PublicUrl
                    if ($url) {
                        Save-PublicUrl $url
                    } else {
                        Remove-Item $UrlFile -Force -ErrorAction SilentlyContinue
                        Write-Log "Named tunnel running. Set SITEGUARD_PUBLIC_URL to record the hostname."
                    }
                } else {
                    $url = Get-PublicUrlFromLog
                    if (-not $url) {
                        Write-Log "Could not parse a quick-tunnel URL; see $CloudflaredLog"
                    } else {
                        Save-PublicUrl $url
                    }
                }
                $failures = 0
            }

            Start-Sleep -Seconds 15
            if ($tunnel.HasExited) { continue }

            try {
                $response = Invoke-WebRequest -UseBasicParsing (Get-HealthTarget) -TimeoutSec 10
                if ($response.StatusCode -eq 200) {
                    $failures = 0
                } else {
                    $failures++
                }
            } catch {
                $failures++
                Write-Log "Health probe failed ($failures/3)."
            }

            if ($failures -ge 3) {
                Write-Log "Tunnel unhealthy; restarting cloudflared."
                Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue
                $failures = 0
            }
        }
    } finally {
        if ($tunnel -and -not $tunnel.HasExited) {
            Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue
        }
        Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
        Write-Log "Supervisor stopped."
    }
}

function Get-StartupLauncher {
    $startup = [Environment]::GetFolderPath("Startup")
    return (Join-Path $startup "SiteGuardPublicDemo.cmd")
}

function Install-Autostart {
    $argument = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Supervise"
    try {
        $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $argument
        $trigger = New-ScheduledTaskTrigger -AtLogOn
        $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RestartCount 3 `
            -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
        Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
            -Settings $settings -Description "SITEGUARD AI public demo tunnel" -Force | Out-Null
        Write-Host "Installed scheduled task '$TaskName' (runs at logon)."
        return
    } catch {
        Write-Host "Scheduled-task registration was denied; using the per-user Startup folder instead."
    }

    $launcher = Get-StartupLauncher
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $launcher) | Out-Null
    $content = "@echo off`r`n:siteguard`r`npowershell.exe $argument`r`ntimeout /t 30 /nobreak >NUL`r`ngoto siteguard"
    Set-Content -Path $launcher -Value $content -Encoding ascii
    Write-Host "Installed startup launcher: $launcher"
}

function Uninstall-Autostart {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Remove-Item (Get-StartupLauncher) -Force -ErrorAction SilentlyContinue
    Write-Host "Removed scheduled task and startup launcher for '$TaskName'."
}

if ($UninstallTask) {
    Uninstall-Autostart
    return
}

if ($Supervise) {
    Invoke-Supervisor
    return
}

if ($InstallTask) {
    Install-Autostart
}

Ensure-Docker
Get-Cloudflared
Wait-ForStack

if (Test-Path $PidFile) {
    $existing = Get-Content $PidFile -ErrorAction SilentlyContinue
    if ($existing -and (Test-SupervisorAlive -ProcessId ([int]$existing))) {
        $url = if (Test-Path $UrlFile) { (Get-Content $UrlFile -Raw).Trim() } else { "(starting)" }
        Write-Host "Public demo already running. URL: $url"
        return
    }
}

Start-Process -FilePath "powershell.exe" `
    -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $PSCommandPath, "-Supervise") `
    -WindowStyle Hidden | Out-Null

for ($i = 0; $i -lt 60; $i++) {
    if (Test-Path $UrlFile) {
        $url = (Get-Content $UrlFile -Raw).Trim()
        if ($url) {
            Write-Host "Public URL: $url"
            return
        }
    }
    Start-Sleep -Seconds 1
}

Write-Host "Tunnel started, but no URL was written yet. Check $SupervisorLog and $CloudflaredLog."
