"""Structured, stable error codes used by the CLI and validators."""

from __future__ import annotations

from typing import Any


class PidfactoryError(Exception):
    """Base exception carrying an actionable, machine-readable reason."""

    exit_code = 2

    def __init__(
        self,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        *,
        exit_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details: dict[str, Any] = details or {}
        if exit_code is not None:
            self.exit_code = exit_code

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe diagnostic without credentials or hidden data."""
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "details": self.details,
            }
        }


class ConfigError(PidfactoryError):
    """Invalid generator configuration."""


class GenerationError(PidfactoryError):
    """Generation failed after a bounded number of attempts."""


class ValidationError(PidfactoryError):
    """A graph, drawing, task, or run failed validation."""

    exit_code = 3


class RenderError(PidfactoryError):
    """SVG or PNG rendering failed."""


class LayoutError(PidfactoryError):
    """No feasible deterministic layout was found within the bounded search."""


class ProviderError(PidfactoryError):
    """A model provider request was refused or failed."""

    exit_code = 4
