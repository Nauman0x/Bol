#!/usr/bin/env bash
# After build.sh: (1) rescore every voice against the Urdu-script text (English words and numbers
# written as spoken, e.g. "order" -> آرڈر), since Whisper writes Urdu script; (2) give Bol-Esha-Voice
# TAKES extra takes per sentence (different seeds) and keep the take with the lowest CER.
#
#   bash demo/best_takes.sh        # from the urdu-tts folder in WSL, then make_site.py and upload
set -euo pipefail
cd "$(dirname "$0")/.."

REPO=/mnt/c/Users/Ehtesham/Bol/urdu-tts
B=demo/build
TAKES=${TAKES:-4}
PY=$HOME/omnivoice/.venv/bin/python
export HF_HUB_OFFLINE=1
ESHA_VOICE=${ESHA_VOICE:-export/omnivoice/Bol-Esha-Voice.pt}   # voice prompt (.pt) for Esha
SETS=$(ls $B/sets/*.csv | xargs -n1 basename | sed 's/\.csv$//')

source piper1-gpl/.venv/bin/activate
score() {  # dir: write index.tsv refs from the Urdu-script text, then CER
    local d=$1 s=$2
    awk -F'|' 'NR==FNR{t[$1]=$2; next} {sub(/\.wav$/, "", $1); print $1 ".wav\t" t[$1]}' \
        $B/sets/$s.omni.txt <(cut -f1 $d/index.tsv | sed 's/$/|/') > $d/index.tsv.new
    mv $d/index.tsv.new $d/index.tsv
    rm -f $d/cer.tsv
    PYTHONPATH=$REPO/scripts python $REPO/scripts/eval_cer.py $d --save $d/cer.tsv > /dev/null 2>&1
}
deactivate

for s in $SETS; do
    for k in $(seq 1 $TAKES); do
        out=$B/takes/bol_esha/$s/seed$k
        [ -f $out/index.tsv ] && continue
        $PY $REPO/scripts/omnivoice_synth.py --voice $ESHA_VOICE --seed $k \
            --text-file $B/sets/$s.omni.txt --out $out --device cuda:0 2>&1 | grep -E "^done|Error"
    done
done

source piper1-gpl/.venv/bin/activate
for d in $B/audio/*/*/ $B/takes/bol_esha/*/*/; do
    d=${d%/}
    if [[ $d == */takes/* ]]; then s=$(basename $(dirname $d)); else s=$(basename $d); fi
    score $d $s
done
deactivate

# Keep the clearest take per sentence (the build.sh take counts as one of them).
python3 - $B <<'PY'
import csv, shutil, sys
from pathlib import Path
b = Path(sys.argv[1])
for setdir in sorted((b / "audio" / "bol_esha").iterdir()):
    takes = [setdir] + sorted((b / "takes" / "bol_esha" / setdir.name).glob("seed*"))
    rows = {}
    for t in takes:
        for r in csv.DictReader(open(t / "cer.tsv", encoding="utf-8"), delimiter="\t"):
            if r["file"] not in rows or float(r["cer"]) < float(rows[r["file"]][1]["cer"]):
                rows[r["file"]] = (t, r)
    for f, (t, r) in rows.items():
        if t != setdir:
            shutil.copy(t / f, setdir / f)
    with open(setdir / "cer.tsv", "w", encoding="utf-8", newline="\n") as out:
        w = csv.DictWriter(out, fieldnames=list(next(iter(rows.values()))[1].keys()), delimiter="\t")
        w.writeheader()
        for f in sorted(rows):
            w.writerow(rows[f][1])
    print(setdir.name, " ".join(f"{f[:-4]}:{float(r['cer']):.3f}" for f, (_, r) in sorted(rows.items())))
PY
