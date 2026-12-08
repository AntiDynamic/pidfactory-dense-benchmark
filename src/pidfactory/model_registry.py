"""Versioned local model identifiers for reproducible development inference."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TransformersModel:
    key: str
    model_id: str
    revision: str
    architecture: str
    license: str
    adapter: str
    trust_remote_code: bool = False


TRANSFORMERS_MODELS: dict[str, TransformersModel] = {
    "qwen3vl_2b": TransformersModel(
        "qwen3vl_2b",
        "Qwen/Qwen3-VL-2B-Instruct",
        "89644892e4d85e24eaac8bacfd4f463576704203",
        "Qwen3-VL",
        "apache-2.0",
        "qwen3vl",
    ),
    "qwen3vl_4b": TransformersModel(
        "qwen3vl_4b",
        "Qwen/Qwen3-VL-4B-Instruct",
        "ebb281ec70b05090aa6165b016eac8ec08e71b17",
        "Qwen3-VL",
        "apache-2.0",
        "qwen3vl",
    ),
    "qwen3vl_8b": TransformersModel(
        "qwen3vl_8b",
        "Qwen/Qwen3-VL-8B-Instruct",
        "0c351dd01ed87e9c1b53cbc748cba10e6187ff3b",
        "Qwen3-VL",
        "apache-2.0",
        "qwen3vl",
    ),
    "smol2": TransformersModel(
        "smol2",
        "HuggingFaceTB/SmolVLM2-2.2B-Instruct",
        "be92141c8d0ceb98596a923c308ac2bbb4a7c466",
        "SmolVLM2/Idefics3",
        "apache-2.0",
        "smolvlm2",
    ),
    "phi35": TransformersModel(
        "phi35",
        "microsoft/Phi-3.5-vision-instruct",
        "12b77fb40b63a2c73c68243d3f767aab688a1b2a",
        "Phi-3.5 Vision",
        "mit",
        "phi3_vision",
        trust_remote_code=True,
    ),
    "internvl35_8b": TransformersModel(
        "internvl35_8b",
        "OpenGVLab/InternVL3_5-8B-Instruct",
        "27506812aa9914804018996329e895977ee2d0c8",
        "InternVL3.5",
        "apache-2.0",
        "internvl35",
        trust_remote_code=True,
    ),
    "llava_next_mistral7b": TransformersModel(
        "llava_next_mistral7b",
        "llava-hf/llava-v1.6-mistral-7b-hf",
        "2424fdd47412fccc66d91719126b420e9fbd7065",
        "LLaVA-NeXT/Mistral-7B",
        "apache-2.0",
        "llava_next",
    ),
}


def validate_model_registry() -> None:
    """Reject mutable revisions and inconsistent model registry keys."""
    for key, model in TRANSFORMERS_MODELS.items():
        if key != model.key:
            raise ValueError(f"model registry key mismatch: {key} != {model.key}")
        if len(model.revision) != 40 or any(
            char not in "0123456789abcdef" for char in model.revision
        ):
            raise ValueError(f"model {key} must use an immutable Hugging Face commit SHA")
