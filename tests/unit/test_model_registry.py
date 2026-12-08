from pidfactory.image_tiling import internvl_grid
from pidfactory.model_registry import TRANSFORMERS_MODELS, validate_model_registry


def test_supported_transformers_models_are_pinned_and_architecture_diverse() -> None:
    validate_model_registry()
    assert {
        "qwen3vl_2b",
        "qwen3vl_4b",
        "qwen3vl_8b",
        "smol2",
        "phi35",
        "internvl35_8b",
        "llava_next_mistral7b",
    } <= set(TRANSFORMERS_MODELS)
    assert TRANSFORMERS_MODELS["qwen3vl_8b"].revision == "0c351dd01ed87e9c1b53cbc748cba10e6187ff3b"
    assert TRANSFORMERS_MODELS["smol2"].adapter == "smolvlm2"
    assert TRANSFORMERS_MODELS["phi35"].adapter == "phi3_vision"
    assert TRANSFORMERS_MODELS["phi35"].trust_remote_code is True
    assert (
        TRANSFORMERS_MODELS["internvl35_8b"].revision == "27506812aa9914804018996329e895977ee2d0c8"
    )
    assert TRANSFORMERS_MODELS["internvl35_8b"].license == "apache-2.0"
    assert TRANSFORMERS_MODELS["internvl35_8b"].trust_remote_code is True
    assert (
        TRANSFORMERS_MODELS["llava_next_mistral7b"].revision
        == "2424fdd47412fccc66d91719126b420e9fbd7065"
    )
    assert TRANSFORMERS_MODELS["llava_next_mistral7b"].license == "apache-2.0"
    assert TRANSFORMERS_MODELS["llava_next_mistral7b"].trust_remote_code is False
    assert TRANSFORMERS_MODELS["smol2"].trust_remote_code is False


def test_internvl_image_grid_selection_is_deterministic_and_bounded() -> None:
    assert internvl_grid(1800, 1100) == (2, 1)
    assert internvl_grid(5000, 1900) == (3, 1)
    assert internvl_grid(1000, 1000) == (2, 2)


def test_registry_rejects_mutable_model_revision() -> None:
    original = TRANSFORMERS_MODELS["smol2"]
    TRANSFORMERS_MODELS["smol2"] = original.__class__(
        original.key,
        original.model_id,
        "main",
        original.architecture,
        original.license,
        original.adapter,
        original.trust_remote_code,
    )
    try:
        try:
            validate_model_registry()
        except ValueError as error:
            assert "immutable Hugging Face commit SHA" in str(error)
        else:
            raise AssertionError("mutable model revision was accepted")
    finally:
        TRANSFORMERS_MODELS["smol2"] = original
