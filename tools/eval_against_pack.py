"""Compare a DubForge script.tsv with a hand-made Dub Together pack.

    python eval_against_pack.py <pack folder> <script.tsv>

Prints how many hand-made lines got a matching auto line (start within 0.4 s),
caption similarity, and how well S1..SN speaker labels map onto real characters.
"""
import collections
import difflib
import glob
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "DubForge"))
import dubforge  # noqa: E402


def load_pack(folder):
    out = []
    for ini in glob.glob(os.path.join(glob.escape(folder), "*.ini")):
        if os.path.basename(ini).startswith("_"):
            continue
        txt = open(ini, encoding="utf-8").read()
        g = lambda k: re.search(k + r'=\[?"?([^"\]\n]*)', txt)[1]  # noqa: E731
        out.append({"start": float(g("dub_timestamps")), "end": float(g("dub_ends")),
                    "character": g("dub_characters"), "text": g("caption")})
    return sorted(out, key=lambda l: l["start"])


def norm(s):
    return re.sub(r"[^\w ]", "", s.lower()).strip()


def main(pack, script):
    gt = load_pack(pack)
    auto = dubforge.read_script(script)
    hits, sims, pairs = 0, [], []
    for g in gt:
        best = min(auto, key=lambda a: abs(a["start"] - g["start"]))
        if abs(best["start"] - g["start"]) <= 0.4:
            hits += 1
        ov = [a for a in auto if min(a["end"], g["end"]) - max(a["start"], g["start"]) > 0]
        text = " ".join(a["text"] for a in ov)
        sims.append(difflib.SequenceMatcher(None, norm(g["text"]), norm(text)).ratio())
        if ov:
            main_a = max(ov, key=lambda a: min(a["end"], g["end"]) - max(a["start"], g["start"]))
            pairs.append((main_a["character"], g["character"]))
    print(f"hand-made lines: {len(gt)}   auto lines: {len(auto)}")
    print(f"start matched (±0.4 s): {hits}/{len(gt)} = {hits / len(gt):.0%}")
    print(f"caption similarity (mean): {sum(sims) / len(sims):.0%}")
    if any(p[0] for p in pairs):
        by = collections.defaultdict(collections.Counter)
        for a, g in pairs:
            by[a][g] += 1
        right = sum(c.most_common(1)[0][1] for c in by.values())
        print(f"speaker purity: {right}/{len(pairs)} = {right / len(pairs):.0%}")
        for a, c in sorted(by.items()):
            print(f"   {a or '-':4s} -> {dict(c.most_common())}")
        base = collections.Counter(g for _, g in pairs).most_common(1)[0][1]
        print(f"   (baseline 'everyone is the most common character': {base / len(pairs):.0%})")


if __name__ == "__main__":
    main(*sys.argv[1:3])
