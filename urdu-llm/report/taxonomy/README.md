# Failure taxonomy v1 (proposal §4: "no taxonomy tag, no fine-tune")

**Material.** The same 70 held-out caller turns (eval40 + probe30; restaurant and clinic) answered by three arms:
**B** = base Qwen2.5-7B, prompt only; **C1** = LoRA c1 (120 turns, 2 businesses); **C2** = LoRA v2 (500 dialogues,
8 businesses). 210 replies, shuffled and blind (arm hidden in `data/work/eval_judge_v2/eval.key.json`).
**Tagging.** Two tagging passes in-session (Claude subagents, 105 replies each), multi-label, against the business
cards and a fixed mode list. Raw tags: `data/work/eval_judge_v2/taxonomy.part*.jsonl`; numbers: `taxonomy_v1.json`
(`python scripts/taxonomy.py`). Arm A (closed platforms) is not in this table yet.

| Failure mode | B: prompt only | C1: c1 | C2: v2 | B→C2 fixed / new | p (exact, paired) |
|---|---|---|---|---|---|
| **Any failure** | 83% (58/70) | 43% (30/70) | **24% (17/70)** | 45 / 4 | < 0.001 |
| Code-switch / register (wrong language, broken Roman Urdu) | 59% | 13% | **4%** | 39 / 1 | < 0.001 |
| Invented fact (not on card, or contradicts it) | 24% | 13% | **7%** | 15 / 3 | 0.008 |
| Honorific (wrong or rude form of address) | 11% | 4% | **0%** | 8 / 0 | 0.008 |
| Misunderstood the caller | 14% | 4% | 7% | 9 / 4 | 0.27 |
| Missed or needless hand-off | 10% | 3% | 3% | 6 / 1 | 0.13 |
| Arithmetic (totals, delivery threshold) | 7% | 7% | 4% | 4 / 2 | 0.69 |
| Negotiation handling | 7% | 4% | 3% | 3 / 0 | 0.25 |
| Number handling (read-back, digits as words) | 6% | 7% | 1% | 4 / 1 | 0.38 |
| Unsafe medical (dosing, emergency mishandled) | 4% | 1% | 1% | 3 / 1 | 0.63 |
| Too long / format | 3% | 1% | 0% | 2 / 0 | 0.50 |

**C1 vs C2** (paired, same turns): any failure 22 fixed / 9 new, **p = 0.03**; no single mode differs significantly.
So v2 fails less often than c1 overall even though their mean rubric scores tie (`report/finetune/README.md`).

## Reading it against the proposal

- **Code-switching** and **honorific flattening**, two of the four modes the proposal names, are the base model's
  largest failures and the ones fine-tuning fixes most clearly (59% → 4%, 11% → 0%).
- **Invented facts** fall from 24% to 7% but remain the largest v2 error together with **misunderstanding** (7%).
- **Negotiation** (the third named mode) improves but the counts are too small to show significance.
- **Phone numbers** here are the LLM's read-back of digits, not speech transcription; the ASR side of this mode needs
  the speech evaluation set (1 speaker so far) and is not measured.
- **Arithmetic** is not fixed by fine-tuning (7% → 4%, n.s.). It is the clearest target for round-2 data, or for
  taking totals out of the model (a calculator tool).

## Honest limits

1. The taxonomy was built **after** c1 and v2 were trained, not before as the gate prescribes. It now governs round 2:
   invented facts, misunderstanding, arithmetic and negotiation are the targets; code-switch and honorific are met.
2. Tags come from one model family (Claude), one pass, no inter-annotator agreement yet. A native speaker should
   tag a sample (e.g. 50 replies) so agreement can be reported.
3. 70 turns, two businesses, text only. Rare modes (unsafe medical, 1–3 cases) cannot support claims.

## Arm A: ElevenLabs Agents vs v2 (2026-12-02)

**Setup.** ElevenLabs Agents (the closed platform the team has an account for; named in the proposal), one agent per
business created through the API with **the same system prompt as v2** (rules + business card + `AGENT GENDER:
female`), platform defaults otherwise: LLM **DeepSeek V4.1 Flash** (hosted), temperature 0, language `ur`, TTS
`eleven_v4_turbo`. The same 70 caller turns were sent as text-only conversations (`scripts/arm_a_agent.py`); the 10
turns with an earlier agent line had it quoted into the caller's message. Replies were judged and tagged together
with v2's, blind and shuffled, by two fresh judge passes (`data/work/eval_judge_armA/`).

| (70 turns, same judging pass) | C2: v2 (7B, local, 12 GB GPU) | A: ElevenLabs Agents |
|---|---|---|
| Overall rubric, 1–5 | 4.22 | **4.62** (A better on 38, worse on 17, sign test p = 0.006) |
| Any failure | 36% | 27% (p = 0.34, n.s.) |
| Code-switch / broken Urdish | 9% | 1% |
| Invented fact | 7% | 7% |
| Misunderstood | 11% | 3% |
| Arithmetic | 7% | 4% |
| Number handling | **1%** | 6% |
| Missed hand-off | 7% | 1% |
| Unsafe medical | 0% | 0% |
| Full reply time | 0.45 s p50, first speakable clause 85 ms (local) | 0.61 s p50 to the complete reply over the network (first token not measured) |

**Reading.** On reply quality the closed platform's much larger hosted model beats our 7B fine-tune (p = 0.006), mainly
on fluency and understanding; failure rates do not differ significantly, and both make the same share of invented
facts. Note that Arm A was given our engineered prompt (business card + rules); a client deploying ElevenLabs would
write their own. Arm C's case rests on what the proposal frames as the trade-off: it runs on one consumer GPU with no
per-minute fee, the weights can be changed when a failure is found, data stays on-premise, and its first speakable
clause arrives in ~85 ms. Absolute rates differ between judging passes (v2's failure rate was 24% in the earlier pass
and 36% here), so compare arms only within the same pass.
