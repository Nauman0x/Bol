"""anonymise.py : on-device, format-preserving PII redaction for Urdish / Urdu call transcripts (proposal §4).

Runs locally with no network or model download, before any transcript enters a training file. Rule-based, in the
spirit of the OpenMed redaction approach the proposal cites (Panahi, 2025), with Pakistani formats added:
  phone     03xx-xxxxxxx, +92 3xx xxxxxxx, landlines, digits spoken as words ("zero teen do ek ...", Urdu number words)
  cnic      12345-1234567-1
  card      13-19 digit card numbers;  iban  PKxx XXXX ...
  email     user@domain
  name      after cues: "mera naam X", "naam X hai", "X sahab/sahiba/baji/bhai/ji", Mr/Mrs/Dr/Miss X, "میرا نام X"
  address   house/ghar/makan/plot/flat/street/gali/block/sector numbers (F-10, G-9/2, block C, gali 4)
Format-preserving: every digit is replaced by a digit, letters in codes by letters, separators and length kept, so the
text still trains the model on what a phone number or address looks like. Replacements are deterministic per value
(a salted hash), so the same number or name maps to the same fake one across a whole conversation.
Business names and prices are not touched; it does not catch names with no cue (report that limit).

  python scripts/anonymise.py in.jsonl out.jsonl [--fields user,assistant,history] [--salt SECRET]
  from anonymise import Redactor; Redactor(salt).redact(text) -> (clean_text, [(kind, original, replacement)])"""
import argparse, hashlib, json, re, sys

DIGIT_WORDS_ROMAN = r"(?:zero|sifar|ek|aik|do|teen|char|chaar|paanch|panch|chhe|chay|che|chhay|saat|sat|aath|aat|nau|no)"
DIGIT_WORDS_URDU = r"(?:صفر|زیرو|ایک|دو|تین|چار|پانچ|چھ|چھے|سات|آٹھ|نو)"
NAMES_FAKE = ["Ahmed", "Sana", "Bilal", "Hina", "Usman", "Ayesha", "Hamza", "Mehwish", "Fahad", "Iqra", "Zain", "Rabia"]
NAMES_FAKE_UR = ["احمد", "ثنا", "بلال", "حنا", "عثمان", "عائشہ", "حمزہ", "مہوش", "فہد", "اقرا", "زین", "رابعہ"]
STOP = {"ji", "jee", "sahab", "bhai", "baji", "aap", "ap", "mera", "meri", "hai", "hain", "manager", "doctor", "dr", "the",
        "order", "call", "number", "naam", "ka", "ki", "ke", "se", "ko", "main", "mein", "beta", "aunty", "uncle", "madam", "sir"}


class Redactor:
    def __init__(self, salt="bol"):
        self.salt = salt
        self.log = []

    # deterministic pseudo-random stream per original value
    def _rng(self, value):
        h = hashlib.sha256((self.salt + "|" + value).encode()).digest()
        i = 0
        while True:
            for b in h: yield b
            i += 1; h = hashlib.sha256(h + bytes([i])).digest()

    def _fake_digits(self, s, keep_prefix=0):
        r = self._rng(s); out = []
        for k, ch in enumerate(s):
            if ch.isdigit() and sum(c.isdigit() for c in s[:k]) >= keep_prefix: out.append(str(next(r) % 10))
            elif ch.isalpha() and ch.isascii() and k >= keep_prefix: out.append(chr(ord("A" if ch.isupper() else "a") + next(r) % 26))
            else: out.append(ch)
        return "".join(out)

    def _fake_word_digits(self, s, words, vocab):
        """Spoken digits ("zero teen do ek ...") -> other spoken digits; the first two stay (0 3 = a mobile number)."""
        r = self._rng(s); n = [0]

        def one(m):
            n[0] += 1
            return m.group(0) if n[0] <= 2 else vocab[next(r) % 10]
        return words.sub(one, s)

    def _fake_name(self, name):
        pool = NAMES_FAKE_UR if re.search(r"[؀-ۿ]", name) else NAMES_FAKE
        return pool[next(self._rng(name.lower())) % len(pool)]

    def _sub(self, kind, rx, text, fn):
        def rep(m):
            orig = m.group("v") if "v" in rx.groupindex else m.group(0)
            if orig in self._made: return m.group(0)  # already a replacement from an earlier pass
            new = fn(orig)
            if new == orig: return m.group(0)
            self.log.append((kind, orig, new)); self._made.add(new)
            return m.group(0).replace(orig, new)
        return rx.sub(rep, text)

    def redact(self, text):
        self.log, self._made = [], set()
        t = text
        t = self._sub("email", RX_EMAIL, t, lambda v: "user" + self._fake_digits("".join(c for c in v if c.isdigit()) or "00", 0)[:3] + "@example.com")
        t = self._sub("iban", RX_IBAN, t, lambda v: v[:2] + self._fake_digits(v[2:]))
        t = self._sub("cnic", RX_CNIC, t, self._fake_digits)
        t = self._sub("card", RX_CARD, t, self._fake_digits)
        t = self._sub("phone", RX_PHONE, t, lambda v: self._fake_digits(v, keep_prefix=_phone_prefix(v)))
        t = self._sub("phone_words", RX_DW_ROMAN_SEQ, t, lambda v: self._fake_word_digits(v, RX_DW_ROMAN, WORDS_ROMAN))
        t = self._sub("phone_words", RX_DW_URDU_SEQ, t, lambda v: self._fake_word_digits(v, RX_DW_URDU, WORDS_URDU))
        t = self._sub("long_number", RX_LONGNUM, t, self._fake_digits)
        t = self._sub("address", RX_ADDR, t, self._fake_digits)
        t = self._sub("address", RX_SECTOR, t, self._fake_digits)
        for rx in RX_NAMES:
            t = self._sub("name", rx, t, lambda v: v if v.lower() in STOP else self._fake_name(v))
        return t, list(self.log)


def _phone_prefix(v):
    d = "".join(c for c in v if c.isdigit())
    if d.startswith("92"): return 3      # keep +92 3 (country code + mobile marker), fake the rest
    if d.startswith("03"): return 2      # keep 03, fake operator digits and number
    return 0


WORDS_ROMAN = ["zero", "ek", "do", "teen", "chaar", "paanch", "chhe", "saat", "aath", "nau"]
WORDS_URDU = ["صفر", "ایک", "دو", "تین", "چار", "پانچ", "چھ", "سات", "آٹھ", "نو"]
RX_DW_ROMAN = re.compile(r"\b" + DIGIT_WORDS_ROMAN + r"\b", re.I)
RX_DW_URDU = re.compile(DIGIT_WORDS_URDU)
# 7+ digit words in a row (with commas/spaces) is a spoken number, not "do teen din"
RX_DW_ROMAN_SEQ = re.compile(r"(?<![\w])(?P<v>" + DIGIT_WORDS_ROMAN + r"(?:[\s,]+" + DIGIT_WORDS_ROMAN + r"){6,})(?![\w])", re.I)
RX_DW_URDU_SEQ = re.compile(r"(?P<v>" + DIGIT_WORDS_URDU + r"(?:[\s،,]+" + DIGIT_WORDS_URDU + r"){6,})")
RX_EMAIL = re.compile(r"(?P<v>[\w.+-]+@[\w-]+\.[\w.]+)")
RX_IBAN = re.compile(r"\b(?P<v>PK\d{2}\s?[A-Z]{4}(?:\s?\d){16})\b", re.I)
RX_CNIC = re.compile(r"(?<!\d)(?P<v>\d{5}-\d{7}-\d)(?!\d)")
RX_CARD = re.compile(r"(?<!\d)(?P<v>\d{4}[ -]\d{4}[ -]\d{4}[ -]\d{1,7})(?!\d)")
RX_PHONE = re.compile(r"(?<![\d\w])(?P<v>(?:\+?92[\s-]?|0)3\d{2}[\s-]?\d{7}|(?:\+?92[\s-]?|0)\d{2,3}[\s-]?\d{6,8})(?!\d)")
RX_LONGNUM = re.compile(r"(?<![\d\w])(?P<v>\d[\d\s-]{7,}\d)(?![\d\w])")  # tracking/order/account numbers, 9+ chars
# number after an address word ("ghar 77", "house no. 12-B", "gali 4"); block letters ("block C") are kept, they
# rarely identify anyone on their own
RX_ADDR = re.compile(r"\b(?:house|ghar|makan|plot|flat|street|st|gali|road|apartment|apt)\s*(?:no\.?|number|#)?\s*"
                     r"(?P<v>\d+[A-Za-z]?(?:[/-]\d+)?)\b", re.I)
# Islamabad-style sector codes: F-10, G-9/2, I-8/4
RX_SECTOR = re.compile(r"\b(?P<v>[A-I]-\d{1,2}(?:/\d)?)(?![\w/])")
NAME = r"(?P<v>[A-Z][a-z]{2,}(?:\s[A-Z][a-z]{2,})?)"
RX_NAMES = [
    re.compile(r"(?i:mera|meri|hamara|my)\s+(?i:naam|name)\s+(?i:hai\s+|is\s+)?" + NAME),
    re.compile(r"(?i:naam)\s+" + NAME + r"\s+(?i:hai|he|h)\b"),
    re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Dr|Doctor|Mister)\.?\s+" + NAME),
    re.compile(NAME + r"\s+(?i:sahab|sahib|sahiba|baji|bhai|ji|sb)\b"),
    re.compile(r"(?:میرا|ہمارا)\s+نام\s+(?P<v>[؀-ۿ]{2,}(?:\s[؀-ۿ]{2,})?)\s+ہے"),
]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("out")
    ap.add_argument("--fields", default="user,assistant,history"); ap.add_argument("--salt", default="bol")
    a = ap.parse_args(); R = Redactor(a.salt); fields = a.fields.split(","); counts = {}
    with open(a.src, encoding="utf-8") as fi, open(a.out, "w", encoding="utf-8") as fo:
        for line in fi:
            if not line.strip(): continue
            row = json.loads(line)
            for f in fields:
                v = row.get(f)
                if isinstance(v, str):
                    row[f], log = R.redact(v)
                elif isinstance(v, list):
                    log = []
                    for turn in v:
                        if isinstance(turn, dict) and isinstance(turn.get("content"), str):
                            turn["content"], l2 = R.redact(turn["content"]); log += l2
                else: continue
                for k, *_ in log: counts[k] = counts.get(k, 0) + 1
            fo.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("redacted:", json.dumps(counts), file=sys.stderr)


if __name__ == "__main__":
    main()
