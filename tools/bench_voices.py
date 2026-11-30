"""Look at the voice groups of an existing project (read-only): group sizes,
how far apart the group centres are, and sample lines per group.

    python bench_voices.py <project folder>
"""
import collections
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "DubForge"))
import dubforge as df  # noqa: E402
import models  # noqa: E402

root = sys.argv[1]
p = models.paths()
lines = [dict(l, character="") for l in df.read_script(os.path.join(root, "script.tsv")) if l["text"]]
wav = os.path.join(root, "audio16k.wav")
emb = df.embed_lines(wav, lines, p["embedding"], p["deps"])
n = df.cluster_speakers(lines, emb, 0)
groups = collections.defaultdict(list)
for l, e in zip(lines, emb):
    if e is not None and l["character"]:
        groups[l["character"]].append((l, e))
print(f"{len(lines)} lines -> {n} voices")
cents = {k: np.mean([e for _, e in v], axis=0) for k, v in groups.items()}
cents = {k: c / np.linalg.norm(c) for k, c in cents.items()}
keys = sorted(groups, key=lambda k: -len(groups[k]))
print("centre distances:")
for a in keys:
    print(f"  {a:10s} ({len(groups[a]):3d} lines) " + " ".join(f"{1 - float(cents[a] @ cents[b]):.2f}" for b in keys))
for k in keys:
    ls = sorted(groups[k], key=lambda x: -(x[0]["end"] - x[0]["start"]))
    print(f"\n{k}: " + " | ".join(f"{df.fmt_t(l['start'])} {l['text'][:45]}" for l, _ in ls[:5]))
