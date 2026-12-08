param(
    [Parameter(Mandatory = $true)][string]$Run,
    [Parameter(Mandatory = $true)][string]$Output,
    [Parameter(Mandatory = $true)][string]$ModelFile,
    [Parameter(Mandatory = $true)][string]$Mmproj,
    [Parameter(Mandatory = $true)][string[]]$TaskIds,
    [Parameter(Mandatory = $true)][string]$ModelName,
    [Parameter(Mandatory = $true)][string]$ModelRevision,
    [Parameter(Mandatory = $true)][string]$ModelLicense,
    [Parameter(Mandatory = $true)][string]$WeightQuantization,
    [Parameter(Mandatory = $true)][string]$ProjectorQuantization,
    [string[]]$PairIds = @(),
    [ValidateSet("image_question", "question_only", "graph_question")]
    [string]$InputCondition = "image_question",
    [string]$PromptVersion = "m19_local_v1",
    [string]$LlamaServer = "llama-server",
    [string]$GpuDevice = "Vulkan0",
    [int]$GpuLayers = 99,
    [int]$ContextSize = 2048,
    [int]$BatchSize = 2048,
    [int]$UbatchSize = 512,
    [ValidateSet("auto", "on", "off")][string]$FlashAttention = "auto",
    [int]$ImageMinTokens = 1024,
    [int]$MtmdBatchMaxTokens = 1024,
    [int]$MaxRequestsPerServer = 3,
    [switch]$DisableObsVulkanCapture,
    [switch]$DisableVulkanImplicitLayers,
    [string]$VulkanLoaderDebug,
    [double]$MinStartAvailableMemoryGiB = 6.0,
    [double]$MinAvailableMemoryGiB = 1.5,
    [double]$Temperature = 0.0,
    [int]$SamplingSeed = 42,
    [int]$MaxTokens = 96,
    [switch]$Resume,
    [switch]$RetryErrors,
    [Nullable[double]]$TotalTimeoutSeconds
)

$ErrorActionPreference = "Stop"
$gib = 1GB
$availableBeforeStart = [double](Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory * 1KB
if (($availableBeforeStart / $gib) -lt $MinStartAvailableMemoryGiB) {
    throw "Only $([math]::Round($availableBeforeStart / $gib, 2)) GiB is available; run requires at least $MinStartAvailableMemoryGiB GiB before model startup."
}
$outputPath = [System.IO.Path]::GetFullPath($Output)
New-Item -ItemType Directory -Force -Path $outputPath | Out-Null
$attemptSuffix = ""
if ($Resume) {
    $attemptStamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $attemptSuffix = "_resume_$attemptStamp"
    $attemptPath = Join-Path $outputPath "attempts\$attemptStamp"
    New-Item -ItemType Directory -Force -Path $attemptPath | Out-Null
    foreach ($artifact in @(
        "responses.jsonl", "pair_responses.jsonl", "metrics.json", "metrics.csv",
        "pair_metrics.json", "pair_scores.jsonl", "failures.jsonl",
        "resource_samples.csv", "resource_summary.json", "cli.stdout.txt", "cli.stderr.txt"
    )) {
        $sourceArtifact = Join-Path $outputPath $artifact
        if (Test-Path -LiteralPath $sourceArtifact -PathType Leaf) {
            Copy-Item -LiteralPath $sourceArtifact -Destination (Join-Path $attemptPath $artifact)
        }
    }
}
$stdoutPath = Join-Path $outputPath "cli$attemptSuffix.stdout.txt"
$stderrPath = Join-Path $outputPath "cli$attemptSuffix.stderr.txt"
$samplePath = Join-Path $outputPath "resource_samples$attemptSuffix.csv"
$summaryPath = Join-Path $outputPath "resource_summary$attemptSuffix.json"
$uv = (Get-Command uv -ErrorAction Stop).Source

$argumentList = @(
    "run", "pidfactory", "evaluate", "--run", $Run, "--provider", "local",
    "--model", $ModelName, "--model-revision", $ModelRevision, "--model-license", $ModelLicense,
    "--weight-quantization", $WeightQuantization,
    "--projector-quantization", $ProjectorQuantization,
    "--model-file", $ModelFile, "--mmproj", $Mmproj,
    "--input-condition", $InputCondition, "--prompt-version", $PromptVersion,
    "--llama-server", $LlamaServer, "--gpu-device", $GpuDevice,
    "--gpu-layers", "$GpuLayers", "--context-size", "$ContextSize",
    "--batch-size", "$BatchSize", "--ubatch-size", "$UbatchSize",
    "--flash-attn", $FlashAttention,
    "--image-min-tokens", "$ImageMinTokens", "--mtmd-batch-max-tokens", "$MtmdBatchMaxTokens",
    "--max-requests-per-server", "$MaxRequestsPerServer",
    "--temperature", "$Temperature",
    "--sampling-seed", "$SamplingSeed", "--max-tokens", "$MaxTokens",
    "--out", $outputPath
)
foreach ($taskId in $TaskIds) {
    $argumentList += @("--task-id", $taskId)
}
foreach ($pairId in $PairIds) {
    $argumentList += @("--pair-id", $pairId)
}
if ($PairIds.Count -eq 0) { $argumentList += "--no-pairs" }
if ($DisableObsVulkanCapture) { $argumentList += "--disable-obs-vulkan-capture" }
if ($DisableVulkanImplicitLayers) { $argumentList += "--disable-vulkan-implicit-layers" }
if ($VulkanLoaderDebug) { $argumentList += @("--vulkan-loader-debug", $VulkanLoaderDebug) }
if ($Resume) { $argumentList += "--resume" }
if ($RetryErrors) { $argumentList += "--retry-errors" }
if ($null -ne $TotalTimeoutSeconds) {
    $argumentList += @("--total-timeout-seconds", "$TotalTimeoutSeconds")
}

$process = Start-Process -FilePath $uv -ArgumentList $argumentList `
    -WorkingDirectory (Get-Location).Path -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath
$samples = [System.Collections.Generic.List[object]]::new()
$safetyStopReason = $null

while (-not $process.HasExited) {
    $process.Refresh()
    $servers = @(Get-Process -Name "llama-server" -ErrorAction SilentlyContinue)
    $gpuUtil = 0.0
    $gpuEnginePeak = 0.0
    $gpuEngines = [System.Collections.Generic.List[object]]::new()
    $sharedBytes = 0.0
    $workingSet = 0.0
    $privateBytes = 0.0
    $serverIds = @($servers | ForEach-Object { $_.Id })
    foreach ($server in $servers) {
        $workingSet += [double]$server.WorkingSet64
        $privateBytes += [double]$server.PrivateMemorySize64
        $instancePattern = "pid_$($server.Id)_"
        $engine = Get-Counter '\GPU Engine(*)\Utilization Percentage' `
            -ErrorAction SilentlyContinue
        if ($engine) {
            foreach ($counter in $engine.CounterSamples | Where-Object { $_.Path -match $instancePattern }) {
                $value = [double]$counter.CookedValue
                $gpuUtil += $value
                $gpuEnginePeak = [math]::Max($gpuEnginePeak, $value)
                $gpuEngines.Add([pscustomobject]@{
                    counter_path = $counter.Path
                    raw_counter_cooked_value = [math]::Round($value, 3)
                })
            }
        }
        $memory = Get-Counter '\GPU Process Memory(*)\Shared Usage' `
            -ErrorAction SilentlyContinue
        if ($memory) {
            $sharedBytes += [double](
                $memory.CounterSamples |
                    Where-Object { $_.Path -match $instancePattern } |
                    Measure-Object -Property CookedValue -Sum
            ).Sum
        }
    }
    $cpuUtilization = $null
    $cpu = Get-Counter '\Processor(_Total)\% Processor Time' -ErrorAction SilentlyContinue
    if ($cpu -and $cpu.CounterSamples.Count -gt 0) {
        $cpuUtilization = [math]::Round([double]$cpu.CounterSamples[0].CookedValue, 3)
    }
    $availableBytes = [double](Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory * 1KB
    $samples.Add([pscustomobject]@{
        utc = [DateTime]::UtcNow.ToString("o")
        evaluation_pid = $process.Id
        server_pids = ($serverIds -join ";")
        gpu_engine_cooked_value_sum = [math]::Round($gpuUtil, 3)
        gpu_engine_max_raw_counter_value = [math]::Round($gpuEnginePeak, 3)
        gpu_engine_instances_json = ConvertTo-Json -InputObject @($gpuEngines) -Compress -Depth 3
        gpu_shared_memory_bytes = [math]::Round($sharedBytes)
        cpu_total_utilization_percent = $cpuUtilization
        server_working_set_bytes = [math]::Round($workingSet)
        server_private_bytes = [math]::Round($privateBytes)
        system_available_memory_bytes = $availableBytes
    })
    if (($availableBytes / $gib) -lt $MinAvailableMemoryGiB) {
        $safetyStopReason = "Available system memory fell below $MinAvailableMemoryGiB GiB."
        $process.Refresh()
        if (-not $process.HasExited) {
            try {
                $process.Kill($true)
                $process.WaitForExit()
            }
            catch [System.InvalidOperationException] {
                $process.Refresh()
            }
        }
        break
    }
    Start-Sleep -Seconds 1
}
$process.WaitForExit()
$samples | Export-Csv -Encoding utf8 -Path $samplePath
$summary = [pscustomobject]@{
    evaluation_exit_code = $process.ExitCode
    samples = $samples.Count
    gpu_activity_samples = @($samples | Where-Object { $_.gpu_engine_cooked_value_sum -gt 0 }).Count
    peak_gpu_engine_cooked_value_sum = ($samples | Measure-Object gpu_engine_cooked_value_sum -Maximum).Maximum
    max_single_gpu_engine_raw_counter_value = ($samples | Measure-Object gpu_engine_max_raw_counter_value -Maximum).Maximum
    peak_gpu_shared_memory_bytes = ($samples | Measure-Object gpu_shared_memory_bytes -Maximum).Maximum
    peak_server_working_set_bytes = ($samples | Measure-Object server_working_set_bytes -Maximum).Maximum
    peak_server_private_bytes = ($samples | Measure-Object server_private_bytes -Maximum).Maximum
    minimum_system_available_memory_bytes = ($samples | Measure-Object system_available_memory_bytes -Minimum).Minimum
    minimum_start_available_memory_gib = [math]::Round($availableBeforeStart / $gib, 3)
    runtime_memory_floor_gib = $MinAvailableMemoryGiB
    safety_stop_reason = $safetyStopReason
    resource_samples_file = [System.IO.Path]::GetFileName($samplePath)
    cli_stdout_file = [System.IO.Path]::GetFileName($stdoutPath)
    cli_stderr_file = [System.IO.Path]::GetFileName($stderrPath)
}
$summary | ConvertTo-Json -Depth 4 | Set-Content -Encoding utf8 -Path $summaryPath
Write-Output ($summary | ConvertTo-Json -Compress)
exit $process.ExitCode

