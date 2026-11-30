"""Who-speaks-when accuracy, measured every 0.1 s against a hand-labelled pack.

    python bench_diar.py <pack folder> <work folder>

Compares the current pipeline (one speaker per line) with audio diarization
(pyannote segmentation + ERes2Net voice prints) at several thresholds.
"""
import argparse
import collections
import os
import shutil
import sys

import numpy as np
from scipy.optimize import linear_sum_assignment

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "DubForge"))
sys.path.insert(0, HERE)
import dubforge as df  # noqa: E402
import models  # noqa: E402
from eval_against_pack import load_pack  # noqa: E402

STEP = 0.1


def frames(segs, dur):
    """segments (start, end, label) -> label per 0.1 s frame (None = nobody, '#' = overlap)."""
    out = [None] * int(dur / STEP + 1)
    for a, b, lab in segs:
        for i in range(int(a / STEP), min(len(out), int(b / STEP))):
            out[i] = lab if out[i] in (None, lab) else "#"
    return out


def score(gt, pred):
    idx = [i for i, g in enumerate(gt) if g not in (None, "#")]
    gl, pl = sorted({gt[i] for i in idx}), sorted({p for p in pred if p not in (None, "#")})
    if not pl:
        return 0.0, 0
    m = np.zeros((len(gl), len(pl)))
    for i in idx:
        if pred[i] in pl:
            m[gl.index(gt[i]), pl.index(pred[i])] += 1
    r, c = linear_sum_assignment(-m)
    # each true speaker gets at most one predicted voice; extra voices count as wrong
    return m[r, c].sum() / len(idx), len(pl)


def main():
    pack, work = sys.argv[1], os.path.abspath(sys.argv[2])
    shutil.rmtree(work, ignore_errors=True)
    os.environ["DUBFORGE_PROJECTS_DIR"] = work
    gt_lines = load_pack(pack)
    tools = df.Tools(None)
    df.LOG = lambda m: None
    proj = df.Project(os.path.join(work, "p"))
    args = argparse.Namespace(video=os.path.join(pack, "dub_video.ogv"), range=None, lang="auto", subs=None,
                              subs_offset=0.0, model=None, prompt=None, beam=5, whisper_jobs=None, speakers=-1,
                              max_line_seconds=6.0, title=None, force=True, split_minutes=0, quality="best",
                              auto_names=False, audio_track=None)
    df.prep(tools, proj, args)
    dur = proj.meta["duration"]
    gt = frames([(g["start"], g["end"], g["character"]) for g in gt_lines], dur)
    truth = len({g["character"] for g in gt_lines})
    lines = df.read_script(proj.p("script.tsv"))
    acc, n = score(gt, frames([(l["start"], l["end"], l["character"]) for l in lines if l["character"]], dur))
    print(f"{os.path.basename(pack)}  ({truth} characters, {dur:.0f} s)")
    print(f"  current: one speaker per line        {acc:6.1%}  voices {n}")
    p = models.paths()
    wav = proj.p("audio16k.wav")
    for thr in (0.9, 1.0, 1.1, 1.2):
        turns = df.diarize(wav, p["segmentation"], p["embedding"], p["deps"], 0, thr)
        acc, n = score(gt, frames(turns, dur))
        print(f"  diarization, threshold {thr}           {acc:6.1%}  voices {n}")
    # hybrid: cut lines where the segmentation hears a change, then group the pieces with our clustering
    base = [dict(l, character="") for l in lines]
    for thr in (0.5, 0.7, 0.9):
        turns = df.diarize(wav, p["segmentation"], p["embedding"], p["deps"], 0, thr)
        pieces = df.split_at_changes(base, turns)
        emb = df.embed_lines(wav, pieces, p["embedding"], p["deps"])
        df.cluster_speakers(pieces, emb, 0)
        acc, n = score(gt, frames([(l["start"], l["end"], l["character"]) for l in pieces if l["character"]], dur))
        print(f"  hybrid (changes at {thr}), {len(pieces)} pieces   {acc:6.1%}  voices {n}")
    emb = df.embed_lines(wav, base, p["embedding"], p["deps"])
    df.cluster_speakers(base, emb, 0)
    acc, n = score(gt, frames([(l["start"], l["end"], l["character"]) for l in base if l["character"]], dur))
    print(f"  same lines, no change detection     {acc:6.1%}  voices {n}")
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
