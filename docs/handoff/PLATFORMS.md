# Cross-platform development and hardware portability

Windows is the recorded original environment, not an exclusive requirement. Fedora, Arch Linux, Ubuntu, other Linux distributions and macOS are welcome as independent ports. This guide provides candidate setup commands; it is not evidence that any new OS has passed the project. The shared Python implementation and locked dependencies are the baseline.

## Additive portability contract

- Keep existing Windows-specific files and working behavior intact, especially `scripts/run_local_vlm_smoke.ps1`, Windows GPU telemetry, memory guard, existing sample configs and frozen evidence. Do not replace PowerShell with Bash or change the Windows default GPU/backend because another machine differs.
- Create a separate file for a new platform: proposed `scripts/run_local_vlm_linux.sh` (or portable Python runner plus platform-specific entry points), `scripts/run_local_vlm_macos.sh`, new platform config under a new `examples/platforms/` directory if needed, and a new dated report/evidence folder. These filenames are proposed, not present at this checkpoint.
- Do not duplicate core graph/oracle/scoring/render code. If a genuinely shared portability fix is required, propose it separately with a small regression test on the affected contract, preserve existing behavior, and obtain approval before modifying shared files. No OS forks of the semantic truth.
- Detect capabilities, not OS assumptions. Use pathlib, explicit UTF-8, case-sensitive path checks, argument arrays instead of shell string construction, portable subprocess lifecycle, and machine-specific telemetry adapters. Never rely on C:\Users\Admin, drive letters, /home paths, a device name like Vulkan0, or a specific driver on other machines.
- Store local model files, IR conversions, caches, toolchains, binaries and private artifacts outside tracked source. Use environment variables or local paths; do not commit hard-coded machine paths or credentials. No sudo/global package installation by an agent without owner approval. Do not replace system Python or remove existing tools.

## Safe clone and setup

Authenticate via approved GitHub access; the repository may be private. Work from the handoff branch or the explicitly authorized later base, not stale main. In an existing checkout, inspect before changing anything.

```sh
git status --short --branch
git log -5 --oneline
git remote -v
git fetch origin
# Only in a clean checkout and when creating a new authorized task branch:
git switch -c feature/linux-local-runner origin/feature/m18-compositional-grammar
uv --version
uv python install 3.13
uv sync --locked --dev
uv run python --version
uv run pidfactory --help
uv run pidfactory doctor
```

The same uv commands work in PowerShell. Use existing Python 3.13 if compatible; uv manages an isolated project environment. If system installation is restricted, request the owner provide dependencies; do not bypass restrictions. Do not run uv lock or upgrade unrelated dependencies on setup. If lock incompatibility is discovered, capture the actual error and propose a separate, reviewed dependency change.

CairoSVG requires native Cairo and usable fonts. On Linux verify system libraries and fonts before editing code. Candidate package commands (review package names against the actual distro/version; install only with permission):

```sh
# Fedora
sudo dnf install cairo fontconfig dejavu-sans-fonts vulkan-tools
# Arch Linux
sudo pacman -S --needed cairo fontconfig ttf-dejavu vulkan-tools
# Ubuntu/Debian
sudo apt install libcairo2 fontconfig fonts-dejavu-core vulkan-tools
```

For Linux Intel graphics check the actual Mesa Vulkan driver package (e.g. Arch vulkan-intel, Fedora mesa-vulkan-drivers); other vendors differ. Do not install an Intel driver on AMD/NVIDIA. Use official OS/vendor documentation for package and driver selection. macOS may require Cairo via the existing package manager, and a Metal rather than Vulkan runtime; current local adapter supports CPU/Vulkan only, so Metal needs a separately approved adapter extension and actual device verification. Windows use existing working Cairo installation and driver first. `doctor` plus a small SVG→PNG smoke should establish usability; do not blindly copy DLLs from untrusted sources.

## Record environment and check graphics

Linux example (diagnostic commands, not installations):

```sh
uname -a
cat /etc/os-release
lscpu
free -h
df -h .
command -v llama-server
llama-server --version
llama-server --list-devices
vulkaninfo --summary
fc-match
```

Windows example:

```powershell
Get-CimInstance Win32_OperatingSystem
Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion
Get-CimInstance Win32_ComputerSystem | Select-Object TotalPhysicalMemory
Get-Command llama-server
llama-server --version
llama-server --list-devices
```

Record architecture, OS/kernel, Python, uv, locked package versions, Cairo/Pillow/font details, CPU, GPU vendor/device/driver, runtime build, actual device name, available RAM and disk. Vulkan loader layer controls are diagnostic only and platform/build dependent. Windows OBS-specific disable was observed effective; broader implicit-layer disabling was not. Do not globally change driver, kernel, registry, TDR, swap, or security policies.

## Portable offline smoke

```sh
uv run pidfactory doctor
uv run pidfactory generate --seed 42 --count 1 --out runs/platform-smoke-001
uv run pidfactory validate --run runs/platform-smoke-001
uv run pidfactory evaluate --run runs/platform-smoke-001 --provider mock --no-pairs --out runs/platform-smoke-001/evaluations/mock
uv run pidfactory report --run runs/platform-smoke-001
```

Use a new output directory each run. If a seed cannot produce a valid task under the configured finite attempts, capture the actual rejection; do not relax gates. Inspect native PNG. Compare semantic/question/answer hash replay with pinned source/config and dependencies. PNG byte identity is only promised for compatible pinned rendering stacks; across fonts/Cairo/OS, record differences and independently validate pixels and answerability. Never alter historical hashes to make a cross-platform replay pass.

## Linux runner acceptance (future work)

Use the same CLI options and frozen manifests as Windows; read help first. The CLI alone does not provide Windows runner's external RAM watchdog. A Linux runner should read MemAvailable from /proc/meminfo or an equivalent verified mechanism, check start/runtime floor, isolate owned subprocesses/process group, stop only its own evaluation and llama-server processes, log timestamps and exit reason, preserve incremental records, and prevent orphan servers. Prefer PID-specific telemetry; GPU counters vary by vendor (e.g. Intel GPU tools/sysfs, NVIDIA tools, AMD tools). Optional telemetry tools require permission and actual availability. Never manufacture a normalized GPU percentage from summed engines. Do not assume GPU memory and RSS are disjoint. Capture missing counters as unavailable. Verify interruption/timeout/resume with fake transport and a tiny real smoke when authorized. Keep Linux results in new paths, do not write over Windows measurements.

## Model portability

Read [EVALUATION_RUNBOOK](EVALUATION_RUNBOOK.md). CPU is an explicit separate baseline; local adapter supports device CPU + zero GPU layers, subject to actual llama.cpp runtime compatibility. CUDA, ROCm, Metal, SYCL, OpenVINO/Optimum Intel are candidates, not verified PIDFactory backend support. Do not merely edit device-validation regex to claim support. Add a provider implementation or supported extension under a new profile with actual backend evidence and tests. No paid calls or unapproved large downloads. Compare same images/questions and explain differences in weights, preprocessing, quantization, device, context and settings.
