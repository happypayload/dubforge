"""Per-line speaker embeddings vs. ground truth: purity at the true speaker
count, and which count an automatic criterion would pick.

    python bench_speakers.py <pack folder> <audio16k.wav> [embedding.onnx ...]
"""
import collections
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "DubForge"))
sys.path.insert(0, HERE)
import dubforge as df  # noqa: E402
import models  # noqa: E402
from eval_against_pack import load_pack  # noqa: E402
from scipy.cluster.hierarchy import fcluster, linkage  # noqa: E402

pack, wav = sys.argv[1], sys.argv[2]
p = models.paths()
sys.path.insert(0, p["deps"])
import sherpa_onnx  # noqa: E402

gt = [g for g in load_pack(pack) if not g["character"].startswith("Intro")]
truth = [g["character"] for g in gt]
off, size, ch, rate = df.wav_data_span(wav)
pcm = np.memmap(wav, dtype="<i2", mode="r", offset=off, shape=(size // 2,))


def purity(lab):
    by = collections.defaultdict(collections.Counter)
    for l, t in zip(lab, truth):
        by[l][t] += 1
    return sum(c.most_common(1)[0][1] for c in by.values()) / len(lab)


def embed(model):
    ex = sherpa_onnx.SpeakerEmbeddingExtractor(sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=model, num_threads=8))
    out = []
    for g in gt:
        a, b = int(g["start"] * rate), int(g["end"] * rate)
        x = np.asarray(pcm[a:b], dtype=np.float32) / 32768.0
        s = ex.create_stream()
        s.accept_waveform(rate, x)
        s.input_finished()
        out.append(np.array(ex.compute(s)))
    return np.array(out)


def report(name, X):
    Xn = X / np.linalg.norm(X, axis=1, keepdims=True)
    Z = linkage(Xn, "average", metric="cosine")
    pur = {k: purity(fcluster(Z, k, "maxclust")) for k in (3, 4, 5, 6)}
    # automatic: cut the tree at a cosine distance
    auto = {t: (len(set(fcluster(Z, t, "distance"))), purity(fcluster(Z, t, "distance"))) for t in (0.5, 0.6, 0.7, 0.8)}
    print(f"{name:42s} k=3..6: " + " ".join(f"{k}:{v:.0%}" for k, v in pur.items())
          + " | by distance: " + " ".join(f"{t}->{n}spk {pp:.0%}" for t, (n, pp) in auto.items()), flush=True)


mf = df.mfcc_features(wav, [{"start": g["start"], "end": g["end"]} for g in gt])
X = np.array(mf)
report("MFCC (old voice matching)", (X - X.mean(0)) / X.std(0))
for m in sys.argv[3:] or [p["embedding"]]:
    report(os.path.basename(m), embed(m))
