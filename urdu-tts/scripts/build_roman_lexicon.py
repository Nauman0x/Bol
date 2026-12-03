"""build_roman_lexicon.py : Roman-Urdu -> Urdu-script word lexicon for the Piper server (lexicon/roman_ur.tsv).

The fine-tuned LLM (urdu-llm lora-v2) answers in Roman Urdu, which the Urdu Piper voices cannot read. This builds a
word lookup from Roman-Urdu-Parl (Alam & Hussain 2022; HF mirror Mavkif/Roman-Urdu-Parl-split, Apache-2.0,
6.37M sentence pairs): sentence pairs with the same word count are aligned word by word, and each Roman spelling
keeps its most frequent Urdu spelling. The server loads it before english_ur.tsv, so the hand-made loanword
spellings still win. Lookup costs microseconds per word, so it adds no measurable latency.

The mirror's Urdu column is UTF-8 that was decoded as cp1252 (mojibake); fix_mojibake() reverses that.
    python build_roman_lexicon.py <dir with train-*.parquet> <out.tsv> [--min-count 3]"""
import argparse, collections, glob, re, sys

import pyarrow.parquet as pq

_CP1252 = {}
for b in range(0x80, 0xA0):
    try: _CP1252[bytes([b]).decode("cp1252")] = b
    except UnicodeDecodeError: pass


def fix_mojibake(s):
    out = bytearray()
    for ch in s:
        o = ord(ch)
        if ch in _CP1252: out.append(_CP1252[ch])
        elif o < 256: out.append(o)
        elif 0xDC80 <= o <= 0xDCFF: out.append(o - 0xDC00)
        else: return None
    try: return out.decode("utf-8")
    except UnicodeDecodeError: return None


ROMAN = re.compile(r"^[a-z']+$")
URDU = re.compile(r"^[؀-ۿݐ-ݿ]+$")
ARABIC_TO_URDU = str.maketrans({"ي": "ی", "ك": "ک", "ه": "ہ"})  # ي ك ه -> ی ک ہ


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("out"); ap.add_argument("--min-count", type=int, default=3)
    a = ap.parse_args()
    pairs = collections.defaultdict(collections.Counter)
    n = used = 0
    for f in sorted(glob.glob(f"{a.src}/train-*.parquet")):
        t = pq.read_table(f).to_pydict()
        for ur, ro in zip(t["Urdu text"], t["Roman-Urdu text"]):
            n += 1
            if not ur or not ro: continue
            ur = fix_mojibake(ur) if not URDU.search(ur.split()[0]) else ur
            if not ur: continue
            uw, rw = ur.split(), ro.lower().split()
            if len(uw) != len(rw): continue
            used += 1
            for u, r in zip(uw, rw):
                if ROMAN.match(r) and URDU.match(u): pairs[r][u.translate(ARABIC_TO_URDU)] += 1
        print(f"{f}: {n} rows read, {used} aligned", file=sys.stderr, flush=True)
    rows = []
    for r, c in pairs.items():
        u, k = c.most_common(1)[0]
        if k >= a.min_count and k / sum(c.values()) >= 0.3: rows.append((r, u, k))
    rows.sort(key=lambda x: -x[2])
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("# Roman-Urdu word -> Urdu spelling, built by scripts/build_roman_lexicon.py from Roman-Urdu-Parl (Apache-2.0).\n")
        f.write("# Loaded before english_ur.tsv, which overrides it for English loanwords. word<TAB>Urdu, most frequent first\n")
        for r, u, k in rows: f.write(f"{r}\t{u}\n")  # two columns: normalize_ur.load_lexicon keeps everything after the first tab
    print(f"{len(rows)} entries from {used}/{n} aligned pairs -> {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
