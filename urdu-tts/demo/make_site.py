"""Turn demo/build (wavs + index.tsv + cer.tsv per voice and set) into the static demo site.

    python3 demo/make_site.py --build demo/build --site demo/site

Writes site/audio/<voice>/<set>/<id>.mp3, site/samples.json (also served at /api/samples via
vercel.json) and copies index.html. Needs ffmpeg.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import statistics
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent

VOICES = [
    {"id": "stock", "name": "Piper stock (no fine-tune)",
     "base": "Piper VITS, ur_PK-fasih-medium", "data": "none: the published Urdu voice as it is",
     "seen_set": None},
    {"id": "rasa_female", "name": "Piper fine-tuned: Rasa female",
     "base": "Piper VITS, from ur_PK-fasih-medium",
     "data": "ai4bharat Rasa, female speaker, conversational, emotion and assistant styles (~11 h)",
     "seen_set": "seen_rasa_female"},
    {"id": "rasa_male", "name": "Piper fine-tuned: Rasa male",
     "base": "Piper VITS, from ur_PK-fasih-medium",
     "data": "ai4bharat Rasa, male speaker, conversational, emotion and assistant styles (~11 h)",
     "seen_set": "seen_rasa_male"},
    {"id": "bol_esha", "name": "Esha (Bol-Esha-Voice)",
     "base": "Zero-shot voice clone, no fine-tuning",
     "data": "two casual recordings of Esha, ~10 s in all (the voice BOL serves). Clips here are the clearest of 5 takes per sentence.",
     "seen_set": None},
]
SETS = [
    {"id": "seen_rasa_female", "name": "Seen: Rasa female training sentences",
     "note": "In the Rasa female voice's training data. Unseen by the other voices."},
    {"id": "seen_rasa_male", "name": "Seen: Rasa male training sentences",
     "note": "In the Rasa male voice's training data. Unseen by the other voices."},
    {"id": "seen_esha", "name": "Esha's recorded script",
     "note": "Sentences from Esha's recording script. The Esha voice only heard one reference clip, so these are new to every voice."},
    {"id": "unseen", "name": "Unseen by every voice",
     "note": "Esha's held-out test lines and BOL call-centre lines; in no voice's training data."},
    {"id": "everyday", "name": "Everyday conversation",
     "note": "Casual lines people say every day at home, on the phone and with friends; in no voice's training data."},
]


def read_tsv(path: Path) -> list[list[str]]:
    return [l.split("\t", 1) for l in path.read_text(encoding="utf-8").splitlines() if "\t" in l]


def to_mp3(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-ac", "1", "-b:a", "64k", str(dst)],
                   check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", type=Path, required=True)
    ap.add_argument("--site", type=Path, required=True)
    args = ap.parse_args()
    audio = args.build / "audio"
    jobs = []
    sets_out = []
    for s in SETS:
        sentences = [l.split("|", 1) for l in (args.build / "sets" / f"{s['id']}.csv")
                     .read_text(encoding="utf-8").splitlines() if "|" in l]
        voices = [v["id"] for v in VOICES]
        real = f"real_{s['id'][5:]}" if (audio / f"real_{s['id'][5:]}" / s["id"]).is_dir() else None
        cols = voices + ([real] if real else [])
        scores, rows = {}, []
        for col in cols:
            d = audio / col / s["id"]
            cer = {r["file"]: float(r["cer"]) for r in
                   csv.DictReader(open(d / "cer.tsv", encoding="utf-8"), delimiter="\t")} if (d / "cer.tsv").exists() else {}
            if cer:
                vals = list(cer.values())
                scores[col] = {"mean": round(statistics.mean(vals), 4), "median": round(statistics.median(vals), 4)}
        for sid, text in sentences:
            row = {"id": sid, "text": text.strip(), "audio": {}, "cer": {}}
            for col in cols:
                wav = audio / col / s["id"] / f"{sid}.wav"
                if not wav.exists():
                    continue
                rel = f"audio/{col}/{s['id']}/{sid}.mp3"
                jobs.append((wav, args.site / rel))
                row["audio"][col] = "/" + rel
                d = audio / col / s["id"] / "cer.tsv"
                if d.exists():
                    for r in csv.DictReader(open(d, encoding="utf-8"), delimiter="\t"):
                        if r["file"] == f"{sid}.wav":
                            row["cer"][col] = round(float(r["cer"]), 4)
            rows.append(row)
        sets_out.append({**s, "real": real, "scores": scores, "sentences": rows})

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda j: to_mp3(*j), jobs))

    manifest = {
        "title": "BOL Urdu TTS: voice comparison",
        "generated": date.today().isoformat(),
        "metric": "Whisper large-v3-turbo character error rate (CER) against the script; lower is clearer. "
                  "Whisper makes its own Urdu mistakes, so compare voices rather than reading numbers as absolute.",
        "voices": VOICES,
        "real_voices": {"real_rasa_female": "Rasa female, real recording",
                        "real_rasa_male": "Rasa male, real recording"},
        "sets": sets_out,
    }
    args.site.mkdir(parents=True, exist_ok=True)
    (args.site / "samples.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    for name in ("index.html", "vercel.json"):
        shutil.copy(HERE / "site_src" / name, args.site / name)
    print(f"{len(jobs)} clips -> {args.site}")


if __name__ == "__main__":
    main()
