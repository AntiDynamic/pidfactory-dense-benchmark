"""Offline mock evaluation, real scoring pipeline, and guarded live-provider gate."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from pidfactory.canonical import canonical_hash
from pidfactory.errors import ProviderError
from pidfactory.local_vlm import (
    LOCAL_PROMPT_VERSION,
    build_local_prompt,
)
from pidfactory.model_io import (
    INPUT_CONDITION_CONTRACT_VERSION,
    InputCondition,
    ModelFacingRequest,
    ModelProvider,
    ProviderResponse,
    image_input_evidence,
    model_request_for_task,
    neutral_graph_evidence,
)
from pidfactory.oracle import (
    AnswerType,
    ScalarAnswer,
    answer_matches,
    normalize_answer,
    question_spec_from_task,
)
from pidfactory.task_schema import BenchmarkTask

REAL_MODEL_LABELS = frozenset({"LOCAL", "LIVE", "OPENAI_PAID_API", "GEMINI_FREE_TIER_ASSUMED"})


class ScoreState(StrEnum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    ABSTAIN = "abstain"
    INVALID_RESPONSE = "invalid_response"
    REQUEST_ERROR = "request_error"
    UNSCORABLE = "unscorable"
    NOT_RUN = "not_run"


class MockAdapter:
    """Deterministic fake adapter exercising every scoring branch."""

    model = "mock/deterministic-v1"
    label = "MOCK"

    @property
    def metadata(self) -> dict[str, Any]:
        return {"provider": "mock", "model": self.model}

    def answer(
        self,
        task: BenchmarkTask,
        *,
        index: int,
        prompt_version: str = "v1",
    ) -> ProviderResponse:
        branch = index % 5
        if branch == 0:
            value: object = task.answer
            raw = json.dumps({"answer": value, "confidence": None})
        elif branch == 1:
            value = _wrong_answer(task.answer, task.answer_type)
            raw = json.dumps({"answer": value, "confidence": None})
        elif branch == 2:
            value = None
            raw = json.dumps({"answer": "ABSTAIN", "confidence": None})
        elif branch == 3:
            value = None
            raw = "this is not JSON"
        else:
            value = None
            raw = json.dumps({"error": "simulated_request_error"})
            return ProviderResponse(
                raw_response=raw,
                parsed_answer=value,
                status="error",
                model=self.model,
                token_usage={"input": 0, "output": 0},
                estimated_cost_usd=0.0,
            )
        return ProviderResponse(
            raw_response=raw,
            parsed_answer=value,
            status="abstain" if branch == 2 else "ok",
            model=self.model,
            token_usage={"input": 0, "output": 0},
            estimated_cost_usd=0.0,
        )


class LiveProviderAdapter:
    """Explicitly guarded network adapter with optional billable usage."""

    label = "LIVE"
    billable = True

    def __init__(
        self,
        *,
        provider: str,
        model: str,
        allow_network: bool,
        allow_spend: bool,
        max_usd: float | None,
        billable: bool = True,
    ) -> None:
        if not allow_network or (billable and not allow_spend):
            raise ProviderError(
                "live_provider_not_permitted",
                "Billable live providers require --allow-network and --allow-spend.",
                {"provider": provider, "model": model, "max_usd": max_usd},
            )
        if max_usd is not None and max_usd <= 0:
            raise ProviderError(
                "provider_settings_invalid", "If provided, --max-usd must be greater than zero."
            )
        if not billable and (allow_spend or max_usd is not None):
            raise ProviderError(
                "free_tier_settings_invalid",
                "The free-tier adapter does not accept spend authorization or a spend cap.",
                {"provider": provider, "model": model, "max_usd": max_usd},
            )
        self.provider = provider
        self.model = model
        self.max_usd = max_usd
        self.billable = billable

    @property
    def metadata(self) -> dict[str, Any]:
        return {"provider": self.provider, "model": self.model, "label": self.label}

    def answer(self, request: ModelFacingRequest, *, index: int) -> ProviderResponse:
        del request, index
        raise ProviderError(
            "live_provider_adapter_unavailable",
            f"No official {self.provider} SDK adapter is bundled in this offline build.",
            {"provider": self.provider, "model": self.model},
        )


EvaluationAdapter = MockAdapter | ModelProvider


def _adapter_label(adapter: EvaluationAdapter) -> str:
    return adapter.label


def _answer_task(
    adapter: EvaluationAdapter,
    task: BenchmarkTask,
    *,
    run_dir: Path,
    index: int,
    deadline: float | None = None,
) -> ProviderResponse:
    if isinstance(adapter, MockAdapter):
        return adapter.answer(task, index=index)
    request = model_request_for_task(
        task,
        run_dir=run_dir,
        generation_settings=getattr(
            adapter, "generation_settings", {"temperature": 0.0, "seed": 42, "max_tokens": 96}
        ),
        input_condition=getattr(adapter, "input_condition", InputCondition.IMAGE_QUESTION),
        prompt_version=getattr(adapter, "prompt_version", LOCAL_PROMPT_VERSION),
    )
    original_timeouts = {
        name: getattr(adapter, name)
        for name in ("request_timeout", "startup_timeout")
        if isinstance(getattr(adapter, name, None), int | float)
    }
    if deadline is not None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ProviderError("evaluation_time_budget_exhausted", "No request time remains.")
        for name, original_timeout in original_timeouts.items():
            setattr(adapter, name, min(float(original_timeout), remaining))
    try:
        return adapter.answer(request, index=index)
    finally:
        for name, original_timeout in original_timeouts.items():
            setattr(adapter, name, original_timeout)


def _wrong_answer(answer: ScalarAnswer, answer_type: str) -> ScalarAnswer:
    if answer_type == "boolean":
        return not bool(answer)
    if answer_type == "integer":
        return int(answer) + 1
    return f"WRONG-{answer}"


def score_response(task: BenchmarkTask, response: ProviderResponse) -> ScoreState:
    """Map an adapter response to an explicit scoring state."""
    if response.status == ScoreState.NOT_RUN.value:
        return ScoreState.NOT_RUN
    if response.status not in {"ok", "abstain"}:
        return ScoreState.REQUEST_ERROR
    if task.validation.get("status") != "passed":
        return ScoreState.UNSCORABLE
    if response.status == "abstain":
        return ScoreState.ABSTAIN
    if response.parsed_answer is None:
        try:
            raw_value = json.loads(response.raw_response)
        except json.JSONDecodeError:
            raw_value = None
        if (
            isinstance(raw_value, dict)
            and isinstance(raw_value.get("answer"), str)
            and raw_value["answer"].strip().upper() == "ABSTAIN"
        ):
            return ScoreState.ABSTAIN
        return ScoreState.INVALID_RESPONSE
    try:
        answer_type = AnswerType(task.answer_type)
        normalized = normalize_answer(response.parsed_answer, answer_type)
    except ValueError:
        return ScoreState.INVALID_RESPONSE
    if not answer_matches(question_spec_from_task(task), normalized):
        return ScoreState.INCORRECT
    return ScoreState.CORRECT


def build_prompt(task_or_question: BenchmarkTask | str, *, prompt_version: str = "v1") -> str:
    """Build the model-facing prompt; never include task_id, answer or oracle."""
    if prompt_version != "v1":
        raise ProviderError("prompt_version_unsupported", "Only prompt v1 is implemented.")
    question = (
        task_or_question.question
        if isinstance(task_or_question, BenchmarkTask)
        else task_or_question
    )
    return (
        "You are answering a question about the provided engineering diagram.\n"
        "Use only the image and the question. The drawing is synthetic for evaluation.\n"
        "If the required visual information is not legible or available, respond with ABSTAIN.\n"
        'Return one JSON object: {"answer": ..., "confidence": null}.\n'
        f"Question: {question}"
    )


@dataclass
class EvaluationResult:
    """Evaluation artifacts and derived metrics."""

    out_dir: Path
    records: list[dict[str, Any]]
    metrics: dict[str, Any]


def _prompt_for_adapter(
    adapter: EvaluationAdapter, task: BenchmarkTask, *, run_dir: Path | None = None
) -> str:
    if adapter.label == "LOCAL":
        condition = getattr(adapter, "input_condition", InputCondition.IMAGE_QUESTION)
        graph_evidence = None
        if condition == InputCondition.GRAPH_QUESTION:
            if run_dir is None:
                raise ProviderError(
                    "graph_evidence_path_missing", "Graph condition requires run data."
                )
            graph = json.loads(
                (run_dir / "graphs" / f"{task.diagram_id}.json").read_text(encoding="utf-8")
            )
            graph_evidence = neutral_graph_evidence(graph)
        return build_local_prompt(
            task.question,
            input_condition=condition,
            prompt_version=getattr(adapter, "prompt_version", LOCAL_PROMPT_VERSION),
            graph_evidence=graph_evidence,
        )
    return build_prompt(task)


def _select_pair_inputs(
    *,
    run_dir: Path,
    tasks: Sequence[BenchmarkTask],
    include_pairs: bool,
    pair_ids: Sequence[str] | None,
) -> tuple[list[dict[str, Any]], list[BenchmarkTask]]:
    if not include_pairs:
        if pair_ids:
            raise ProviderError(
                "pairs_disabled", "Pair IDs cannot be selected with pairs disabled."
            )
        return [], []
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.is_file():
        if pair_ids:
            raise ProviderError(
                "pair_manifest_missing", "Explicit pair selection requires a run manifest."
            )
        return [], []
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    declared = [item for item in manifest.get("pairs", []) if isinstance(item, dict)]
    base_ids = {task.task_id for task in tasks}
    if pair_ids is None:
        selected = [item for item in declared if item.get("base_task_id") in base_ids]
    else:
        if len(pair_ids) != len(set(pair_ids)):
            raise ProviderError("duplicate_pair_id", "Specify each pair ID only once.")
        by_id = {str(item.get("pair_id", "")): item for item in declared}
        missing = sorted(set(pair_ids) - by_id.keys())
        if missing:
            raise ProviderError(
                "evaluation_pair_missing",
                "Requested pair ID is not in this run.",
                {"pair_ids": missing},
            )
        selected = [by_id[pair_id] for pair_id in pair_ids]
        missing_bases = sorted(
            str(item.get("base_task_id", ""))
            for item in selected
            if item.get("base_task_id") not in base_ids
        )
        if missing_bases:
            raise ProviderError(
                "pair_base_task_missing",
                "Explicit pairs require their base task in the selected main questions.",
                {"base_task_ids": missing_bases},
            )
    selected_ids = {str(item.get("variant_task_id", "")) for item in selected}
    variants = [
        BenchmarkTask.model_validate(item)
        for item in _read_jsonl(run_dir / "pairs.jsonl")
        if item.get("task_id") in selected_ids
    ]
    variant_by_id = {task.task_id: task for task in variants}
    missing_variants = sorted(selected_ids - variant_by_id.keys())
    if missing_variants:
        raise ProviderError(
            "pair_variant_missing",
            "Selected pair variant files are missing.",
            {"task_ids": missing_variants},
        )
    return selected, [variant_by_id[str(item.get("variant_task_id", ""))] for item in selected]


def _not_run_record(
    task: BenchmarkTask, *, adapter: EvaluationAdapter, label: str, run_dir: Path
) -> dict[str, Any]:
    response = ProviderResponse(
        raw_response="",
        parsed_answer=None,
        status=ScoreState.NOT_RUN.value,
        model=adapter.model,
    )
    return _response_record(
        task,
        response,
        ScoreState.NOT_RUN,
        label=label,
        prompt=_prompt_for_adapter(adapter, task, run_dir=run_dir),
    )


def _append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def preflight_evaluation(
    tasks: Sequence[BenchmarkTask],
    *,
    adapter: EvaluationAdapter,
    max_usd: float | None,
    usd_per_task_ceiling: float = 0.05,
) -> dict[str, Any]:
    """Check the optional spend cap before any live request is sent.

    Mock evaluation is always free. Live adapters additionally require the
    explicit opt-in flags enforced by :class:`LiveProviderAdapter`; a spend
    cap remains optional for billable adapters.
    """
    if isinstance(adapter, LiveProviderAdapter):
        is_live = True
        is_billable = adapter.billable
    else:
        is_live = False
        is_billable = False
    label = _adapter_label(adapter)
    worst_case = round(len(tasks) * max(0.0, usd_per_task_ceiling), 6) if is_billable else 0.0
    ok = not is_billable or max_usd is None or worst_case <= max_usd
    result: dict[str, Any] = {
        "label": label,
        "tasks": len(tasks),
        "usd_per_task_ceiling": usd_per_task_ceiling if is_billable else 0.0,
        "worst_case_usd": worst_case,
        "max_usd": max_usd,
        "spend_cap_enforced": is_billable and max_usd is not None,
        "ok": ok,
        "network_allowed": is_live,
        "spend_allowed": is_billable,
    }
    if not ok:
        raise ProviderError(
            "budget_preflight_failed",
            "Worst-case estimated spend exceeds the configured cap; no request was sent.",
            result,
        )
    return result


def evaluate_tasks(
    tasks: list[BenchmarkTask],
    *,
    out_dir: Path,
    adapter: EvaluationAdapter,
    run_dir: Path,
    max_usd: float | None = None,
    include_pairs: bool = True,
    pair_ids: Sequence[str] | None = None,
    resume: bool = False,
    retry_errors: bool = False,
    total_timeout_seconds: float | None = None,
) -> EvaluationResult:
    """Evaluate tasks and persist provider-labeled, reproducible artifacts."""
    task_ids = [task.task_id for task in tasks]
    if len(task_ids) != len(set(task_ids)):
        raise ProviderError(
            "evaluation_duplicate_task_id",
            "Each selected evaluation task must have a unique task ID.",
        )
    if total_timeout_seconds is not None and total_timeout_seconds <= 0:
        raise ProviderError("evaluation_timeout_invalid", "Total time budget must be positive.")
    if retry_errors and not resume:
        raise ProviderError(
            "retry_errors_requires_resume", "Retrying request errors requires resume."
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    selected_pairs, pair_variant_tasks = _select_pair_inputs(
        run_dir=run_dir,
        tasks=tasks,
        include_pairs=include_pairs,
        pair_ids=pair_ids,
    )
    selected_pair_ids = [str(item.get("pair_id", "")) for item in selected_pairs]
    preflight = preflight_evaluation(
        [*tasks, *pair_variant_tasks], adapter=adapter, max_usd=max_usd
    )
    generation_settings = getattr(
        adapter, "generation_settings", {"temperature": 0.0, "seed": 42, "max_tokens": 96}
    )
    provider_metadata = adapter.metadata
    main_prompt_version = getattr(adapter, "prompt_version", "v1")
    input_condition = getattr(adapter, "input_condition", InputCondition.IMAGE_QUESTION)
    evidence_tasks = [(task, "main", None) for task in tasks] + [
        (task, "pair_variant", str(pair.get("pair_id", "")))
        for pair, task in zip(selected_pairs, pair_variant_tasks, strict=True)
    ]
    input_manifest = {
        "schema_version": "1.2",
        "label": preflight["label"],
        "run_manifest_sha256": hashlib.sha256((run_dir / "manifest.json").read_bytes()).hexdigest()
        if (run_dir / "manifest.json").is_file()
        else None,
        "provider_identity": provider_metadata,
        "prompt_version": main_prompt_version,
        "input_condition": input_condition.value,
        "input_condition_contract_version": INPUT_CONDITION_CONTRACT_VERSION,
        "generation_settings": dict(generation_settings),
        "provider_contract": [
            "condition-specific validated evidence",
            "question",
            "answer response schema",
            "generation settings",
        ],
        "selected_task_ids": [task.task_id for task in tasks],
        "selected_pairs": [
            {
                "pair_id": pair.get("pair_id"),
                "pair_type": pair.get("pair_type"),
                "base_task_id": pair.get("base_task_id"),
                "variant_task_id": pair.get("variant_task_id"),
            }
            for pair in selected_pairs
        ],
        "items": [
            {
                **image_input_evidence(
                    task,
                    run_dir=run_dir,
                    prompt=_prompt_for_adapter(adapter, task, run_dir=run_dir),
                    generation_settings=dict(generation_settings),
                    input_condition=input_condition,
                    prompt_version=main_prompt_version,
                ),
                "role": role,
                "pair_id": pair_id,
            }
            for task, role, pair_id in evidence_tasks
        ]
        if not isinstance(adapter, MockAdapter)
        else [],
    }
    frozen_path = out_dir / "frozen_inputs.json"
    response_path = out_dir / "responses.jsonl"
    pair_response_path = out_dir / "pair_responses.jsonl"
    if resume:
        if not frozen_path.is_file():
            raise ProviderError(
                "resume_manifest_missing", "Cannot resume without frozen_inputs.json."
            )
        previous_manifest = json.loads(frozen_path.read_text(encoding="utf-8"))
        if previous_manifest != input_manifest:
            raise ProviderError(
                "resume_fingerprint_mismatch",
                "Frozen image, question, schema, prompt, model, pair or generation settings differ.",
            )
    elif any(path.is_file() for path in (frozen_path, response_path, pair_response_path)):
        raise ProviderError(
            "evaluation_output_exists",
            "Output already contains a frozen or response artifact; use --resume or a new output directory.",
        )
    else:
        frozen_path.write_text(
            json.dumps(input_manifest, ensure_ascii=False, sort_keys=True, indent=2),
            encoding="utf-8",
        )
    (out_dir / "preflight.json").write_text(
        json.dumps(preflight, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8"
    )

    expected_ids = {task.task_id for task in tasks}
    prior_records = _read_jsonl(response_path) if resume else []
    completed_by_id: dict[str, dict[str, Any]] = {}
    for record in prior_records:
        task_id_value = str(record.get("task_id", ""))
        if task_id_value not in expected_ids:
            raise ProviderError(
                "resume_task_mismatch",
                "Saved response contains a task outside the frozen selection.",
            )
        if record.get("state") == ScoreState.NOT_RUN.value:
            continue
        previous = completed_by_id.get(task_id_value)
        if previous is not None and previous.get("state") != ScoreState.REQUEST_ERROR.value:
            raise ProviderError(
                "resume_duplicate_response", "Saved responses contain a duplicate task ID."
            )
        completed_by_id[task_id_value] = record
    if retry_errors:
        completed_by_id = {
            task_id_value: record
            for task_id_value, record in completed_by_id.items()
            if record.get("state") != ScoreState.REQUEST_ERROR.value
        }

    deadline = (
        time.monotonic() + total_timeout_seconds if total_timeout_seconds is not None else None
    )
    for index, task in enumerate(tasks):
        if task.task_id in completed_by_id:
            continue
        if deadline is not None and deadline <= time.monotonic():
            completed_by_id[task.task_id] = _not_run_record(
                task, adapter=adapter, label=preflight["label"], run_dir=run_dir
            )
            continue
        request_started = time.perf_counter()
        try:
            response = _answer_task(adapter, task, run_dir=run_dir, index=index, deadline=deadline)
        except ProviderError as exc:
            response = ProviderResponse(
                raw_response="",
                parsed_answer=None,
                status="error",
                model=adapter.model,
                latency_ms=round((time.perf_counter() - request_started) * 1000),
                performance={
                    "request_error_code": exc.code,
                    "request_error_message": exc.message,
                    "request_error_details": exc.details,
                },
            )
        state = score_response(task, response)
        record = _response_record(
            task,
            response,
            state,
            label=preflight["label"],
            prompt=_prompt_for_adapter(adapter, task, run_dir=run_dir),
        )
        completed_by_id[task.task_id] = record
        _append_jsonl(response_path, record)

    records = [
        completed_by_id.get(task.task_id)
        or _not_run_record(task, adapter=adapter, label=preflight["label"], run_dir=run_dir)
        for task in tasks
    ]
    cached_pair_responses = _read_jsonl(pair_response_path) if resume else []

    pair_evaluation = (
        score_pairs(
            run_dir=run_dir,
            base_records=records,
            adapter=adapter,
            max_usd=max_usd,
            pair_ids=selected_pair_ids,
            cached_responses=cached_pair_responses,
            response_path=pair_response_path,
            deadline=deadline,
            retry_errors=retry_errors,
        )
        if include_pairs
        else _empty_pair_evaluation(adapter=adapter, max_usd=max_usd)
    )
    total_cost = sum(float(record.get("estimated_cost_usd", 0.0)) for record in records)
    total_cost += pair_evaluation.total_cost

    _write_jsonl(out_dir / "responses.jsonl", records)
    failures = [record for record in records if record["state"] != ScoreState.CORRECT.value]
    _write_jsonl(out_dir / "failures.jsonl", failures)
    _write_jsonl(out_dir / "pair_responses.jsonl", pair_evaluation.responses)
    _write_jsonl(out_dir / "pair_scores.jsonl", pair_evaluation.results)

    state_counts = Counter(record["state"] for record in records)
    correct = state_counts[ScoreState.CORRECT.value]
    scored = state_counts[ScoreState.CORRECT.value] + state_counts[ScoreState.INCORRECT.value]
    attempted = (
        len(records)
        - state_counts[ScoreState.REQUEST_ERROR.value]
        - state_counts[ScoreState.UNSCORABLE.value]
        - state_counts[ScoreState.NOT_RUN.value]
    )
    by_family: dict[str, Counter[str]] = defaultdict(Counter)
    for record in records:
        by_family[record["question_family"]][record["state"]] += 1
    family_accuracy: dict[str, float | None] = {}
    for family, counts in sorted(by_family.items()):
        family_scored = counts[ScoreState.CORRECT.value] + counts[ScoreState.INCORRECT.value]
        family_accuracy[family] = (
            counts[ScoreState.CORRECT.value] / family_scored if family_scored else None
        )
    macro_values = [value for value in family_accuracy.values() if value is not None]
    metrics: dict[str, Any] = {
        "label": preflight["label"],
        "model": adapter.model,
        "run_dir_name": run_dir.name,
        "max_usd": max_usd,
        "preflight": preflight,
        "total_estimated_cost_usd": round(total_cost, 6),
        "denominators": {
            "tasks_total": len(records),
            "attempted": attempted,
            "scored": scored,
            "not_run": state_counts[ScoreState.NOT_RUN.value],
            "excluded": len(records) - scored,
        },
        "state_counts": {key: state_counts.get(key.value, 0) for key in ScoreState},
        "correct": correct,
        "accuracy_scored": correct / scored if scored else None,
        "accuracy_attempted": correct / attempted if attempted else None,
        "macro_family_accuracy": (sum(macro_values) / len(macro_values) if macro_values else None),
        "per_family": family_accuracy,
        "pairs": pair_evaluation.metrics,
        "real_models_evaluated": int(
            preflight["label"] in REAL_MODEL_LABELS
            and any(
                record["state"] not in {ScoreState.REQUEST_ERROR.value, ScoreState.NOT_RUN.value}
                for record in records
            )
        ),
    }
    if metrics["real_models_evaluated"] == 0:
        metrics["no_real_models_statement"] = (
            "No real multimodal models were evaluated in this run."
        )
    if preflight["label"] in REAL_MODEL_LABELS:
        metrics["provider_metadata"] = adapter.metadata
    (out_dir / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    (out_dir / "pair_metrics.json").write_text(
        json.dumps(pair_evaluation.metrics, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    with (out_dir / "metrics.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["metric", "value"])
        writer.writerow(["label", metrics["label"]])
        writer.writerow(["model", metrics["model"]])
        writer.writerow(["tasks_total", len(records)])
        writer.writerow(["attempted", attempted])
        writer.writerow(["not_run", state_counts[ScoreState.NOT_RUN.value]])
        writer.writerow(["scored", scored])
        writer.writerow(["correct", correct])
        writer.writerow(["accuracy_scored", metrics["accuracy_scored"]])
        writer.writerow(["accuracy_attempted", metrics["accuracy_attempted"]])
        writer.writerow(["pairs_total", pair_evaluation.metrics["pairs_total"]])
        writer.writerow(["pairs_scorable", pair_evaluation.metrics["pairs_scorable"]])
        writer.writerow(["strict_pair_accuracy", pair_evaluation.metrics["strict_pair_accuracy"]])
        writer.writerow(["relation_accuracy", pair_evaluation.metrics["relation_accuracy"]])
        for key, value in metrics["state_counts"].items():
            writer.writerow([f"state_{key}", value])
    return EvaluationResult(out_dir=out_dir, records=records, metrics=metrics)


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(
            json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in records
        ),
        encoding="utf-8",
    )


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def _response_record(
    task: BenchmarkTask,
    response: ProviderResponse,
    state: ScoreState,
    *,
    label: str,
    prompt: str,
) -> dict[str, Any]:
    """Build one traceable response record shared by main and pair scoring."""
    return {
        "task_id": task.task_id,
        "diagram_id": task.diagram_id,
        "question_family": task.question_family,
        "pattern": str(task.oracle.get("program", "")),
        "label": label,
        "model": response.model,
        "prompt_sha256": canonical_hash(prompt),
        "image_ref": task.image_ref,
        "raw_response": response.raw_response,
        "parsed_answer": response.parsed_answer,
        "state": state.value,
        "latency_ms": response.latency_ms,
        "token_usage": response.token_usage or {},
        "performance": response.performance or {},
        "estimated_cost_usd": response.estimated_cost_usd,
    }


def _normalized_prediction(parsed: object | None, answer_type: str) -> ScalarAnswer | None:
    if parsed is None:
        return None
    try:
        return normalize_answer(parsed, AnswerType(answer_type))
    except ValueError:
        return None


@dataclass
class PairEvaluation:
    """Per-pair scoring results plus aggregate contract metrics."""

    metrics: dict[str, Any]
    results: list[dict[str, Any]]
    responses: list[dict[str, Any]]
    total_cost: float


def _empty_pair_evaluation(*, adapter: EvaluationAdapter, max_usd: float | None) -> PairEvaluation:
    return PairEvaluation(
        metrics={
            "label": _adapter_label(adapter),
            "model": adapter.model,
            "max_usd": max_usd,
            "total_estimated_cost_usd": 0.0,
            "pairs_total": 0,
            "pairs_scorable": 0,
            "both_correct": 0,
            "both_correct_rate": None,
            "relation_accuracy": None,
            "strict_pair_accuracy": None,
            "by_type": {},
            "contract": "pair evaluation disabled for this run",
        },
        results=[],
        responses=[],
        total_cost=0.0,
    )


def score_pairs(
    *,
    run_dir: Path,
    base_records: list[dict[str, Any]],
    adapter: EvaluationAdapter,
    max_usd: float | None = None,
    pair_ids: Sequence[str] | None = None,
    cached_responses: Sequence[dict[str, Any]] = (),
    response_path: Path | None = None,
    deadline: float | None = None,
    retry_errors: bool = False,
) -> PairEvaluation:
    """Score both members of every saved pair against their shared key contract.

    A ``layout_invariant`` pair must produce the same answer on both images; a
    ``topology_counterfactual`` pair must change its answer. The base member is
    reused from the main evaluation so the pair contract is checked against the
    exact response already scored, not a second simulated call.
    """
    label = _adapter_label(adapter)
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.is_file():
        return PairEvaluation(
            metrics={
                "label": label,
                "model": adapter.model,
                "max_usd": max_usd,
                "total_estimated_cost_usd": 0.0,
                "pairs_total": 0,
                "pairs_scorable": 0,
                "both_correct": 0,
                "both_correct_rate": None,
                "relation_accuracy": None,
                "strict_pair_accuracy": None,
                "by_type": {},
                "contract": (
                    "layout pairs require an equal answer; topology counterfactuals "
                    "require a different answer"
                ),
            },
            results=[],
            responses=[],
            total_cost=0.0,
        )
    pair_tasks = [
        BenchmarkTask.model_validate(record) for record in _read_jsonl(run_dir / "pairs.jsonl")
    ]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    declared = [item for item in manifest.get("pairs", []) if isinstance(item, dict)]
    if pair_ids is None:
        pair_records = declared
    else:
        by_id = {str(item.get("pair_id", "")): item for item in declared}
        pair_records = [by_id[pair_id] for pair_id in pair_ids if pair_id in by_id]
        if len(pair_records) != len(pair_ids):
            raise ProviderError("evaluation_pair_missing", "Pair selection changed after freezing.")
    base_by_id = {record["task_id"]: record for record in base_records}
    task_by_id = {task.task_id: task for task in pair_tasks}

    results: list[dict[str, Any]] = []
    responses: list[dict[str, Any]] = []
    cached_by_task: dict[str, dict[str, Any]] = {}
    expected_variant_ids = {str(item.get("variant_task_id", "")) for item in pair_records}
    for record in cached_responses:
        task_id_value = str(record.get("task_id", ""))
        if task_id_value not in expected_variant_ids:
            raise ProviderError(
                "resume_pair_mismatch", "Saved pair response is outside the frozen pair selection."
            )
        if record.get("state") == ScoreState.NOT_RUN.value:
            continue
        previous = cached_by_task.get(task_id_value)
        if previous is not None and previous.get("state") != ScoreState.REQUEST_ERROR.value:
            raise ProviderError(
                "resume_duplicate_pair_response", "Saved pair responses contain duplicate task IDs."
            )
        cached_by_task[task_id_value] = record
    if retry_errors:
        cached_by_task = {
            task_id_value: record
            for task_id_value, record in cached_by_task.items()
            if record.get("state") != ScoreState.REQUEST_ERROR.value
        }
    total_cost = 0.0
    for index, pair in enumerate(pair_records):
        base_id = str(pair.get("base_task_id", ""))
        variant_id = str(pair.get("variant_task_id", ""))
        base_record = base_by_id.get(base_id)
        variant_task = task_by_id.get(variant_id)
        if base_record is None or variant_task is None:
            results.append(
                {
                    "pair_id": pair.get("pair_id", ""),
                    "pair_type": pair.get("pair_type", ""),
                    "base_task_id": base_id,
                    "variant_task_id": variant_id,
                    "base_state": "missing",
                    "variant_state": "missing",
                    "expected_relation": "",
                    "predicted_relation": "unscorable",
                    "both_correct": False,
                    "relation_correct": False,
                    "pair_correct": False,
                    "error": "missing_pair_member",
                }
            )
            continue

        if (
            isinstance(adapter, LiveProviderAdapter)
            and adapter.billable
            and adapter.max_usd is not None
            and total_cost > adapter.max_usd
        ):
            raise ProviderError(
                "budget_exceeded", "Estimated spend would exceed the configured cap."
            )
        variant_record = cached_by_task.get(variant_id)
        if variant_record is None:
            if deadline is not None and deadline <= time.monotonic():
                variant_record = _not_run_record(
                    variant_task, adapter=adapter, label=label, run_dir=run_dir
                )
            else:
                request_started = time.perf_counter()
                try:
                    response = _answer_task(
                        adapter, variant_task, run_dir=run_dir, index=index, deadline=deadline
                    )
                except ProviderError as exc:
                    response = ProviderResponse(
                        raw_response="",
                        parsed_answer=None,
                        status="error",
                        model=adapter.model,
                        latency_ms=round((time.perf_counter() - request_started) * 1000),
                        performance={
                            "request_error_code": exc.code,
                            "request_error_message": exc.message,
                            "request_error_details": exc.details,
                        },
                    )
                state = score_response(variant_task, response)
                variant_record = _response_record(
                    variant_task,
                    response,
                    state,
                    label=label,
                    prompt=_prompt_for_adapter(adapter, variant_task, run_dir=run_dir),
                )
            if response_path is not None and variant_record["state"] != ScoreState.NOT_RUN.value:
                _append_jsonl(response_path, variant_record)
        try:
            state = ScoreState(str(variant_record["state"]))
        except (KeyError, ValueError) as exc:
            raise ProviderError(
                "resume_pair_record_invalid", "Saved pair response has an unknown scoring state."
            ) from exc
        total_cost += float(variant_record.get("estimated_cost_usd", 0.0))
        responses.append(variant_record)

        expected = "equal" if pair.get("pair_type") == "layout_invariant" else "different"
        base_prediction = _normalized_prediction(
            base_record.get("parsed_answer"), variant_task.answer_type
        )
        variant_prediction = _normalized_prediction(
            variant_record.get("parsed_answer"), variant_task.answer_type
        )
        if base_prediction is None or variant_prediction is None:
            predicted = "unscorable"
        else:
            predicted = "equal" if base_prediction == variant_prediction else "different"
        both_correct = (
            base_record.get("state") == ScoreState.CORRECT.value and state is ScoreState.CORRECT
        )
        relation_correct = predicted == expected
        results.append(
            {
                "pair_id": pair.get("pair_id", ""),
                "pair_type": pair.get("pair_type", ""),
                "base_task_id": base_id,
                "variant_task_id": variant_id,
                "base_state": base_record.get("state", "unknown"),
                "variant_state": state.value,
                "base_answer": pair.get("base_answer"),
                "variant_answer": pair.get("variant_answer"),
                "expected_relation": expected,
                "predicted_relation": predicted,
                "both_correct": both_correct,
                "relation_correct": relation_correct,
                "pair_correct": both_correct and relation_correct,
            }
        )

    scorable = [
        item
        for item in results
        if item["base_state"] in {ScoreState.CORRECT.value, ScoreState.INCORRECT.value}
        and item["variant_state"] in {ScoreState.CORRECT.value, ScoreState.INCORRECT.value}
    ]
    by_type: dict[str, dict[str, float | int | None]] = {}
    for pair_type in sorted({str(item["pair_type"]) for item in results}):
        members = [item for item in results if item["pair_type"] == pair_type]
        by_type[pair_type] = {
            "pairs": len(members),
            "strict_pair_accuracy": (
                sum(1 for item in members if item["pair_correct"]) / len(members)
                if members
                else None
            ),
        }
    metrics: dict[str, Any] = {
        "label": label,
        "model": adapter.model,
        "max_usd": max_usd,
        "total_estimated_cost_usd": round(total_cost, 6),
        "pairs_total": len(results),
        "pairs_scorable": len(scorable),
        "both_correct": sum(1 for item in results if item["both_correct"]),
        "both_correct_rate": (
            sum(1 for item in results if item["both_correct"]) / len(results) if results else None
        ),
        "relation_accuracy": (
            sum(1 for item in scorable if item["relation_correct"]) / len(scorable)
            if scorable
            else None
        ),
        "strict_pair_accuracy": (
            sum(1 for item in results if item["pair_correct"]) / len(results) if results else None
        ),
        "by_type": by_type,
        "contract": (
            "layout pairs require an equal answer; topology counterfactuals "
            "require a different answer"
        ),
    }
    return PairEvaluation(
        metrics=metrics,
        results=results,
        responses=responses,
        total_cost=total_cost,
    )
