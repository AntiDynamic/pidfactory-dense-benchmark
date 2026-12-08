"""PIDFactory — deterministic graph-grounded P&ID visual benchmark factory."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("pidfactory")
except PackageNotFoundError:  # pragma: no cover - only for source checkouts
    __version__ = "0.1.0"

__all__ = ["__version__"]
