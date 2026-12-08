# PIDFactory environment report

Audit date: 2026-12-01 (local time zone Asia/Kolkata)
Repository: `/home/anti/Projects/pidfactory-visual-benchmark`
Audit target: `feature/m18-compositional-grammar` at `8d2cffb5d476ff86687d71e1a2735128d6ceb4a5`

## Host

| Item | Observed |
|---|---|
| OS | Omarchy 4.5.0, Arch-based Linux; kernel `7.2.15-4-omarchy`, x86_64 |
| CPU | Intel 11th Gen Core i5-1135G7, 4 cores / 8 threads, 2.40 GHz base |
| RAM | 7.4 GiB total; 3.1 GiB available when checked; 14 GiB swap |
| GPU | Intel Iris Xe Graphics (TigerLake-LP GT2), integrated/shared memory; no dedicated VRAM reported |
| NVIDIA/CUDA | `nvidia-smi` and `nvcc` unavailable; no NVIDIA GPU/driver or CUDA toolkit detected |
| Vulkan | `/dev/dri/card1` and `renderD128` exist. `vulkaninfo` is unavailable, so Vulkan device/runtime capability was not verified. |
| Disk | 475G filesystem, 345G available at `/home/anti` |
| Python | 3.13.15; matches project requirement `==3.13.*` |
| Git | 2.56.0 |
| uv | 0.13.10 |
| Docker | 29.9.2 |
| VS Code | `code` CLI installed, version 1.147.0; no running Code process detected, so current VS Code workspace/extension state is unknown |

The laptop is suitable for CPU-based generation, validation and ordinary Python checks if project dependencies are installed. The 7.4 GiB RAM and integrated GPU are not a practical local target for loading the 4B model. No AI-model download or dependency installation was performed for this audit. No `.venv` exists in the checkout.

## Commands and evidence

Commands run included `uname -a`, `cat /etc/os-release`, `lscpu`, `free -h`, `df -h .`, `python3 --version`, `git --version`, `uv --version`, `docker --version`, `lspci -nn`, `nvidia-smi`, `nvcc`, `vulkaninfo`, `code --version`, `code --status`, and checks for `.venv`, `runs/`, `/dev/dri` and model files in `Projects`, `Downloads`, `lfs` and `.cache`.

`lspci` identifies Intel Iris Xe. `nvidia-smi`, `nvcc`, and `vulkaninfo` were not available. `code --status` stated that Code was not already running. Disk/RAM values are a point-in-time observation and can change.

## Authentication and network

The private GitHub repository clone succeeded. `gh auth status` reported that the saved `AntiDynamic` GitHub CLI credential is invalid; no token or credential value was read or recorded. The clone itself succeeded through Git's available authentication path. Reauthenticate only if future GitHub CLI operations require it, using `gh auth login` or the browser; never paste a token into chat or notebook output.
