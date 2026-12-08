"""Shared fixtures for fast, offline tests."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from pidfactory.canonical import canonical_hash, sha256_hex
from pidfactory.config import GeneratorConfig
from pidfactory.domain.grammar import compose_graph
from pidfactory.domain.schema import DiagramGraph, PatternId, QuestionFamily
from pidfactory.oracle import QuestionSpec, generate_question
from pidfactory.pipeline import RenderArtifacts, render_graph
from pidfactory.tasks import RunResult, generate_run


@dataclass(frozen=True)
class RenderedCase:
    """A semantic graph, a valid question and its real rendered artifacts."""

    graph: DiagramGraph
    artifacts: RenderArtifacts
    spec: QuestionSpec


@pytest.fixture
def make_rendered_case() -> Callable[[PatternId, int, int], RenderedCase]:
    """Build a real rendered case for one pattern/seed/attempt combination."""

    def _make(pattern: PatternId, seed: int = 42, attempt: int = 0) -> RenderedCase:
        graph = compose_graph(pattern, seed=seed, attempt_index=attempt)
        spec = generate_question(
            graph,
            tuple(QuestionFamily),
            seed=seed,
            sample_index=attempt,
        )
        assert spec is not None
        config = GeneratorConfig(seed=seed, count=1, output_dir="")
        artifacts = render_graph(
            graph,
            svg_width=config.svg_width,
            svg_height=config.svg_height,
            font_size=config.font_size,
            png_width=config.image_width,
            png_height=config.image_height,
        )
        return RenderedCase(graph=graph, artifacts=artifacts, spec=spec)

    return _make


@pytest.fixture(scope="session")
def cached_generate_run(tmp_path_factory: pytest.TempPathFactory) -> Callable[..., RunResult]:
    """Generate each deterministic test run once, then copy it for isolated mutations.

    Saved-run corruption tests exercise verification against the copied bytes;
    regenerating the same seed/configuration for every mutation adds cost without
    increasing coverage. Each copy receives its own output path and valid
    manifest self-hash.
    """
    cache_root = tmp_path_factory.mktemp("pidfactory-generated-runs")
    cache: dict[str, tuple[Path, RunResult]] = {}

    def _generate(config: GeneratorConfig, out: Path) -> RunResult:
        normalized = config.snapshot()
        normalized["output_dir"] = ""
        key = canonical_hash(normalized)
        if key not in cache:
            template = cache_root / key
            template_config = config.model_copy(update={"output_dir": str(template)})
            cache[key] = (template, generate_run(template_config, template))

        template, original = cache[key]
        shutil.copytree(template, out)
        manifest: dict[str, Any] = json.loads((out / "manifest.json").read_bytes())
        manifest["config"]["output_dir"] = str(out)
        manifest.pop("manifest_sha256", None)
        manifest_bytes = json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode(
            "utf-8"
        )
        manifest["manifest_sha256"] = sha256_hex(manifest_bytes)
        (out / "manifest.json").write_bytes(
            json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
        )
        return RunResult(
            manifest=manifest,
            tasks=deepcopy(original.tasks),
            pair_tasks=deepcopy(original.pair_tasks),
            run_dir=out,
        )

    return _generate
