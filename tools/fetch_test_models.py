"""Fetch candidate speaker-embedding models for bench_speakers.py into
%LOCALAPPDATA%\\DubForge\\models\\candidates."""
import os
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "DubForge"))
import models  # noqa: E402

REL = models.SHERPA_REL + "speaker-recongition-models/"
CANDS = [("3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx", 29596978),
         ("3dspeaker_speech_eres2net_sv_en_voxceleb_16k.onnx", 26485263),
         ("nemo_en_titanet_small.onnx", 40257283)]
out = os.path.join(models.MODELS, "candidates")
os.makedirs(out, exist_ok=True)
for name, size in CANDS:
    dest = os.path.join(out, name)
    if not (os.path.isfile(dest) and os.path.getsize(dest) == size):
        urllib.request.urlretrieve(REL + name, dest)
    print(name, os.path.getsize(dest) == size, flush=True)
