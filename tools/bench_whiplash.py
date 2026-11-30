"""Speaker detection on a music-heavy, two-person scene ("Not quite my tempo",
Whiplash): Fletcher whispers and screams, Andrew answers, a band plays under
the first half. The automatic count found 7 voices.

    python bench_whiplash.py <folder with audio16k.wav + transcript.json> [variant ...]

Scores each variant: voices found, and how many hand-labelled lines land in a
voice whose majority is the right person (F = Fletcher, A = Andrew).
"""
import json
import os
import sys
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "DubForge"))
import dubforge as df  # noqa: E402
import models  # noqa: E402

# start time of a line in the transcript as DubForge cut it -> who says it
LABELS = {
    2.94: "F", 5.78: "F", 166.34: "A", 172.80: "F", 173.88: "F", 175.56: "F", 178.09: "F",
    180.95: "A", 181.83: "F", 183.33: "F", 184.32: "F", 186.76: "F", 187.96: "A", 188.26: "F",
    190.31: "F", 195.66: "F", 204.12: "F", 205.57: "A", 207.10: "F", 208.38: "A", 210.46: "F",
    213.92: "F", 217.96: "F", 218.79: "A", 219.33: "F", 220.43: "A", 221.90: "F", 223.64: "A",
    225.08: "F", 227.80: "F", 231.75: "F", 240.03: "F", 245.66: "F", 275.01: "F", 278.38: "F",
    283.32: "F", 288.26: "F", 299.84: "F", 304.14: "F",
}
# the same labels as time spans, so re-cut lines can be scored by their middle
SPANS = []


def load(folder):
    segs = json.load(open(os.path.join(folder, "transcript.json"), encoding="utf-8"))["segments"]
    words = [w for sg in segs for w in sg.get("words", [])]
    lines = df.finalize_times(df.build_lines(segs), 311.92)
    return segs, words, lines


def score(lines):
    who = {}
    for ln in lines:
        mid = (ln["start"] + ln["end"]) / 2
        for a, b, lab in SPANS:
            if a <= mid < b:
                who.setdefault(ln["character"], Counter())[lab] += 1
                break
    right = sum(c.most_common(1)[0][1] for c in who.values())
    total = sum(sum(c.values()) for c in who.values())
    # with exactly 2 people, both must exist as a majority somewhere
    majors = {c.most_common(1)[0][0] for c in who.values()}
    voices = len({ln["character"] for ln in lines})
    return voices, right, total, majors


def run(folder, variant):
    p = models.paths()
    wav16 = os.path.join(folder, "audio16k.wav")
    segs, words, lines = load(folder)
    df.LOG = lambda *a, **k: None
    t = time.time()
    turns = df.diarize(wav16, p["segmentation"], p["embedding"], p["deps"], 0, 0.7)
    lines = df.split_at_changes(lines, turns, words)
    emb = df.embed_lines(wav16, lines, p["embedding"], p["deps"])
    found = df.cluster_speakers(lines, emb, variant.get("n", 0))
    v, right, total, majors = score(lines)
    sizes = Counter(ln["character"] for ln in lines)
    if df.SIMILAR:
        print("   same person? " + ", ".join(f"{k} ~ {v[0]} ({v[1]})" for k, v in df.SIMILAR.items()))
    fixes = (total - right) + (v - len(majors))
    print(f"{variant['name']:28s} voices {v}  right {right}/{total}  people {''.join(sorted(majors))}  fixes {fixes}  "
          f"sizes {sorted(sizes.values(), reverse=True)}  {time.time() - t:.0f}s")


def main():
    folder = sys.argv[1]
    _, _, lines = load(folder)
    for ln in lines:
        lab = LABELS.get(round(ln["start"], 2))
        if lab:
            SPANS.append((ln["start"], ln["end"], lab))
    print(f"{len(SPANS)} labelled lines ({sum(1 for s in SPANS if s[2] == 'A')} Andrew)")
    variants = {
        "now": {"name": "automatic"},
        "two": {"name": "exactly 2", "n": 2},
    }
    for key in sys.argv[2:] or variants:
        run(folder, variants[key])


if __name__ == "__main__":
    main()
