# To do on the RTX 5070 PC

## 0. Get the code (in WSL)
```
git fetch origin
git checkout fyp1-pending
git lfs pull
```

## 1. Latency run
Terminal 1, LLM server (expects the models in `~/urdu-llm`):
```
bash urdu-llm/scripts/serve_v2.sh
```
Terminal 2, voice server, inside the Piper venv:
```
cd urdu-tts && python server/serve.py --voices models --port 8030
```
Terminal 3, from the repo root:
```
export GROQ_API_KEY=...        # never commit this
for c in 1 2 4 8; do python3 urdu-eval/scripts/e2e_latency.py --concurrency $c; done
```
Terminal 4, while the runs go:
```
nvidia-smi --query-gpu=power.draw,memory.used --format=csv -l 1
```
- [ ] `urdu-eval/results/e2e_latency_c1.json`, `c2`, `c4`, `c8` created
- [ ] Note typical power draw (W) and peak memory
- [ ] Commit and push the result files

`e2e_latency.py` has only been tested against fake servers. The LLM server has 2 slots
(`--parallel 2`), so runs at 4 and 8 will include queueing.

## 2. Listening-test scores (any machine with the database URL)
Create `eval-recorder/.env.local` (git-ignored) containing `AIVEN_DATABASE_URL=...`, then:
```
cd eval-recorder
npm ci
node scripts/export_ratings.mjs
python ../urdu-eval/scripts/score_listening.py exports/ratings.csv
```
- [ ] MOS, 95% CI and rater agreement recorded

The scorer covers the naturalness question only. Accent ("sounds local") and A/B still need adding.

## 3. Cost per minute
Needs: PC or GPU price, months to spread it over, power draw (from step 1), electricity rate per kWh,
concurrency (from step 1) and share of the day in use.
```
python urdu-eval/scripts/cost_model.py --hardware-usd <price> --amortise-months <months> \
  --power-watts <watts> --usd-per-kwh <rate> --concurrency <n> --utilisation <0-1>
```
- [ ] Output saved with its assumptions. Hosted speech recognition is extra: add `--other-usd-per-min`.

## 4. Check
- [ ] The published Esha voice (`ur_PK-bol_esha-medium`, epoch 110) is the one trained on the 6 h set
