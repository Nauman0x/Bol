"""MOS per system with 95% CI, and inter-rater agreement, from the listening-test export.

  python scripts/score_listening.py ../eval-recorder/exports/ratings.csv

CI: bootstrap over raters. Agreement: Krippendorff's alpha (interval) over the same clips.
"""
import csv, random, statistics as st, sys
from collections import defaultdict


def mos(by_rater, n_boot=2000, seed=0):
    rng, raters = random.Random(seed), list(by_rater)
    flat = [x for r in raters for x in by_rater[r]]
    boots = sorted(st.fmean([x for r in rng.choices(raters, k=len(raters)) for x in by_rater[r]]) for _ in range(n_boot))
    return st.fmean(flat), boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot) - 1]


def alpha_interval(items):
    """items: lists of ratings of one clip. Clips with fewer than 2 ratings are ignored."""
    items = [v for v in items if len(v) > 1]
    values = [x for v in items for x in v]
    n = len(values)
    if n < 2:
        return None

    def pair_sq(v):  # sum of squared differences over ordered pairs
        return 2 * (len(v) * sum(x * x for x in v) - sum(v) ** 2)

    observed = sum(pair_sq(v) / (len(v) - 1) for v in items) / n
    expected = pair_sq(values) / (n * (n - 1))
    return None if expected == 0 else 1 - observed / expected


def main(path):
    scores, clips = defaultdict(lambda: defaultdict(list)), defaultdict(list)
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["kind"] == "mos" and r["score"]:
                scores[r["system_a"]][r["rater_id"]].append(float(r["score"]))
                clips[(r["system_a"], r["sentence_id"])].append(float(r["score"]))
    if not scores:
        sys.exit("no MOS ratings in " + path)
    print("system              MOS   95% CI        raters  ratings")
    for system, by_rater in sorted(scores.items()):
        m, lo, hi = mos(by_rater)
        print(f"{system:18s} {m:5.2f}  [{lo:.2f}, {hi:.2f}]  {len(by_rater):6d}  {sum(map(len, by_rater.values())):7d}")
    a = alpha_interval(clips.values())
    print("Krippendorff alpha:", "n/a" if a is None else f"{a:.3f}")


if __name__ == "__main__":
    main(sys.argv[1])
