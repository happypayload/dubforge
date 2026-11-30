"""How well DubForge groups voices, measured on packs people labelled by hand
(Workshop subscriptions): every line's own MP3 gets a voice print, DubForge's
grouping runs on them, and the result is compared with the pack's characters.

    python bench_packs.py <cache folder> [variant ...]

Per variant: how often the number of voices is right, too many / too few, and
how many lines land in a group whose majority is the right character.
Read-only on the packs; voice prints are cached in <cache folder>.
"""
import glob
import os
import re
import subprocess
import sys
from collections import Counter

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "DubForge"))
import dubforge as df  # noqa: E402
import models  # noqa: E402

WORKSHOP = r"C:\Program Files (x86)\Steam\steamapps\workshop\content\5020310"
GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Dub Together"
FFMPEG = os.path.join(GAME, "bin", "ffmpeg.exe")


def read_pack(folder):
    lines = []
    for ini in sorted(glob.glob(os.path.join(folder, "*.ini"))):
        if os.path.basename(ini).startswith("_"):
            continue
        txt = open(ini, encoding="utf-8", errors="replace").read()
        ch = re.search(r'dub_characters=\["([^"]*)"', txt)
        ts = re.search(r"dub_timestamps=\[([\d.]+)", txt)
        te = re.search(r"dub_ends=\[([\d.]+)", txt)
        mp3 = ini[:-4] + ".mp3"
        if not (ch and ts and te and os.path.isfile(mp3)) or not ch[1].strip():
            continue
        lines.append({"start": float(ts[1]), "end": float(te[1]), "who": ch[1].strip().lower(), "mp3": mp3})
    return lines


def embed_pack(folder, cache):
    key = os.path.join(cache, os.path.basename(folder) + ".npz")
    lines = read_pack(folder)
    if os.path.isfile(key):
        z = np.load(key, allow_pickle=True)
        return lines, [None if e is None else np.asarray(e, dtype=np.float32) for e in z["emb"]]
    p = models.paths()
    if p["deps"] not in sys.path:
        sys.path.insert(0, p["deps"])
    import sherpa_onnx  # noqa: PLC0415
    ex = sherpa_onnx.SpeakerEmbeddingExtractor(sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=p["embedding"], num_threads=8))
    emb = []
    for ln in lines:
        raw = subprocess.run([FFMPEG, "-v", "error", "-i", ln["mp3"], "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                             capture_output=True, creationflags=df.NO_WINDOW).stdout
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        if len(x) < 0.25 * 16000:
            emb.append(None)
            continue
        if len(x) < 0.8 * 16000:  # as DubForge does: widen very short lines (here: pad by repeating)
            x = np.tile(x, int(np.ceil(0.8 * 16000 / len(x))))[:int(0.8 * 16000)]
        st = ex.create_stream()
        st.accept_waveform(16000, x)
        st.input_finished()
        v = np.array(ex.compute(st), dtype=np.float32)
        emb.append(v / (np.linalg.norm(v) + 1e-9))
    np.savez(key, emb=np.array(emb, dtype=object))
    return lines, emb


def score(lines, labels):
    groups = {}
    for ln, lab in zip(lines, labels):
        if lab:
            groups.setdefault(lab, Counter())[ln["who"]] += 1
    right = sum(c.most_common(1)[0][1] for c in groups.values())
    total = sum(sum(c.values()) for c in groups.values())
    found_people = {c.most_common(1)[0][0] for c in groups.values()}
    return len(groups), right, total, found_people


def run_variant(packs, variant):
    exact = over = under = 0
    right = total = fixes = 0
    misses = []
    for name, lines, emb in packs:
        work = [{"start": l["start"], "end": l["end"], "character": "", "text": "x"} for l in lines]
        apply(variant)
        true_n = len({l["who"] for l in lines})
        df.cluster_speakers(work, emb, true_n if variant.get("exact") else 0)
        found, r, t, people = score(lines, [w["character"] for w in work])
        fixes += (t - r) + (found - len(people))  # lines to move + groups to merge
        exact += found == true_n
        over += found > true_n
        under += found < true_n
        right += r
        total += t
        if found != true_n:
            misses.append(f"{name[:28]} {found}/{true_n}")
    apply({})
    n = len(packs)
    print(f"{variant.get('name', 'as now'):34s} count right {exact:2d}/{n}  too many {over:2d}  too few {under:2d}  "
          f"lines right {100 * right / max(total, 1):.1f}%  fixes {fixes} ({100 * fixes / max(total, 1):.1f}% of lines)")
    return misses


DEFAULTS = {"SPEAKER_CUT": df.SPEAKER_CUT, "ABSORB_DIST": df.ABSORB_DIST, "ABSORB_DIST_TINY": df.ABSORB_DIST_TINY,
            "ABSORB_SHARE": df.ABSORB_SHARE}


def apply(variant):
    for k, v in DEFAULTS.items():
        setattr(df, k, variant.get(k, v))
    # cluster_speakers takes the cut as a default argument
    df.cluster_speakers.__defaults__ = (0, variant.get("SPEAKER_CUT", DEFAULTS["SPEAKER_CUT"]))


VARIANTS = {
    "now": {},
    "cut75": {"name": "cut 0.75", "SPEAKER_CUT": 0.75},
    "cut80": {"name": "cut 0.80", "SPEAKER_CUT": 0.80},
    "cut85": {"name": "cut 0.85", "SPEAKER_CUT": 0.85},
    "exact": {"name": "exactly N (true count)", "exact": True},
}


def main():
    cache = sys.argv[1]
    os.makedirs(cache, exist_ok=True)
    folders = sorted(glob.glob(os.path.join(WORKSHOP, "*"))) + [os.path.join(GAME, "included_packs", "Sprite Fright")]
    packs = []
    for f in folders:
        lines = read_pack(f)
        if len(lines) < 6 or len({l["who"] for l in lines}) < 2:
            continue
        lines, emb = embed_pack(f, cache)
        title = re.search(r'title="([^"]*)"', open(os.path.join(f, "_pack_info.ini"), encoding="utf-8", errors="replace").read())
        packs.append((title[1] if title else os.path.basename(f), lines, emb))
    print(f"{len(packs)} packs, {sum(len(p[1]) for p in packs)} lines, "
          f"{sum(len({l['who'] for l in p[1]}) for p in packs)} characters")
    for key in sys.argv[2:] or VARIANTS:
        misses = run_variant(packs, VARIANTS[key])
        if os.environ.get("SHOW_MISSES"):
            print("   ", "; ".join(misses))


if __name__ == "__main__":
    main()
