"""taxonomy.py : failure taxonomy v1 (the proposal's "no tag, no fine-tune" gate) from the blind 210-item mix.

Reads data/work/eval_judge_v2/taxonomy.part*.jsonl (modes tagged blind per reply) and eval.key.json (which arm wrote
each reply), then reports the per-mode error rate per arm with Wilson 95% intervals, and paired McNemar-style exact
tests base -> v2 (same 70 caller turns). Writes report/taxonomy/taxonomy_v1.json and prints a markdown table.
  python scripts/taxonomy.py"""
import collections, json, math, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
JD = ROOT / "data/work/eval_judge_v2"
MODES = ["code_switch", "invented_fact", "misunderstood", "arithmetic", "number_handling", "missed_handoff",
         "honorific", "negotiation", "unsafe_medical", "too_long_or_format"]
ARMS = {"base": "B (prompt only)", "c1": "C1 (c1 LoRA)", "v2": "C2 (v2 LoRA)"}

tags = {}
for p in sorted(JD.glob("taxonomy.part*.jsonl")):
    for l in p.read_text(encoding="utf-8").splitlines():
        if l.strip(): j = json.loads(l); tags[j["item"]] = j
key = json.loads((JD / "eval.key.json").read_text())
by = collections.defaultdict(dict)  # arm -> (set,id) -> set(modes)
for item, k in key.items():
    arm = k["set"].split("_", 1)[1]
    by[arm][(k["set"].split("_")[0], k["id"])] = set(tags[item]["modes"])


def wilson(x, n, z=1.96):
    if n == 0: return (0, 0)
    p = x / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def exact_p(b, c):  # two-sided exact McNemar on discordant pairs
    n = b + c
    if n == 0: return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


res = {}
ids = sorted(by["base"])
for m in MODES + ["any_failure"]:
    row = {}
    for arm in ARMS:
        hit = [(bool(by[arm][i]) if m == "any_failure" else m in by[arm][i]) for i in ids]
        x, n = sum(hit), len(hit); lo, hi = wilson(x, n)
        row[arm] = {"errors": x, "n": n, "rate": x / n, "ci95": [round(lo, 3), round(hi, 3)]}
    hb = [(bool(by["base"][i]) if m == "any_failure" else m in by["base"][i]) for i in ids]
    hv = [(bool(by["v2"][i]) if m == "any_failure" else m in by["v2"][i]) for i in ids]
    fixed = sum(a and not b for a, b in zip(hb, hv)); broke = sum(b and not a for a, b in zip(hb, hv))
    row["base_to_v2"] = {"fixed": fixed, "new": broke, "p_exact": round(exact_p(fixed, broke), 4)}
    res[m] = row

out = ROOT / "report/taxonomy"; out.mkdir(parents=True, exist_ok=True)
(out / "taxonomy_v1.json").write_text(json.dumps({"n_turns": len(ids), "arms": ARMS, "modes": res}, indent=1), encoding="utf-8")
print(f"| Failure mode | {' | '.join(ARMS.values())} | base->v2 fixed / new | p |")
print("|---|" + "---|" * (len(ARMS) + 2))
for m, row in res.items():
    cells = [f"{100 * row[a]['rate']:.0f}% ({row[a]['errors']}/{row[a]['n']})" for a in ARMS]
    print(f"| {m} | " + " | ".join(cells) + f" | {row['base_to_v2']['fixed']} / {row['base_to_v2']['new']} | {row['base_to_v2']['p_exact']} |")
