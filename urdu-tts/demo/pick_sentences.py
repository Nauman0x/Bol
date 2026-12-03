"""Pick the demo sentences: some each voice was trained on ("seen") and some no voice saw ("unseen").

    python demo/pick_sentences.py --out demo/build/sets      # from the urdu-tts folder

Seen sets come from each fine-tuned voice's own training list (Rasa female, Rasa male,
Esha). Unseen sentences are Esha's held-out test lines and BOL's call-centre test lines,
kept only if their text is in none of the three training lists. Each set is an id|text
csv; Rasa sets keep the clip ids so the real recording can be shown next to them.
"""

from __future__ import annotations

import argparse
import random
import re
from pathlib import Path

DATA = Path("data")
_NORM = re.compile(r"[^\w]+")


def key(text: str) -> str:
    return _NORM.sub(" ", text).strip()


def read_csv(path: Path) -> list[tuple[str, str]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if "|" in line:
            fid, text = line.split("|", 1)
            rows.append((Path(fid).stem, text.strip()))
    return rows


def pick(rows, n, rng, min_words=4, max_words=14):
    ok = [r for r in rows if min_words <= len(r[1].split()) <= max_words and not re.search(r"[A-Za-z0-9]", r[1])]
    return rng.sample(ok, n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seen", type=int, default=5)
    ap.add_argument("--unseen", type=int, default=10)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    args.out.mkdir(parents=True, exist_ok=True)

    train = {
        "rasa_female": read_csv(DATA / "rasa_f" / "metadata.csv"),
        "rasa_male": read_csv(DATA / "rasa_m" / "metadata.csv"),
        "esha": read_csv(DATA / "esha" / "metadata.csv"),
    }
    trained_text = {key(t) for rows in train.values() for _, t in rows}

    sets = {}
    # Rasa conversational style only: closest to how BOL speaks, and comparable across voices.
    for name, rows in train.items():
        pool = [r for r in rows if "_CONV_" in r[0]] if name.startswith("rasa") else rows
        sets[f"seen_{name}"] = pick(pool, args.seen, rng)

    candidates = read_csv(DATA / "esha" / "test.csv")
    candidates += [(f"bol{i:02d}", t.strip()) for i, t in
                   enumerate(Path("sentences/test_lines.txt").read_text(encoding="utf-8").splitlines(), 1) if t.strip()]
    unseen = [r for r in candidates if key(r[1]) not in trained_text]
    rng.shuffle(unseen)
    # Half Esha held-out lines, half BOL call-centre lines (these have English words in Latin script).
    esha_part = [r for r in unseen if not r[0].startswith("bol")][: args.unseen // 2]
    bol_part = [r for r in unseen if r[0].startswith("bol")][: args.unseen - len(esha_part)]
    sets["unseen"] = esha_part + bol_part
    print(f"unseen candidates {len(candidates)}, not in any training list {len(unseen)}")

    # Casual everyday lines (demo/everyday.txt, written for the demo), also in no training list.
    everyday = [(f"day{i:02d}", t.strip()) for i, t in
                enumerate((Path(__file__).parent / "everyday.txt").read_text(encoding="utf-8").splitlines(), 1)
                if t.strip()]
    clash = [r for r in everyday if key(r[1]) in trained_text]
    if clash:
        raise SystemExit(f"everyday lines found in training data: {clash}")
    sets["everyday"] = everyday

    for name, rows in sets.items():
        with open(args.out / f"{name}.csv", "w", encoding="utf-8", newline="\n") as f:
            for fid, text in rows:
                f.write(f"{fid}|{text}\n")
        print(name, len(rows))


if __name__ == "__main__":
    main()
