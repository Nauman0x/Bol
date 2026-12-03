"""gen_dialogues.py : in-session generation of multi-turn Urdish support dialogues (no API calls).

  brief    python scripts/gen_dialogues.py brief --batches 20 --per 25 --seed 0
           writes data/work/gen/NNN.brief.md (one business per batch, scenario + caller persona + real seed lines)
  validate python scripts/gen_dialogues.py validate NNN      checks data/work/gen/NNN.out.jsonl, writes NNN.report.json
  merge    python scripts/gen_dialogues.py merge             all passing dialogues -> data/sft/train_v2.jsonl (one row per agent turn)

Caller turns are style-anchored on REAL customer messages (data/real/customer_seeds.jsonl, Inferencelab corpus,
Apache-2.0). Agent turns are written by Claude in-session and tagged synthetic. Held-out ('test') business types are
never briefed here."""
import argparse, collections, json, pathlib, random, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from prompts import GENDER, CALLER  # noqa: E402,F401

ROOT = pathlib.Path(__file__).resolve().parent.parent
GEN = ROOT / "data/work/gen"
BIZ = json.loads((ROOT / "data/gen/businesses.json").read_text(encoding="utf-8"))
BIZ = {k: v for k, v in BIZ.items() if not k.startswith("_")}
RULES = json.loads((ROOT / "data/bakeoff/probe_systems.json").read_text(encoding="utf-8"))["common_rules"]
SEEDS = [json.loads(l) for l in (ROOT / "data/real/customer_seeds.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

# scenario tags = failure-taxonomy targets; weight = how often they are drawn
SCEN = {
    "order": 3, "price": 2, "product_question": 2, "delivery": 2, "complaint": 3, "refund_exchange": 2,
    "booking": 2, "negotiation": 2, "payment": 1, "address_landmark": 2, "number_readback": 2,
    "unknown_fact_handoff": 3, "status_followup": 1, "english_caller": 1, "angry_caller": 2,
    "wrong_number_or_smalltalk": 1, "emergency": 1,
}
NOT_FOR = {"emergency": {"rest", "clothing", "mobile", "salon", "courier", "acrepair"},
           "booking": {"courier", "mobile", "pharmacy", "clothing"}}
SEED_CAT = {"order": "order", "price": "price", "product_question": "product_question", "delivery": "delivery",
            "complaint": "complaint", "refund_exchange": "complaint", "angry_caller": "complaint",
            "status_followup": "contact", "booking": "booking"}
PERSONAS = [
    "young man, very casual (bhai, yar), heavy SMS spelling (nhi, h, kr, ap)",
    "young woman, casual, mixes English words, short messages",
    "middle-aged man, polite, uses aap and ji, fairly standard Roman Urdu spelling",
    "middle-aged woman (aunty), polite but direct, some Punjabi flavour",
    "elderly man (uncle/baba ji), slow and respectful, simple words, repeats himself",
    "student, mixes a lot of English, casual",
    "busy professional, mostly English with some Urdu",
    "irritated customer, short sentences, blames the business",
    "first-time caller, unsure what to ask, needs guidance",
    "Karachi speaker, uses 'yaar', 'abay' style casualness but not abusive",
]
AGENT_FEMALE_SHARE = {"salon": 1.0}  # every other business: 0.5, so the prompt, not the business, sets the gender
SCHEMA = '{"id": "<NNN-xx>", "biz": "<biz>", "tag": "<scenario>", "agent_gender": "male|female", "persona": "<persona label>", "seed_ids": ["ilab...."], "turns": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}, ...]}'


def brief(a):
    rnd = random.Random(a.seed)
    GEN.mkdir(parents=True, exist_ok=True)
    train_biz = [k for k, v in BIZ.items() if v["split"] == "train"]
    by_cat = collections.defaultdict(list)
    for s in SEEDS: by_cat[s["category"]].append(s)
    for b in range(a.batches):
        biz = train_biz[b % len(train_biz)]
        tags = [t for t in SCEN if biz not in NOT_FOR.get(t, ())]
        items = []
        for i in range(a.per):
            tag = rnd.choices(tags, weights=[SCEN[t] for t in tags])[0]
            pool = by_cat.get(SEED_CAT.get(tag, ""), []) or SEEDS
            seeds = rnd.sample(pool, 1) + rnd.sample(SEEDS, 2)
            ag = "female" if rnd.random() < AGENT_FEMALE_SHARE.get(biz, 0.5) else "male"
            items.append({"id": f"{b:03d}-{i:02d}", "tag": tag, "agent_gender": ag, "persona": rnd.choice(PERSONAS),
                          "turns": rnd.choice([2, 2, 3, 3, 3, 4, 4, 5]), "seeds": seeds})
        md = [f"# Batch {b:03d}: {biz} ({BIZ[biz]['type']})\n",
              "Write the dialogues below as JSON lines into `data/work/gen/%03d.out.jsonl` (one object per line, no other text).\n" % b,
              "## Agent rules (the agent side MUST follow these exactly)\n", RULES, "\n\n## Business card (the ONLY facts the agent may use)\n", BIZ[biz]["card"],
              f"\nThe agent is the {BIZ[biz]['staff']}.\n",
              "\n## How to write\n"
              "- Each dialogue is a phone call/WhatsApp-style exchange: user turn first, agent turn last; `turns` = the number of user turns (each followed by one agent reply).\n"
              "- **Caller side must sound like real Pakistani customers.** Copy the spelling habits, slang, abbreviations and English mixing of the REAL seed messages given per item (nhi/nahi/nai, h/hy/hai, kr/kar, plz, bhai, yar, sir g). Typos are fine. Never polish the caller. You may adapt the first seed into the opening line when it fits this business; otherwise just imitate its style.\n"
              "- **Agent side:** polite natural Urdish as staff really speak, 1-2 short sentences, <=35 words, an opening 'ji', 'ji bilkul', 'ji sahab' etc. when natural, aap by default; match a casual caller with 'bhai'/'sir' but stay respectful. No emoji, markdown, lists, brackets, Urdu script.\n"
              "- **Numbers:** prices may be numerals (e.g. 1520 rupay). Phone numbers, tracking numbers, article numbers and order IDs spoken by the agent must be in words digit by digit (e.g. 'zero teen do do...').\n"
              "- **Facts:** use only the card. Totals must be arithmetically correct. If the caller asks something the card does not cover, the agent says so and offers the manager/reception/complaints team; never invent.\n"
              "- Scenario meanings: unknown_fact_handoff = caller asks something NOT on the card; number_readback = caller gives a phone/tracking/article number and the agent reads it back in words to confirm; address_landmark = caller gives an address by landmarks; negotiation = caller haggles; english_caller = caller writes mostly English (agent still answers in Urdish, may use more English words); wrong_number_or_smalltalk = caller is confused or chats, agent politely steers; emergency = medical emergency, agent tells them to call 1122 / go to hospital at once, nothing else.\n"
              "- **Never claim what the agent cannot know:** stock, order/parcel status, rider location, a slot being free, unless the card gives it. Say the team will check and confirm. Do not admit fault before the complaint is checked; apologise for the trouble instead.\n"
              "- **Hand-off target:** use the exact team the card names (complaints team, reception, manager, pharmacist on duty, senior beautician, claims team, technician).\n"
              "- **Vary agent openers:** about a third of agent replies should start with 'ji' (real staff say it often; do not drop it entirely); also use 'acha', 'theek hai', 'zaroor', 'maazrat', the caller's name, or start directly with the answer.\n"
              "- **Gender agreement (Urdu verbs agree with the speaker):** each item gives the agent's gender, which the real system prompt states as 'AGENT GENDER: male/female'. The agent's own verbs must match it in EVERY reply: male = karta hoon, deta hoon, raha hoon, karunga, dunga; female = karti hoon, deti hoon, rahi hoon, karungi, dungi. The caller's own verbs must match the caller's gender (a woman says 'le leti hoon', 'aa rahi hoon'). The agent addresses an unknown-gender caller with respectful plural forms (aap lena chahenge); once the caller is clearly a woman, feminine forms (aap lengi, aa sakti hain). Third persons keep their own gender (manager sahab batayenge). In about a quarter of dialogues let the caller's gender show only through her/his own verbs, so the agent must pick it up.\n"
              "- Vary openings (salam, AOA, hello, direct question), lengths and outcomes (some callers do not buy, some get handed off). Do not reuse the same agent sentence across dialogues.\n"
              f"\n## Output schema (one per line)\n`{SCHEMA}`\n\n## Items\n"]
        for it in items:
            seed_txt = "\n".join(f"  - `{s['id']}` ({s['category']}): {s['text']}" for s in it["seeds"])
            md.append(f"### {it['id']}\n- tag: **{it['tag']}**; agent: **{it['agent_gender']}**; user turns: {it['turns']}; caller: {it['persona']}\n- real seed messages (style reference):\n{seed_txt}\n")
        (GEN / f"{b:03d}.brief.md").write_text("\n".join(md), encoding="utf-8")
        (GEN / f"{b:03d}.items.json").write_text(json.dumps({"biz": biz, "items": items}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"wrote {a.batches} briefs to {GEN}")


URDU = re.compile(r"[؀-ۿ]")
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF☀-➿]")
MARKUP = re.compile(r"[*#_\[\]{}<>|`]|^\s*[-•\d]+[.)]\s", re.M)
LONGNUM = re.compile(r"\b0\d{2,3}[\s-]?\d{6,8}\b|\b\d{9,}\b|\b\d{4}[\s-]\d{3,4}[\s-]\d{3,4}\b")  # phone/tracking-like digit strings


def numbers(s): return {int(x) for x in re.findall(r"\d+", s.replace(",", ""))}


def check(d, biz):
    errs, flags = [], []
    if d.get("biz") != biz: errs.append("biz mismatch")
    t = d.get("turns") or []
    if len(t) < 2 or len(t) % 2 or any(x.get("role") != ("user" if i % 2 == 0 else "assistant") for i, x in enumerate(t)):
        errs.append("turns must alternate user/assistant and end with assistant"); return errs, flags
    card_nums = numbers(BIZ[biz]["card"])
    for i, x in enumerate(t):
        c = (x.get("content") or "").strip()
        if not c: errs.append(f"turn {i} empty"); continue
        if x["role"] != "assistant": continue
        if len(c.split()) > 35: errs.append(f"turn {i} >35 words")
        if URDU.search(c): errs.append(f"turn {i} urdu script")
        if EMOJI.search(c): errs.append(f"turn {i} emoji")
        if MARKUP.search(c): errs.append(f"turn {i} markup")
        if LONGNUM.search(c): errs.append(f"turn {i} long number in digits (must be words)")
        if re.search(r"complaint (number|no)\.?\s+(\w+\s+){2,}.*\bhai\b", c, re.I): flags.append(f"turn {i} states a complaint number: agents must not invent one")
        if len(re.findall(r"[.?!](\s|$)", c)) > 3: errs.append(f"turn {i} too many sentences")
        prior = numbers(" ".join(y["content"] for y in t[:i]))
        new = {n for n in numbers(c) if n >= 10} - card_nums - prior
        if re.search(r"stock (mein|me|main) (hai|hain|available)|dono stock|available hai", c, re.I): flags.append(f"turn {i} claims availability: check the card allows it")
        if new: flags.append(f"turn {i} numbers not on card/prior turns (check arithmetic): {sorted(new)}")
    return errs, flags


def validate(a):
    n = a.batch.zfill(3)
    biz = json.loads((GEN / f"{n}.items.json").read_text(encoding="utf-8"))["biz"]
    src = GEN / f"{n}.out.jsonl"
    ok, bad, flagged = [], [], []
    for ln, line in enumerate(src.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip(): continue
        try: d = json.loads(line)
        except json.JSONDecodeError as e: bad.append({"line": ln, "errs": [f"json: {e}"]}); continue
        errs, flags = check(d, biz)
        (bad if errs else ok).append({"id": d.get("id"), "line": ln, "errs": errs, "flags": flags})
        if flags and not errs: flagged.append({"id": d.get("id"), "flags": flags})
    rep = {"batch": n, "biz": biz, "pass": len(ok), "fail": len(bad), "failures": bad, "flagged_for_review": flagged}
    (GEN / f"{n}.report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("batch", "biz", "pass", "fail")}), f"flagged={len(flagged)}")
    for b in bad: print("  FAIL", b.get("id"), b["errs"])
    for f in flagged: print("  FLAG", f["id"], f["flags"])


def agent_gender(d):
    """Round-1 dialogues carry no label: read it off the agent's own verbs. Gender-neutral dialogues are split 50/50 by
    a hash of the id (salon = female), so in training the system prompt, not the business, decides the gender."""
    from gender_check import M1, F1, g
    seen = g(" ".join(t["content"] for t in d["turns"] if t["role"] == "assistant"), M1, F1)
    if seen in ("m", "f"): return {"m": "male", "f": "female"}[seen]
    if d["biz"] == "salon": return "female"
    return "female" if sum(map(ord, d["id"])) % 2 else "male"


def merge(a):
    rows, dialogues, firsts = [], 0, set()
    for out in sorted(GEN.glob("*.out.jsonl")):
        n = out.name[:3]
        biz = json.loads((GEN / f"{n}.items.json").read_text(encoding="utf-8"))["biz"]
        rejected = set((GEN / f"{n}.reject.txt").read_text().split()) if (GEN / f"{n}.reject.txt").exists() else set()
        for line in out.read_text(encoding="utf-8").splitlines():
            if not line.strip(): continue
            d = json.loads(line)
            if d["id"] in rejected or check(d, biz)[0]: continue
            key = re.sub(r"\W+", " ", d["turns"][0]["content"].lower()).strip()
            if key in firsts: continue
            firsts.add(key); dialogues += 1
            t = d["turns"]
            ag = d.get("agent_gender") or agent_gender(d)
            flipped = False
            if not d.get("agent_gender") and ag == "male" and biz != "salon" and (sum(map(ord, d["id"])) // 2) % 2:
                # balance: about half of round-1 male agents become female; only first-person agent verbs change
                from gender_check import to_female
                t = [dict(x, content=to_female(x["content"])) if x["role"] == "assistant" else x for x in t]
                ag, flipped = "female", True
            for i in range(1, len(t), 2):
                rows.append({"biz": biz, "tag": d["tag"], "agent_gender": ag, "gender_flipped": flipped, "history": t[:i - 1], "user": t[i - 1]["content"], "assistant": t[i]["content"],
                             "source": "synthetic", "gen": "claude-in-session", "dialogue_id": d["id"], "seed_ids": d.get("seed_ids", [])})
    out = ROOT / "data/sft/train_v2.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"{dialogues} dialogues -> {len(rows)} rows in {out}")
    print(json.dumps(collections.Counter(r["biz"] for r in rows)), json.dumps(collections.Counter(r["tag"] for r in rows)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("brief"); b.add_argument("--batches", type=int, default=20); b.add_argument("--per", type=int, default=25); b.add_argument("--seed", type=int, default=0)
    v = sp.add_parser("validate"); v.add_argument("batch")
    sp.add_parser("merge")
    a = ap.parse_args(); {"brief": brief, "validate": validate, "merge": merge}[a.cmd](a)
