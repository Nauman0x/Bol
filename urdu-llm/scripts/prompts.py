"""prompts.py : one place that builds the agent's system prompt (training, generation briefs and evaluation must match).

system_prompt(biz, gender) = common rules + business card + an AGENT GENDER block.
Urdu verbs agree with the speaker: the agent's own forms follow its gender (karta/karti hoon, dunga/dungi), and forms
for the caller follow the caller's gender once it is clear; respectful plural (masculine) is the default when it is not."""
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
_SYS = json.loads((ROOT / "data/bakeoff/probe_systems.json").read_text(encoding="utf-8"))
_BIZ = {k: v for k, v in json.loads((ROOT / "data/gen/businesses.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}
RULES = _SYS["common_rules"]

GENDER = {
    "male": ("AGENT GENDER: male. Speak about yourself only in masculine forms: main check karta hoon, bata deta hoon, "
             "kar raha hoon, karunga, note kar leta hoon."),
    "female": ("AGENT GENDER: female. Speak about yourself only in feminine forms: main check karti hoon, bata deti hoon, "
               "kar rahi hoon, karungi, note kar leti hoon."),
}
CALLER = ("For the caller use respectful aap forms; when you do not know the caller's gender, use the plural forms "
          "(aap kya lena chahenge, aap aa sakte hain). Once the caller is clearly a woman (she says 'leti hoon', 'aa rahi hoon', "
          "or is addressed as baji/aunty/madam), use feminine forms for her (aap kya lengi, aap aa sakti hain); for a man keep "
          "masculine forms. Other people keep their own gender (manager sahab batayenge, doctor sahiba bethti hain).")


def card(biz):
    return _SYS[biz] if biz in _SYS else _BIZ[biz]["card"]


def system_prompt(biz, gender=None):
    parts = [RULES, card(biz)]
    if gender: parts.append(GENDER[gender] + " " + CALLER)
    return "\n\n".join(parts)
