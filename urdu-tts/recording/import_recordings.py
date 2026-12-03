"""Import a recording session that was pushed to git with Git LFS as a raw training set.

A friend who records on her own machine pushes `Sound 0001.wav` ... to a branch
(the .wav files are Git LFS objects). This turns them into the layout
prepare_dataset.py expects, pairing clip N with line N of the recording script:

    # 1. Windows, in the repo: download the audio, then list branch path -> LFS object
    git lfs fetch origin dev-esha -I "recordings/*"
    python recording/import_recordings.py map --ref origin/dev-esha --folder recordings --out map.tsv

    # 2. WSL: copy the objects into <out>/wavs/NNNN.wav and write <out>/raw.tsv
    python recording/import_recordings.py copy --map map.tsv --script recording/script.txt \
        --lfs-dir /mnt/c/Users/<you>/Bol/.git/lfs/objects --out data/raw_esha

The pairing by number is an assumption (the recording tool did not save the text),
so check it with recording/check_recordings.py before training.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

NUMBER = re.compile(r"(\d+)\.wav$", re.IGNORECASE)


def git(*args: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], check=True, capture_output=True, **kw)


def cmd_map(args) -> None:
    listing = git("ls-tree", "-r", args.ref, "--", args.folder).stdout.decode("utf-8", "replace")
    entries = []  # (number, blob, path)
    for line in listing.splitlines():
        meta, _, path = line.partition("\t")
        m = NUMBER.search(path)
        if m:
            entries.append((int(m.group(1)), meta.split()[2], path))
    if not entries:
        sys.exit(f"No numbered .wav files under {args.ref}:{args.folder}")

    # One `git cat-file --batch` for every pointer instead of a process per file.
    proc = subprocess.run(
        ["git", "cat-file", "--batch"],
        input="".join(blob + "\n" for _, blob, _ in entries).encode(),
        capture_output=True,
        check=True,
    )
    data, pos, rows = proc.stdout, 0, []
    for number, blob, path in entries:
        end = data.index(b"\n", pos)
        _, _, size = data[pos:end].decode().split()
        body = data[end + 1 : end + 1 + int(size)].decode("utf-8", "replace")
        pos = end + 1 + int(size) + 1
        oid = re.search(r"^oid sha256:([0-9a-f]{64})$", body, re.MULTILINE)
        osize = re.search(r"^size (\d+)$", body, re.MULTILINE)
        if not (oid and osize):
            sys.exit(f"{path} is not a Git LFS pointer (a plain file?):\n{body[:120]}")
        rows.append((number, oid.group(1), osize.group(1), path))
    rows.sort()
    Path(args.out).write_text("".join("\t".join(map(str, r)) + "\n" for r in rows), encoding="utf-8")
    numbers = [r[0] for r in rows]
    gaps = sorted(set(range(1, max(numbers) + 1)) - set(numbers))
    print(f"{len(rows)} clips, numbered {min(numbers)}-{max(numbers)}, {len(gaps)} gaps {gaps[:10]}")
    print(f"{sum(int(r[2]) for r in rows) / 1e6:.0f} MB of audio -> {args.out}")


def cmd_copy(args) -> None:
    script = [
        " ".join(l.split()) for l in Path(args.script).read_text(encoding="utf-8").splitlines() if l.strip()
    ]
    wavs = Path(args.out) / "wavs"
    wavs.mkdir(parents=True, exist_ok=True)
    lfs, missing, bad_size, beyond, lines = Path(args.lfs_dir), [], [], [], []
    for number, oid, size, path in (r.split("\t") for r in Path(args.map).read_text(encoding="utf-8").splitlines()):
        number = int(number)
        src = lfs / oid[:2] / oid[2:4] / oid
        if not src.exists():
            missing.append(path)
            continue
        if src.stat().st_size != int(size):
            bad_size.append(path)
            continue
        if number > len(script):
            beyond.append(number)
            continue
        name = f"{number:04d}.wav"
        if not (wavs / name).exists() or (wavs / name).stat().st_size != int(size):
            shutil.copyfile(src, wavs / name)
        lines.append(f"{name}\t{script[number - 1]}\n")
    (Path(args.out) / "raw.tsv").write_text("".join(lines), encoding="utf-8")
    print(f"{len(lines)} clips copied to {wavs}; raw.tsv paired with {args.script} by number")
    for label, items in (("missing LFS object", missing), ("wrong size", bad_size), ("beyond the script", beyond)):
        if items:
            print(f"  {len(items)} {label}: {items[:5]}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("map")
    m.add_argument("--ref", required=True)
    m.add_argument("--folder", default="recordings")
    m.add_argument("--out", required=True)
    m.set_defaults(fn=cmd_map)
    c = sub.add_parser("copy")
    c.add_argument("--map", required=True)
    c.add_argument("--script", required=True)
    c.add_argument("--lfs-dir", required=True)
    c.add_argument("--out", required=True)
    c.set_defaults(fn=cmd_copy)
    a = ap.parse_args()
    a.fn(a)
