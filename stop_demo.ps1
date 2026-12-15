$ErrorActionPreference = 'Stop'
$runtime = Join-Path $env:TEMP 'privacyshield-demo-runtime'

function Stop-RecordedDemoProcess([string]$ManifestName) {
    $manifestPath = Join-Path $runtime $ManifestName
    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
        Write-Output "No recorded $ManifestName process."
        return
    }

    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $rootProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $($manifest.processId)" -ErrorAction SilentlyContinue
    if (-not $rootProcess) {
        Write-Output "Recorded PID $($manifest.processId) is no longer running; no other process was touched."
        return
    }

    $matchesRoot = $rootProcess.ExecutablePath -ieq $manifest.executablePath -and
        $rootProcess.CommandLine -like "*$($manifest.commandPattern)*"
    if (-not $matchesRoot) {
        Write-Warning "PID $($manifest.processId) no longer matches the recorded demo command. No process was stopped."
        return
    }

    $ownedChild = $null
    if ($ManifestName -eq 'backend.json') {
        if ($manifest.listenerProcessId) {
            $ownedChild = Get-CimInstance Win32_Process -Filter "ProcessId = $($manifest.listenerProcessId)" -ErrorAction SilentlyContinue
        }
        else {
            $matchingChildren = @(Get-CimInstance Win32_Process |
                Where-Object {
                    [int]$_.ParentProcessId -eq [int]$manifest.processId -and
                    $_.CommandLine -like "*$($manifest.commandPattern)*"
                })
            if ($matchingChildren.Count -eq 1) {
                $ownedChild = $matchingChildren[0]
            }
            elseif ($matchingChildren.Count -gt 1) {
                Write-Warning 'Multiple backend child processes match the runserver command. No process was stopped.'
                return
            }
        }

        if ($ownedChild) {
            $expectedChildExecutable = $manifest.listenerExecutablePath
            $expectedChildCommand = $manifest.listenerCommandPattern
            if ([int]$ownedChild.ParentProcessId -ne [int]$manifest.processId -or
                ($expectedChildExecutable -and $ownedChild.ExecutablePath -ine $expectedChildExecutable) -or
                ($expectedChildCommand -and $ownedChild.CommandLine -notlike "*$expectedChildCommand*") -or
                $ownedChild.CommandLine -notlike "*$($manifest.commandPattern)*") {
                Write-Warning "Backend listener PID $($ownedChild.ProcessId) no longer matches the recorded child command. No process was stopped."
                return
            }
        }
    }

    if ($ownedChild) {
        Stop-Process -Id ([int]$ownedChild.ProcessId) -Force
        Write-Output "Stopped the recorded backend listener PID $($ownedChild.ProcessId)."
    }
    Stop-Process -Id ([int]$manifest.processId) -Force
    Remove-Item -LiteralPath $manifestPath
    Write-Output "Stopped the recorded demo process PID $($manifest.processId)."
}

Stop-RecordedDemoProcess 'frontend.json'
Stop-RecordedDemoProcess 'backend.json'
