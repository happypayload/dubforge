"""Time whisper (CPU vs GPU build) and sweep the speaker-detection threshold.

    python bench_parts.py <pack folder> <work folder>
"""
import collections
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "DubForge"))
sys.path.insert(0, HERE)
import dubforge as df  # noqa: E402
import models  # noqa: E402
from eval_against_pack import load_pack  # noqa: E402

pack, work = sys.argv[1], sys.argv[2]
tools = df.Tools(None)
p = models.paths()
wav = os.path.join(work, "q_standard", "audio16k.wav")
gt = [g for g in load_pack(pack) if not g["character"].startswith("Intro")]

for name, exe, model in [("cpu small", tools.whisper, tools.whisper_model), ("gpu small", p["whisper_gpu"], tools.whisper_model),
                         ("gpu turbo", p["whisper_gpu"], p["turbo"]), ("gpu large", p["whisper_gpu"], p["large"])]:
    t = time.time()
    r = subprocess.run([exe, "-m", model, "-f", wav, "-l", "de", "-t", "4" if "gpu" in name else "14", "-otxt", "-of",
                        os.path.join(work, "b_" + name.replace(" ", "_")), "--vad", "--vad-model", tools.vad_model],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    gpu_line = [l for l in r.stderr.splitlines() if "CUDA" in l or "use gpu" in l.lower() or "ggml_cuda" in l][:2]
    print(f"{name:10s} {time.time() - t:6.1f}s rc={r.returncode} {gpu_line}", flush=True)

lines = [{"start": g["start"], "end": g["end"], "character": "", "text": g["text"]} for g in gt]
for thr in (0.3, 0.4, 0.5, 0.6, 0.7):
    for n in (0,):
        t = time.time()
        turns = df.diarize(wav, p["segmentation"], p["embedding"], p["deps"], n, threshold=thr)
        ls = [dict(l) for l in lines]
        found = df.assign_speakers(ls, turns)
        by = collections.defaultdict(collections.Counter)
        for l, g in zip(ls, gt):
            by[l["character"]][g["character"]] += 1
        right = sum(c.most_common(1)[0][1] for c in by.values())
        print(f"thr {thr}: {found} speakers, purity {right}/{len(gt)} = {right / len(gt):.0%}, {time.time() - t:.1f}s  "
              + " | ".join(f"{k}:{dict(v.most_common(3))}" for k, v in sorted(by.items())), flush=True)
