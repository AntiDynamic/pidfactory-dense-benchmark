# Exact questions and reference answers

These rows are copied from `runs/m14_main42/review_pack/audit_questions.json` and correspond one-to-one with the refreshed images in `refreshed_images/`. They are review evidence only; question text and answer keys are never embedded in model-facing PNGs.

| Task ID | Image | Family | Question | Reference answer | Accepted answers |
|---|---|---|---|---|---|
| `t-7856c1ce4b41432c` | `bypass-4891.png` | bypass | Is there a depicted process-piping route from IN-4891 to OUT-4895 that does not pass through XV-4893? | `true` | `[true]` |
| `t-bd545b77cd23546a` | `crossing-412-rwc8ca3946.png` | direct | Is V-413 directly joined to CV-RW2FC0 by a single drawn process pipe (with no component in between)? | `true` | `[true]` |
| `t-6f1d495d60a52764` | `exchanger_bypass-8177.png` | bypass | Is there a depicted process-piping route from IN-8177 to OUT-8181 that does not pass through E-8179? | `true` | `[true]` |
| `t-013932a50b22350d` | `split_merge-6670.png` | branch | How many process-pipe branches leave junction J-6674 in the drawn direction? | `1` | `[1]` |
| `t-68fbd0ef2d3c03db` | `crossing-4461-rwbdd861c2.png` | count | How many vessels are drawn on this schematic? | `1` | `[1]` |
| `t-876f74e0d7fc76e8` | `split_merge-906.png` | branch | How many process-pipe branches leave junction J-907 in the drawn direction? | `2` | `[2]` |
| `t-b77ee14ab5baa03b` | `crossing-3069-rw82976e14.png` | count | How many vessels are drawn on this schematic? | `1` | `[1]` |
| `t-d2b3a2986e5647e7` | `transfer-8343-rwa1a96557.png` | tag | What tag is printed on the component directly upstream of pump P-8345 along the depicted process pipe? | `"XV-8344"` | `["XV-8344"]` |
| `t-f16247512efc0895` | `crossing-1116-rwc467cbf6.png` | tag | What tag is printed on the component directly upstream of pump P-1127 along the depicted process pipe? | `"CV-RW15DC"` | `["CV-RW15DC"]` |
| `t-99a54bde30b3bdd1` | `split_merge-2484.png` | crossing | Are the process lines joined at the filled-dot junction J-2488? | `true` | `[true]` |
| `t-249fc2f8bc3fe524` | `crossing-3761-rwaee8d1f1.png` | direct | Is CV-RW35AF directly joined to P-3772 by a single drawn process pipe (with no component in between)? | `false` | `[false]` |
| `t-8f454f1abc69475d` | `transfer-7678-rw47a64ab0.png` | control | Which controller sends the blue dashed control signal to valve CV-RW498A? | `"PIC-RWB676"` | `["PIC-RWB676"]` |
| `t-f7b444ebf3868b6f` | `crossing-282-rw6b17c986.png` | path | Following the drawn design-direction arrows, does a process-piping route exist from IN-282 to OUT-284? | `true` | `[true]` |
| `t-c5780f36bc6d8c98` | `split_merge-4859.png` | path | Following the drawn design-direction arrows, does a process-piping route exist from IN-4859 to OUT-4864? | `true` | `[true]` |
| `t-7bb5542a763b0235` | `measurement_control-7070-rw6977a349.png` | instrument | Which pressure transmitter is attached to vessel V-7070 by the dotted measurement line? | `"PT-7074"` | `["PT-7074"]` |
| `t-8bb6202ba1706fb1` | `measurement_control-2807-rwd8578b98.png` | control | Which controller sends the blue dashed control signal to valve CV-2808? | `"PIC-2812"` | `["PIC-2812"]` |
| `t-f924199058d67c7c` | `split_merge-3636.png` | crossing | Are the process lines joined at the filled-dot junction J-3640? | `true` | `[true]` |
| `t-9dace61666e34a42` | `transfer-2915-rw07884b0a.png` | instrument | Which pressure transmitter is attached to vessel V-2915 by the dotted measurement line? | `"PT-RW55C0"` | `["PT-RW55C0"]` |
| `t-3348fb7ab51ef9a3-counterfactual` | `bypass-4891-counterfactual.png` | bypass | Is there a depicted process-piping route from IN-4891 to OUT-4895 that does not pass through XV-4893? | `false` | `[false]` |
| `t-bd545b77cd23546a-mirror` | `crossing-412-rwc8ca3946-mirror.png` | direct | Is V-413 directly joined to CV-RW2FC0 by a single drawn process pipe (with no component in between)? | `true` | `[true]` |
| `t-7a19002ad824042d-counterfactual` | `exchanger_bypass-8177-counterfactual.png` | bypass | Is there a depicted process-piping route from IN-8177 to OUT-8181 that does not pass through E-8179? | `false` | `[false]` |
| `t-013932a50b22350d-mirror` | `split_merge-6670-mirror.png` | branch | How many process-pipe branches leave junction J-6674 in the drawn direction? | `1` | `[1]` |
| `t-876f74e0d7fc76e8-mirror` | `split_merge-906-mirror.png` | branch | How many process-pipe branches leave junction J-907 in the drawn direction? | `2` | `[2]` |
| `t-b77ee14ab5baa03b-mirror` | `crossing-3069-rw82976e14-mirror.png` | count | How many vessels are drawn on this schematic? | `1` | `[1]` |
| `t-d2b3a2986e5647e7-mirror` | `transfer-8343-rwa1a96557-mirror.png` | tag | What tag is printed on the component directly upstream of pump P-8345 along the depicted process pipe? | `"XV-8344"` | `["XV-8344"]` |

Statuses: `HUMAN_SIGNOFF: PENDING`; `DOMAIN_EXPERT_SIGNOFF: PENDING`; `AI_VISUAL_REVIEW: COMPLETED_WITH_BLOCKERS`; `LIVE_VLM_EVALUATION: NOT_STARTED`.
