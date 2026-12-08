# LLaVA-NeXT adapter configuration

- Model: `llava-hf/llava-v1.6-mistral-7b-hf`
- Pinned revision: `2424fdd47412fccc66d91719126b420e9fbd7065`
- License shown on the official Hugging Face card: Apache-2.0.
- Official checkpoint loading uses `LlavaNextForConditionalGeneration`, `AutoProcessor`, and `processor.apply_chat_template()`.
- Adapter settings: FP16, `device_map="auto"`, SDPA, no quantization, no remote code.
- Each request gets its own user message and generation call. The model's processor handles the checkpoint's high-resolution image decomposition; the runner records the resulting `pixel_values` shape when present.
- Prompt and output contract match the other development adapters, while image processing remains model-specific.

This is adapter implementation, not model evidence. No LLaVA-NeXT inference result is claimed until a GPU run produces and archives genuine outputs.
