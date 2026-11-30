"""Optional add-ons DubForge can download: better Whisper models, a GPU build of
whisper.cpp, and sherpa-onnx speaker detection. Everything lives in
%LOCALAPPDATA%\\DubForge (never in the game folder) and is only fetched when the
user asks for it in the app.
"""
import json
import os
import shutil
import subprocess
import threading
import urllib.request
import tarfile
import zipfile

DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "DubForge")
MODELS = os.path.join(DATA_DIR, "models")
DEPS = os.path.join(DATA_DIR, "deps")
HF = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/"
SHERPA_REL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
# CUDA 12 build: the 11.8 zip ships without cuBLAS (cublas64_11.dll) and silently falls back to the CPU
WHISPER_GPU_URL = "https://github.com/ggml-org/whisper.cpp/releases/download/b5454/whisper-bin-win-cuda-12.4.0-x64.zip"

# id -> what it is, files to fetch (url, local name, size), how to unpack
CATALOG = {
    "whisper-turbo": {
        "name": "Better speech recognition", "detail": "Whisper large-v3-turbo",
        "files": [(HF + "ggml-large-v3-turbo-q5_0.bin", "ggml-large-v3-turbo-q5_0.bin", 574041195)],
    },
    "whisper-large": {
        "name": "Best speech recognition", "detail": "Whisper large-v3",
        "files": [(HF + "ggml-large-v3-q5_0.bin", "ggml-large-v3-q5_0.bin", 1081140203)],
    },
    "whisper-gpu": {
        "name": "Graphics card acceleration", "detail": "NVIDIA CUDA",
        "files": [(WHISPER_GPU_URL, "whisper-cuda.zip", 684913404)], "unzip_to": "whisper-cuda", "needs_nvidia": True,
    },
    "speakers": {
        "name": "Automatic speaker detection",
        "detail": "3D-Speaker ERes2Net",
        # picked by test: on a hand-labelled 4-character TV clip it grouped 98% of lines correctly and found
        # the right number of speakers by itself; WeSpeaker ResNet34 and CAM++ scored below 50%.
        "files": [
            ("pypi:sherpa-onnx==2.0.0:cp311-cp311-win_amd64", "sherpa_onnx.whl", 2145698),
            ("pypi:sherpa-onnx-core==2.0.0:py3-none-win_amd64", "sherpa_onnx_core.whl", 16621107),
            (SHERPA_REL + "speaker-recongition-models/3dspeaker_speech_eres2net_sv_en_voxceleb_16k.onnx",
             "3dspeaker_speech_eres2net_sv_en_voxceleb_16k.onnx", 26485263),
            # finds speaker changes inside the audio (who speaks when), not just per line
            (SHERPA_REL + "speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2",
             "segmentation.tar.bz2", 6958444),
        ],
        "check": ["sherpa-onnx-pyannote-segmentation-3-0/model.onnx"],
    },
}


def has_nvidia():
    try:
        p = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True,
                           timeout=8, creationflags=0x08000000 if os.name == "nt" else 0)
        return p.stdout.strip().splitlines()[0] if p.returncode == 0 and p.stdout.strip() else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def gpu_status():
    """(name, free graphics memory in MB) if an NVIDIA card is usable right now,
    else None. Laptops in Eco mode / on battery can switch the card off."""
    try:
        p = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.free", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=8,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        if p.returncode != 0 or not p.stdout.strip():
            return None
        name, free = p.stdout.strip().splitlines()[0].rsplit(",", 1)
        return name.strip(), int(free.strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _done_marker(mid):
    return os.path.join(MODELS, f".{mid}.ok")


def installed(mid):
    if not os.path.isfile(_done_marker(mid)):
        return False
    # plain model files must still be there (an older add-on version may have had other files)
    return (all(os.path.isfile(os.path.join(MODELS, name)) for url, name, _ in CATALOG[mid]["files"]
                if name.endswith((".bin", ".onnx")))
            and all(os.path.isfile(os.path.join(MODELS, c)) for c in CATALOG[mid].get("check", [])))


def paths():
    """Where the installed add-ons are, for the engine."""
    out = {}
    if installed("whisper-turbo"):
        out["turbo"] = os.path.join(MODELS, "ggml-large-v3-turbo-q5_0.bin")
    if installed("whisper-large"):
        out["large"] = os.path.join(MODELS, "ggml-large-v3-q5_0.bin")
    if installed("whisper-gpu"):
        for root, _dirs, files in os.walk(os.path.join(MODELS, "whisper-cuda")):
            if "whisper-cli.exe" in files:
                out["whisper_gpu"] = os.path.join(root, "whisper-cli.exe")
                break
    if installed("speakers"):
        out["embedding"] = os.path.join(MODELS, "3dspeaker_speech_eres2net_sv_en_voxceleb_16k.onnx")
        out["segmentation"] = os.path.join(MODELS, "sherpa-onnx-pyannote-segmentation-3-0", "model.onnx")
        out["deps"] = DEPS
    return out


def _pypi_url(spec):
    _, req, tag = spec.split(":", 2)
    name, ver = req.split("==")
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{ver}/json", timeout=30) as r:
        data = json.load(r)
    for u in data["urls"]:
        if u["filename"].endswith(tag + ".whl"):
            return u["url"]
    raise RuntimeError(f"no wheel {tag} for {req}")


class Downloader:
    """One add-on download at a time, with progress for the UI."""

    def __init__(self):
        self.lock = threading.Lock()
        self.state = None   # {"id", "done", "total", "status", "error"}
        self.cancel = threading.Event()

    def view(self):
        return dict(self.state) if self.state else None

    def busy(self):
        return bool(self.state and self.state["status"] in ("downloading", "unpacking"))

    def start(self, mid):
        if mid not in CATALOG:
            raise ValueError("unknown add-on")
        with self.lock:
            if self.busy():
                raise RuntimeError("Another download is still running.")
            total = sum(f[2] for f in CATALOG[mid]["files"])
            self.state = {"id": mid, "done": 0, "total": total, "status": "downloading", "error": None}
            self.cancel.clear()
        threading.Thread(target=self._run, args=(mid,), daemon=True).start()

    def _fetch(self, url, dest, size, base):
        if url.startswith("pypi:"):
            url = _pypi_url(url)
        part = dest + ".part"
        have = os.path.getsize(part) if os.path.isfile(part) else 0
        if os.path.isfile(dest) and os.path.getsize(dest) == size:
            self.state["done"] = base + size
            return
        req = urllib.request.Request(url, headers={"User-Agent": "DubForge", **({"Range": f"bytes={have}-"} if have else {})})
        with urllib.request.urlopen(req, timeout=60) as r:
            if have and r.status != 206:
                have = 0
            with open(part, "ab" if have else "wb") as f:
                while True:
                    if self.cancel.is_set():
                        raise RuntimeError("cancelled")
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    have += len(chunk)
                    self.state["done"] = base + have
        if os.path.getsize(part) != size:
            raise RuntimeError(f"{os.path.basename(dest)} is incomplete ({os.path.getsize(part)} of {size} bytes)")
        os.replace(part, dest)

    def _run(self, mid):
        item = CATALOG[mid]
        os.makedirs(MODELS, exist_ok=True)
        try:
            base = 0
            got = []
            for url, name, size in item["files"]:
                dest = os.path.join(MODELS, name)
                self._fetch(url, dest, size, base)
                got.append(dest)
                base += size
            self.state["status"] = "unpacking"
            if item.get("unzip_to"):
                out = os.path.join(MODELS, item["unzip_to"])
                shutil.rmtree(out, ignore_errors=True)
                with zipfile.ZipFile(got[0]) as z:
                    z.extractall(out)
                os.remove(got[0])
            if mid == "speakers":
                os.makedirs(DEPS, exist_ok=True)
                for g in got:
                    if g.endswith(".whl"):
                        with zipfile.ZipFile(g) as z:
                            z.extractall(DEPS)
                        os.remove(g)
                    elif g.endswith(".tar.bz2"):
                        with tarfile.open(g, "r:bz2") as t:
                            t.extractall(MODELS, filter="data")
                        os.remove(g)
            with open(_done_marker(mid), "w") as f:
                f.write("ok")
            self.state["status"] = "done"
        except Exception as e:  # noqa: BLE001
            self.state["status"], self.state["error"] = "error", str(e)

    def remove(self, mid):
        item = CATALOG[mid]
        if os.path.isfile(_done_marker(mid)):
            os.remove(_done_marker(mid))
        for _url, name, _size in item["files"]:
            for p in (os.path.join(MODELS, name), os.path.join(MODELS, name) + ".part"):
                if os.path.isfile(p):
                    os.remove(p)
        if item.get("unzip_to"):
            shutil.rmtree(os.path.join(MODELS, item["unzip_to"]), ignore_errors=True)
        if mid == "speakers":
            shutil.rmtree(DEPS, ignore_errors=True)
            shutil.rmtree(os.path.join(MODELS, "sherpa-onnx-pyannote-segmentation-3-0"), ignore_errors=True)
