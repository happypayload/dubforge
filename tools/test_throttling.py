"""Does Windows power throttling (EcoQoS, "efficiency mode") slow down whisper?
Runs the same whisper job normally, with throttling forced on, and with it
forced off (what DubForge now does for its helper processes).

    python test_throttling.py <audio16k.wav> <seconds>
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "DubForge"))
import dubforge as df  # noqa: E402
import models  # noqa: E402

wav, secs = sys.argv[1], int(sys.argv[2])
p = models.paths()
tools = df.Tools(None)
args = [p["whisper_gpu"], "-m", p["large"], "-f", wav, "-d", str(secs * 1000), "-l", "en", "-t", "4",
        "--vad", "--vad-model", tools.vad_model, "-np"]
for mode in ("normal", "throttled", "unthrottled"):
    t = time.time()
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=df.NO_WINDOW)
    if mode != "normal":
        df.set_throttling(proc._handle, mode == "throttled")
    proc.wait()
    print(f"{mode:12s} {secs} s of audio in {time.time() - t:5.1f} s", flush=True)
