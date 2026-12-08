"""Typed configuration loading with safe YAML parsing."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from pidfactory.capabilities import (
    CAPABILITY_BY_ID,
    PRIORITY_CAPABILITIES,
    PROGRAMS_BY_CAPABILITY,
)
from pidfactory.domain.patterns import DIAGNOSTIC_PATTERNS, EXPANDED_PATTERNS, LEGACY_PATTERNS
from pidfactory.domain.rewrites import EXPANDED_OPERATORS, LEGACY_OPERATORS, OPERATORS
from pidfactory.domain.schema import PatternId, QuestionFamily

GENERATOR_VERSION = "0.1.0"
LEGACY_GRAMMAR_VERSION = "legacy_v1"
EXPANDED_GRAMMAR_VERSION = "expanded_v2"
DIAGNOSTIC_GRAMMAR_VERSION = "diagnostic_v3"
INDUSTRIAL_GRAMMAR_VERSION = "industrial_dense_v1"
INDUSTRIAL_GRAMMAR_VERSION_V2 = "industrial_dense_v2"
INDUSTRIAL_GRAMMAR_VERSION_V3 = "industrial_dense_v3"
INDUSTRIAL_GRAMMAR_VERSIONS = {
    INDUSTRIAL_GRAMMAR_VERSION,
    INDUSTRIAL_GRAMMAR_VERSION_V2,
    INDUSTRIAL_GRAMMAR_VERSION_V3,
}
INDUSTRIAL_PATTERN_BY_VERSION = {
    INDUSTRIAL_GRAMMAR_VERSION: PatternId.INDUSTRIAL_DENSE,
    INDUSTRIAL_GRAMMAR_VERSION_V2: PatternId.INDUSTRIAL_DENSE_V2,
    INDUSTRIAL_GRAMMAR_VERSION_V3: PatternId.INDUSTRIAL_DENSE_V3,
}


class GeneratorConfig(BaseModel):
    """Validated generator inputs. No network or provider settings live here."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "1.0"
    seed: int = Field(default=42, ge=0)
    count: int = Field(default=10, ge=1, le=1000)
    max_attempts: int = Field(default=200, ge=1, le=10_000)
    grammar_profile: Literal[
        "legacy_v1",
        "expanded_v2",
        "diagnostic_v3",
        "industrial_dense_v1",
        "industrial_dense_v2",
        "industrial_dense_v3",
    ] = "legacy_v1"
    patterns: tuple[PatternId, ...] = LEGACY_PATTERNS
    families: tuple[QuestionFamily, ...] = tuple(QuestionFamily)
    image_width: int = Field(default=1600, ge=800, le=4096)
    image_height: int = Field(default=1000, ge=500, le=4096)
    svg_width: int = Field(default=1200, ge=600, le=4096)
    svg_height: int = Field(default=750, ge=400, le=4096)
    font_size: int = Field(default=14, ge=12, le=24)
    image_profile: Literal["benchmark_clean", "audit_preview", "industrial_cad"] = "benchmark_clean"
    debug_overlays: bool = False
    rewrite_steps_min: int = Field(default=1, ge=0, le=8)
    rewrite_steps_max: int = Field(default=3, ge=0, le=8)
    max_components: int = Field(default=16, ge=4, le=40)
    rewrite_operators: tuple[str, ...] = LEGACY_OPERATORS
    patterns_explicit: bool = Field(default=False, exclude=True, repr=False)
    operators_explicit: bool = Field(default=False, exclude=True, repr=False)
    balance_families: bool = False
    generate_layout_pairs: bool = True
    target_capabilities: tuple[str, ...] = ()
    target_programs: tuple[str, ...] = ()
    target_path_lengths: tuple[int, ...] = ()
    output_dir: str = ""

    @field_validator("rewrite_operators")
    @classmethod
    def _known_operators(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value or len(set(value)) != len(value):
            raise ValueError("rewrite_operators must be a non-empty unique list")
        unknown = sorted(set(value) - set(OPERATORS))
        if unknown:
            raise ValueError(f"unknown rewrite operators: {unknown}")
        return value

    @field_validator("patterns", "families")
    @classmethod
    def _non_empty_unique(cls, value: tuple[Any, ...]) -> tuple[Any, ...]:
        if not value:
            raise ValueError("must contain at least one entry")
        if len(set(value)) != len(value):
            raise ValueError("must not contain duplicates")
        return value

    @field_validator("target_capabilities")
    @classmethod
    def _known_capabilities(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("target_capabilities must not contain duplicates")
        unknown = sorted(set(value) - set(CAPABILITY_BY_ID))
        if unknown:
            raise ValueError(f"unknown target capabilities: {unknown}")
        return value

    @field_validator("target_programs")
    @classmethod
    def _known_target_programs(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("target_programs must not contain duplicates")
        known = {program for programs in PROGRAMS_BY_CAPABILITY.values() for program in programs}
        unknown = sorted(set(value) - known)
        if unknown:
            raise ValueError(f"unknown target_programs: {unknown}")
        return value

    @field_validator("target_path_lengths")
    @classmethod
    def _supported_route_depths(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if len(set(value)) != len(value):
            raise ValueError("target_path_lengths must not contain duplicates")
        unsupported = sorted(set(value) - {2, 4, 6, 8})
        if unsupported:
            raise ValueError(f"target_path_lengths supports only 2, 4, 6, and 8: {unsupported}")
        return value

    @model_validator(mode="after")
    def _profile_defaults_and_scope(self) -> GeneratorConfig:
        # Expand only fields the caller left at the legacy defaults. Explicit
        # pattern/operator lists remain authoritative for reproducible studies.
        if self.grammar_profile in {EXPANDED_GRAMMAR_VERSION, DIAGNOSTIC_GRAMMAR_VERSION}:
            if self.patterns == LEGACY_PATTERNS and not (
                self.patterns_explicit or "patterns" in self.model_fields_set
            ):
                object.__setattr__(
                    self,
                    "patterns",
                    DIAGNOSTIC_PATTERNS
                    if self.grammar_profile == DIAGNOSTIC_GRAMMAR_VERSION
                    else EXPANDED_PATTERNS,
                )
            if self.rewrite_operators == LEGACY_OPERATORS and not (
                self.operators_explicit or "rewrite_operators" in self.model_fields_set
            ):
                object.__setattr__(self, "rewrite_operators", EXPANDED_OPERATORS)
            if (
                self.grammar_profile == DIAGNOSTIC_GRAMMAR_VERSION
                and "target_capabilities" not in self.model_fields_set
            ):
                object.__setattr__(self, "target_capabilities", PRIORITY_CAPABILITIES)
        if self.grammar_profile in INDUSTRIAL_GRAMMAR_VERSIONS:
            industrial_pattern = INDUSTRIAL_PATTERN_BY_VERSION[self.grammar_profile]
            if self.patterns == LEGACY_PATTERNS and not (
                self.patterns_explicit or "patterns" in self.model_fields_set
            ):
                object.__setattr__(self, "patterns", (industrial_pattern,))
            if "families" not in self.model_fields_set:
                object.__setattr__(self, "families", (QuestionFamily.INSTRUMENT,))
            for field_name, default_value in (
                ("max_components", 40),
                ("svg_width", 2600),
                ("svg_height", 1400),
                ("image_width", 2600),
                ("image_height", 1400),
            ):
                if field_name not in self.model_fields_set:
                    object.__setattr__(self, field_name, default_value)
            if self.max_components < 23:
                raise ValueError(f"{self.grammar_profile} requires max_components >= 23")
            for field_name in ("rewrite_steps_min", "rewrite_steps_max"):
                if field_name not in self.model_fields_set:
                    object.__setattr__(self, field_name, 0)
                elif getattr(self, field_name) != 0:
                    raise ValueError(
                        f"{self.grammar_profile} uses explicit regional topology; rewrites must be 0"
                    )
            if self.target_capabilities or self.target_programs or self.target_path_lengths:
                raise ValueError(
                    f"{self.grammar_profile} does not yet support diagnostic target quotas"
                )
        if self.grammar_profile == DIAGNOSTIC_GRAMMAR_VERSION:
            if self.target_programs and not self.target_capabilities:
                raise ValueError("target_programs requires target_capabilities")
            if self.target_programs and len(self.target_capabilities) != 1:
                raise ValueError("target_programs requires exactly one target_capability")
            supported_programs = {
                program
                for capability in self.target_capabilities
                for program in PROGRAMS_BY_CAPABILITY[capability]
            }
            unsupported_programs = sorted(set(self.target_programs) - supported_programs)
            if unsupported_programs:
                raise ValueError(
                    "target_programs must be supported by a requested capability: "
                    f"{unsupported_programs}"
                )
            unsupported = sorted(
                capability
                for capability in self.target_capabilities
                if not PROGRAMS_BY_CAPABILITY[capability] and capability != "layout_invariance"
            )
            if unsupported:
                raise ValueError(
                    "diagnostic target capabilities have no executable question operation: "
                    f"{unsupported}"
                )
            if (
                self.target_path_lengths
                and "multi_hop_connectivity" not in self.target_capabilities
            ):
                raise ValueError(
                    "target_path_lengths requires multi_hop_connectivity in target_capabilities"
                )
            if self.target_path_lengths and PatternId.SERIAL_CHAIN not in self.patterns:
                raise ValueError("target_path_lengths requires the serial_chain pattern")
        elif self.target_path_lengths:
            raise ValueError("target_path_lengths requires grammar_profile='diagnostic_v3'")
        elif self.target_programs:
            raise ValueError("target_programs requires grammar_profile='diagnostic_v3'")
        elif self.grammar_profile == LEGACY_GRAMMAR_VERSION:
            if any(pattern not in LEGACY_PATTERNS for pattern in self.patterns):
                raise ValueError("expanded patterns require grammar_profile='expanded_v2'")
            if any(operator not in LEGACY_OPERATORS for operator in self.rewrite_operators):
                raise ValueError("expanded rewrite operators require grammar_profile='expanded_v2'")
        elif self.grammar_profile == EXPANDED_GRAMMAR_VERSION:
            if any(pattern not in EXPANDED_PATTERNS for pattern in self.patterns):
                raise ValueError("diagnostic patterns require grammar_profile='diagnostic_v3'")
            if any(operator not in EXPANDED_OPERATORS for operator in self.rewrite_operators):
                raise ValueError(
                    "diagnostic rewrite operators require grammar_profile='diagnostic_v3'"
                )
        elif self.grammar_profile in INDUSTRIAL_GRAMMAR_VERSIONS:
            expected_pattern = INDUSTRIAL_PATTERN_BY_VERSION[self.grammar_profile]
            if self.patterns != (expected_pattern,):
                raise ValueError(
                    f"{self.grammar_profile} currently supports only {expected_pattern.value} pattern"
                )
            if self.rewrite_steps_min != 0 or self.rewrite_steps_max != 0:
                raise ValueError(f"{self.grammar_profile} requires rewrite_steps_min=max=0")
        if (
            self.grammar_profile == DIAGNOSTIC_GRAMMAR_VERSION
            and self.target_capabilities
            and self.balance_families
        ):
            raise ValueError(
                "diagnostic target_capabilities and balance_families are separate sampling controls; disable balance_families"
            )
        if not self.generate_layout_pairs and "layout_invariance" in self.target_capabilities:
            raise ValueError("layout_invariance requires generate_layout_pairs=true")
        return self

    @model_validator(mode="after")
    def _attempts_cover_count(self) -> GeneratorConfig:
        if self.max_attempts < self.count:
            raise ValueError("max_attempts must be greater than or equal to count")
        if self.rewrite_steps_max < self.rewrite_steps_min:
            raise ValueError("rewrite_steps_max must be greater than or equal to rewrite_steps_min")
        return self

    def snapshot(self) -> dict[str, object]:
        """Return a run-safe, canonicalizable configuration snapshot."""
        snapshot = self.model_dump(mode="json")
        snapshot.pop("patterns_explicit", None)
        snapshot.pop("operators_explicit", None)
        # Keep historical default snapshots stable; older runs always included
        # layout-pair generation and did not store this optional setting.
        if self.generate_layout_pairs:
            snapshot.pop("generate_layout_pairs", None)
        return snapshot


def _read_mapping(path: Path) -> dict[str, Any]:
    suffix = path.suffix.lower()
    try:
        if suffix == ".yaml" or suffix == ".yml":
            loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        elif suffix == ".json":
            loaded = json.loads(path.read_text(encoding="utf-8"))
        elif suffix == ".toml":
            with path.open("rb") as handle:
                loaded = tomllib.load(handle)
        else:
            raise ValueError(f"unsupported config extension: {suffix or '(none)'}")
    except (yaml.YAMLError, json.JSONDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"invalid {suffix.lstrip('.') or 'config'} file: {exc}") from exc
    if loaded is None:
        return {}
    if not isinstance(loaded, dict):
        raise ValueError("config root must be a mapping")
    return loaded


def load_config(path: Path | None = None, **overrides: object) -> GeneratorConfig:
    """Load a config file safely and apply explicit CLI overrides.

    Unknown keys, unsafe YAML tags, and non-mapping roots are rejected.
    """
    raw: dict[str, Any] = _read_mapping(path) if path is not None else {}
    raw.update({key: value for key, value in overrides.items() if value is not None})
    raw["patterns_explicit"] = "patterns" in raw
    raw["operators_explicit"] = "rewrite_operators" in raw
    return GeneratorConfig.model_validate(raw)
