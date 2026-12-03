# Qwen Local Hackathon 2026 – Project Requirements

Organizer: Qwen Pakistan. Fully online, free. Registered: yes (confirmed).

## Timeline (Pakistan time)

| Date | Event |
|---|---|
| Fri 20 Nov, 11:59 PM | Registration closes (done) |
| Mon 23 Nov, 7:00 PM | Live kickoff, Google Meet (link TBA) |
| Mon 23 – Sat 28 Nov | Build week, help via WhatsApp |
| Sat 28 Nov, 11:59 PM | **Submissions close** |
| Sun 29 Nov, 8:00 PM | Results announced |

## Task

Take a small open-weight Qwen model and do at least one of:

- Fine-tune with LoRA / QLoRA for a specific task
- Quantize so it runs well on everyday hardware
- Run locally (llama.cpp, Ollama, MLX, vLLM)

Then build a small demo showing it doing something useful. No training from scratch.

## Rules

- Solo or team of up to 3
- Any small open-weight Qwen model; follow its license
- **Build during the hackathon week. Older projects do not qualify.** Keep this work in its own fresh effort; do not reuse earlier FYP assets (plans, datasets, results) as the submission.
- Only use datasets we are allowed to use. No private or personal data.
- Judges' decisions are final
- Winners need a free ModelScope account to receive credits

## Submission checklist

- [ ] Model weights or adapter (plus quantized version if made) published on ModelScope or Hugging Face
- [ ] Public GitHub repo with README covering: base model, data, method, hardware, before/after results
- [ ] 2–3 minute demo video of the model running locally
- [ ] **Step 1:** showcase PR to finetune-anywhere opened (folder `showcase/qwen-local-hackathon-2026/<team-name>/`)
- [ ] **Step 2:** 1–3 min demo video posted on LinkedIn or X, tagging @junaiddshaukat and Qwen Pakistan, with #QwenLocalHackathon
- [ ] **Step 3:** Google form filled by ONE team member (https://forms.gle/YXAUgFyoJ8TstaGeA) with the PR link and the demo post link
- All three are required; missing any one means the entry does not count.

## Judging criteria

1. **Usefulness** – solves a real problem
2. **Technical work** – fine-tuning / quantization done properly
3. **Measured results** – before/after numbers, not vibes
4. **Runs locally** – performance on modest hardware
5. **Write-up and demo** – others can understand and reproduce

## Our idea: Urdish Support Agent (bring your own policy)

**Problem.** Small Pakistani businesses answer customers on WhatsApp/Instagram in Roman Urdu, Urdu script and English, often mixed. They cannot afford a support team or per-message cloud APIs. Small base models reply in the wrong script (English or Hindi Devanagari) and make up policies.

**What the model does.** Input: the business's **policy card** (returns, delivery, COD, warranty, timings, etc.) + the customer's message. Output:
1. A reply **in the customer's own script** (Roman Urdu in, Roman Urdu out; Urdu in, Urdu out).
2. Facts **only from the policy card**; when the card is silent, say so and hand off to a human.
3. A one-line tag for the owner's inbox, e.g. `{"intent":"order_status","order_id":"4521","handoff":false}`.

**Any business can adopt it by writing its own policy card.** The model learns the behaviour, not one shop's facts. Training spans many business types (clothing, food delivery, electronics, pharmacy, salon, courier, tutoring, ...); the held-out test uses **business types and policy cards never seen in training** to prove it adapts.

- Base: Qwen3-1.7B primary (CPU-friendly), Qwen3-4B comparison. Apache-2.0, non-thinking mode.
- Data: ~400 synthetic chats across ~15 businesses + ~60 held-out on 3 unseen businesses. Drafted by Claude, every example reviewed by the team, disclosed in the README, released MIT. No real customer data.
- Method: QLoRA (Unsloth) using the starter repo tooling (`finetune-anywhere`), GGUF Q8_0 and Q4_K_M.
- Runtime: Ollama / llama.cpp **CPU-only** (no GPU laptop available, so the demo runs the Q4 model on the PC with the GPU disabled, `num_gpu 0`, standing in for a normal laptop).
- Hardware: RTX 5070 12 GB (WSL2) for training only.

### Metrics (base vs tuned, at fp16 / Q8 / Q4)

| Metric | Scoring |
|---|---|
| Script match % | automatic (character-set check) |
| Intent + order-ID accuracy | automatic (tag parse vs reference) |
| Correct handoff % (abstains exactly when policy is silent) | automatic |
| Grounded in policy, no invented facts | rubric + judge model, spot-checked by hand |
| CPU tokens/sec, RAM, size on disk | llama-bench / Ollama, GPU disabled |

### Plan

| Day | Work |
|---|---|
| Mon 23 | Kickoff, new repo, starter-repo smoke run, policy-card format + tag schema, first data batch |
| Tue 24 | Finish dataset (review every example), splits, baseline eval of base 1.7B/4B |
| Wed 25 | QLoRA 1.7B and 4B |
| Thu 26 | Merge, GGUF Q8/Q4, eval all variants on CPU |
| Fri 27 | Demo (side-by-side base vs tuned on CPU), record video, write README |
| Sat 28 | Publish weights + dataset, open showcase PR well before 19:00 UTC (midnight PKT) |

## Submission (via starter repo PR)

Official steps (organizer announcement): (1) PR copying `showcase/_template/` to `showcase/qwen-local-hackathon-2026/<team-name>/` with `model.yaml` + `README.md` filled; (2) 1–3 min demo video posted on LinkedIn or X tagging @junaiddshaukat and Qwen Pakistan (linkedin.com/company/qwenpakistan), #QwenLocalHackathon; (3) one member fills https://forms.gle/YXAUgFyoJ8TstaGeA with the PR link and post link. PR + post + form = submitted.

One PR to `junaiddshaukat/finetune-anywhere` adding only `showcase/qwen-local-hackathon-2026/<team-name>/` with `model.yaml` (schema-valid) and `README.md` (template sections). Needs public model link (HF/ModelScope), public demo video, our public repo. No weights or files > 5 MB in the PR. PR creation time decides eligibility.

## Prep (setup only, before build week)

- [ ] WSL2 + CUDA works on RTX 5070
- [ ] Unsloth, llama.cpp, Ollama installed
- [ ] Hugging Face and ModelScope accounts
- [ ] Join Qwen Pakistan WhatsApp group
- [x] Decide solo or team (team; names/GitHub TBD)
- [x] Pick business niche (any business via policy card)
