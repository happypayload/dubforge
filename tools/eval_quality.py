"""Compare speech models and speaker detection against a hand-made pack.

    python eval_quality.py <pack folder> <work folder> [standard better best]

For each quality: runs DubForge prep (automatic speaker count), then reports
time, word error rate of the whole transcript against the pack's captions,
how many speakers were found, speaker purity per line, and names it picked.
"""
import argparse
import collections
import glob
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "DubForge"))
sys.path.insert(0, HERE)
import dubforge as df  # noqa: E402
from eval_against_pack import load_pack  # noqa: E402


def words(s):
    s = re.sub(r"\*[^*]*\*", " ", s.lower())          # *Gollum Stimme* stage notes
    return re.sub(r"[^\w\s]", " ", s).split()


def wer(ref, hyp):
    d = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, d[0] = d[0], i
        for j, h in enumerate(hyp, 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r != h))
            prev, d[j] = d[j], cur
    return d[len(hyp)] / max(len(ref), 1)


def main():
    pack, work = sys.argv[1], sys.argv[2]
    quals = sys.argv[3:] or ["standard", "better", "best"]
    gt = load_pack(pack)
    video = os.path.join(pack, "dub_video.ogv")
    tools = df.Tools(None)
    # spoken lines only (the intro song is sung, the pack keeps it anyway)
    ref = [w for g in gt if not g["character"].startswith("Intro") for w in words(g["text"])]
    for qual in quals:
        root = os.path.join(work, f"q_{qual}")
        shutil.rmtree(root, ignore_errors=True)
        proj = df.Project(root)
        args = argparse.Namespace(video=video, range=None, lang="auto", subs=None, subs_offset=0.0, model=None, prompt=None,
                                  beam=5, whisper_jobs=None, speakers=-1, max_line_seconds=6.0, title=None, force=True,
                                  split_minutes=0, quality=qual, auto_names=True)
        df.LOG = lambda m: None
        t = time.time()
        df.prep(tools, proj, args)
        el = time.time() - t
        lines = df.read_script(proj.p("script.tsv"))
        spoken = [l for l in lines if not any(g["character"].startswith("Intro") and min(l["end"], g["end"]) - max(l["start"], g["start"]) > 0.3 for g in gt)]
        hyp = [w for l in spoken for w in words(l["text"])]
        # speaker purity on overlap with hand-made lines
        pairs = []
        for g in gt:
            if g["character"].startswith("Intro"):
                continue
            ov = [(min(l["end"], g["end"]) - max(l["start"], g["start"]), l) for l in lines]
            ov = [x for x in ov if x[0] > 0]
            if ov:
                pairs.append((max(ov, key=lambda x: x[0])[1]["character"], g["character"]))
        by = collections.defaultdict(collections.Counter)
        for a, g in pairs:
            by[a][g] += 1
        right = sum(c.most_common(1)[0][1] for c in by.values())
        named = sum(1 for a, g in pairs if a == g)
        cast = proj.meta.get("cast", {})
        print(f"\n== {qual}: {el:.0f}s for 2:15 | WER {wer(ref, hyp):.1%} | {len(lines)} lines")
        print(f"   speakers found: {cast.get('speakers')} ({cast.get('method')}), purity {right}/{len(pairs)} = {right / max(len(pairs), 1):.0%}, "
              f"named correctly: {named}/{len(pairs)}")
        print(f"   auto names: {cast.get('named')} | heard: {cast.get('heard')}")
        for a, c in sorted(by.items()):
            print(f"     {a or '-':12s} -> {dict(c.most_common())}")


if __name__ == "__main__":
    main()
