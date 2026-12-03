"""Check a raw recording set (wavs/ + raw.tsv) before it is used for training.

    python recording/check_recordings.py --raw data/raw_esha --out data/esha_check \
        --max-cer 0.5 --write-clean data/raw_esha_clean

Per clip it measures
  * format: sample rate, channels, duration, peak, clipped-sample share, leading/trailing silence
  * level and noise: speech level vs the room-noise floor in the quietest frames (dB)
  * content: Whisper transcript vs the script line, and vs the lines either side. If the
    best match is not the clip's own line, the numbering is shifted there (a skipped or
    repeated sentence), which would teach the model the wrong text for every later clip
  * speaker: WavLM x-vector similarity to the speaker's median voice, per block of 100
    clips, to catch a change of microphone, room or voice between sessions

and writes <out>/check.tsv plus a summary. --write-clean makes a raw set (wavs symlinked)
with only the clips that pass --max-cer, are not clipped, and are quiet enough.
Whisper makes its own mistakes on Urdu, so CER against the script is a relative
signal (compare clips with each other), not an absolute one.
"""

from __future__ import annotations

import argparse
import os
import sys
import warnings
from pathlib import Path

import jiwer
import numpy as np
import soundfile as sf
import soxr
import torch
from transformers import pipeline

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from download_data import Embedder  # noqa: E402
from eval_cer import comparable  # noqa: E402

NEIGHBOURS = 3


def frame_db(x: np.ndarray, sr: int, ms: int = 20) -> np.ndarray:
    n = int(sr * ms / 1000)
    frames = x[: len(x) // n * n].reshape(-1, n)
    return 10 * np.log10((frames**2).mean(axis=1) + 1e-12)


def audio_stats(path: Path) -> dict:
    info = sf.info(path)
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    db = frame_db(x, sr)
    speech = np.percentile(db, 95)
    noise = np.percentile(db, 10)
    active = np.flatnonzero(db > speech - 25)
    return {
        "sr": info.samplerate,
        "ch": info.channels,
        "subtype": info.subtype,
        "sec": len(x) / sr,
        "peak": float(np.abs(x).max()),
        "clip": float((np.abs(x) >= 0.999).mean()),
        "speech_db": float(speech),
        "noise_db": float(noise),
        "snr": float(speech - noise),
        "lead_ms": int(active[0] * 20) if len(active) else 0,
        "tail_ms": int((len(db) - 1 - active[-1]) * 20) if len(active) else 0,
        "x16": soxr.resample(x, sr, 16000),
        "sr_orig": sr,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", default="openai/whisper-large-v3-turbo")
    ap.add_argument("--max-cer", type=float, default=0.5)
    ap.add_argument("--max-clip", type=float, default=0.001, help="max share of clipped samples")
    ap.add_argument("--min-snr", type=float, default=20.0, help="min speech-to-noise-floor dB")
    ap.add_argument("--write-clean", type=Path, default=None)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    args.out.mkdir(parents=True, exist_ok=True)

    rows = [l.split("\t", 1) for l in (args.raw / "raw.tsv").read_text(encoding="utf-8").splitlines()]
    names = [r[0] for r in rows]
    texts = [comparable(r[1]) for r in rows]
    device = "cuda" if torch.cuda.is_available() else "cpu"

    print(f"{len(rows)} clips: measuring audio")
    stats = [audio_stats(args.raw / "wavs" / n) for n in names]

    print("transcribing with Whisper")
    asr = pipeline("automatic-speech-recognition", model=args.model, device=device,
                   dtype=torch.float16 if device == "cuda" else torch.float32)
    hyps = []
    for i, s in enumerate(stats):
        out = asr({"raw": s["x16"], "sampling_rate": 16000}, return_timestamps=s["sec"] > 29,
                  generate_kwargs={"language": "urdu", "task": "transcribe", "no_repeat_ngram_size": 4})
        hyps.append(comparable(out["text"]))
        if i % 300 == 299:
            print(f"  {i + 1}/{len(rows)}", flush=True)
    del asr
    torch.cuda.empty_cache()

    print("speaker embeddings")
    embs = Embedder(device)([(s["x16"], 16000) for s in stats])
    centre = np.median(embs, axis=0)
    centre /= np.linalg.norm(centre)
    sims = embs @ centre

    def cer(ref, hyp):
        return min(1.0, jiwer.cer(ref, hyp[: int(len(ref) * 1.5) + 10])) if ref else 1.0

    table = []
    for i, name in enumerate(names):
        own = cer(texts[i], hyps[i])
        best_off, best = 0, own
        for off in range(-NEIGHBOURS, NEIGHBOURS + 1):
            j = i + off
            if off and 0 <= j < len(texts):
                c = cer(texts[j], hyps[i])
                if c < best - 0.15:  # clearly better than its own line, not just noise
                    best_off, best = off, c
        s = stats[i]
        table.append({**s, "name": name, "cer": own, "best_off": best_off, "best_cer": best,
                      "sim": float(sims[i]), "hyp": hyps[i], "ref": texts[i]})

    with open(args.out / "check.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("file\tsec\tsr\tch\tpeak\tclip\tspeech_db\tnoise_db\tsnr\tlead_ms\ttail_ms\tcer\tbest_off\tbest_cer\tspk_sim\tref\thyp\n")
        for t in table:
            f.write(f"{t['name']}\t{t['sec']:.2f}\t{t['sr_orig']}\t{t['ch']}\t{t['peak']:.3f}\t{t['clip']:.5f}\t"
                    f"{t['speech_db']:.1f}\t{t['noise_db']:.1f}\t{t['snr']:.1f}\t{t['lead_ms']}\t{t['tail_ms']}\t"
                    f"{t['cer']:.3f}\t{t['best_off']}\t{t['best_cer']:.3f}\t{t['sim']:.3f}\t{t['ref']}\t{t['hyp']}\n")

    def pct(key, *ps):
        v = [t[key] for t in table]
        return " / ".join(f"{np.percentile(v, p):.1f}" for p in ps)

    n = len(table)
    print("\n== format:", sorted({(t["sr_orig"], t["ch"], t["subtype"]) for t in table}))
    print(f"== duration s (min/median/max): {pct('sec', 0, 50, 100)}  total {sum(t['sec'] for t in table) / 3600:.2f} h")
    print(f"== speech-to-noise dB (5th/median/95th): {pct('snr', 5, 50, 95)};  speech level dB (median): {pct('speech_db', 50)}")
    print(f"== clipped clips (> {args.max_clip:.1%} of samples): {sum(t['clip'] > args.max_clip for t in table)};  peak >= 0.99: {sum(t['peak'] >= 0.99 for t in table)}")
    print(f"== leading/trailing silence ms (median): {pct('lead_ms', 50)} / {pct('tail_ms', 50)}")
    print(f"== Whisper CER vs own script line: median {np.median([t['cer'] for t in table]):.1%}, "
          f"over {args.max_cer:.0%}: {sum(t['cer'] > args.max_cer for t in table)}")
    shifted = [t for t in table if t["best_off"]]
    print(f"== numbering: {n - len(shifted)} clips match their own line best; {len(shifted)} match a neighbouring line better")
    if shifted:
        offs = {}
        for t in shifted:
            offs[t["best_off"]] = offs.get(t["best_off"], 0) + 1
        print("   offsets:", dict(sorted(offs.items())), " first:", [t["name"] for t in shifted[:8]])
    print("== speaker similarity to median voice, per block of 100 clips (mean):")
    print("   " + "  ".join(f"{np.mean(sims[b:b + 100]):.2f}" for b in range(0, n, 100)))
    print(f"   clips under 0.80: {int((sims < 0.80).sum())}")

    if args.write_clean:
        keep = [t for t in table if t["cer"] <= args.max_cer and t["clip"] <= args.max_clip
                and t["snr"] >= args.min_snr and not t["best_off"]]
        (args.write_clean / "wavs").parent.mkdir(parents=True, exist_ok=True)
        args.write_clean.mkdir(exist_ok=True)
        link = args.write_clean / "wavs"
        if not link.exists():
            os.symlink(os.path.relpath(args.raw / "wavs", args.write_clean), link)
        with open(args.write_clean / "raw.tsv", "w", encoding="utf-8", newline="\n") as f:
            raw = dict(r for r in rows)
            for t in keep:
                f.write(f"{t['name']}\t{raw[t['name']]}\n")
        print(f"\nkept {len(keep)} of {n} clips -> {args.write_clean} "
              f"(dropped: {sum(t['cer'] > args.max_cer for t in table)} high CER, "
              f"{sum(t['clip'] > args.max_clip for t in table)} clipped, "
              f"{sum(t['snr'] < args.min_snr for t in table)} noisy, {len(shifted)} misnumbered)")


if __name__ == "__main__":
    main()
