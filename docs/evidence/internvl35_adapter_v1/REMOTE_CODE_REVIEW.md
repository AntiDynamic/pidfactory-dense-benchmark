# InternVL3.5-8B adapter checkpoint and code review

- Model: `OpenGVLab/InternVL3_5-8B-Instruct`
- Immutable Hugging Face revision: `27506812aa9914804018996329e895977ee2d0c8`
- Model card: <https://huggingface.co/OpenGVLab/InternVL3_5-8B-Instruct>
- Model card states Apache-2.0 and Transformers >=4.52.1.
- Adapter environment pins Transformers 4.57.1, uses FP16, eager attention, and `device_map="auto"`.
- Remote custom code is enabled only for this immutable revision. It is loaded in the isolated Kaggle worker, not in the local generator environment.

## Reviewed Python files

SHA-256 values were computed from files downloaded from the model repository at the pinned revision on 2026-12-02:

| File | SHA-256 |
| --- | --- |
| `modeling_internvl_chat.py` | `ec972dd3d1c7f5da06455034d5cfe54968a9555dff60804edee9a7fb5759db34` |
| `modeling_intern_vit.py` | `a33ec11c517041c7fcbaaff3d736d846498468efaf4a64400a89d55132d5f638` |
| `configuration_internvl_chat.py` | `e9fdff47225fd380d940a4a2b6818b303fd2a5fdddf44fce0a75b05a4beb1539` |
| `configuration_intern_vit.py` | `6530df52748e4f7766568825e1d11f55dfa6cc421990020a640c548dc6cd2646` |
| `conversation.py` | `b1b9f280e9cb9211e519e2b8071002b57cc742aadb2f49b05fa674ee3c7d83ee` |

The inspected modules define model/configuration classes, image encoding, conversation templates, and generation. Their imports are limited to PyTorch, Transformers, `einops`, `timm`, and optional FlashAttention paths. No shell execution, subprocess invocation, network requests, or dynamic evaluation was found in the reviewed files. FlashAttention is explicitly disabled in the adapter.

## Image handling

The publisher's documented dynamic tiling path uses 448×448 tiles. This adapter caps the grid at four tiles and includes the documented thumbnail when a multi-tile grid is selected (so a request can process five tiles including that thumbnail). Each request is independent, with no history. Per-request native dimensions, tile count, tile dimensions, raw response, normalized response, latency, and runtime metadata are persisted.

This is an adapter qualification configuration, not a maximum-resolution study. Four tiles may omit detail available under the publisher's twelve-tile maximum.
