"""Speaker clustering on long material.

    python bench_long.py repeat <pack folder> <times>   labelled clip repeated N times (truth known)
    python bench_long.py project <project folder>        real episode (no truth: cluster sizes)

Compares clustering variants by speaker count, purity (when known) and how
many lines end up in big clusters.
"""
import collections
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "DubForge"))
sys.path.insert(0, HERE)
import dubforge as df  # noqa: E402
import models  # noqa: E402
from scipy.cluster.hierarchy import fcluster, linkage  # noqa: E402

P = models.paths()


def variant_current(lines, emb):
    ls = [dict(l, character="") for l in lines]
    df.cluster_speakers(ls, emb, 0)
    return [l["character"] for l in ls]


def variant_anchor(lines, emb, cut=0.7, merge=0.0, min_frac=0.015, assign=0.75, min_anchor=1.5):
    """Cluster only lines long enough for a reliable voice print, drop tiny
    groups, then give every line to the nearest remaining voice."""
    idx = [i for i, e in enumerate(emb) if e is not None]
    anchors = [i for i in idx if lines[i]["end"] - lines[i]["start"] >= min_anchor]
    if len(anchors) < 4:
        anchors = idx
    X = np.array([emb[i] for i in anchors])
    lab = fcluster(linkage(X, "average", metric="cosine"), cut, "distance")
    groups = {c: X[lab == c] for c in set(lab)}
    big = {c: g for c, g in groups.items() if len(g) >= max(3, min_frac * len(anchors))}
    cents = {c: g.mean(0) / np.linalg.norm(g.mean(0)) for c, g in big.items()}
    # merge voices whose centres are very close
    while merge and len(cents) > 1:
        keys = list(cents)
        best = min(((1 - float(cents[a] @ cents[b]), a, b) for i, a in enumerate(keys) for b in keys[i + 1:]))
        if best[0] >= merge:
            break
        _, a, b = best
        g = np.vstack([big[a], big[b]])
        big[a] = g
        cents[a] = g.mean(0) / np.linalg.norm(g.mean(0))
        del big[b], cents[b]
    out = [""] * len(lines)
    keys = list(cents)
    C = np.array([cents[k] for k in keys])
    for i in idx:
        d = 1 - C @ emb[i]
        j = int(np.argmin(d))
        if d[j] < assign:
            out[i] = f"V{keys[j]}"
    return out


def summary(name, labels, truth=None):
    cnt = collections.Counter(l for l in labels if l)
    n = len(labels)
    big = [c for c, k in cnt.items() if k >= 0.03 * n]
    s = f"{name:34s} {len(cnt):3d} voices, {len(big)} with >=3% of lines, unassigned {labels.count('')/n:.0%}"
    if truth:
        by = collections.defaultdict(collections.Counter)
        for l, t in zip(labels, truth):
            by[l][t] += 1
        right = sum(c.most_common(1)[0][1] for k, c in by.items() if k)
        s += f", purity {right / n:.0%}"
    sizes = sorted(cnt.values(), reverse=True)
    print(s + f"  sizes {sizes[:12]}{'…' if len(sizes) > 12 else ''}", flush=True)


def run_all(lines, emb, truth=None):
    summary("current (cut .7 + fold singles)", variant_current(lines, emb), truth)
    for kw in ({}, {"merge": 0.4}, {"merge": 0.5}, {"cut": 0.75, "merge": 0.5}, {"min_frac": 0.03, "merge": 0.5},
               {"cut": 0.65, "merge": 0.5, "min_frac": 0.02}):
        summary("anchor " + " ".join(f"{k}={v}" for k, v in kw.items()), variant_anchor(lines, emb, **kw), truth)


if __name__ == "__main__":
    mode = sys.argv[1]
    tools = df.Tools(None)
    if mode == "repeat":
        sys.path.insert(0, HERE)
        from eval_against_pack import load_pack
        pack, times = sys.argv[2], int(sys.argv[3])
        gt = [g for g in load_pack(pack) if not g["character"].startswith("Intro")]
        one = os.path.join(tempfile.gettempdir(), "df_one.wav")
        subprocess.run([tools.ffmpeg, "-v", "error", "-y", "-i", os.path.join(pack, "dub_video.ogv"), "-ac", "1", "-ar", "16000",
                        "-c:a", "pcm_s16le", one], check=True)
        with wave.open(one) as w:
            frames, rate = w.readframes(w.getnframes()), w.getframerate()
        dur = len(frames) / 2 / rate
        long = os.path.join(tempfile.gettempdir(), "df_long.wav")
        df.write_wav(long, 1, rate, [frames] * times)
        lines, truth = [], []
        for k in range(times):
            for g in gt:
                lines.append({"start": g["start"] + k * dur, "end": g["end"] + k * dur, "character": "", "text": ""})
                truth.append(g["character"])
        print(f"{times} x clip = {dur * times / 60:.1f} min, {len(lines)} lines, truth: 4 voices")
        run_all(lines, df.embed_lines(long, lines, P["embedding"], P["deps"]), truth)
    else:
        root = sys.argv[2]
        lines = df.read_script(os.path.join(root, "script.tsv"))
        print(f"{root}: {len(lines)} lines")
        run_all(lines, df.embed_lines(os.path.join(root, "audio16k.wav"), lines, P["embedding"], P["deps"]))
