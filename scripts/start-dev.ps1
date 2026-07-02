param(
    [switch]$NoReload,
    [switch]$SkipCdm,
    [switch]$SkipPlugin,
    [switch]$SkipFrontend,
    [switch]$StopExisting,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$ExternalDir = Join-Path $Root "external"
$CdmDir = Join-Path $ExternalDir "cdm-app"
$EnvFile = Join-Path $BackendDir ".env"
$Python = Join-Path $BackendDir ".venv\Scripts\python.exe"
$script:DevJobs = @()

$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {
    # Older hosts may not allow changing console encoding. Child Python processes
    # still get PYTHONUTF8/PYTHONIOENCODING above.
}

function Import-DotEnv {
    param([string]$Path)

    if (-not (Test-Path -LiteralPath $Path)) {
        throw "Missing env file: $Path"
    }

    foreach ($rawLine in Get-Content -LiteralPath $Path -Encoding utf8) {
        $line = $rawLine.Trim()
        if (-not $line -or $line.StartsWith("#") -or -not $line.Contains("=")) {
            continue
        }
        $parts = $line.Split("=", 2)
        $key = $parts[0].Trim()
        $value = $parts[1].Trim()
        if ($value.Length -ge 2 -and $value[0] -eq $value[$value.Length - 1] -and ($value[0] -eq '"' -or $value[0] -eq "'")) {
            $value = $value.Substring(1, $value.Length - 2)
        }
        if ($key) {
            Set-Item -Path "Env:$key" -Value $value
        }
    }
}

function Require-Path {
    param([string]$Path, [string]$Message)
    if (-not (Test-Path -LiteralPath $Path)) {
        throw $Message
    }
}

function Start-DevJob {
    param(
        [string]$Name,
        [string]$WorkingDirectory,
        [string]$FilePath,
        [string[]]$Arguments
    )

    Write-Host "Starting $Name..."
    if ($DryRun) {
        Write-Host "  cwd: $WorkingDirectory"
        Write-Host "  cmd: $FilePath $($Arguments -join ' ')"
        return
    }
    Start-Job -Name $Name -ScriptBlock {
        param($wd, $file, $argList)
        Set-Location -LiteralPath $wd
        $env:PYTHONUTF8 = "1"
        $env:PYTHONIOENCODING = "utf-8"
        try {
            [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
        } catch {
        }
        & $file @argList 2>&1
    } -ArgumentList $WorkingDirectory, $FilePath, $Arguments | ForEach-Object {
        $script:DevJobs += $_
    }
}

function Get-DevPortOwners {
    param([int[]]$Ports)

    $owners = @()
    foreach ($port in $Ports) {
        $connections = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
        foreach ($connection in @($connections)) {
            $processId = [int]$connection.OwningProcess
            $commandLine = ""
            $parentProcessId = $null
            try {
                $process = Get-CimInstance Win32_Process -Filter "ProcessId = $processId" -ErrorAction Stop
                $commandLine = [string]$process.CommandLine
                $parentProcessId = $process.ParentProcessId
            } catch {
            }
            $owners += [PSCustomObject]@{
                Port = $port
                ProcessId = $processId
                ParentProcessId = $parentProcessId
                CommandLine = $commandLine
            }
        }
    }
    return $owners
}

function Stop-DevPortOwners {
    param([object[]]$Owners)

    $rootText = [string]$Root
    $safeProcesses = @{}
    foreach ($owner in @($Owners)) {
        $ownerMatchesWorkspace = $owner.CommandLine -and $owner.CommandLine.Contains($rootText)
        $parentMatchesWorkspace = $false
        $parentProcessId = $null
        if ($owner.ParentProcessId) {
            try {
                $parent = Get-CimInstance Win32_Process -Filter "ProcessId = $($owner.ParentProcessId)" -ErrorAction Stop
                if ($parent.CommandLine -and $parent.CommandLine.Contains($rootText)) {
                    $parentMatchesWorkspace = $true
                    $parentProcessId = [int]$parent.ProcessId
                }
            } catch {
            }
        }

        if (-not $ownerMatchesWorkspace -and -not $parentMatchesWorkspace) {
            throw "Port $($owner.Port) is occupied by PID $($owner.ProcessId), but it does not look like this workspace. Stop it manually or choose another port."
        }

        $safeProcesses[[int]$owner.ProcessId] = $true
        if ($parentProcessId) {
            $safeProcesses[$parentProcessId] = $true
        }
    }

    foreach ($processId in ($safeProcesses.Keys | Sort-Object -Descending)) {
        Write-Host "Stopping existing dev process PID $processId..."
        Stop-Process -Id $processId -Force -ErrorAction Stop
    }
    Start-Sleep -Seconds 1
}

function Assert-PortsAvailable {
    param([int[]]$Ports)

    $owners = @(Get-DevPortOwners $Ports)
    if (-not $owners) {
        return
    }

    if ($StopExisting) {
        Stop-DevPortOwners $owners
        $remaining = @(Get-DevPortOwners $Ports)
        if ($remaining) {
            $details = ($remaining | ForEach-Object { "port $($_.Port) -> PID $($_.ProcessId)" }) -join "; "
            throw "Some dev ports are still occupied after StopExisting: $details"
        }
        return
    }

    $details = ($owners | ForEach-Object {
        $cmd = if ($_.CommandLine) { " ($($_.CommandLine))" } else { "" }
        "port $($_.Port) -> PID $($_.ProcessId)$cmd"
    }) -join "`n"
    throw "Dev ports are already in use:`n$details`nStop those processes, or run .\scripts\start-dev.ps1 -StopExisting"
}

Require-Path $Python "Missing backend venv Python: $Python. Run backend dependency setup first."
Import-DotEnv $EnvFile

if (-not $env:OPENAI_API_KEY) {
    Write-Warning "OPENAI_API_KEY is empty. LLM-backed planning, CDM extraction, and disposal advice will fall back or fail."
}

if (-not $env:MAGIC_PDF_CONFIG_PATH) {
    $defaultMagicConfig = Join-Path $CdmDir "magic-pdf.json"
    if (Test-Path -LiteralPath $defaultMagicConfig) {
        $env:MAGIC_PDF_CONFIG_PATH = $defaultMagicConfig
    }
}

$reloadArgs = @()
if (-not $NoReload) {
    $reloadArgs = @("--reload", "--reload-dir", "app")
}

$requiredPorts = @(9000, 8001)
if (-not $SkipCdm) {
    $requiredPorts += 8002
}
if (-not $SkipPlugin) {
    $requiredPorts += 8003
}
if (-not $SkipFrontend) {
    $requiredPorts += 5173
}
if (-not $DryRun) {
    Assert-PortsAvailable $requiredPorts
}

Start-DevJob "backend-9000" $BackendDir $Python (@("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "9000") + $reloadArgs)

if (-not $env:INTERNAL_API_BASE_URL) {
    $env:INTERNAL_API_BASE_URL = "http://127.0.0.1:9000"
}
Start-DevJob "orchestrator-8001" $BackendDir $Python (@("-m", "uvicorn", "app.orchestrator.api:app", "--host", "127.0.0.1", "--port", "8001") + $reloadArgs)

if (-not $SkipCdm) {
    $cdmReloadArgs = @()
    if (-not $NoReload) {
        $cdmReloadArgs = @("--reload")
    }
    Start-DevJob "cdm-8002" $CdmDir $Python (@("-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8002") + $cdmReloadArgs)
}

if (-not $SkipPlugin) {
    Start-DevJob "plugin-8003" $ExternalDir $Python @("-m", "uvicorn", "collision_agent_with_physics:app", "--host", "127.0.0.1", "--port", "8003")
}

if (-not $SkipFrontend) {
    $npm = (Get-Command "npm.cmd" -ErrorAction SilentlyContinue).Source
    if (-not $npm) {
        $npm = (Get-Command "npm" -ErrorAction SilentlyContinue).Source
    }
    if (-not $npm) {
        throw "npm was not found in PATH."
    }
    Start-DevJob "frontend-5173" $FrontendDir $npm @("run", "dev", "--", "--host", "127.0.0.1", "--port", "5173")
}

if ($DryRun) {
    Write-Host ""
    Write-Host "Dry run complete. No services were started."
    return
}

Write-Host ""
Write-Host "Services are starting. Open http://127.0.0.1:5173 after the frontend finishes booting."
Write-Host "Logs stream below. Press Ctrl+C to stop all jobs."
Write-Host ""

try {
    while ($true) {
        foreach ($job in @($script:DevJobs)) {
            $output = Receive-Job -Job $job -ErrorAction Continue
            if ($output) {
                foreach ($line in $output) {
                    Write-Host "[$($job.Name)] $line"
                }
            }
            if ($job.State -in @("Failed", "Stopped", "Completed")) {
                $reason = $job.ChildJobs[0].JobStateInfo.Reason
                if ($reason) {
                    Write-Warning "$($job.Name) exited: $reason"
                } else {
                    Write-Warning "$($job.Name) exited with state $($job.State)"
                }
            }
        }
        Start-Sleep -Seconds 1
    }
}
finally {
    Write-Host "Stopping services..."
    $script:DevJobs | Stop-Job -ErrorAction SilentlyContinue
    $script:DevJobs | Remove-Job -Force -ErrorAction SilentlyContinue
}
