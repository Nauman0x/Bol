"""gender_check.py : Urdu gender agreement audit for generated dialogues (data/work/gen/*.out.jsonl).

Urdu verbs agree with the speaker/subject: main karta/deta/raha hoon (male) vs karti/deti/rahi hoon (female);
karunga/karungi, dunga/dungi. Checks:
  1. agent self-reference: which gender each dialogue's agent uses, and dialogues that MIX both;
  2. caller self-reference vs persona (a 'woman'/'aunty' caller saying 'karta hoon' is wrong);
  3. agent addressing a caller known to be female with masculine 'aap ... sakte/karenge/aayenge' forms.
Run: python scripts/gender_check.py [--show N]"""
import argparse, collections, json, pathlib, re

GEN = pathlib.Path(__file__).resolve().parent.parent / "data/work/gen"
STEM = r"(kar|de|le|rah|sak|chah|bata|bhej|dekh|samajh|pooch|puch|connect kar|note kar|check kar|confirm kar|likh|parh|sun|ja|aa|kehna chah)"
# first-person forms: '<stem>ta/ti hoon', '<stem>unga/ungi', 'doon ga/gi'
M1 = re.compile(rf"\b{STEM}(ta|ra)\s+(hoon|hun|hu|tha)\b|\b\w+(unga|oonga|onga)\b|\b(doon|dun|loon|lun)\s?ga\b|\bmain\s+\w+\s+(gaya|aaya|chuka)\b", re.I)
F1 = re.compile(rf"\b{STEM}(ti|ri)\s+(hoon|hun|hu|thi)\b|\b\w+(ungi|oongi|ongi)\b|\b(doon|dun|loon|lun)\s?gi\b|\bmain\s+\w+\s+(gayi|gai|aayi|chuki)\b", re.I)
# agent addressing the caller (2nd person aap): masculine plural-respect vs feminine forms
ADDR_M = re.compile(r"\baap\b(?!\s+(ko|se|ki|ka|ke|ne|kay|ke liye)\b)(?:(?!\b(manager|team|woh|wo|hum|main|doctor|technician|rider|beautician|pharmacist)\b)[^.?!,]){0,30}?\b(sakte|karenge|aayenge|ayenge|jayenge|lenge|denge|rahe|chahte|bhejenge|batayenge|aaye the|gaye the)\b", re.I)
ADDR_F = re.compile(r"\baap\b(?!\s+(ko|se|ki|ka|ke|ne|kay|ke liye)\b)(?:(?!\b(manager|team|woh|wo|hum|main|doctor|technician|rider|beautician|pharmacist)\b)[^.?!,]){0,30}?\b(sakti|karengi|aayengi|ayengi|jayengi|lengi|dengi|rahi|chahti|bhejengi|batayengi|aayi thi|gayi thi)\b", re.I)
FEMALE_PERSONA = re.compile(r"woman|aunty|girl|baji|lady|mother|ammi", re.I)
MALE_PERSONA = re.compile(r"\bman\b|uncle|baba|boy|bhai\b", re.I)


_FLIP = [  # first-person masculine -> feminine, agent turns only (3rd-person 'order aa raha hai' has no 'hoon')
    (re.compile(r"\b(\w+?)(ta)(\s+(?:hoon|hun|hu))\b", re.I), r"\1ti\3"),
    (re.compile(r"\b(\w+?)(ra)(ha)(\s+(?:hoon|hun|hu))\b", re.I), r"\1rahi\4"),
    (re.compile(r"\braha(\s+(?:hoon|hun|hu))\b", re.I), r"rahi\1"),
    (re.compile(r"\b(\w+?)(unga|oonga|onga)\b", re.I), lambda m: m.group(1) + {"unga": "ungi", "oonga": "oongi", "onga": "ongi"}[m.group(2).lower()]),
    (re.compile(r"\b(doon|dun|loon|lun)(\s?)ga\b", re.I), r"\1\2gi"),
]


# Negatives drop 'hoon' ("main nahi kar sakta"), so the verb alone carries gender. Count/flip it only when the agent
# is the subject: 'main/mai' in the same clause, or the agent idiom 'keh nahi sakta' / 'nahi keh sakta'.
_NEG = re.compile(r"\b(nahi|nai|nhi)\s+((?:\w+\s+){0,2}?)(\w*?)(sak|kar|de|le|ja|jaan|jan|rakh|bata|keh|kah|samajh)(ta|ti)\b", re.I)
_CLAUSE = re.compile(r"[^.?!,;]+")
_ME = re.compile(r"\b(main|mai|mein khud)\b|\bkeh nahi sak|\bnahi keh sak", re.I)


def _neg_forms(text):
    """(clause_span, match) pairs for first-person negative verbs."""
    for c in _CLAUSE.finditer(text):
        if _ME.search(c.group(0)):
            for m in _NEG.finditer(c.group(0)): yield c, m


def neg_gender(text):
    s = {("m" if m.group(5).lower() == "ta" else "f") for _, m in _neg_forms(text)}
    return "".join(sorted(s, key="mf".index))


def to_female(text):
    for pat, rep in _FLIP: text = pat.sub(rep, text)
    out, last = [], 0
    for c, m in _neg_forms(text):
        if m.group(5).lower() == "ta":
            i = c.start() + m.start(5)
            out += [text[last:i], "ti"]; last = i + 2
    return "".join(out) + text[last:]


def g(text, m, f):
    neg = neg_gender(text) if m is M1 else ""
    return ("m" if m.search(text) or "m" in neg else "") + ("f" if f.search(text) or "f" in neg else "")


def main(a):
    st, issues = collections.Counter(), collections.defaultdict(list)
    per_biz = collections.defaultdict(collections.Counter)
    for fn in sorted(GEN.glob("*.out.jsonl")):
        for line in fn.read_text(encoding="utf-8").splitlines():
            if not line.strip(): continue
            d = json.loads(line); st["dialogues"] += 1
            agent = " ".join(t["content"] for t in d["turns"] if t["role"] == "assistant")
            caller = " ".join(t["content"] for t in d["turns"] if t["role"] == "user")
            ag = g(agent, M1, F1); per_biz[d["biz"]][ag or "none"] += 1
            if ag == "mf": issues["agent_mixes_genders"].append(d["id"])
            pers = d.get("persona", "")
            cf = bool(FEMALE_PERSONA.search(pers)) and not MALE_PERSONA.search(pers.replace("woman", ""))
            cm = bool(MALE_PERSONA.search(pers.replace("woman", ""))) and not cf
            cg = g(caller, M1, F1)
            if cf and "m" in cg and "f" not in cg: issues["female_caller_uses_male_forms"].append(d["id"])
            if cm and "f" in cg and "m" not in cg: issues["male_caller_uses_female_forms"].append(d["id"])
            caller_female = cf or ("f" in cg and "m" not in cg) or d["biz"] == "salon"
            if caller_female and ADDR_M.search(agent) and not ADDR_F.search(agent):
                issues["female_caller_addressed_masculine"].append(d["id"])
            caller_male = cm or ("m" in cg and "f" not in cg)
            if caller_male and ADDR_F.search(agent) and not ADDR_M.search(agent):
                issues["male_caller_addressed_feminine"].append(d["id"])
    print(json.dumps({"dialogues": st["dialogues"], "agent_self_gender_by_biz": {k: dict(v) for k, v in per_biz.items()},
                      "issues": {k: len(v) for k, v in issues.items()}}, indent=1))
    for k, v in issues.items(): print(k, v[: a.show])
    return issues


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--show", type=int, default=12); main(ap.parse_args())
