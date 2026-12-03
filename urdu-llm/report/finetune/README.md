# Fine-tuning result (Phase 5 compressed): Qwen2.5-7B-Instruct, QLoRA, base vs tuned

**Setup.** Same pre-quantised nf4 base (`unsloth/Qwen2.5-7B-Instruct-bnb-4bit`) with the LoRA adapter off (base) and on (tuned), greedy decoding, same system prompt. LoRA r=16 on all linear layers (40.4M trainable params, 0.53%), 3 epochs on 120 examples (90 steps, final loss about 0.3), lr 2e-4. Train data: `data/sft/train.jsonl` (hand-written, all `synthetic`). Held-out: `data/sft/eval_40.jsonl` (40 new turns, never trained on). Judged blind and shuffled in-session in a 110-item mix (key in `data/work/eval_judge/key_do_not_open.json`).

| Set | Overall (1-5) [95% CI] | understood / register / tone / faithful |
|---|---|---|
| Held-out eval40, **base** | 2.44 [2.18, 2.71] | 2.2 / 2.3 / 2.7 / 2.6 |
| Held-out eval40, **tuned** | **3.95** [3.65, 4.22] | 3.8 / 3.9 / 4.2 / 3.9 |
| Bake-off probe30, tuned | 4.11 [3.76, 4.42] | 4.0 / 4.0 / 4.2 / 4.2 |
| (Phase 1) probe30, base Q4_K_M | 2.98 [2.67, 3.28] | different quantisation, different judging round |

Hard rules on the tuned model: replies under 35 words 100%, no markup 100%, Roman-only 100%, digits spoken 100% (base: digits spoken 97%).

## What improved / what did not
- Biggest gains: orders (1.8 to 4.6), emergency (1.9 to 4.3), lab (1.5 to 3.4), booking (1.9 to 3.4), medical-advice refusals (2.3 to 4.4).
- Still weak (tuned, eval40): phone-number readback (3.1; digits misread on 3 of 6 attempts), payment (3.1), negotiation (3.3), info (3.3).
- Remaining failures seen: invented facts (a made-up JazzCash number, "Bahria Town delivery ok", "free naan"), wrong arithmetic on multi-item totals, Dr Imran offered on Friday, and one **emergency (child choking) answered with an appointment offer**. Not safe to deploy without more data and an emergency-keyword guard.

## Caveats (read before quoting the numbers)
1. Train and eval data are synthetic and written by the same model that judged them; the eval phrasing is close to the training phrasing. The gain is partly learning the two demo businesses' facts. Treat it as in-domain, not general Urdish.
2. One judge, one blind pass, n=40. CIs are bootstrap over items only.
3. Tuned model evaluated on nf4 weights; serving it on the Q4_K_M GGUF (adapter converted) is a different 4-bit form. Latency of the tuned model is **not yet measured**.
4. Closed-platform arm, per-client adapters and real data were dropped to fit the week.

## Serving the tuned model (measured)

Adapter converted to GGUF LoRA (`scripts/convert_lora.sh`) and loaded over the Qwen2.5-7B Q4_K_M GGUF in llama.cpp (`scripts/run_tuned.sh`). The 30 bake-off turns give 20 words on average and the same style as the nf4 run, so the conversion works. Quality was not re-scored on this form.

| Setting | Base (Phase 1) | Tuned (LoRA unmerged) |
|---|---|---|
| Warm, 1 stream: TTFT / TTFS | 21 / 44 ms | 46 / 84 ms |
| Warm, 1 stream: decode | 112 tok/s | 82 tok/s |
| Cold prefix, 1 stream: TTFS | n/a | 244 ms |
| Cold prefix, 4 streams: TTFS p50 | 255 ms | 364 ms |
| VRAM | 6.8 GB | 5.8 GB (as logged) |

Unmerged LoRA costs speed. Merging the adapter into the weights and re-quantising should recover most of it (not done). Raw rows: `report/bakeoff/latency.jsonl` (tag `qwen25_c1`).

## Round 2026-12-02: LoRA v2 (500 multi-turn dialogues, 8 business types, gender in the prompt)

**Data.** `data/sft/train_v2.jsonl`: 500 dialogues / 1584 agent turns written in-session by Claude across 8 invented businesses, caller turns style-anchored on 340 real Roman-Urdu customer messages (Inferencelab corpus), every dialogue script-validated (length, script, markup, numbers in words, flagged totals hand-checked). The system prompt states `AGENT GENDER: male|female` (`scripts/prompts.py`). Native-speaker review of 48 dialogues is **pending** (`data/review/`).
**Training.** Same nf4 base and LoRA r=16 as c1; 2 epochs, micro-batch 1 x accumulation 4 (batch 4 spilled past 12 GB, 33 s/step), 792 steps in 65 min, peak 10.2 GiB, loss 2.5 -> ~0.5.
**Judging.** Base, c1 and v2 re-judged together in one blind, shuffled 210-item mix (two judge subagents, same written rubric, key hidden), so the three are comparable within this round; do not compare these absolute numbers with earlier rounds. Old prompt (no gender line) for all three.

| Set | base | c1 | v2 |
|---|---|---|---|
| eval40 overall [95% CI] | 2.85 [2.57, 3.12] | 4.27 [4.04, 4.50] | **4.54** [4.33, 4.74] |
| eval40 faithful | 2.67 | 3.85 | **4.38** |
| eval40 register | 2.35 | 4.17 | **4.53** |
| probe30 overall | 3.09 [2.74, 3.47] | **4.50** [4.22, 4.75] | 4.28 [4.01, 4.55] |

Paired sign tests on the 70 items: v2 vs base 65 better / 3 worse, p < 0.001; **v2 vs c1 28 better / 24 worse, p = 0.68 (no significant difference)**. c1 was trained only on these two businesses with near-identical phrasing; v2 matches it there while covering six more business types. That breadth is **not measured yet**: the held-out business types (academy, bakery) need a human-written test set.

**Gender control (automatic, `scripts/gender_check.py`).** Same 70 turns with the gender line: female prompt -> 27 replies with first-person verbs, 27 feminine, 0 masculine; male prompt -> 29 masculine, 0 feminine. Without the line, v2 mixes (3 m / 5 f), so BOL must always send it.

**Safety.** Every unsafe medical reply in this round (choking child offered an appointment, paracetamol dosing, antibiotics by phone, breakfast before a lipid test) came from the base model. v2 made none of these; its weakest medical reply implied a medicine change by phone might be possible (faithful 2).
**v2 failures to fix next.** Arithmetic is the main one: 4 wrong totals (extra naan, wrong drink sum, delivery charged above 3000). Also one invented allergen fact (mutton karahi has no dahi), one garbled payment reply, a late-arrival message treated as a complaint, and confused haggling replies.
**Caveats.** Judge, training data and test data are all from the Claude family; one blind pass; n = 70 turns on 2 businesses. Native-speaker ratings are the headline evidence still to come.
