"""Deterministic run generation with bounded attempts and full provenance."""

from __future__ import annotations

import json
import platform
import shutil
import sys
from collections import Counter
from dataclasses import dataclass, field
from importlib.metadata import version
from pathlib import Path
from typing import Any

from pidfactory.canonical import canonical_hash, sha256_hex
from pidfactory.capabilities import (
    CAPABILITY_BY_ID,
    PATTERNS_BY_CAPABILITY,
    PROGRAMS_BY_CAPABILITY,
)
from pidfactory.config import GENERATOR_VERSION, GeneratorConfig
from pidfactory.diversity import diversity_summary
from pidfactory.domain.complexity import compute_complexity
from pidfactory.domain.family_quota import (
    FamilyQuotaState,
    family_targets,
    next_preferred_family,
)
from pidfactory.domain.grammar import (
    choose_pattern,
    choose_rewrite_steps,
    compose_graph_detailed,
)
from pidfactory.domain.rewrites import RULE_PROFILE
from pidfactory.domain.schema import Connection, DiagramGraph, PatternId, QuestionFamily
from pidfactory.errors import GenerationError
from pidfactory.layout.quality import VisualQualityReport
from pidfactory.marker_labels import neutralize_marker_labels as _neutralize_diagnostic_marker_tags
from pidfactory.oracle import QuestionSpec, generate_question
from pidfactory.pairs import (
    COUNTERFACTUAL_PATTERNS,
    PairResult,
    make_counterfactual_specs,
    make_counterfactual_variant,
    make_layout_variant,
)
from pidfactory.pipeline import (
    RenderArtifacts,
    audit_artifact_quality,
    prepare_graph_geometry,
    render_graph,
    validate_artifacts,
)
from pidfactory.task_schema import BenchmarkTask, build_task
from pidfactory.validate import ValidationReport, validate_task

LAYOUT_CANDIDATES: tuple[str, ...] = ("base", "alt-a", "alt-b", "alt-c")
MAX_LAYOUT_PAIRS = 5
MAX_TOPOLOGY_PAIRS = 5
MAX_BOOLEAN_QUOTA_MISS_STREAK = 30
CounterfactualSpecs = tuple[QuestionSpec, QuestionSpec, DiagramGraph, tuple[str, ...]]


@dataclass
class GenerationStats:
    """Counters recorded for honest acceptance reporting."""

    attempts: int = 0
    accepted: int = 0
    rejected: int = 0
    reject_reason_counts: Counter[str] = field(default_factory=Counter)
    family_counts: Counter[str] = field(default_factory=Counter)
    pattern_counts: Counter[str] = field(default_factory=Counter)
    rewrite_operator_counts: Counter[str] = field(default_factory=Counter)
    complexity_bands: Counter[str] = field(default_factory=Counter)
    rewrite_steps: Counter[int] = field(default_factory=Counter)
    crossing_reconciliations: Counter[str] = field(default_factory=Counter)
    layout_keys: Counter[str] = field(default_factory=Counter)
    boolean_answers: dict[str, Counter[str]] = field(default_factory=dict)
    boolean_quota_misses: Counter[str] = field(default_factory=Counter)
    boolean_quota_relaxed: Counter[str] = field(default_factory=Counter)
    capability_counts: Counter[str] = field(default_factory=Counter)

    def as_dict(self, max_attempts: int) -> dict[str, Any]:
        return {
            "attempts": self.attempts,
            "accepted": self.accepted,
            "rejected": self.rejected,
            "max_attempts": max_attempts,
            "reject_reason_counts": dict(sorted(self.reject_reason_counts.items())),
            "family_counts": dict(sorted(self.family_counts.items())),
            "pattern_counts": dict(sorted(self.pattern_counts.items())),
            "rewrite_operator_counts": dict(sorted(self.rewrite_operator_counts.items())),
            "rewrite_step_counts": dict(sorted(self.rewrite_steps.items())),
            "complexity_bands": dict(sorted(self.complexity_bands.items())),
            "crossing_reconciliations": dict(sorted(self.crossing_reconciliations.items())),
            "layout_keys": dict(sorted(self.layout_keys.items())),
            "boolean_answer_counts": {
                family: dict(sorted(counts.items()))
                for family, counts in sorted(self.boolean_answers.items())
            },
            "boolean_quota_misses": dict(sorted(self.boolean_quota_misses.items())),
            "boolean_quota_relaxed": dict(sorted(self.boolean_quota_relaxed.items())),
            "capability_counts": dict(sorted(self.capability_counts.items())),
        }


@dataclass
class AcceptedTask:
    """An accepted task together with all artifacts and validator reports."""

    task: BenchmarkTask
    artifacts: RenderArtifacts
    reports: dict[str, ValidationReport]
    task_report: ValidationReport
    quality: VisualQualityReport


@dataclass
class RunResult:
    """Everything needed for validate/report commands and tests."""

    manifest: dict[str, Any]
    tasks: list[BenchmarkTask]
    pair_tasks: list[BenchmarkTask]
    run_dir: Path


def _reject(stats: GenerationStats, reason: str, *, detail: str = "") -> dict[str, str]:
    stats.rejected += 1
    stats.reject_reason_counts[reason] += 1
    return {"reason": reason, "detail": detail}


def _environment() -> dict[str, str]:
    library_names = (
        "cairosvg",
        "networkx",
        "pillow",
        "pydantic",
        "pyyaml",
        "rich",
        "svgwrite",
        "typer",
    )
    libraries: dict[str, str] = {}
    for name in library_names:
        try:
            libraries[name] = version(name)
        except Exception:  # pragma: no cover - only if a package is missing
            libraries[name] = "unknown"
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "generator_version": GENERATOR_VERSION,
        **libraries,
    }


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(
            json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in records
        ),
        encoding="utf-8",
    )


def _all_ok(reports: dict[str, ValidationReport], task_report: ValidationReport) -> bool:
    return all(report.ok for report in reports.values()) and task_report.ok


def _boolean_class_quota_allows(
    counts_by_family: dict[str, Counter[str]], family: str, answer: bool | int | str
) -> bool:
    """Keep diagnostic Boolean classes within one example when both are feasible."""
    observed = counts_by_family.get(family, Counter())
    true_count = observed.get("true", 0) + int(answer is True)
    false_count = observed.get("false", 0) + int(answer is False)
    return abs(true_count - false_count) <= 1


def _next_boolean_target(counts_by_family: dict[str, Counter[str]], family: str) -> bool | None:
    """Prefer the currently underrepresented class without inventing infeasible targets."""
    observed = counts_by_family.get(family, Counter())
    true_count, false_count = observed.get("true", 0), observed.get("false", 0)
    if true_count > false_count:
        return False
    if false_count > true_count:
        return True
    return None


def _prepare_output_dir(out_dir: Path) -> None:
    """Allow regeneration of a known prior run; refuse to mix with other files."""
    if not out_dir.exists():
        return
    if not out_dir.is_dir():
        raise GenerationError("output_path_not_directory", f"Not a directory: {out_dir}")
    manifest = out_dir / "manifest.json"
    if manifest.is_file():
        for child in (
            "diagrams",
            "graphs",
            "pairs",
            "validations",
            "evaluations",
            "report",
            "manifest.json",
            "manifest.sha256",
            "tasks.jsonl",
            "pairs.jsonl",
            "rejected.jsonl",
            "diversity.json",
            "validation_report.json",
            "visual_quality.json",
        ):
            target = out_dir / child
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists() or target.is_symlink():
                target.unlink()
        return
    if any(out_dir.iterdir()):
        raise GenerationError(
            "output_dir_not_empty",
            "Refusing to mix a new run with unrelated files. Use an empty directory.",
            {"path": str(out_dir)},
        )


def generate_run(config: GeneratorConfig, out_dir: Path) -> RunResult:
    """Generate a complete, validated run under *out_dir*."""
    _prepare_output_dir(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    diagrams_dir = out_dir / "diagrams"
    pairs_dir = out_dir / "pairs"
    validations_dir = out_dir / "validations"
    graphs_dir = out_dir / "graphs"
    for directory in (diagrams_dir, pairs_dir, validations_dir, graphs_dir):
        directory.mkdir(parents=True, exist_ok=True)

    stats = GenerationStats()
    accepted: list[AcceptedTask] = []
    rejected_records: list[dict[str, Any]] = []
    pair_tasks: list[BenchmarkTask] = []
    pair_artifacts: list[RenderArtifacts] = []
    pair_records: list[dict[str, Any]] = []
    quality_reports: dict[str, VisualQualityReport] = {}
    used_diagram_ids: set[str] = set()
    seen_fingerprints: set[str] = set()
    quota = FamilyQuotaState(
        targets=family_targets(config.count, config.families) if config.balance_families else {}
    )

    layout_pair_count = 0
    counterfactual_pair_count = 0
    pending_counterfactual: (
        tuple[QuestionSpec, QuestionSpec, DiagramGraph, tuple[str, ...]] | None
    ) = None
    counterfactual_changes: tuple[str, ...] = ()

    for attempt_index in range(config.max_attempts):
        if stats.accepted >= config.count:
            break
        stats.attempts += 1
        requested_capability = (
            config.target_capabilities[stats.accepted % len(config.target_capabilities)]
            if config.grammar_profile == "diagnostic_v3" and config.target_capabilities
            else None
        )
        candidate_patterns = config.patterns
        if requested_capability is not None:
            targeted_patterns = tuple(
                pattern
                for pattern in PATTERNS_BY_CAPABILITY[requested_capability]
                if pattern in config.patterns
                and not (
                    requested_capability == "layout_invariance"
                    and pattern in COUNTERFACTUAL_PATTERNS
                )
            )
            if targeted_patterns:
                candidate_patterns = targeted_patterns
        target_route_length: int | None = None
        if requested_capability == "multi_hop_connectivity" and config.target_path_lengths:
            target_index = stats.capability_counts[requested_capability]
            target_route_length = config.target_path_lengths[
                target_index % len(config.target_path_lengths)
            ]
            pattern = PatternId.SERIAL_CHAIN
            rewrite_steps = 0
        else:
            pattern = choose_pattern(candidate_patterns, config.seed, attempt_index)
            rewrite_steps = choose_rewrite_steps(
                config.seed,
                attempt_index,
                config.rewrite_steps_min,
                config.rewrite_steps_max,
            )
        if requested_capability == "crossing_junction_discrimination":
            # The reviewed base motifs provide explicit false/true marker
            # cases; current rewrites can invalidate their crossing geometry.
            rewrite_steps = 0
        try:
            composed = compose_graph_detailed(
                pattern,
                seed=config.seed,
                attempt_index=attempt_index,
                rewrite_steps=rewrite_steps,
                max_components=config.max_components,
                operators=config.rewrite_operators,
                grammar_profile=config.grammar_profile,
                route_length_edges=target_route_length,
            )
            graph = composed.graph
            if target_route_length is not None:
                graph = graph.model_copy(
                    update={
                        "metadata": {
                            **graph.metadata,
                            "generation_contract": {
                                "capability_id": requested_capability,
                                "requested_route_length_edges": target_route_length,
                                "achieved_route_length_edges": graph.metadata.get(
                                    "requested_route_length_edges"
                                ),
                            },
                        }
                    }
                )
            if config.grammar_profile == "diagnostic_v3":
                graph = _neutralize_diagnostic_marker_tags(graph, config.seed)
            rewrite_history = [
                record.model_dump(mode="json") for record in composed.rewrite_history
            ]
            rejected_rewrites = [
                record.model_dump(mode="json") for record in composed.rejected_attempts
            ]
        except Exception as exc:
            rejected_records.append(
                {
                    "attempt": attempt_index,
                    "pattern": pattern.value,
                    "requested_capability": requested_capability,
                    **_reject(stats, "graph_composition_failed", detail=str(exc)[:200]),
                }
            )
            continue

        if graph.id in used_diagram_ids:
            rejected_records.append(
                {
                    "attempt": attempt_index,
                    "pattern": pattern.value,
                    "requested_capability": requested_capability,
                    **_reject(stats, "near_duplicate", detail=graph.id),
                }
            )
            continue

        # A rewrite can introduce new line intersections. Reconcile crossings
        # and audit each bounded layout alternative before accepting a graph.
        # Only the chosen layout's report reaches visual_quality.json.
        preferred_value = (
            next_preferred_family(quota.targets, stats.family_counts) if quota.targets else None
        )
        if requested_capability is not None:
            preferred_value = next(
                (
                    family.value
                    for family in CAPABILITY_BY_ID[requested_capability].families
                    if family in config.families
                ),
                preferred_value,
            )
        preferred = QuestionFamily(preferred_value) if preferred_value is not None else None
        if requested_capability is not None:
            targeted_families = CAPABILITY_BY_ID[requested_capability].families
            preferred = next(
                (family for family in targeted_families if family in config.families),
                preferred,
            )
        layout_reasons: list[str] = []
        quota_miss_family: str | None = None
        answer_class_miss: str | None = None
        chosen: (
            tuple[
                DiagramGraph,
                str,
                QuestionSpec,
                RenderArtifacts,
                VisualQualityReport,
                dict[str, ValidationReport],
                CounterfactualSpecs | None,
            ]
            | None
        ) = None

        layout_candidates = (
            ("base",)
            if config.grammar_profile
            in {"industrial_dense_v1", "industrial_dense_v2", "industrial_dense_v3"}
            else LAYOUT_CANDIDATES
        )
        for layout_key in layout_candidates:
            candidate_graph, crossing_status = prepare_graph_geometry(
                graph,
                svg_width=config.svg_width,
                svg_height=config.svg_height,
                font_size=config.font_size,
                layout_key=layout_key,
            )
            if config.grammar_profile == "diagnostic_v3":
                # Geometry reconciliation can discover crossings introduced by
                # rewrites. Neutralize those IDs too, then rebuild geometry so
                # visible labels and model-facing questions share the same
                # answer-independent marker namespace.
                neutral_graph = _neutralize_diagnostic_marker_tags(candidate_graph, config.seed)
                if neutral_graph is not candidate_graph:
                    candidate_graph, crossing_status = prepare_graph_geometry(
                        neutral_graph,
                        svg_width=config.svg_width,
                        svg_height=config.svg_height,
                        font_size=config.font_size,
                        layout_key=layout_key,
                    )
            candidate_counterfactual = None
            if (
                requested_capability == "counterfactual_reasoning"
                and counterfactual_pair_count < MAX_TOPOLOGY_PAIRS
            ):
                cf = make_counterfactual_specs(candidate_graph)
                if cf is not None:
                    candidate_counterfactual = cf

            candidate_spec: QuestionSpec | None
            if candidate_counterfactual is not None:
                candidate_spec = candidate_counterfactual[0]
            elif requested_capability == "counterfactual_reasoning":
                layout_reasons.append(f"{layout_key}:counterfactual_pair_unavailable")
                continue
            else:
                candidate_spec = generate_question(
                    candidate_graph,
                    config.families,
                    seed=config.seed,
                    sample_index=attempt_index,
                    preferred_family=preferred,
                    grammar_profile=config.grammar_profile,
                    target_boolean_answers=(
                        {
                            family: target
                            for family in config.families
                            if (target := _next_boolean_target(stats.boolean_answers, family.value))
                            is not None
                        }
                        if config.grammar_profile == "diagnostic_v3"
                        else None
                    ),
                    allowed_programs=(
                        config.target_programs or PROGRAMS_BY_CAPABILITY[requested_capability]
                        if requested_capability is not None
                        and requested_capability != "layout_invariance"
                        else None
                    ),
                )
            if candidate_spec is None:
                layout_reasons.append(f"{layout_key}:no_applicable_question_family")
                continue
            if (
                requested_capability is not None
                and requested_capability != "layout_invariance"
                and candidate_spec.family not in CAPABILITY_BY_ID[requested_capability].families
            ):
                layout_reasons.append(f"{layout_key}:requested_capability_not_supported")
                continue
            allowed_programs = (
                PROGRAMS_BY_CAPABILITY.get(requested_capability, ())
                if requested_capability is not None
                else ()
            )
            if (
                requested_capability not in {None, "layout_invariance"}
                and candidate_spec.program not in allowed_programs
            ):
                layout_reasons.append(f"{layout_key}:requested_operation_not_supported")
                continue
            if quota.is_retryable_miss(
                candidate_spec.family.value, preferred_value, stats.family_counts
            ):
                quota_miss_family = candidate_spec.family.value
                break
            if (
                (
                    config.grammar_profile == "diagnostic_v3"
                    and candidate_spec.answer_type.value == "boolean"
                    and requested_capability != "counterfactual_reasoning"
                )
                and not _boolean_class_quota_allows(
                    stats.boolean_answers,
                    candidate_spec.family.value,
                    candidate_spec.answer,
                )
                and stats.boolean_quota_misses[candidate_spec.family.value]
                < (MAX_BOOLEAN_QUOTA_MISS_STREAK)
            ):
                answer_class_miss = candidate_spec.family.value
                break

            try:
                candidate_artifacts = render_graph(
                    candidate_graph,
                    svg_width=config.svg_width,
                    svg_height=config.svg_height,
                    font_size=config.font_size,
                    png_width=config.image_width,
                    png_height=config.image_height,
                    profile=config.image_profile,
                    debug_overlays=config.debug_overlays,
                )
            except Exception as exc:
                layout_reasons.append(f"{layout_key}:render_failed:{str(exc)[:80]}")
                continue

            candidate_svg_ref = f"diagrams/{candidate_graph.id}.svg"
            candidate_quality = audit_artifact_quality(
                candidate_artifacts,
                png_width=config.image_width,
                png_height=config.image_height,
                font_size=config.font_size,
                svg_ref=candidate_svg_ref,
            )
            candidate_reports = validate_artifacts(
                candidate_artifacts,
                candidate_spec,
                png_width=config.image_width,
                png_height=config.image_height,
                font_size=config.font_size,
                svg_ref=candidate_svg_ref,
                quality=candidate_quality,
            )
            candidate_failed = sorted(
                {code for report in candidate_reports.values() for code in report.failed_codes()}
            )
            if candidate_failed:
                layout_reasons.append(f"{layout_key}:{candidate_failed[0]}")
                continue
            chosen = (
                candidate_graph,
                crossing_status,
                candidate_spec,
                candidate_artifacts,
                candidate_quality,
                candidate_reports,
                candidate_counterfactual,
            )
            break

        if quota_miss_family is not None:
            quota.record_miss()
            rejected_records.append(
                {
                    "attempt": attempt_index,
                    "pattern": pattern.value,
                    "diagram": graph.id,
                    "requested_capability": requested_capability,
                    **_reject(stats, "family_quota_miss", detail=quota_miss_family),
                }
            )
            continue
        if answer_class_miss is not None:
            stats.boolean_quota_misses[answer_class_miss] += 1
            rejected_records.append(
                {
                    "attempt": attempt_index,
                    "pattern": pattern.value,
                    "diagram": graph.id,
                    "requested_capability": requested_capability,
                    **_reject(stats, "answer_class_quota_miss", detail=answer_class_miss),
                }
            )
            continue
        if chosen is None:
            rejected_records.append(
                {
                    "attempt": attempt_index,
                    "pattern": pattern.value,
                    "diagram": graph.id,
                    "requested_capability": requested_capability,
                    **_reject(stats, "layout_infeasible", detail=";".join(layout_reasons)[:200]),
                }
            )
            continue

        (
            graph,
            crossing_status,
            spec,
            artifacts,
            quality,
            reports,
            pending_counterfactual,
        ) = chosen
        stats.crossing_reconciliations[crossing_status] += 1
        stats.layout_keys[graph.layout_key] += 1
        svg_ref = f"diagrams/{graph.id}.svg"
        quality_reports[svg_ref] = quality

        complexity = compute_complexity(graph, artifacts.geometry)
        provisional_task = build_task(
            graph=graph,
            spec=spec,
            geometry=artifacts.geometry,
            image_ref=f"diagrams/{graph.id}.png",
            svg_hash=artifacts.svg_hash,
            png_hash=artifacts.png_hash,
            seed=config.seed,
            png_width=config.image_width,
            png_height=config.image_height,
            render_profile=config.image_profile,
            rewrite_history=rewrite_history,
            complexity=complexity.as_dict(),
            view_box=artifacts.view_box,
            requested_capability=requested_capability,
        )
        task_report = validate_task(
            provisional_task.to_dict(),
            spec=spec,
            image_ref=provisional_task.image_ref,
            seen_fingerprints=seen_fingerprints,
        )
        if not task_report.ok:
            code = task_report.failed_codes()[0]
            rejected_records.append(
                {
                    "attempt": attempt_index,
                    "pattern": pattern.value,
                    "diagram": graph.id,
                    "requested_capability": requested_capability,
                    **_reject(stats, code),
                }
            )
            continue

        if not _all_ok(reports, task_report):
            continue

        task = provisional_task
        pair_updates: dict[str, str] = {}
        staged_pair_tasks: list[BenchmarkTask] = []
        staged_pair_artifacts: list[RenderArtifacts] = []
        staged_pair_records: list[dict[str, Any]] = []
        staged_pair_quality: list[VisualQualityReport] = []
        if (
            (config.generate_layout_pairs and layout_pair_count < MAX_LAYOUT_PAIRS)
            or requested_capability == "layout_invariance"
        ) and pending_counterfactual is None:
            candidate_pair_id = f"pair-layout-{layout_pair_count + 1:03d}"
            layout_result: PairResult | None = make_layout_variant(
                artifacts, spec, config, candidate_pair_id
            )
            if requested_capability == "layout_invariance" and layout_result is None:
                rejected_records.append(
                    {
                        "attempt": attempt_index,
                        "pattern": pattern.value,
                        "diagram": graph.id,
                        "requested_capability": requested_capability,
                        **_reject(stats, "layout_pair_infeasible"),
                    }
                )
                quality_reports.pop(svg_ref, None)
                continue
            if layout_result is not None:
                variant_ref = f"pairs/{layout_result.task.diagram_id}.svg"
                pair_quality = audit_artifact_quality(
                    layout_result.artifacts,
                    png_width=config.image_width,
                    png_height=config.image_height,
                    font_size=config.font_size,
                    svg_ref=variant_ref,
                )
                if not pair_quality.ok:
                    code = sorted(
                        item.code
                        for item in pair_quality.violations
                        if item.severity.value == "fatal"
                    )[0]
                    rejected_records.append(
                        {
                            "attempt": attempt_index,
                            "pattern": pattern.value,
                            "diagram": graph.id,
                            "requested_capability": requested_capability,
                            **_reject(stats, "pair_visual_quality", detail=code),
                        }
                    )
                    quality_reports.pop(svg_ref, None)
                    continue
                layout_pair_count += 1
                pair_updates.update(
                    {"pair_id": candidate_pair_id, "pair_type": layout_result.pair_type}
                )
                staged_pair_tasks.append(layout_result.task)
                staged_pair_artifacts.append(layout_result.artifacts)
                staged_pair_records.append(
                    _pair_record(
                        candidate_pair_id,
                        task,
                        layout_result,
                        artifacts.graph,
                        graph_hash_equal=True,
                        answer_equal=True,
                    )
                )
                staged_pair_quality.append(pair_quality)

        if pending_counterfactual is not None and counterfactual_pair_count < MAX_TOPOLOGY_PAIRS:
            base_spec, variant_spec, mutated_graph, changed_edges = pending_counterfactual
            if base_spec == spec:
                candidate_pair_id = f"pair-topology-{counterfactual_pair_count + 1:03d}"
                cf_result = make_counterfactual_variant(
                    mutated_graph,
                    variant_spec,
                    config,
                    candidate_pair_id,
                    changed_edges,
                    view_box=artifacts.view_box,
                )
                variant_ref = f"pairs/{cf_result.task.diagram_id}.svg"
                pair_quality = audit_artifact_quality(
                    cf_result.artifacts,
                    png_width=config.image_width,
                    png_height=config.image_height,
                    font_size=config.font_size,
                    svg_ref=variant_ref,
                )
                if not pair_quality.ok:
                    code = sorted(
                        item.code
                        for item in pair_quality.violations
                        if item.severity.value == "fatal"
                    )[0]
                    rejected_records.append(
                        {
                            "attempt": attempt_index,
                            "pattern": pattern.value,
                            "diagram": graph.id,
                            "requested_capability": requested_capability,
                            **_reject(stats, "pair_visual_quality", detail=code),
                        }
                    )
                    quality_reports.pop(svg_ref, None)
                    continue
                counterfactual_pair_count += 1
                counterfactual_changes = (*counterfactual_changes, *changed_edges)
                pair_updates.update(
                    {"pair_id": candidate_pair_id, "pair_type": cf_result.pair_type}
                )
                staged_pair_tasks.append(cf_result.task)
                staged_pair_artifacts.append(cf_result.artifacts)
                staged_pair_records.append(
                    _pair_record(
                        candidate_pair_id,
                        task,
                        cf_result,
                        artifacts.graph,
                        graph_hash_equal=False,
                        answer_equal=False,
                    )
                )
                staged_pair_quality.append(pair_quality)

        if pair_updates:
            task = task.model_copy(update=pair_updates)
        pair_tasks.extend(staged_pair_tasks)
        pair_artifacts.extend(staged_pair_artifacts)
        pair_records.extend(staged_pair_records)
        for report in staged_pair_quality:
            quality_reports[report.rendered_svg] = report

        svg_path = diagrams_dir / f"{graph.id}.svg"
        png_path = diagrams_dir / f"{graph.id}.png"
        graph_path = graphs_dir / f"{graph.id}.json"
        svg_path.write_text(artifacts.svg_text, encoding="utf-8")
        png_path.write_bytes(artifacts.png_bytes)
        graph_path.write_text(
            json.dumps(graph.model_dump(mode="json"), ensure_ascii=False, sort_keys=True),
            encoding="utf-8",
        )

        combined_report = {
            "task_id": task.task_id,
            "diagram_id": graph.id,
            "layers": {name: report.to_dict() for name, report in reports.items()},
            "task": task_report.to_dict(),
            "rewrite_history": rewrite_history,
            "rewrite_rejected_attempts": rejected_rewrites,
            "complexity": complexity.as_dict(),
            "layout_diagnostics": dict(sorted(artifacts.geometry.diagnostics.items())),
            "accepted": True,
        }
        (validations_dir / f"{task.task_id}.json").write_text(
            json.dumps(combined_report, ensure_ascii=False, sort_keys=True, indent=2),
            encoding="utf-8",
        )

        accepted.append(
            AcceptedTask(
                task=task,
                artifacts=artifacts,
                reports=reports,
                task_report=task_report,
                quality=quality,
            )
        )
        if spec.answer_type.value == "boolean":
            family_answers = stats.boolean_answers.setdefault(spec.family.value, Counter())
            family_answers[str(spec.answer).lower()] += 1
            if stats.boolean_quota_misses[spec.family.value] >= MAX_BOOLEAN_QUOTA_MISS_STREAK:
                stats.boolean_quota_relaxed[spec.family.value] += 1
            stats.boolean_quota_misses[spec.family.value] = 0
        used_diagram_ids.add(graph.id)
        stats.accepted += 1
        if requested_capability is not None:
            stats.capability_counts[requested_capability] += 1
        quota.record_acceptance()
        stats.family_counts[spec.family.value] += 1
        stats.pattern_counts[pattern.value] += 1
        stats.rewrite_steps[rewrite_steps] += 1
        stats.complexity_bands[complexity.band] += 1
        for record in composed.rewrite_history:
            stats.rewrite_operator_counts[record.operator] += 1

    if stats.accepted < config.count:
        raise GenerationError(
            "attempt_budget_exhausted",
            f"Generated {stats.accepted}/{config.count} accepted tasks in "
            f"{stats.attempts}/{config.max_attempts} attempts.",
            {
                "reject_reason_counts": dict(sorted(stats.reject_reason_counts.items())),
            },
        )

    for pair_task, artifact in zip(pair_tasks, pair_artifacts, strict=True):
        stem = pair_task.image_ref.rsplit("/", 1)[-1].removesuffix(".png")
        (pairs_dir / f"{stem}.svg").write_text(artifact.svg_text, encoding="utf-8")
        (pairs_dir / f"{stem}.png").write_bytes(artifact.png_bytes)
        (graphs_dir / f"{stem}.json").write_text(
            json.dumps(
                artifact.graph.model_dump(mode="json"),
                ensure_ascii=False,
                sort_keys=True,
            ),
            encoding="utf-8",
        )

    return _finalize(
        config=config,
        out_dir=out_dir,
        stats=stats,
        accepted=accepted,
        pair_tasks=pair_tasks,
        pair_records=pair_records,
        rejected_records=rejected_records,
        counterfactual_changes=counterfactual_changes,
        quota=quota,
        quality_reports=quality_reports,
    )


def _connection_detail(connection: Connection) -> dict[str, object]:
    """Serialize one exact semantic edge for a persisted pair diff."""
    return {
        "id": connection.id,
        "kind": connection.kind.value,
        "source": {"kind": connection.source.kind, "id": connection.source.id},
        "target": {"kind": connection.target.kind, "id": connection.target.id},
        "design_direction": connection.design_direction,
        "service": connection.service,
    }


def _exact_graph_diff(base: DiagramGraph, variant: DiagramGraph) -> dict[str, object]:
    """Persist exact removed/added edges and node sets, never a prose summary."""
    base_edges = {edge.id: edge for edge in base.connections}
    variant_edges = {edge.id: edge for edge in variant.connections}
    removed = sorted(set(base_edges) - set(variant_edges))
    added = sorted(set(variant_edges) - set(base_edges))
    base_components = {item.id for item in base.components}
    variant_components = {item.id for item in variant.components}
    base_junctions = {item.id for item in base.junctions}
    variant_junctions = {item.id for item in variant.junctions}
    return {
        "removed_connections": [_connection_detail(base_edges[key]) for key in removed],
        "added_connections": [_connection_detail(variant_edges[key]) for key in added],
        "removed_component_ids": sorted(base_components - variant_components),
        "added_component_ids": sorted(variant_components - base_components),
        "removed_junction_ids": sorted(base_junctions - variant_junctions),
        "added_junction_ids": sorted(variant_junctions - base_junctions),
    }


def _pair_record(
    pair_id: str,
    base_task: BenchmarkTask,
    result: PairResult,
    base_graph: DiagramGraph,
    *,
    graph_hash_equal: bool,
    answer_equal: bool,
) -> dict[str, Any]:
    variant_task = result.task
    return {
        "pair_id": pair_id,
        "pair_type": result.pair_type,
        "base_task_id": base_task.task_id,
        "variant_task_id": variant_task.task_id,
        "base_graph_hash": base_task.provenance.get("graph_hash"),
        "variant_graph_hash": variant_task.provenance.get("graph_hash"),
        "graph_hash_equal": graph_hash_equal,
        "answer_equal": answer_equal,
        "base_answer": base_task.answer,
        "variant_answer": variant_task.answer,
        "changed_edge_ids": list(result.changed_edge_ids),
        "base_image_ref": base_task.image_ref,
        "variant_image_ref": variant_task.image_ref,
        "base_png_hash": base_task.provenance.get("png_hash"),
        "variant_png_hash": variant_task.provenance.get("png_hash"),
        "base_svg_hash": base_task.provenance.get("svg_hash"),
        "variant_svg_hash": variant_task.provenance.get("svg_hash"),
        "base_view_box": base_task.provenance.get("view_box"),
        "variant_view_box": variant_task.provenance.get("view_box"),
        "exact_graph_diff": _exact_graph_diff(base_graph, result.artifacts.graph),
    }


def _layout_diagnostics_summary(entries: list[AcceptedTask]) -> dict[str, int]:
    """Aggregate bounded-search work units from accepted layout diagnostics."""
    totals: Counter[str] = Counter()
    occurrences: Counter[str] = Counter()
    numeric_keys = (
        "candidate_evaluations",
        "candidate_rejections",
        "astar_expansions",
        "label_retries",
        "routing_work_units",
    )
    list_keys = (
        "astar_fallbacks",
        "hard_conflict_edges",
        "label_conflicts",
        "stale_waypoints_discarded",
    )
    for entry in entries:
        diagnostics = entry.artifacts.geometry.diagnostics
        for key in numeric_keys:
            value = diagnostics.get(key, 0)
            if isinstance(value, int):
                totals[key] += value
        for key in list_keys:
            value = diagnostics.get(key, ())
            if isinstance(value, (list, tuple)):
                occurrences[key] += len(value)
    return {
        **{key: totals[key] for key in numeric_keys},
        **{f"{key}_count": occurrences[key] for key in list_keys},
    }


def _finalize(
    *,
    config: GeneratorConfig,
    out_dir: Path,
    stats: GenerationStats,
    accepted: list[AcceptedTask],
    pair_tasks: list[BenchmarkTask],
    pair_records: list[dict[str, Any]],
    rejected_records: list[dict[str, Any]],
    counterfactual_changes: tuple[str, ...],
    quota: FamilyQuotaState,
    quality_reports: dict[str, VisualQualityReport],
) -> RunResult:
    tasks = [entry.task for entry in accepted]
    _write_jsonl(out_dir / "tasks.jsonl", [task.to_dict() for task in tasks])
    _write_jsonl(out_dir / "pairs.jsonl", [task.to_dict() for task in pair_tasks])
    _write_jsonl(out_dir / "rejected.jsonl", rejected_records)

    fatal_by_code: Counter[str] = Counter()
    for report in quality_reports.values():
        fatal_by_code.update(
            item.code for item in report.violations if item.severity.value == "fatal"
        )
    fatal_total = sum(fatal_by_code.values())
    raw_box_contacts = sum(report.raw_box_segment_contacts for report in quality_reports.values())
    authorized_contacts = sum(
        report.authorized_port_contacts for report in quality_reports.values()
    )
    pixel_scales_x = [report.pixel_scale_x for report in quality_reports.values()]
    pixel_scales_y = [report.pixel_scale_y for report in quality_reports.values()]
    visual_quality_payload: dict[str, Any] = {
        "schema_version": "1.0",
        "profile": config.image_profile,
        "pixel_scale_method": "per-diagram saved SVG viewBox at delivered PNG size",
        "pixel_scale": {
            "min_x": min(pixel_scales_x, default=0.0),
            "max_x": max(pixel_scales_x, default=0.0),
            "min_y": min(pixel_scales_y, default=0.0),
            "max_y": max(pixel_scales_y, default=0.0),
        },
        "aggregate": {
            "images": len(quality_reports),
            "classified_fatal_violations": fatal_total,
            "raw_box_segment_contacts": raw_box_contacts,
            "raw_segment_pair_intersections": sum(
                report.raw_segment_pair_intersections for report in quality_reports.values()
            ),
            "authorized_port_contacts": authorized_contacts,
            "declared_crossings": sum(
                report.declared_crossings for report in quality_reports.values()
            ),
            "fatal_counts_by_code": dict(sorted(fatal_by_code.items())),
            "zero_fatal": not fatal_by_code,
        },
        "images": [report.to_dict() for _, report in sorted(quality_reports.items())],
    }
    (out_dir / "visual_quality.json").write_bytes(
        json.dumps(visual_quality_payload, ensure_ascii=False, sort_keys=True, indent=2).encode(
            "utf-8"
        )
    )

    semantic_hashes = sorted(task.semantic_hash() for task in tasks)
    render_hashes = sorted(entry.artifacts.png_hash for entry in accepted)
    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "generator_version": GENERATOR_VERSION,
        "config": config.snapshot(),
        "counts": stats.as_dict(config.max_attempts),
        "pairs": pair_records,
        "rewrites": {
            "rule_profile": RULE_PROFILE,
            "operator_counts": dict(sorted(stats.rewrite_operator_counts.items())),
            "steps_histogram": dict(sorted(stats.rewrite_steps.items())),
            "complexity_bands": dict(sorted(stats.complexity_bands.items())),
        },
        "family_quota": {
            "enabled": config.balance_families,
            "targets": dict(sorted(quota.targets.items())),
            "achieved": dict(sorted(stats.family_counts.items())),
            "families_met": sum(
                1
                for family, target in quota.targets.items()
                if stats.family_counts.get(family, 0) >= target
            ),
        },
        "counterfactual_changed_edge_ids": list(counterfactual_changes),
        "visual_quality": {
            "images": len(quality_reports),
            "classified_fatal_violations": fatal_total,
            "raw_box_segment_contacts": raw_box_contacts,
            "authorized_port_contacts": authorized_contacts,
            "fatal_counts_by_code": dict(sorted(fatal_by_code.items())),
            "zero_fatal": not fatal_by_code,
        },
        "layout_diagnostics": _layout_diagnostics_summary(accepted),
        "diversity": {
            # Kept for backward compatibility; this counts tag-bearing hashes.
            "distinct_graphs": len({task.provenance.get("graph_hash") for task in tasks}),
            "distinct_question_families": len({task.question_family for task in tasks}),
            "distinct_patterns": len(stats.pattern_counts),
            **diversity_summary(
                [entry.artifacts.graph for entry in accepted],
                graph_hashes=[task.provenance.get("graph_hash", "") for task in tasks],
                representative_ids=[task.task_id for task in tasks],
            ),
        },
        "canonical": {
            "semantic_hash": canonical_hash(semantic_hashes),
            "render_hash": canonical_hash(render_hashes),
            "content_includes_timestamps": False,
        },
        "environment": _environment(),
    }
    # Write canonical bytes explicitly: text-mode write_text translates "\n" to
    # "\r\n" on Windows, which would make the self-hash platform-dependent.
    manifest_bytes = json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode(
        "utf-8"
    )
    (out_dir / "manifest.json").write_bytes(manifest_bytes)
    # JSON object keys are strings on disk. Normalize through JSON before
    # hashing so integer-keyed histograms use the same lexical sort order in
    # generation and later verification.
    normalized_manifest = json.loads(manifest_bytes.decode("utf-8"))
    normalized_bytes = json.dumps(
        normalized_manifest, ensure_ascii=False, sort_keys=True, indent=2
    ).encode("utf-8")
    manifest["manifest_sha256"] = sha256_hex(normalized_bytes)
    (out_dir / "manifest.json").write_bytes(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    )
    return RunResult(
        manifest=manifest,
        tasks=tasks,
        pair_tasks=pair_tasks,
        run_dir=out_dir,
    )


def load_tasks(run_dir: Path) -> list[BenchmarkTask]:
    """Load accepted tasks from an existing run."""
    from pidfactory.task_schema import BenchmarkTask as TaskModel

    records = [
        json.loads(line)
        for line in (run_dir / "tasks.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return [TaskModel.model_validate(record) for record in records]


def load_pair_tasks(run_dir: Path) -> list[BenchmarkTask]:
    """Load scored pair variants from an existing run."""
    from pidfactory.task_schema import BenchmarkTask as TaskModel

    path = run_dir / "pairs.jsonl"
    if not path.is_file():
        return []
    records = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    return [TaskModel.model_validate(record) for record in records]


def load_manifest(run_dir: Path) -> dict[str, Any]:
    """Load and minimally check a run manifest."""
    path = run_dir / "manifest.json"
    if not path.is_file():
        raise GenerationError("manifest_missing", "manifest.json not found in run directory.")
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if loaded.get("schema_version") != "1.0":
        raise GenerationError("manifest_unsupported", "Unsupported manifest schema version.")
    return loaded


__all__ = [
    "AcceptedTask",
    "GenerationStats",
    "RunResult",
    "generate_run",
    "load_manifest",
    "load_tasks",
]
