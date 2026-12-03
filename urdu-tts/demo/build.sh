#!/usr/bin/env bash
# Build the voice comparison demo site (demo/site, deployed to Vercel).
#
#   bash demo/build.sh          # from the urdu-tts folder in WSL; needs the GPU for OmniVoice and Whisper
#
# Four voices speak the same sentences: stock Piper (ur_PK-fasih, no fine-tune), Piper fine-tuned
# on Rasa female, Piper fine-tuned on Rasa male, and Bol-Esha-Voice
# (OmniVoice zero-shot clone of Esha, the voice BOL serves; LORA=<checkpoint> to demo the LoRA fine-tune instead).
# Sets: sentences each fine-tuned voice was trained on (seen_*) and sentences none was (unseen).
# Rasa's real recordings are included (CC BY 4.0); Esha's are not (not cleared for public release).
set -euo pipefail
cd "$(dirname "$0")/.."

REPO=/mnt/c/Users/Ehtesham/Bol/urdu-tts   # scripts are run from the repo copy (newest)
B=demo/build
LORA=${LORA:-}
OMNI_PY=$HOME/omnivoice/.venv/bin/python
export HF_HUB_OFFLINE=1
ESHA_VOICE=${ESHA_VOICE:-export/omnivoice/Bol-Esha-Voice.pt}   # voice prompt (.pt) for Esha
declare -A PIPER=(
    [stock]=voices/ur/ur_PK/fasih/medium/ur_PK-fasih-medium.onnx
    [rasa_female]=export/ur_PK-bol_rasa_female-medium.onnx
    [rasa_male]=export/ur_PK-bol_rasa_male-medium.onnx
)

python3 $REPO/demo/pick_sentences.py --out $B/sets
SETS=$(ls $B/sets/*.csv | xargs -n1 basename | sed 's/\.csv$//')

source piper1-gpl/.venv/bin/activate
for v in "${!PIPER[@]}"; do
    for s in $SETS; do
        out=$B/audio/$v/$s
        [ -f $out/index.tsv ] && continue
        PYTHONPATH=$REPO/scripts python $REPO/scripts/synth.py --model ${PIPER[$v]} --text-file $B/sets/$s.csv \
            --name-from-id --lexicon $REPO/lexicon/english_ur.tsv $REPO/lexicon/urdu_fix.tsv --out $out | tail -1
    done
done

# Rasa real recordings for their seen sets.
for v in rasa_female rasa_male; do
    case $v in rasa_female) src=data/rasa_f ;; rasa_male) src=data/rasa_m ;; esac
    out=$B/audio/real_$v/seen_$v; mkdir -p $out; : > $out/index.tsv
    while IFS='|' read -r id text; do cp $src/wavs/$id.wav $out/; printf '%s.wav\t%s\n' "$id" "$text" >> $out/index.tsv; done < $B/sets/seen_$v.csv
done

# OmniVoice gets the same number and English-to-Urdu-script normalisation as in the server.
deactivate
for s in $SETS; do
    out=$B/audio/bol_esha/$s
    [ -f $out/index.tsv ] && continue
    PYTHONPATH=$REPO/scripts $OMNI_PY - "$B/sets/$s.csv" "$B/sets/$s.omni.txt" <<'PY'
import sys
from pathlib import Path
from normalize_ur import load_lexicons, normalize
lex = load_lexicons(Path("lexicon") / n for n in ("roman_ur.tsv", "english_ur.tsv", "roman_ur_extra.tsv"))
rows = [l.split("|", 1) for l in open(sys.argv[1], encoding="utf-8").read().splitlines()]
open(sys.argv[2], "w", encoding="utf-8").write("".join(f"{i}|{normalize(t, lex)}\n" for i, t in rows))
PY
    $OMNI_PY $REPO/scripts/omnivoice_synth.py --voice $ESHA_VOICE ${LORA:+--lora $LORA} \
        --text-file $B/sets/$s.omni.txt --out $out --device cuda:0 2>&1 | grep -E "^done|Error"
    # Score against the original text, like the Piper voices.
    sed 's/|/.wav\t/' $B/sets/$s.csv > $out/index.tsv
done

# Whisper CER per voice and set.
source piper1-gpl/.venv/bin/activate
for d in $B/audio/*/*/; do
    cer=${d%/}/cer.tsv
    [ -f $cer ] || PYTHONPATH=$REPO/scripts python $REPO/scripts/eval_cer.py $d --save $cer > /dev/null 2>&1
done
deactivate

python3 $REPO/demo/make_site.py --build $B --site demo/site
