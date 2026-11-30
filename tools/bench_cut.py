"""Sweep the speaker distance cut (with/without folding single-line voices) on
the hand-made lines of one or more packs.

    python bench_cut.py <pack folder> [<pack folder> …]
"""
import collections
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "DubForge"))
sys.path.insert(0, HERE)
import dubforge as df  # noqa: E402
import models  # noqa: E402
from eval_against_pack import load_pack  # noqa: E402

p = models.paths()
tools = df.Tools(None)
for pack in sys.argv[1:]:
    gt = [g for g in load_pack(pack) if not g["character"].startswith("Intro")]
    wav = os.path.join(tempfile.gettempdir(), "dubforge_cut.wav")
    subprocess.run([tools.ffmpeg, "-v", "error", "-y", "-i", os.path.join(pack, "dub_video.ogv"), "-ac", "1", "-ar", "16000",
                    "-c:a", "pcm_s16le", wav], check=True)
    emb = df.embed_lines(wav, gt, p["embedding"], p["deps"])
    truth = collections.Counter(g["character"] for g in gt)
    print(f"\n{os.path.basename(pack)}: {len(gt)} lines, {len(truth)} characters {dict(truth)}")
    for fold in (True, False):
        for cut in (0.6, 0.7, 0.75, 0.8):
            lines = [{"start": g["start"], "end": g["end"], "character": "", "text": ""} for g in gt]
            if not fold:
                orig = df.cluster_speakers.__defaults__
            n = df.cluster_speakers(lines, emb, 0, cut) if fold else _nofold(lines, emb, cut) if False else None
            if not fold:
                from scipy.cluster.hierarchy import fcluster, linkage
                import numpy as np
                idx = [i for i, e in enumerate(emb) if e is not None]
                lab = fcluster(linkage(np.array([emb[i] for i in idx]), "average", metric="cosine"), cut, "distance")
                for i, l in zip(idx, lab):
                    lines[i]["character"] = f"S{l}"
                n = len(set(lab))
            by = collections.defaultdict(collections.Counter)
            for l, g in zip(lines, gt):
                by[l["character"]][g["character"]] += 1
            right = sum(c.most_common(1)[0][1] for c in by.values())
            print(f"  fold={fold!s:5s} cut={cut}: {n} speakers, purity {right / len(gt):.0%}")
