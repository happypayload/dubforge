"""Time a full prepare run (working copy, audio, speech, voices) on a real video.

    python bench_prep.py <video> <test folder> [from-to] [--no-gpu]

--no-gpu pretends the graphics card is switched off (laptop Eco mode).
"""
import argparse
import os
import shutil
import sys
import time

video, work = sys.argv[1], os.path.abspath(sys.argv[2])
rng = next((a for a in sys.argv[3:] if not a.startswith("--")), None)
os.environ["DUBFORGE_PROJECTS_DIR"] = os.path.join(work, "projects")
shutil.rmtree(work, ignore_errors=True)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "DubForge"))
import dubforge as df  # noqa: E402
import models  # noqa: E402

if "--no-gpu" in sys.argv:
    models.gpu_status = lambda: None

steps, last = [], [time.time()]


def log(msg):
    now = time.time()
    print(f"  +{now - last[0]:6.1f}s  {msg.strip()}", flush=True)
    last[0] = now


df.LOG = log
args = argparse.Namespace(video=video, range=rng, lang="auto", subs=None, subs_offset=0.0, model=None, prompt=None,
                          beam=5, whisper_jobs=None, speakers=-1, max_line_seconds=6.0, title="bench", force=True,
                          split_minutes=0, quality="auto", auto_names=True, audio_track=None)
t = time.time()
proj = df.Project(df.default_project_dir(video, "bench", df.parse_range(rng) if rng else None))
df.prep(df.Tools(None), proj, args)
print(f"TOTAL {time.time() - t:.0f}s for {df.fmt_t(proj.meta['duration'])} of video", flush=True)
shutil.rmtree(work, ignore_errors=True)
