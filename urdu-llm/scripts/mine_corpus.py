"""mine_corpus.py : pull customer-style Roman Urdu messages out of the Inferencelab RomanUrdu-NLP-Sentiment-Corpus.

Keeps short Roman-script messages that touch buying, prices, delivery, complaints, bookings or contact, and drops
abuse and politics. The output is a pool of REAL customer phrasing, used as style seeds for dialogue generation and
as raw material for test scenarios. It is never used as agent replies.

Run: python scripts/mine_corpus.py <inferencelab.csv> <out.jsonl>
Source: huggingface.co/datasets/Inferencelab/RomanUrdu-NLP-Sentiment-Corpus (Apache-2.0, attribution required)."""
import collections, csv, json, re, sys

# Strong service signals only: loose words (chahiye, lena, dr, ab tak, call, number) matched news, trading and
# feelings far more often than customers in the first pass (about 6 in 40 sampled rows were customer-like).
TOPICS = {
    "order": r"order\w*|bhej\s?d[oe]|bhej\s?dain|bhejo|bhejen|bhijwa\w*|mangwa\w*|cash on delivery|cod\b",
    "price": r"price|kitn[ae]y? k[ae]\b|kitn[ae]y? ka\b|kitn[ae]y? ki\b|qeemat|keemat|qimat|rs\.?\s?\d|\d+\s?(rs|rupa?y\w*|rupees?|k)\b|discount|sale\b|mehng[ae]|mahang[ae]|sast[ae]",
    "delivery": r"deliver\w*|parcel|courier|shipping|tracking|rider",
    "product": r"size|colou?r|stock|available|in stock|out of stock|quality|original h|article",
    "complaint": r"complain\w*|shikayat|kharab|toot[ae] hu|damage\w*|refund|return|exchange|wapas kr|wapas kar|fraud|dhoka|scam",
    "booking": r"appointment|booking|reservation|clinic|timing\w*|khulta|khulti|kab khul",
    "contact": r"address|location|whatsapp|inbox|dm\b|contact|reply nahi|reply nhi|call nahi|call nhi|phone nahi|phone nhi",
}
TOPIC_RE = {k: re.compile(rf"\b({v})", re.I) for k, v in TOPICS.items()}
BAD = re.compile(r"\b(bitch|fuck\w*|harami|haramzad\w*|kutt[aie]\w*|kanjar\w*|randi|chutiy\w*|gandu|bsdk|bkl|bc|mc|"
                 r"behn?chod|madarchod|lanat\w*|khanzeer|beghairat|bay?ghairat|lun\b|gashti|"
                 r"pti|pmln|pml|ppp|imran|nawaz|zardari|bilawal|maryam|shahbaz|modi|mqm|juif|army|fauj|establishment)\b", re.I)
URDU_SCRIPT = re.compile(r"[؀-ۿ]")
ROMAN_URDU = re.compile(r"\b(hai|hy|he|hain|hen|ka|ki|ke|ko|se|nahi|nhi|nai|mein|main|kya|kia|kab|kahan|ap|aap|bhai|yar|yr|"
                        r"krna|karna|kr|kar|ho|hoga|hogi|tha|thi|wala|wali|acha|theek|thk|bata|batao|bhi|b)\b", re.I)


def main(src, out):
    seen, kept, why = set(), [], collections.Counter()
    with open(src, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            m = " ".join((row["message"] or "").split())
            n = len(m.split())
            if not 3 <= n <= 30: why["length"] += 1; continue
            if URDU_SCRIPT.search(m): why["urdu_script"] += 1; continue
            if not ROMAN_URDU.search(m): why["not_roman_urdu"] += 1; continue
            if BAD.search(m): why["abuse_or_politics"] += 1; continue
            topics = [k for k, r in TOPIC_RE.items() if r.search(m)]
            if not topics: why["off_topic"] += 1; continue
            key = re.sub(r"\W+", " ", m.lower()).strip()
            if key in seen: why["duplicate"] += 1; continue
            seen.add(key)
            kept.append({"text": m, "topics": topics, "label": row["label"], "source": "real_public:inferencelab"})
    with open(out, "w", encoding="utf-8") as f:
        for r in kept: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tc = collections.Counter(t for r in kept for t in r["topics"])
    print(json.dumps({"kept": len(kept), "dropped": dict(why), "by_topic": dict(tc.most_common())}, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
