"""Synthesise Urdu sentences with a Piper voice (.onnx) or a training checkpoint (.ckpt).

    python scripts/synth.py --model voices/ur/ur_PK/fasih/medium/ur_PK-fasih-medium.onnx \
        --text-file sentences/listen.txt --out samples/baseline
    python scripts/synth.py --model "runs/lightning_logs/version_0/checkpoints/epoch=....ckpt" \
        --config runs/ur_PK-bol-medium.onnx.json --text-file data/s2/test.csv --out samples/test

--text-file is one sentence per line, or a Piper csv (file.wav|text).
Writes <out>/0001.wav ... and <out>/index.tsv (file<TAB>text) for eval_cer.py.
With --name-from-id and an id|text file, each file is named <id>.wav instead,
so it pairs with a human recording of the same sentence.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

from piper import PiperVoice, SynthesisConfig

from normalize_ur import load_lexicons, normalize


def export_checkpoint(ckpt: Path, config: Path) -> Path:
    preview = Path("runs/preview")
    preview.mkdir(parents=True, exist_ok=True)
    # Name by run version too (every run has a last.ckpt), and re-export when the
    # checkpoint is newer than the preview: last.ckpt is overwritten every epoch.
    onnx = preview / f"{ckpt.parent.parent.name}-{ckpt.stem.replace('=', '')}.onnx"
    if not onnx.exists() or onnx.stat().st_mtime < ckpt.stat().st_mtime:
        subprocess.run(
            [sys.executable, str(Path(__file__).with_name("piper_export_onnx.py")),
             "--checkpoint", str(ckpt), "--output-file", str(onnx)],
            check=True,
        )
    shutil.copyfile(config, str(onnx) + ".json")
    return onnx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", type=Path, required=True, help=".onnx voice or .ckpt checkpoint")
    ap.add_argument("--config", type=Path, default=None, help="voice config json; required for .ckpt")
    ap.add_argument("--text", action="append", default=[])
    ap.add_argument("--text-file", type=Path, default=None)
    # English words in Latin script -> Urdu spelling (as the Rasa voice was trained on),
    # and Urdu words respelled with diacritics where espeak mispronounces them.
    lexicon_dir = Path(__file__).parent.parent / "lexicon"
    ap.add_argument("--lexicon", type=Path, nargs="*",
                    default=[lexicon_dir / "english_ur.tsv", lexicon_dir / "urdu_fix.tsv", lexicon_dir / "phonemes.tsv"])
    ap.add_argument("--no-lexicon", action="store_true")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--name-from-id", action="store_true",
                    help="name each file after the id in an id|text line (default: 0001.wav, ...)")
    # Sampling noise; lower is cleaner but flatter. Defaults come from the voice config (0.667 / 0.8).
    ap.add_argument("--noise-scale", type=float, default=None)
    ap.add_argument("--noise-w", type=float, default=None)
    ap.add_argument("--length-scale", type=float, default=None, help=">1 slower, <1 faster")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    model = args.model
    if model.suffix == ".ckpt":
        if not args.config:
            sys.exit("--config is required with a .ckpt model")
        model = export_checkpoint(model, args.config)

    texts = [(None, t) for t in args.text]  # (id or None, text)
    if args.text_file:
        for line in args.text_file.read_text(encoding="utf-8-sig").splitlines():
            sid, _, text = line.rpartition("|")
            if text.strip():
                texts.append((Path(sid.strip()).stem or None, text.strip()))
    if args.name_from_id:
        ids = [sid for sid, _ in texts]
        if None in ids:
            sys.exit("--name-from-id needs every line as id|text")
        if len(set(ids)) != len(ids):
            sys.exit("--name-from-id: duplicate ids in the text file")
    if not texts:
        sys.exit("No text given.")

    lexicon = None if args.no_lexicon else load_lexicons(p for p in args.lexicon if p.exists())
    voice = PiperVoice.load(str(model))
    syn_config = SynthesisConfig(
        noise_scale=args.noise_scale, noise_w_scale=args.noise_w, length_scale=args.length_scale
    )
    args.out.mkdir(parents=True, exist_ok=True)

    audio_seconds, started = 0.0, time.perf_counter()
    with open(args.out / "index.tsv", "w", encoding="utf-8", newline="\n") as index:
        for i, (sid, text) in enumerate(texts, start=1):
            text = normalize(text, lexicon)
            name = f"{sid}.wav" if args.name_from_id else f"{i:04d}.wav"
            with wave.open(str(args.out / name), "wb") as wav_file:
                voice.synthesize_wav(text, wav_file, syn_config=syn_config)
            with wave.open(str(args.out / name), "rb") as wav_file:
                audio_seconds += wav_file.getnframes() / wav_file.getframerate()
            index.write(f"{name}\t{text}\n")
    elapsed = time.perf_counter() - started

    print(f"{len(texts)} files, {audio_seconds:.1f} s audio in {elapsed:.1f} s")
    print(f"real-time factor {elapsed / audio_seconds:.3f} (below 1 is faster than real time)")


if __name__ == "__main__":
    main()
