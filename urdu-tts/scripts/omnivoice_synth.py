"""Speak sentences in a cloned voice with OmniVoice (k2-fsa/OmniVoice), for comparison
with the Piper voices.

    python scripts/omnivoice_synth.py --ref data/raw_esha/wavs/1281.wav \
        --ref-text-from data/esha/metadata.csv \
        --text-file data/esha/test.csv --limit 20 --out samples/omni_esha --device cpu

A cloned voice is saved once as a named voice file and reused after that:

    python scripts/omnivoice_synth.py --ref data/raw_esha/wavs/1281.wav \
        --ref-text-from data/esha/metadata.csv --save-voice export/omnivoice/Bol-Esha-Voice.pt
    python scripts/omnivoice_synth.py --voice export/omnivoice/Bol-Esha-Voice.pt \
        --text-file sentences/test_lines.txt --out samples/test_bol_esha

--text-file takes "id|text" lines (a Piper csv) or plain lines; output is wavs plus
index.tsv in the same layout as synth.py, so eval_cer.py scores it directly. With ids,
files are named after them (--name-from-id behaviour), so they line up with the real
recordings of the same sentences.

Runs in its own venv (~/omnivoice/.venv): OmniVoice needs torch 2.8, which Piper's
venv does not have. Weights are CC-BY-NC (training data), code Apache-2.0.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import soundfile as sf
import torch
from omnivoice import OmniVoice
from omnivoice.models.omnivoice import OmniVoiceGenerationConfig, VoiceClonePrompt

SR = 24000


def read_lines(path: Path) -> list[tuple[str | None, str]]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        sid, sep, text = line.rpartition("|")
        out.append((Path(sid).stem if sep else None, text.strip()))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", type=Path, default=None, help="reference clip of the voice, 3-10 s")
    ap.add_argument("--voice", type=Path, default=None, help="saved voice file (.pt) instead of --ref")
    ap.add_argument("--save-voice", type=Path, default=None,
                    help="save the voice made from --ref to this .pt file (then exit unless --text-file)")
    ap.add_argument("--ref-text", default=None, help="what the reference clip says")
    ap.add_argument("--ref-text-from", type=Path, default=None,
                    help="Piper csv to look the reference clip's text up in")
    ap.add_argument("--text-file", type=Path, default=None)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", type=Path, default=None, help="output folder; required with --text-file")
    ap.add_argument("--model", default="k2-fsa/OmniVoice")
    ap.add_argument("--lora", type=Path, default=None, help="LoRA adapter dir from fine-tuning")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--threads", type=int, default=0, help="CPU threads (0 = torch default)")
    ap.add_argument("--language", default="ur")
    ap.add_argument("--steps", type=int, default=32, help="diffusion steps; fewer is faster")
    ap.add_argument("--speed", type=float, default=None)
    ap.add_argument("--class-temperature", type=float, default=0.0,
                    help="sampling temperature for audio tokens; 0 = always the most likely (flatter)")
    ap.add_argument("--guidance", type=float, default=2.0, help="classifier-free guidance scale")
    ap.add_argument("--seed", type=int, default=None, help="random seed, for different takes of the same text")
    args = ap.parse_args()

    if args.threads:
        torch.set_num_threads(args.threads)
    if (args.ref is None) == (args.voice is None):
        raise SystemExit("give exactly one of --ref and --voice")
    if args.text_file is None and args.save_voice is None:
        raise SystemExit("nothing to do: give --text-file and/or --save-voice")
    if args.text_file is not None and args.out is None:
        raise SystemExit("--text-file needs --out")
    ref_text = args.ref_text
    if args.ref is not None and ref_text is None and args.ref_text_from:
        ref_text = dict((Path(i).name, t) for i, t in
                        (l.split("|", 1) for l in args.ref_text_from.read_text(encoding="utf-8").splitlines() if "|" in l)
                        )[args.ref.name]
    if args.ref is not None and ref_text is None:
        raise SystemExit("give --ref-text or --ref-text-from (otherwise OmniVoice loads Whisper to transcribe it)")

    dtype = torch.float32 if args.device == "cpu" else torch.float16
    t0 = time.time()
    model = OmniVoice.from_pretrained(args.model, device_map=args.device, dtype=dtype)
    if args.lora:
        from omnivoice.utils.lora import load_lora_adapter  # needs OmniVoice from source (>0.2.1)

        model = load_lora_adapter(model, str(args.lora))
    print(f"loaded in {time.time() - t0:.0f}s", flush=True)
    if args.voice is not None:
        prompt = VoiceClonePrompt.load(str(args.voice), map_location=args.device)
    else:
        prompt = model.create_voice_clone_prompt(ref_audio=str(args.ref), ref_text=ref_text)
    if args.save_voice is not None:
        args.save_voice.parent.mkdir(parents=True, exist_ok=True)
        prompt.save(str(args.save_voice))
        print(f"saved voice to {args.save_voice}")
    if args.text_file is None:
        return

    texts = read_lines(args.text_file)
    if args.limit:
        texts = texts[: args.limit]
    cfg = OmniVoiceGenerationConfig(num_step=args.steps, class_temperature=args.class_temperature,
                                    guidance_scale=args.guidance)

    args.out.mkdir(parents=True, exist_ok=True)
    if args.seed is not None:
        torch.manual_seed(args.seed)
    total_audio = total_time = 0.0
    with open(args.out / "index.tsv", "w", encoding="utf-8", newline="\n") as index:
        for n, (sid, text) in enumerate(texts, 1):
            name = f"{sid}.wav" if sid else f"{n:03d}.wav"
            t0 = time.time()
            audio = model.generate(text=text, language=args.language, voice_clone_prompt=prompt,
                                   speed=args.speed, generation_config=cfg)[0]
            took = time.time() - t0
            sf.write(args.out / name, audio, SR)
            index.write(f"{name}\t{text}\n")
            index.flush()
            sec = len(audio) / SR
            total_audio += sec
            total_time += took
            print(f"{n}/{len(texts)} {name} {sec:.1f}s audio in {took:.1f}s (RTF {took / sec:.2f})", flush=True)
    print(f"done: {total_audio:.0f}s audio in {total_time:.0f}s, RTF {total_time / max(total_audio, 1e-9):.2f}")


if __name__ == "__main__":
    main()
