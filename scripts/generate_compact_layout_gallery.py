#!/usr/bin/env python3
"""Generate offline, validated matched layout examples with bounded retries."""

from __future__ import annotations

import argparse
import json
import time
from html import escape
from math import ceil
from pathlib import Path
from typing import Any, cast

from PIL import Image, ImageDraw, ImageOps

from pidfactory.domain.industrial_network import (
    IndustrialArchitecture,
    build_industrial_region_network_v4,
)
from pidfactory.oracle import make_multi_constraint_route_question
from pidfactory.pipeline import render_graph, validate_artifacts

ARCHITECTURES: tuple[IndustrialArchitecture, ...] = (
    "separation_recovery",
    "pump_distribution",
)
BANDS = (("small", 25), ("medium", 50), ("large", 100))


def _json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def _raster_width(canvas_width: int) -> int:
    """Keep 17-unit source labels at least 14 pixels at nominal canvas scale."""
    return max(3200, ceil(canvas_width * 14 / 17))


def _html(output: Path, records: list[dict[str, Any]]) -> None:
    figures = []
    for record in records:
        label = escape(
            f"{record['architecture']} · {record['components']} objects · seed {record['seed']}"
        )
        figures.append(
            f"<h2>{label}</h2><p>Logical canvas area reduction: "
            f"{record['logical_area_reduction']:.1%}</p><div class='pair'>"
        )
        for profile in ("legacy", "compact_v1"):
            path = escape(record[profile]["png"], quote=True)
            figures.append(
                f"<figure><figcaption>{profile}</figcaption>"
                f"<a href='{path}'><img loading='lazy' src='{path}' alt='{profile}'></a></figure>"
            )
        figures.append("</div>")
    (output / "index.html").write_text(
        "<!doctype html><html lang='en'><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>Compact P&amp;ID layout comparison</title>"
        "<style>body{font:16px/1.5 system-ui;margin:24px;background:#fafafa}"
        ".pair{display:flex;gap:16px}figure{margin:0;width:50%}img{width:100%;background:white}"
        "@media(max-width:700px){.pair{display:block}figure{width:100%}}</style>"
        "<h1>Compact P&amp;ID layouts: first increment</h1>"
        "<p>Both layouts pass all six implemented validation layers. Click to inspect native images. "
        "Matched graphs and PNG widths; heights vary. These are not equal pixel budgets. "
        "No model inference or question-generator upgrade is claimed.</p>"
        + "".join(figures)
        + "</html>",
        encoding="utf-8",
    )


def _sheet(output: Path, records: list[dict[str, Any]]) -> None:
    width, height = 1200, 1000
    sheet = Image.new("RGB", (width * 2, height * len(records)), "white")
    draw = ImageDraw.Draw(sheet)
    for row, record in enumerate(records):
        for col, profile in enumerate(("legacy", "compact_v1")):
            draw.text(
                (col * width + 16, row * height + 12),
                f"{profile} | {record['architecture']} | {record['components']} objects"
                f" | seed {record['seed']}",
                fill="#152030",
            )
            with Image.open(output / record[profile]["png"]) as image:
                thumb = ImageOps.contain(image.convert("RGB"), (width - 32, height - 60))
            sheet.paste(
                thumb,
                (col * width + (width - thumb.width) // 2, row * height + 45),
            )
    sheet.save(output / "comparison.png")


def generate(output: Path, *, seed: int, samples: int, max_attempts: int) -> dict[str, Any]:
    """Write fresh evidence; never overwrite a run or relax an acceptance gate."""
    if not 1 <= samples <= 3 or not 1 <= max_attempts <= 8:
        raise ValueError("samples must be 1..3 and max_attempts must be 1..8")
    output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    records: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    deficits: list[dict[str, Any]] = []

    def checkpoint(complete: bool = False) -> dict[str, Any]:
        manifest = {
            "layout_profile": "compact_v1",
            "seed": seed,
            "samples_per_cell": samples,
            "max_attempts_per_cell": max_attempts,
            "requested_pairs": len(BANDS) * len(ARCHITECTURES) * samples,
            "accepted_pairs": len(records),
            "deficits": deficits,
            "rejected_attempts": rejected,
            "records": records,
            "wall_seconds": round(time.monotonic() - started, 3),
            "complete": complete,
            "inference_performed": False,
            "comparison_policy": "Same graph, font and adaptive PNG width (nominal text >=14px); height follows each canvas aspect. Not equal pixel budgets.",
            "question_policy": "Existing oracle used only as artifact validation witness; question sampling unchanged.",
        }
        _json(output / "manifest.json", manifest)
        return manifest

    checkpoint()
    for band_index, (band, count) in enumerate(BANDS):
        for architecture_index, architecture in enumerate(ARCHITECTURES):
            for sample in range(samples):
                accepted = False
                cell = {"band": band, "architecture": architecture, "sample": sample}
                for attempt in range(max_attempts):
                    case_seed = (
                        seed
                        + band_index * 10007
                        + architecture_index * 1009
                        + sample * 100003
                        + attempt * 97409
                    )
                    variants: dict[str, Any] = {}
                    try:
                        graphs = {
                            profile: build_industrial_region_network_v4(
                                case_seed,
                                target_components=count,
                                architecture=architecture,
                                layout_profile=cast(Any, profile),
                            )
                            for profile in ("compact_v1", "legacy")
                        }
                        png_width = _raster_width(
                            max(
                                cast(dict[str, int], graph.metadata["grid"])["canvas_width_hint"]
                                for graph in graphs.values()
                            )
                        )
                        for profile, graph in graphs.items():
                            chains = cast(
                                list[dict[str, Any]], graph.metadata["instrumentation_chains"]
                            )
                            chain = chains[0]
                            question = make_multi_constraint_route_question(
                                graph,
                                source_id="INLET",
                                target_id="OUTLET",
                                required_ids=(chain["vessel_id"],),
                                excluded_ids=(chain["control_valve_id"],),
                            )
                            grid = cast(dict[str, Any], graph.metadata["grid"])
                            svg_width, svg_height = (
                                grid["canvas_width_hint"],
                                grid["canvas_height_hint"],
                            )
                            png_height = round(png_width * svg_height / svg_width)
                            artifacts = render_graph(
                                graph,
                                svg_width=svg_width,
                                svg_height=svg_height,
                                font_size=17,
                                png_width=png_width,
                                png_height=png_height,
                                profile="industrial_cad",
                            )
                            reports = validate_artifacts(
                                artifacts,
                                question,
                                png_width=png_width,
                                png_height=png_height,
                                font_size=17,
                                svg_ref="diagram.svg",
                            )
                            failures = {
                                name: report.failed_codes()
                                for name, report in reports.items()
                                if not report.ok
                            }
                            if failures:
                                rejected.append(
                                    {
                                        **cell,
                                        "seed": case_seed,
                                        "profile": profile,
                                        "failures": failures,
                                    }
                                )
                                break
                            variants[profile] = (graph, question, artifacts, reports, png_height)
                        if len(variants) != 2:
                            continue
                        legacy_graph = variants["legacy"][0]
                        compact_graph = variants["compact_v1"][0]
                        if legacy_graph.canonical_dict() != compact_graph.canonical_dict():
                            raise RuntimeError("layout changed semantic graph content")
                        if variants["legacy"][1] != variants["compact_v1"][1]:
                            raise RuntimeError("layout changed validation question or answer")
                        record: dict[str, Any] = {
                            **cell,
                            "seed": case_seed,
                            "components": count,
                            "semantic_graph_equal": True,
                        }
                        for profile, (
                            graph,
                            question,
                            artifacts,
                            reports,
                            png_height,
                        ) in variants.items():
                            relative = Path(f"{band}-{architecture}-{sample}") / profile
                            folder = output / relative
                            folder.mkdir(parents=True)
                            (folder / "diagram.png").write_bytes(artifacts.png_bytes)
                            (folder / "diagram.svg").write_text(
                                artifacts.svg_text, encoding="utf-8"
                            )
                            _json(folder / "graph.json", graph.model_dump(mode="json"))
                            _json(
                                folder / "validation.json",
                                {
                                    name: report.model_dump(mode="json")
                                    for name, report in reports.items()
                                },
                            )
                            _json(
                                output / "private" / relative / "question.json",
                                question.model_dump(mode="json"),
                            )
                            grid = graph.metadata["grid"]
                            record[profile] = {
                                "png": str(relative / "diagram.png"),
                                "png_sha256": artifacts.png_hash,
                                "svg_sha256": artifacts.svg_hash,
                                "logical_area": grid["canvas_width_hint"]
                                * grid["canvas_height_hint"],
                                "png_size": [png_width, png_height],
                                "validation_layers": {
                                    name: report.ok for name, report in reports.items()
                                },
                            }
                        record["logical_area_reduction"] = round(
                            1
                            - record["compact_v1"]["logical_area"]
                            / record["legacy"]["logical_area"],
                            4,
                        )
                        records.append(record)
                        print(
                            json.dumps(
                                {
                                    **cell,
                                    "accepted_seed": case_seed,
                                    "area_reduction": record["logical_area_reduction"],
                                }
                            ),
                            flush=True,
                        )
                        accepted = True
                        break
                    except (ValueError, RuntimeError) as error:
                        rejected.append({**cell, "seed": case_seed, "error": str(error)})
                if not accepted:
                    deficits.append(cell)
                checkpoint()
    manifest = checkpoint(complete=True)
    if records:
        _html(output, records)
        _sheet(output, records)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=620)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--max-attempts", type=int, default=4)
    args = parser.parse_args()
    result = generate(
        args.output, seed=args.seed, samples=args.samples, max_attempts=args.max_attempts
    )
    print(json.dumps({key: result[key] for key in ("accepted_pairs", "deficits", "wall_seconds")}))
    raise SystemExit(1 if result["deficits"] else 0)


if __name__ == "__main__":
    main()
