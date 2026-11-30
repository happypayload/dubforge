"""Install DubForge add-ons from the command line (same code the app's Settings use).

    python get_addons.py [speakers whisper-gpu whisper-turbo whisper-large]
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "DubForge"))
import models  # noqa: E402

d = models.Downloader()
for mid in sys.argv[1:] or ["speakers", "whisper-gpu", "whisper-turbo", "whisper-large"]:
    if models.installed(mid):
        print(mid, "already installed", flush=True)
        continue
    d.start(mid)
    t = time.time()
    while d.busy():
        time.sleep(2)
    s = d.view()
    print(mid, s["status"], s["error"] or "", f"{s['done'] / 1e6:.0f}/{s['total'] / 1e6:.0f} MB in {time.time() - t:.0f}s", flush=True)
print(models.paths())
