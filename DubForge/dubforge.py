#!/usr/bin/env python3
"""DubForge - a standalone pack builder for Dub Together.

Turns a video of any length into ready-to-play Dub Together packs, using the
tools the game already ships (bin/ffmpeg.exe, bin/whisper, bin/python + Demucs).

    dubforge.py auto  VIDEO [options]     transcribe + build in one go
    dubforge.py prep  VIDEO [options]     transcribe, write an editable script.tsv
    dubforge.py build PROJECT [options]   turn script.tsv into pack folder(s)

Run it with the game's own Python so nothing has to be installed:
    "<game>\\bin\\python\\python.exe" -X utf8 dubforge.py ...
(DubForge.bat does exactly that.)
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import wave

try:
    import numpy as np
except ImportError:  # only speaker guessing and backing splicing need it
    np = None

VERSION = "1.0.0"
MAX_LINES = 500           # PackLoader.MAX_LINES
LINE_PAD_START = 0.10     # same padding the in-game auto lines use
LINE_PAD_END = 0.15
CPU = os.cpu_count() or 4

# Whisper language code -> pack language code (PackLoader.SPRACHEN)
LANGS = {
    "de": "GER", "en": "ENG", "es": "SPA", "fr": "FRE", "pt": "POR", "it": "ITA",
    "ru": "RUS", "ar": "ARA", "zh": "CHI", "da": "DAN", "fi": "FIN", "el": "GRE",
    "id": "IND", "ja": "JPN", "ko": "KOR", "nl": "DUT", "no": "NOR", "nn": "NOR",
    "pl": "POL", "ro": "ROM", "sv": "SWE", "cs": "CZE", "tr": "TUR", "uk": "UKR",
    "hu": "HUN", "vi": "VIE",
}
PACK_LANGS = set(LANGS.values())
PREP_SPANS = {"copy": (0.0, 0.06), "import": (0.06, 0.10), "transcribe": (0.10, 0.80), "speakers": (0.80, 0.98)}


# ----------------------------------------------------------------- utilities

class DubForgeError(Exception):
    """A problem worth showing to the user as-is."""


class Cancelled(DubForgeError):
    pass


# Hooks for the desktop app (dubforge_app.py); the CLI keeps the defaults.
LOG = None          # callable(str) or None -> print
PROGRESS = None     # callable(fraction 0..1, label) or None
CANCEL = threading.Event()
_PROCS = set()
_PROCS_LOCK = threading.Lock()
NO_WINDOW = 0x08000000 if os.name == "nt" else 0   # no console flashing up from the app


def log(msg):
    if LOG:
        LOG(msg)
    else:
        print(msg, flush=True)


def report(frac, label=None):
    if PROGRESS:
        PROGRESS(max(0.0, min(1.0, frac)), label)


class Ticker:
    """Moves the progress bar from lo towards hi while a tool runs that reports
    nothing itself, based on an estimated duration (never past 95% of the span)."""

    def __init__(self, lo, hi, est_seconds, label):
        self.lo, self.hi, self.est, self.label = lo, hi, max(est_seconds, 1.0), label
        self._stop = threading.Event()

    def __enter__(self):
        if PROGRESS:
            t0 = time.time()

            def tick():
                while not self._stop.wait(0.5):
                    f = 1 - math.exp(-(time.time() - t0) / self.est * 1.6)
                    report(self.lo + (self.hi - self.lo) * min(f, 0.95), self.label)
            threading.Thread(target=tick, daemon=True).start()
        report(self.lo, self.label)
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if exc[0] is None:
            report(self.hi, self.label)


def fail(msg):
    raise DubForgeError(msg)


def cancel_all():
    """Stop the running job: kill every child process."""
    CANCEL.set()
    with _PROCS_LOCK:
        for p in list(_PROCS):
            try:
                p.kill()
            except OSError:
                pass


def fmt_t(t):
    t = max(t, 0.0)
    m, s = divmod(t, 60.0)
    h, m = divmod(int(m), 60)
    return f"{h}:{m:02d}:{s:06.3f}" if h else f"{m}:{s:06.3f}"


def parse_t(s):
    """'83.5', '1:23.5' or '0:01:23.500' -> seconds."""
    s = str(s).strip().replace(",", ".")
    if not s:
        raise ValueError("empty time")
    sec = 0.0
    for part in s.split(":"):
        sec = sec * 60.0 + float(part)
    return sec


def parse_range(s):
    a, _, b = s.partition("-")
    return parse_t(a) if a else 0.0, parse_t(b) if b else None


def set_throttling(handle, on):
    """Windows 11 'efficiency mode' (EcoQoS) for a process. Windowless helper
    processes of a background app can get it on their own and then run many
    times slower, so DubForge switches it off for every tool it starts."""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    class State(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]
    st = State(1, 0x1, 0x1 if on else 0x0)          # PROCESS_POWER_THROTTLING_EXECUTION_SPEED
    k32 = ctypes.windll.kernel32
    k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    return bool(k32.SetProcessInformation(wintypes.HANDLE(int(handle)), 4, ctypes.byref(st), ctypes.sizeof(st)))


def unthrottle_self():
    if os.name == "nt":
        import ctypes
        set_throttling(ctypes.windll.kernel32.GetCurrentProcess(), False)


def run(args, check=True, capture=False, env=None):
    if CANCEL.is_set():
        raise Cancelled("cancelled")
    p = subprocess.Popen([str(a) for a in args], stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                         stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                         errors="replace", env=env, creationflags=NO_WINDOW)
    if os.name == "nt":
        set_throttling(p._handle, False)
    with _PROCS_LOCK:
        _PROCS.add(p)
    try:
        out, err = p.communicate()
    finally:
        with _PROCS_LOCK:
            _PROCS.discard(p)
    if CANCEL.is_set():
        raise Cancelled("cancelled")
    res = subprocess.CompletedProcess(p.args, p.returncode, out, err)
    if check and p.returncode != 0:
        tail = "\n".join((err or "").strip().splitlines()[-12:])
        raise RuntimeError(f"{os.path.basename(str(args[0]))} failed (code {p.returncode}):\n{tail}")
    return res


def run_ffmpeg_progress(args, seconds, lo, hi, label):
    """Run ffmpeg and move the progress bar from lo to hi by how far it really
    got (its own -progress output), instead of guessing from the video length."""
    if CANCEL.is_set():
        raise Cancelled("cancelled")
    args = [str(args[0]), "-progress", "pipe:1", "-nostats", *[str(a) for a in args[1:]]]
    err_lines = []
    p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
                         encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    if os.name == "nt":
        set_throttling(p._handle, False)
    with _PROCS_LOCK:
        _PROCS.add(p)
    # stderr must be drained too, or a chatty ffmpeg blocks on a full pipe
    drain = threading.Thread(target=lambda: err_lines.extend(p.stderr), daemon=True)
    drain.start()
    report(lo, label)
    try:
        for line in p.stdout:
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    done = int(line.split("=", 1)[1]) / 1e6
                except ValueError:
                    continue
                report(lo + (hi - lo) * min(max(done / max(seconds, 0.1), 0.0), 0.99), label)
        p.wait()
    finally:
        with _PROCS_LOCK:
            _PROCS.discard(p)
    drain.join(timeout=2)
    if CANCEL.is_set():
        raise Cancelled("cancelled")
    if p.returncode != 0:
        tail = "\n".join("".join(err_lines).strip().splitlines()[-12:])
        raise RuntimeError(f"ffmpeg failed (code {p.returncode}):\n{tail}")
    report(hi, label)


def slug(s):
    """CreatorScreen._slug: file name part of a line."""
    out = re.sub(r"[^\w\s-]", "", s.lower().strip())
    out = re.sub(r"\s+", "_", out).replace("-", "_")
    while "__" in out:
        out = out.replace("__", "_")
    return out[:40] if out else "line"


def ini_text(s):
    """CreatorScreen._ini_text: one line, no double quotes."""
    t = s.replace('"', "'").replace("\r\n", " ")
    for c in "\n\r\t":
        t = t.replace(c, " ")
    return t.strip()


def safe_dirname(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().rstrip(". ")
    if name.upper().split(".")[0] in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                                       *(f"LPT{i}" for i in range(1, 10))}:
        name = "_" + name
    return name[:120] or "DubForge Pack"


# ------------------------------------------------------------- game / tools

def steam_dirs():
    """Steam's install folder as Steam itself records it (it may live on any drive)."""
    out = []
    try:
        import winreg
    except ImportError:
        return out
    for hive, key, name in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath")):
        try:
            with winreg.OpenKey(hive, key) as k:
                v = os.path.normpath(winreg.QueryValueEx(k, name)[0])
            if v.lower() not in (o.lower() for o in out):
                out.append(v)
        except OSError:
            pass
    return out


class Tools:
    def __init__(self, game_dir=None):
        self.game = self._find_game(game_dir)
        b = os.path.join(self.game, "bin")
        self.ffmpeg = os.path.join(b, "ffmpeg.exe")
        self.whisper = os.path.join(b, "whisper", "whisper-cli.exe")
        self.whisper_model = os.path.join(b, "whisper", "ggml-small-q5_1.bin")
        self.vad_model = os.path.join(b, "whisper", "ggml-silero-v5.1.2.bin")
        self.python = os.path.join(b, "python", "python.exe")
        self.hf_home = os.path.join(b, "python", "hf_home")
        self.packs = os.path.join(self.game, "packs")
        if not os.path.isfile(self.ffmpeg):
            fail(f"bin/ffmpeg.exe not found in {self.game}")

    @staticmethod
    def _find_game(explicit):
        cands = [explicit, os.environ.get("DUBTOGETHER_DIR")]
        here = os.path.dirname(os.path.abspath(__file__))
        cands += [here, os.path.dirname(here), os.path.dirname(os.path.dirname(here))]
        steam_roots = steam_dirs() + [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]
        for root in list(steam_roots):
            vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
            if os.path.isfile(vdf):
                with open(vdf, encoding="utf-8", errors="replace") as f:
                    steam_roots += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        cands += [os.path.join(r, "steamapps", "common", "Dub Together") for r in steam_roots]
        for c in cands:
            if c and os.path.isfile(os.path.join(c, "DubTogether.exe")):
                return os.path.abspath(c)
        fail("Dub Together not found. Pass --game \"<install folder>\" or set DUBTOGETHER_DIR.")

    def probe(self, path):
        p = run([self.ffmpeg, "-hide_banner", "-i", path], check=False)
        txt = p.stderr or ""
        m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", txt)
        if not m:
            fail(f"ffmpeg cannot read {path}")
        dur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
        fps, vcodec, width, height = None, "", 0, 0
        vm = re.search(r"Stream #[^\n]*Video: (\w+)[^\n]*", txt)
        if vm:
            vcodec = vm[1]
            fm = re.search(r"([\d.]+) fps", vm[0]) or re.search(r"([\d.]+) tbr", vm[0])
            if fm:
                fps = float(fm[1])
            sm = re.search(r", (\d{2,5})x(\d{2,5})", vm[0])
            if sm:
                width, height = int(sm[1]), int(sm[2])
        tracks = audio_tracks(txt)
        return {"duration": dur, "fps": fps, "has_video": vm is not None, "vcodec": vcodec, "width": width,
                "height": height, "has_audio": bool(tracks), "tracks": tracks}


# ISO 639-2 tags in video files -> Whisper language codes
ISO3 = {"ger": "de", "deu": "de", "eng": "en", "spa": "es", "fre": "fr", "fra": "fr", "ita": "it", "por": "pt",
        "rus": "ru", "jpn": "ja", "kor": "ko", "chi": "zh", "zho": "zh", "dut": "nl", "nld": "nl", "pol": "pl",
        "tur": "tr", "swe": "sv", "dan": "da", "fin": "fi", "nor": "no", "nob": "no", "gre": "el", "ell": "el",
        "cze": "cs", "ces": "cs", "hun": "hu", "rum": "ro", "ron": "ro", "ukr": "uk", "ara": "ar", "ind": "id",
        "vie": "vi"}


def audio_tracks(ffmpeg_info):
    """Audio streams from `ffmpeg -i` output, in order: index among audio
    streams, language, default flag, title."""
    tracks, cur = [], None
    for line in ffmpeg_info.splitlines():
        m = re.match(r"\s*Stream #\d+:\d+(?:\[\w+\])?(?:\((\w+)\))?: (\w+): (.*)", line)
        if m:
            cur = None
            if m[2] == "Audio":
                lang3 = (m[1] or "").lower()
                ch = re.search(r"\b(mono|stereo|5\.1|7\.1|\d+ channels)", m[3])
                cur = {"n": len(tracks), "lang3": lang3 if lang3 not in ("und", "") else "",
                       "lang": ISO3.get(lang3, ""), "default": "(default)" in m[3], "title": "",
                       "channels": ch[1] if ch else "", "codec": m[3].split(",")[0].strip()}
                tracks.append(cur)
            continue
        t = re.match(r"\s+title\s*:\s*(.+)", line)
        if cur is not None and t and not cur["title"]:
            cur["title"] = t[1].strip()
    return tracks


def choose_track(tracks, lang=None):
    """The track in the spoken language if one was chosen, else the one the file
    marks as default, else the first. (Dual-language releases often put the
    original language first and mark the dub as default.)"""
    if not tracks:
        return 0
    if lang and lang != "auto":
        for t in tracks:
            if t["lang"] == lang:
                return t["n"]
    for t in tracks:
        if t["default"]:
            return t["n"]
    return 0


# ------------------------------------------------------------- wav helpers

def wav_data_span(path):
    """(data_offset, n_bytes, channels, rate) of a PCM16 WAV, without loading it."""
    with open(path, "rb") as f:
        riff, _, wav_id = struct.unpack("<4sI4s", f.read(12))
        if riff != b"RIFF" or wav_id != b"WAVE":
            raise ValueError(f"{path} is not a WAV file")
        ch = rate = None
        while True:
            hdr = f.read(8)
            if len(hdr) < 8:
                raise ValueError(f"{path}: no data chunk")
            cid, size = struct.unpack("<4sI", hdr)
            if cid == b"fmt ":
                fmt = f.read(size)
                _, ch, rate = struct.unpack("<HHI", fmt[:8])
                if size % 2:
                    f.read(1)
            elif cid == b"data":
                off = f.tell()
                total = os.path.getsize(path) - off
                if size in (0, 0xFFFFFFFF) or size > total:
                    size = total
                return off, size - size % (2 * ch), ch, rate
            else:
                f.seek(size + (size % 2), 1)


def write_wav(path, ch, rate, frames_bytes_iter):
    with wave.open(path, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(rate)
        for chunk in frames_bytes_iter:
            w.writeframesraw(chunk)


def read_frames(path, t0, t1):
    off, size, ch, rate = wav_data_span(path)
    n = size // (2 * ch)
    a = max(0, min(n, int(round(t0 * rate))))
    b = max(a, min(n, int(round(t1 * rate))))
    with open(path, "rb") as f:
        f.seek(off + a * 2 * ch)
        return f.read((b - a) * 2 * ch), ch, rate


# --------------------------------------------------------------- project

class Project:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.meta_path = os.path.join(self.root, "project.json")
        self.meta = {}
        if os.path.isfile(self.meta_path):
            with open(self.meta_path, encoding="utf-8") as f:
                self.meta = json.load(f)

    def p(self, *parts):
        return os.path.join(self.root, *parts)

    def save(self):
        os.makedirs(self.root, exist_ok=True)
        tmp = self.meta_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.meta, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.meta_path)


DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "DubForge")
PROJECTS_DIR = os.environ.get("DUBFORGE_PROJECTS_DIR") or os.path.join(DATA_DIR, "projects")


def _same_range(r1, r2):
    r1, r2 = r1 or [0, None], r2 or [0, None]
    return all((x is None and y is None) or (x is not None and y is not None and abs(x - y) < 0.05)
               for x, y in zip(r1, r2))


def default_project_dir(video, title=None, rng=None):
    """Projects live in DubForge's own folder, never next to the source video.
    The same source video and the same part of it reopen the existing project."""
    src = os.path.normcase(os.path.abspath(video))
    want = [float(rng[0]) if rng else 0.0, float(rng[1]) if rng and rng[1] is not None else None]
    if os.path.isdir(PROJECTS_DIR):
        for name in sorted(os.listdir(PROJECTS_DIR)):
            meta = os.path.join(PROJECTS_DIR, name, "project.json")
            try:
                with open(meta, encoding="utf-8") as f:
                    m = json.load(f)
                if os.path.normcase(m.get("source", "")) == src and _same_range(m.get("source_range"), want):
                    return os.path.join(PROJECTS_DIR, name)
            except (OSError, ValueError):
                continue
    base = safe_dirname(title or os.path.splitext(os.path.basename(video))[0])[:80]
    root, n = os.path.join(PROJECTS_DIR, base), 1
    while os.path.exists(root):
        n += 1
        root = os.path.join(PROJECTS_DIR, f"{base} ({n})")
    return root


WORK_HEIGHT = 720   # the pack video is 480p; 720p keeps the editor sharp and everything fast


def adopt_video(proj, source, tools=None, rng=None):
    """Put the video DubForge works on into the project. The source is only ever
    read. A chosen part is cut out; a large or unplayable source (4K, VP9/HEVC,
    mkv …) is converted to 720p H.264 so every later step and the editor's
    preview are fast. A small H.264 MP4 used whole is just copied."""
    source = os.path.abspath(source)
    if same_path_inside(source, proj.root):
        return source
    tools = tools or Tools(None)
    st = os.stat(source)
    info = tools.probe(source)
    a, b = rng or (0.0, None)
    b = info["duration"] if b is None else min(b, info["duration"])
    a = max(0.0, min(a, b - 1.0))
    whole = a < 0.05 and b > info["duration"] - 0.05
    plain = (whole and info["vcodec"] == "h264" and 0 < info["height"] <= 1080
             and os.path.splitext(source)[1].lower() in (".mp4", ".m4v", ".mov"))
    dest = proj.p("video" + (os.path.splitext(source)[1].lower() if plain else ".mp4"))
    want = {"source": source, "source_size": st.st_size, "source_mtime": st.st_mtime,
            "source_range": [round(a, 3), None if whole else round(b, 3)]}
    if all(proj.meta.get(k) == v for k, v in want.items()) and os.path.isfile(dest) and os.path.getsize(dest) > 0:
        return dest
    os.makedirs(proj.root, exist_ok=True)
    part_len = b - a
    free = shutil.disk_usage(proj.root).free
    need = (st.st_size if plain else int(part_len * 1.2e6)) + int(part_len * 0.2e6) + 200 * 2**20
    if free < need:
        fail(f"Not enough disk space ({free // 2**20} MB free, about {need // 2**20} MB needed).")
    lo, hi = PREP_SPANS["copy"]
    part = dest[:-len(os.path.splitext(dest)[1])] + ".part" + os.path.splitext(dest)[1]
    if plain:
        log(f"• Copying the video ({st.st_size // 2**20} MB) …")
        done = 0
        with open(source, "rb") as fi, open(part, "wb") as fo:
            while True:
                if CANCEL.is_set():
                    fo.close()
                    os.remove(part)
                    raise Cancelled("cancelled")
                chunk = fi.read(8 << 20)
                if not chunk:
                    break
                fo.write(chunk)
                done += len(chunk)
                report(lo + (hi - lo) * done / max(st.st_size, 1), "Preparing the video")
    else:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import models  # noqa: PLC0415
        card = models.gpu_status()
        cpu_enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21"]
        enc = ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "23"] if card else cpu_enc
        log(f"• Preparing the video: {fmt_t(a)}–{fmt_t(b)} of {fmt_t(info['duration'])}, "
            f"{info['vcodec']} {info['width']}x{info['height']} → H.264 {WORK_HEIGHT}p"
            f"{' on the graphics card' if card else ''} …")

        def convert(encoder):
            run_ffmpeg_progress([tools.ffmpeg, "-v", "error", "-y", "-ss", f"{a:.3f}", "-i", source, "-t", f"{part_len:.3f}",
                                 "-map", "0:v:0", "-map", "0:a", "-sn", "-dn",
                                 "-vf", f"scale=-2:min({WORK_HEIGHT}\\,ih)", *encoder, "-pix_fmt", "yuv420p",
                                 "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-movflags", "+faststart", part],
                                part_len, lo, hi, "Preparing the video")
        try:
            convert(enc)
        except RuntimeError:
            if enc is cpu_enc:
                raise
            log("  graphics card encoder failed, using the processor")
            convert(cpu_enc)
    os.replace(part, dest)
    for old in os.listdir(proj.root):   # an earlier working copy in another format
        if re.fullmatch(r"video\.[a-z0-9]{2,5}", old) and os.path.join(proj.root, old) != dest:
            os.remove(os.path.join(proj.root, old))
    proj.meta.update(want)
    proj.save()
    return dest


def same_path_inside(path, folder):
    path, folder = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    return path.startswith(folder.rstrip("\\/") + os.sep)


# ------------------------------------------------------------ media import

def import_media(tools, proj, video, rng, track=None, lang=None):
    """Decode the audio once. No frame dumps: that is what makes the in-game
    Creator choke on long videos (24 JPEGs per second of video)."""
    info = tools.probe(video)
    t0, t1 = rng
    t1 = info["duration"] if t1 is None else min(t1, info["duration"])
    if t1 - t0 < 1.0:
        fail("the selected range is shorter than one second")
    if not info["has_audio"]:
        fail("this video has no sound track")
    tracks = info["tracks"]
    if track is None or not 0 <= int(track) < len(tracks):
        track = choose_track(tracks, lang)
    track = int(track)
    tinfo = tracks[track]
    key = f"{os.path.abspath(video)}|{os.path.getsize(video)}|{os.path.getmtime(video)}|{t0:.3f}|{t1:.3f}|a{track}"
    if proj.meta.get("media_key") == key and all(os.path.isfile(proj.p(f)) for f in ("audio.wav", "audio16k.wav")):
        log("• Audio already imported, reusing it.")
        return
    log(f"• Importing audio ({fmt_t(t1 - t0)} of {fmt_t(info['duration'])}), sound track {track + 1} of {len(tracks)}"
        + (f" ({tinfo['lang3']}{', ' + tinfo['title'] if tinfo['title'] else ''})" if tinfo['lang3'] or tinfo['title'] else "") + " …")
    os.makedirs(proj.root, exist_ok=True)
    cut = ["-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}"]
    # One decode, two outputs: 44.1 kHz stereo for the pack, 16 kHz mono for Whisper.
    with Ticker(*PREP_SPANS["import"], (t1 - t0) / 150.0, "Reading the sound track"):
        run([tools.ffmpeg, "-v", "error", "-y", *cut, "-i", video, "-vn",
             "-map", f"0:a:{track}", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", proj.p("audio.wav"),
             "-map", f"0:a:{track}", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", proj.p("audio16k.wav")])
    proj.meta.update({"video": os.path.abspath(video), "range": [t0, t1], "duration": t1 - t0,
                      "fps": info["fps"], "media_key": key, "audio_track": track, "track_lang": tinfo["lang"]})
    proj.meta.pop("transcript_key", None)
    proj.save()


# ----------------------------------------------------------- transcription

def frame_energy(path16k, hop=0.05):
    """RMS per 50 ms of the 16 kHz track (memory-mapped, works for hours of audio)."""
    off, size, ch, rate = wav_data_span(path16k)
    data = np.memmap(path16k, dtype="<i2", mode="r", offset=off, shape=(size // 2,))
    step = int(rate * hop)
    n = len(data) // step
    out = np.empty(n, dtype=np.float32)
    blk = 20000
    for i in range(0, n, blk):
        j = min(n, i + blk)
        seg = np.asarray(data[i * step:j * step], dtype=np.float32).reshape(j - i, step)
        out[i:j] = np.sqrt((seg * seg).mean(axis=1))
    return out, hop


def chunk_points(duration, path16k, target=240.0, window=25.0):
    """Cut points for parallel Whisper runs, placed in the quietest spot near
    every `target` seconds so no word is cut in half."""
    if duration <= target * 1.25:
        return [0.0, duration]
    pts = [0.0]
    if np is not None:
        en, hop = frame_energy(path16k)
        k = max(1, int(0.4 / hop))
        smooth = np.convolve(en, np.ones(k) / k, mode="same")
    while duration - pts[-1] > target * 1.25:
        want = pts[-1] + target
        if np is None:
            pts.append(want)
            continue
        a, b = int((want - window) / hop), int((want + window) / hop)
        a, b = max(a, 0), min(b, len(smooth) - 1)
        pts.append((a + int(np.argmin(smooth[a:b]))) * hop if b > a else want)
    pts.append(duration)
    return pts


def detect_language(tools, wav16, t_speech):
    tmp = wav16 + ".langprobe.wav"
    frames, ch, rate = read_frames(wav16, max(0.0, t_speech - 1.0), t_speech + 29.0)
    write_wav(tmp, ch, rate, [frames])
    try:
        p = run([tools.whisper, "-m", tools.whisper_model, "-f", tmp, "-l", "auto", "-dl",
                 "-t", str(min(8, CPU))], check=False)
    finally:
        os.remove(tmp)
    m = re.search(r"auto-detected language: (\w+)", p.stderr or "")
    return m[1] if m else None


def first_speech(wav16):
    if np is None:
        return 0.0
    en, hop = frame_energy(wav16)
    thr = max(float(np.percentile(en, 60)), 1.0)
    idx = np.nonzero(en > thr)[0]
    return float(idx[0] * hop) if len(idx) else 0.0


def whisper_words(seg):
    """Words with real timestamps from a whisper.cpp -ojf segment.

    With --vad, whisper.cpp reports token offsets on the VAD-compressed timeline
    (silence removed), while segment offsets are real time. Dub Together reads
    the token offsets as-is, so its word list drifts by many seconds. Here the
    token span is mapped onto the segment's real span."""
    s_from, s_to = seg["offsets"]["from"] / 1000.0, seg["offsets"]["to"] / 1000.0
    toks = [t for t in seg.get("tokens", []) if not t["text"].startswith("[_")]
    if not toks:
        return []
    k_from = toks[0]["offsets"]["from"] / 1000.0
    k_to = toks[-1]["offsets"]["to"] / 1000.0
    scale = (s_to - s_from) / (k_to - k_from) if k_to - k_from > 0.05 else 1.0
    m = lambda t: s_from + (t / 1000.0 - k_from) * scale  # noqa: E731
    words, cur = [], None
    for t in toks:
        txt = t["text"]
        if txt.startswith(" ") or cur is None:
            if cur and cur["word"].strip():
                words.append(cur)
            cur = {"word": txt, "start": m(t["offsets"]["from"]), "end": m(t["offsets"]["to"]), "p": [t.get("p", 1.0)]}
        else:
            cur["word"] += txt
            cur["end"] = m(t["offsets"]["to"])
            cur["p"].append(t.get("p", 1.0))
    if cur and cur["word"].strip():
        words.append(cur)
    for w in words:
        w["p"] = round(min(w["p"]), 3)
        w["word"] = w["word"].strip()
        w["start"], w["end"] = round(w["start"], 3), round(max(w["end"], w["start"]), 3)
    return words


MARKER_RE = re.compile(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|♪")


def only_markers(text):
    """CreatorScreen._nur_marker: [Musik], (lacht), ♪ … carry no line."""
    rest = MARKER_RE.sub("", text).replace("…", "").strip()
    return not re.search(r"\w", rest)


def transcribe(tools, proj, lang, model, prompt, jobs, beam, gpu_exe=None, cpu_model=None):
    """gpu_exe: a CUDA build of whisper-cli (DubForge add-on); runs one chunk at a time.
    If the card goes away during the run (laptop Eco mode, battery), the rest
    runs on the processor with all threads and `cpu_model`."""
    wav16 = proj.p("audio16k.wav")
    dur = proj.meta["duration"]
    model = model or tools.whisper_model
    exe = gpu_exe if gpu_exe and os.path.isfile(gpu_exe) else tools.whisper
    if not os.path.isfile(exe) or not os.path.isfile(model):
        fail("bin/whisper is missing in the game folder. Use --subs with a subtitle file instead.")
    if lang in (None, "", "auto"):
        lang = detect_language(tools, wav16, first_speech(wav16)) or "en"
        log(f"• Language detected: {lang}")
    key = hashlib.sha1(f"{proj.meta['media_key']}|{model}|{lang}|{prompt}|{beam}|v2".encode()).hexdigest()
    if proj.meta.get("transcript_key") == key and os.path.isfile(proj.p("transcript.json")):
        log("• Transcript already done, reusing it.")
        return lang
    pts = chunk_points(dur, wav16)
    chunks = list(zip(pts[:-1], pts[1:]))
    # whisper.cpp scales badly past ~6-8 threads, several smaller runs in parallel go faster
    jobs = jobs or (1 if exe != tools.whisper else max(1, min(len(chunks), CPU // 6 or 1)))
    threads = 4 if exe != tools.whisper else max(2, (CPU - 1) // jobs)
    wdir = proj.p("whisper")
    os.makedirs(wdir, exist_ok=True)
    log(f"• Transcribing {fmt_t(dur)} with {os.path.basename(model)} on {'the graphics card' if exe != tools.whisper else 'the CPU'}, "
        f"{len(chunks)} chunk(s), {jobs} at a time, language '{lang}' …")

    state = {"exe": exe, "model": model, "threads": threads}

    def one(i):
        a, b = chunks[i]
        out = os.path.join(wdir, f"chunk_{i:03d}_{key[:10]}")
        if os.path.isfile(out + ".json"):
            return i, out + ".json", True
        cw = out + ".wav"
        frames, ch, rate = read_frames(wav16, a, b)
        write_wav(cw, ch, rate, [frames])
        args = [state["exe"], "-m", state["model"], "-f", cw, "-l", lang, "-t", state["threads"],
                "-bs", beam, "-bo", beam, "-ojf", "-of", out, "--no-prints"]
        if os.path.isfile(tools.vad_model):
            args += ["--vad", "--vad-model", tools.vad_model]
        if prompt:
            args += ["--prompt", prompt]
        try:
            res = run(args)
            if state["exe"] != tools.whisper and "no GPU found" in (res.stderr or ""):
                # the card is gone: this chunk ran on 4 threads; finish on the processor properly
                log("  graphics card not available, continuing on the processor")
                state.update(exe=tools.whisper, model=cpu_model or state["model"], threads=max(2, CPU - 1))
        finally:
            if os.path.exists(cw):
                os.remove(cw)
        return i, out + ".json", False

    results = {}
    t_start = time.time()
    lo, hi = PREP_SPANS["transcribe"]
    # measured x realtime (beam 5): graphics card small 15, turbo 20, large 10;
    # CPU small 6 (parallel chunks add ~1.6x), turbo ~2, large ~0.8; greedy ~1.6x faster
    kind = "large" if "large-v3-q" in model or model.endswith("large-v3.bin") else "turbo" if "turbo" in model else "small"
    if exe != tools.whisper:
        speed = {"small": 15.0, "turbo": 20.0, "large": 10.0}[kind]
    else:
        speed = {"small": 6.0, "turbo": 2.0, "large": 0.8}[kind] * (1.6 if jobs > 1 else 1.0) * min(1.0, CPU / 16)
    speed *= 1.0 if beam > 1 else 1.6
    with Ticker(lo, hi, dur / speed, "Recognising speech"), cf.ThreadPoolExecutor(jobs) as ex:
        futs = [ex.submit(one, i) for i in range(len(chunks))]
        done = 0
        for fut in cf.as_completed(futs):
            i, path, cached = fut.result()
            results[i] = path
            done += 1
            el = time.time() - t_start
            eta = el / done * (len(chunks) - done)
            log(f"  chunk {done}/{len(chunks)} {'(cached)' if cached else ''} – {el:.0f}s elapsed, ~{eta:.0f}s left")
    segments = []
    for i, (a, _b) in enumerate(chunks):
        with open(results[i], encoding="utf-8") as f:
            data = json.load(f)
        for seg in data.get("transcription", []):
            text = seg.get("text", "").strip()
            if not text or only_markers(text):
                continue
            words = whisper_words(seg)
            for w in words:
                w["start"] = round(w["start"] + a, 3)
                w["end"] = round(w["end"] + a, 3)
            segments.append({"start": round(seg["offsets"]["from"] / 1000.0 + a, 3),
                             "end": round(seg["offsets"]["to"] / 1000.0 + a, 3),
                             "text": text, "words": words})
    with open(proj.p("transcript.json"), "w", encoding="utf-8") as f:
        json.dump({"language": lang, "segments": segments}, f, ensure_ascii=False)
    proj.meta["transcript_key"] = key
    proj.meta["language"] = lang
    proj.save()
    log(f"  {len(segments)} segments in {time.time() - t_start:.0f}s")
    return lang


# ---------------------------------------------------------- subtitle import

SPEAKER_RE = re.compile(r"^\s*(?:\[([^\]]{1,40})\]|([A-ZÄÖÜÀ-Þ][\wÄÖÜäöüß .'-]{0,30}):)\s*(.*)$", re.S)


def load_subs(path, offset):
    """SRT / VTT -> segments. `NAME: text` or `[NAME] text` become characters,
    '- A / - B' dialogue cues are split in two lines."""
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        txt = f.read().replace("\r\n", "\n")
    segs = []
    for block in re.split(r"\n\s*\n", txt):
        m = re.search(r"(\d[\d:.,]*)\s*-->\s*(\d[\d:.,]*)", block)
        if not m:
            continue
        a, b = parse_t(m[1]) - offset, parse_t(m[2]) - offset
        body = block[m.end():].strip()
        body = re.sub(r"<[^>]+>|\{[^}]+\}", "", body)
        if b <= 0 or not body or only_markers(body):
            continue
        parts = [p.strip() for p in re.split(r"\n(?=\s*[-–]\s)", body)]
        parts = [re.sub(r"^\s*[-–]\s*", "", p).replace("\n", " ").strip() for p in parts if p.strip()]
        total = sum(len(p) for p in parts) or 1
        t = a
        for p in parts:
            d = (b - a) * len(p) / total
            ch = ""
            sm = SPEAKER_RE.match(p)
            if sm and sm[3].strip():
                ch, p = (sm[1] or sm[2]).strip(), sm[3].strip()
                ch = ch.title() if ch.isupper() else ch
            if not only_markers(p):
                segs.append({"start": round(max(t, 0.0), 3), "end": round(t + d, 3), "text": p,
                             "words": [], "character": ch})
            t += d
    segs.sort(key=lambda s: s["start"])
    return segs


# ------------------------------------------------------------- line builder

SENT_END = re.compile(r"[.?!…]$|[.?!…][\"'»”)]$")
SOFT_END = re.compile(r"[,;:–—]$")


def build_lines(segments, max_dur=6.0, max_chars=110, gap_split=1.2, sent_gap=0.3):
    """Whisper segments -> dubbable lines.

    The in-game ✨ button turns every Whisper segment into one line as-is. Whisper
    segments often span two speakers ("Was? – Hase.") or run 10+ seconds, so they
    are cut here at pauses and sentence ends, and long ones are split again."""
    lines = []
    for seg in segments:
        words = seg.get("words") or []
        if len(words) < 2:
            lines.append({"start": seg["start"], "end": seg["end"], "text": seg["text"],
                          "character": seg.get("character", "")})
            continue
        pieces, cur = [], [words[0]]
        for w_prev, w in zip(words, words[1:]):
            gap = w["start"] - w_prev["end"]
            if gap >= gap_split or (SENT_END.search(w_prev["word"]) and gap >= sent_gap):
                pieces.append(cur)
                cur = []
            cur.append(w)
        pieces.append(cur)
        out = []
        for p in pieces:
            out.extend(split_long(p, max_dur, max_chars))
        for p in out:
            lines.append({"start": p[0]["start"], "end": p[-1]["end"],
                          "text": " ".join(w["word"] for w in p).strip(), "character": seg.get("character", "")})
    # merge fragments without punctuation into the line before when they touch
    merged = []
    for ln in lines:
        prev = merged[-1] if merged else None
        short = ln["end"] - ln["start"] < 0.7 and len(ln["text"].split()) <= 2 and not SENT_END.search(ln["text"])
        if prev and short and ln["start"] - prev["end"] < 0.25 and prev["character"] == ln["character"] \
                and ln["end"] - prev["start"] <= max_dur:
            prev["end"] = ln["end"]
            prev["text"] += " " + ln["text"]
        else:
            merged.append(dict(ln))
    return merged


def split_long(words, max_dur, max_chars):
    dur = words[-1]["end"] - words[0]["start"]
    chars = sum(len(w["word"]) + 1 for w in words)
    if len(words) < 2 or (dur <= max_dur and chars <= max_chars):
        return [words]
    best, best_score = None, -1e9
    mid = (words[0]["start"] + words[-1]["end"]) / 2
    for i in range(1, len(words)):
        gap = words[i]["start"] - words[i - 1]["end"]
        prev = words[i - 1]["word"]
        score = gap * 4 + (2.0 if SENT_END.search(prev) else 1.0 if SOFT_END.search(prev) else 0.0)
        score -= abs(words[i]["start"] - mid) / max(dur, 0.1) * 1.5
        if score > best_score:
            best, best_score = i, score
    return split_long(words[:best], max_dur, max_chars) + split_long(words[best:], max_dur, max_chars)


def finalize_times(lines, duration):
    """Padding like the game (-0.1 / +0.15 s) without overlapping the next line."""
    lines.sort(key=lambda l: l["start"])
    for i, ln in enumerate(lines):
        a = max(ln["start"] - LINE_PAD_START, 0.0)
        if i and a < lines[i - 1]["end"]:
            a = max(ln["start"], lines[i - 1]["end"])
        nxt = lines[i + 1]["start"] if i + 1 < len(lines) else duration
        b = min(ln["end"] + LINE_PAD_END, max(nxt, ln["end"]), duration)
        ln["start"], ln["end"] = round(a, 3), round(max(b, a + 0.3), 3)
    return lines


TAIL_MIN = 0.15   # every take keeps ringing at least this long after its end
TAIL_MAX = 0.45   # ...and follows a fading voice at most this long


def let_ends_ring(lines, wav16, duration):
    """Takes are cut a little after the line ends, so the last syllable and its
    fade are never clipped. Follows the voice while it is still audible, up to
    TAIL_MAX. Takes of different speakers may overlap (each plays on its own in
    the game); a take never runs into the next take of the same speaker."""
    off, size, _ch, rate = wav_data_span(wav16)
    data = np.memmap(wav16, dtype="<i2", mode="r", offset=off, shape=(size // 2,))
    hop = rate // 50  # 20 ms
    rms = lambda a, b: float(np.sqrt(np.mean(np.square(np.asarray(data[a:b], dtype=np.float32))))) if b > a else 0.0  # noqa: E731
    order = sorted(range(len(lines)), key=lambda i: lines[i]["start"])
    for pos, i in enumerate(order):
        ln = lines[i]
        nxt = next((lines[k]["start"] for k in order[pos + 1:] if lines[k]["character"] == ln["character"]), duration)
        a, b = int(ln["start"] * rate), int(ln["end"] * rate)
        inside = [rms(x, x + hop) for x in range(a, max(a, b - hop), hop)]
        quiet = (np.percentile(inside, 90) if inside else 0.0) * 0.12
        ring, run, x = 0.0, 0, b
        while ring < TAIL_MAX and x + hop <= len(data):
            run = run + 1 if rms(x, x + hop) <= quiet else 0
            if run >= 2:
                break
            ring += 0.02
            x += hop
        end = ln["end"] + min(max(TAIL_MIN, ring), TAIL_MAX)
        end = min(end, max(nxt - 0.02, ln["end"]), duration)
        ln["end"] = round(end, 3)
    return lines


# ------------------------------------------------------- speaker guessing

def mfcc_features(wav16, lines):
    """Per-line voice fingerprint: mean MFCC over the louder frames. Rough, but it
    turns 'type a name into 300 lines' into 'rename S1..S6 once'. (Tested on a
    hand-labelled 4-character pack: std and pitch features made it worse.)"""
    off, size, ch, rate = wav_data_span(wav16)
    data = np.memmap(wav16, dtype="<i2", mode="r", offset=off, shape=(size // 2,))
    n_fft, hop, n_mels, n_ceps = 512, 160, 40, 20
    freqs = np.linspace(0, rate / 2, n_fft // 2 + 1)
    mel = lambda f: 2595 * np.log10(1 + f / 700.0)  # noqa: E731
    imel = lambda m: 700 * (10 ** (m / 2595.0) - 1)  # noqa: E731
    edges = imel(np.linspace(mel(60), mel(7600), n_mels + 2))
    fb = np.zeros((n_mels, len(freqs)), dtype=np.float32)
    for i in range(n_mels):
        l, c, r = edges[i:i + 3]
        fb[i] = np.clip(np.minimum((freqs - l) / (c - l), (r - freqs) / (r - c)), 0, None)
    k = np.arange(n_ceps)[:, None]
    dct = np.cos(np.pi / n_mels * (np.arange(n_mels)[None, :] + 0.5) * k).astype(np.float32)
    win = np.hanning(n_fft).astype(np.float32)
    feats = []
    for ln in lines:
        a, b = int(ln["start"] * rate), int(ln["end"] * rate)
        x = np.asarray(data[a:b], dtype=np.float32) / 32768.0
        if len(x) < n_fft * 4:
            feats.append(None)
            continue
        x = np.append(x[0], x[1:] - 0.97 * x[:-1])
        nfr = 1 + (len(x) - n_fft) // hop
        idx = np.arange(n_fft)[None, :] + hop * np.arange(nfr)[:, None]
        fr = x[idx] * win
        spec = np.abs(np.fft.rfft(fr, axis=1)) ** 2
        energy = spec.sum(axis=1)
        keep = energy > np.percentile(energy, 40)          # voiced-ish frames only
        if keep.sum() < 5:
            keep[:] = True
        logmel = np.log(spec[keep] @ fb.T + 1e-8)
        cep = logmel @ dct.T   # no mean normalisation: channel colour helps on TV mixes
        feats.append(cep[:, 1:].mean(0))
    return feats


def guess_speakers(wav16, lines, n_speakers):
    if np is None:
        log("  (numpy missing, speaker guessing skipped)")
        return
    try:
        from scipy.cluster.hierarchy import fcluster, linkage
    except ImportError:
        log("  (scipy missing, speaker guessing skipped)")
        return
    feats = mfcc_features(wav16, lines)
    idx = [i for i, f in enumerate(feats) if f is not None and not lines[i].get("character")]
    if len(idx) < n_speakers:
        return
    X = np.array([feats[i] for i in idx])
    X = (X - X.mean(0)) / (X.std(0) + 1e-6)
    lab = fcluster(linkage(X, "average", metric="cosine"), n_speakers, "maxclust")
    # name clusters by first appearance: S1 speaks first
    order = {}
    for l in lab:
        order.setdefault(l, len(order) + 1)
    for i, l in zip(idx, lab):
        lines[i]["character"] = SPEAKER_LABEL.format(order[l])


SPEAKER_LABEL = "Speaker {}"


def embed_lines(wav16, lines, emb_model, deps, lo=0.0, hi=1.0):
    """One voice fingerprint per line (sherpa-onnx speaker embedding). Lines
    under 0.5 s get None: too short to tell voices apart."""
    if deps and deps not in sys.path:
        sys.path.insert(0, deps)
    import sherpa_onnx  # noqa: PLC0415 - optional add-on
    ex = sherpa_onnx.SpeakerEmbeddingExtractor(
        sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=emb_model, num_threads=max(1, CPU - 2)))
    off, size, ch, rate = wav_data_span(wav16)
    pcm = np.memmap(wav16, dtype="<i2", mode="r", offset=off, shape=(size // 2,))
    out = []
    for i, ln in enumerate(lines):
        if CANCEL.is_set():
            raise Cancelled("cancelled")
        if i % 10 == 0:
            report(lo + (hi - lo) * i / max(len(lines), 1), "Telling voices apart")
        a, b = ln["start"], ln["end"]
        if b - a < 0.25:
            out.append(None)
            continue
        if b - a < 0.8:                  # "No." / "Sure.": widen a little so there is enough voice to go on
            mid = (a + b) / 2
            a, b = max(0.0, mid - 0.4), mid + 0.4
        x = np.asarray(pcm[int(a * rate):int(b * rate)], dtype=np.float32) / 32768.0
        st = ex.create_stream()
        st.accept_waveform(rate, x)
        st.input_finished()
        v = np.array(ex.compute(st), dtype=np.float32)
        out.append(v / (np.linalg.norm(v) + 1e-9))
    return out


def diarize(wav16, seg_model, emb_model, deps, n_speakers=0, threshold=0.7, lo=0.0, hi=1.0):
    """Who speaks when, from the audio itself: pyannote segmentation finds speaker
    changes (also inside a sentence), voice prints group the turns. n_speakers=0
    lets the clustering decide how many people there are.
    Returns [(start, end, speaker_index)] sorted by time."""
    if deps and deps not in sys.path:
        sys.path.insert(0, deps)
    import sherpa_onnx  # noqa: PLC0415 - optional add-on
    cfg = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=seg_model),
            num_threads=max(1, CPU // 2)),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=emb_model, num_threads=max(1, CPU // 2)),
        clustering=sherpa_onnx.FastClusteringConfig(num_clusters=n_speakers if n_speakers > 0 else -1,
                                                   threshold=threshold),
        min_duration_on=0.2, min_duration_off=0.3)
    if not cfg.validate():
        raise DubForgeError("speaker detection models are incomplete – reinstall them in Settings")
    sd = sherpa_onnx.OfflineSpeakerDiarization(cfg)
    off, size, ch, rate = wav_data_span(wav16)
    pcm = np.memmap(wav16, dtype="<i2", mode="r", offset=off, shape=(size // 2,))
    samples = np.asarray(pcm, dtype=np.float32) / 32768.0

    def cb(done, total):
        report(lo + (hi - lo) * done / max(total, 1), "Telling voices apart")
        return 0
    res = sd.process(samples, callback=cb).sort_by_start_time()
    if CANCEL.is_set():
        raise Cancelled("cancelled")
    return [(r.start, r.end, r.speaker) for r in res]


def plausible_seconds(text):
    """Longest a line could take to say, even slowly with pauses (generous:
    normal speech is 3-4 times faster)."""
    return 1.2 + 0.22 * len(text.strip())


def fit_to_speech(lines, turns, join_gap=0.6, pad=0.12):
    """Over music, speech recognition stretches single words across seconds of
    drums, or makes words up ("17,", "head," over a drum solo). Only lines far
    too long for their text are touched; there `turns` (where the audio has
    speech, from pyannote) decide:
      no speech inside  -> the line is dropped (made up over music)
      speech inside     -> the line shrinks to its longest stretch of speech
                           (with neighbours less than `join_gap` away), at most
                           as long as the text could plausibly take.
    Back-to-back stretched lines are one phrase cut up ("were you" / "dragging?"):
    they are joined first, so the speech in either keeps the whole text.
    Returns (lines, trimmed, dropped)."""
    stretched = lambda l: l["end"] - l["start"] > plausible_seconds(l["text"])  # noqa: E731
    joined = []
    for ln in lines:
        prev = joined[-1] if joined else None
        if (prev and stretched(prev) and stretched(ln) and ln["start"] - prev["end"] < 0.3
                and prev.get("character", "") == ln.get("character", "")):
            joined[-1] = dict(prev, end=ln["end"], text=f'{prev["text"]} {ln["text"]}'.strip())
        else:
            joined.append(dict(ln))
    out, trimmed, dropped = [], 0, 0
    for ln in joined:
        a, b = ln["start"], ln["end"]
        most = plausible_seconds(ln["text"])
        if b - a <= most:
            out.append(ln)
            continue
        spans = sorted((max(ta, a), min(tb, b)) for ta, tb, _ in turns if tb > a and ta < b)
        if sum(e - s for s, e in spans) < 0.15:
            dropped += 1
            continue
        runs = []
        for s, e in spans:
            if runs and s - runs[-1][1] < join_gap:
                runs[-1][1] = max(runs[-1][1], e)
            else:
                runs.append([s, e])
        s, e = max(runs, key=lambda r: r[1] - r[0])
        s, e = max(a, s - pad), min(b, e + pad)
        if e - s > most:   # still too long: keep the part around the middle of that speech
            mid = (s + e) / 2
            s, e = mid - most / 2, mid + most / 2
        out.append(dict(ln, start=round(s, 3), end=round(max(e, s + 0.3), 3)))
        trimmed += 1
    return out, trimmed, dropped


def split_at_changes(lines, turns, words=None, min_piece=0.6):
    """Cut lines where the audio says the speaker changes (fast back-and-forth
    puts two people into one Whisper segment). Pieces shorter than `min_piece`
    are not trusted and stay with their neighbour. Text is split at the word
    nearest to the change (word timings if given, else proportionally)."""
    out = []
    for ln in lines:
        a0, b0 = ln["start"], ln["end"]
        parts = []
        for ta, tb, spk in turns:
            if tb <= a0 or ta >= b0:
                continue
            a, b = max(ta, a0), min(tb, b0)
            if parts and parts[-1][2] == spk and a - parts[-1][1] < 0.3:
                parts[-1][1] = max(parts[-1][1], b)
            elif not parts or a >= parts[-1][1] - 0.05:
                parts.append([a, b, spk])
            elif b - a > parts[-1][1] - parts[-1][0]:      # overlapping speech: keep the longer turn
                parts[-1] = [a, b, spk]
        # absorb pieces too short to trust into the longer neighbour
        changed = True
        while changed and len(parts) > 1:
            changed = False
            for i, (a, b, s) in enumerate(parts):
                if b - a < min_piece:
                    j = i - 1 if i == len(parts) - 1 or (i > 0 and parts[i - 1][1] - parts[i - 1][0] >= parts[i + 1][1] - parts[i + 1][0]) else i + 1
                    parts[j][0], parts[j][1] = min(parts[j][0], a), max(parts[j][1], b)
                    del parts[i]
                    changed = True
                    break
            # neighbours with the same voice become one
            k = 0
            while k < len(parts) - 1:
                if parts[k][2] == parts[k + 1][2]:
                    parts[k][1] = parts[k + 1][1]
                    del parts[k + 1]
                    changed = True
                else:
                    k += 1
        if len(parts) < 2:
            out.append(dict(ln))
            continue
        cuts = [(parts[i][1] + parts[i + 1][0]) / 2 for i in range(len(parts) - 1)]
        toks = ln["text"].split()
        lw = [w for w in (words or []) if a0 - 0.2 <= (w["start"] + w["end"]) / 2 <= b0 + 0.2]
        if lw and len(lw) == len(toks):
            mids = [(w["start"] + w["end"]) / 2 for w in lw]
            idx = [sum(1 for m in mids if m < c) for c in cuts]
        else:
            idx = [round(len(toks) * (c - a0) / max(b0 - a0, 0.01)) for c in cuts]
        bounds = [a0] + cuts + [b0]
        tix = [0] + idx + [len(toks)]
        for i in range(len(bounds) - 1):
            text = " ".join(toks[tix[i]:tix[i + 1]])
            piece = {"start": round(bounds[i], 3), "end": round(bounds[i + 1], 3), "character": ln.get("character", ""),
                     "text": text}
            if text or not toks:
                out.append(piece)
            elif out:                         # no words fell into this piece: give its time to the previous one
                out[-1]["end"] = piece["end"]
    return out


SPEAKER_CUT = 0.7    # cosine distance between voices (tuned on two labelled packs and a full episode)
SPEAKER_ASSIGN = 0.75  # a line further than this from every voice stays unassigned ("Nobody yet")
ANCHOR_SECONDS = 1.5   # only lines this long are used to find the voices; short ones give shaky voice prints


def cluster_speakers(lines, emb, n_speakers=0, cut=SPEAKER_CUT):
    """Group lines by voice ('Speaker 1' speaks first). Returns the count.

    1. Find the voices from lines long enough for a reliable voice print.
    2. On long material, drop voices with only a handful of those lines: they are
       mostly the same people sounding different (shouting, music under it).
    3. Give every line, short ones included, to the closest remaining voice.
    Tested: 2-min clips 4/4 and 4-5/5 voices; a 20-min episode went from 35
    (wrong audio track) / 14 voices to 7, which matches its cast."""
    from scipy.cluster.hierarchy import fcluster, linkage  # noqa: PLC0415
    idx = [i for i, e in enumerate(emb) if e is not None and not lines[i].get("character")]
    if len(idx) < 2:
        return 0
    anchors = [i for i in idx if lines[i]["end"] - lines[i]["start"] >= ANCHOR_SECONDS]
    short = len(idx) < 120          # a clip, not an episode: every line counts, use them all
    if short or len(anchors) < max(4, n_speakers):
        anchors = idx
    X = np.array([emb[i] for i in anchors])
    Z = linkage(X, "average", metric="cosine")
    # always find the voices the automatic way first; a fixed count is applied afterwards
    # (cutting the tree straight into N groups peels off a few odd lines as "speaker 2")
    lab = fcluster(Z, cut, "distance")
    groups = {c: X[lab == c] for c in set(lab)}
    if short:
        # a voice heard in a single line is usually a stray: join the closest group if near enough
        cents = {c: g.mean(0) for c, g in groups.items()}
        for c in [c for c, g in groups.items() if len(g) == 1 and len(groups) > 1]:
            v = groups[c][0]
            others = {o: 1 - float(v @ cents[o] / (np.linalg.norm(cents[o]) + 1e-9))
                      for o in groups if o != c and len(groups[o]) > 1}
            if others:
                o = min(others, key=others.get)
                if others[o] < cut + 0.1:
                    groups[o] = np.vstack([groups[o], groups.pop(c)])
        # tiny groups that clearly sound like a main voice (same person shouting, music under it)
        groups = absorb_small_voices(groups, len(anchors), tiny_limit=ABSORB_DIST)
    else:
        # longer material: voices with only a handful of solid lines are mostly the same
        # people sounding different (shouting, a put-on voice, music underneath)
        min_size = max(2, round(0.015 * len(anchors)))
        groups = {c: g for c, g in groups.items() if len(g) >= min_size} or groups
        groups = absorb_small_voices(groups, len(anchors))
    if n_speakers:
        groups = fit_voice_count(groups, n_speakers)
    keys = list(groups)
    C = np.array([groups[k].mean(0) / (np.linalg.norm(groups[k].mean(0)) + 1e-9) for k in keys])
    order = {}
    SIMILAR.clear()
    for i in idx:
        d = 1 - C @ emb[i]
        j = int(np.argmin(d))
        # every line gets the closest voice; far-off ones are marked for a check instead of left empty
        order.setdefault(keys[j], len(order) + 1)
        lines[i]["character"] = SPEAKER_LABEL.format(order[keys[j]])
        if not n_speakers and d[j] >= SPEAKER_ASSIGN:
            lines[i]["unsure"] = True
    # small voices that are not clearly someone else: name the closest main voice, so the
    # cast screen can offer a one-click merge, and mark their lines for a check
    if not n_speakers and len(keys) > 1:
        sizes = {k: sum(1 for i in idx if lines[i]["character"] == SPEAKER_LABEL.format(order.get(k, 0))) for k in keys}
        big = [k for k in keys if sizes[k] >= max(3, ABSORB_SHARE * len(idx))]
        for k in keys:
            if k in big or k not in order or not big:
                continue
            dist = {b: 1 - float(C[keys.index(k)] @ C[keys.index(b)]) for b in big}
            b = min(dist, key=dist.get)
            if b in order:
                SIMILAR[SPEAKER_LABEL.format(order[k])] = [SPEAKER_LABEL.format(order[b]), round(dist[b], 2)]
                for i in idx:
                    if lines[i]["character"] == SPEAKER_LABEL.format(order[k]):
                        lines[i]["unsure"] = True
        # big voices that sound very alike: maybe one person (whispering vs screaming)
        for k in big:
            if k not in order or SPEAKER_LABEL.format(order[k]) in SIMILAR:
                continue
            dist = {b: 1 - float(C[keys.index(k)] @ C[keys.index(b)]) for b in big if b != k and sizes[b] >= sizes[k]}
            b = min(dist, key=dist.get) if dist else None
            if b in order and dist[b] < SAME_HINT:
                SIMILAR[SPEAKER_LABEL.format(order[k])] = [SPEAKER_LABEL.format(order[b]), round(dist[b], 2)]
    return len(order)


SIMILAR = {}   # voice label -> [voice it may be the same person as, distance] from the last clustering
SAME_HINT = 0.45  # two big voices this close: offer "same person?" (one person whispering and
                  # screaming, music under one of them). Not merged automatically: in 78 labelled
                  # Workshop packs only 3 of 7 such pairs were really one person.


def fit_voice_count(groups, n):
    """Bring the automatic voice groups to exactly n: merge the pair of groups
    that is cheapest to join (Ward: voice distance weighted by size, so a stray
    group folds in early and two big groups only join when they sound alike),
    or split the largest one into two even halves.
    Tested: in 78 labelled Workshop packs (true count given) 25.7% of lines
    needed a fix, against 26.0% when folding the smallest group in; on a
    two-person scene with music and screaming both people were
    found instead of two groups of the same man."""
    from scipy.cluster.hierarchy import fcluster, linkage  # noqa: PLC0415

    def cent(g):
        c = g.mean(0)
        return c / (np.linalg.norm(c) + 1e-9)
    groups = dict(groups)
    while len(groups) > n:
        keys = list(groups)
        C = np.array([cent(groups[k]) for k in keys])
        sz = np.array([len(groups[k]) for k in keys], dtype=float)
        cost = (1 - C @ C.T) * (sz[:, None] * sz[None, :]) / (sz[:, None] + sz[None, :])
        np.fill_diagonal(cost, np.inf)
        i, j = np.unravel_index(int(np.argmin(cost)), cost.shape)
        groups[keys[i]] = np.vstack([groups[keys[i]], groups.pop(keys[j])])
    nxt = max(groups) + 1 if groups else 1
    while len(groups) < n:
        big = max(groups, key=lambda c: len(groups[c]))
        g = groups[big]
        if len(g) < 2:
            break
        # Ward linkage on unit vectors splits into balanced halves (like k-means)
        unit = g / (np.linalg.norm(g, axis=1, keepdims=True) + 1e-9)
        lab = fcluster(linkage(unit, "ward"), 2, "maxclust")
        groups[big], groups[nxt] = g[lab == 1], g[lab == 2]
        nxt += 1
    return groups


ABSORB_SHARE = 0.06    # a voice with less than 6% of the lines …
ABSORB_DIST = 0.6      # … that sounds this close to a main voice is that voice (tested: a booming put-on voice, 0.49)
ABSORB_TINY_SHARE = 0.03
ABSORB_DIST_TINY = 0.72


def absorb_small_voices(groups, total, tiny_limit=None):
    """Fold minor voice groups into the main voice they sound closest to."""
    def cent(g):
        c = g.mean(0)
        return c / (np.linalg.norm(c) + 1e-9)
    main = {c for c, g in groups.items() if len(g) >= max(3, ABSORB_SHARE * total)}
    if not main:
        return groups
    for c in sorted((c for c in groups if c not in main), key=lambda c: len(groups[c])):
        dist = {m: 1 - float(cent(groups[c]) @ cent(groups[m])) for m in main}
        m = min(dist, key=dist.get)
        # tiny groups (a few exclamations, lines over music) may sound a bit further off
        tiny = len(groups[c]) < ABSORB_TINY_SHARE * total or len(groups[c]) <= 2
        limit = (tiny_limit or ABSORB_DIST_TINY) if tiny else ABSORB_DIST
        if dist[m] < limit:
            groups[m] = np.vstack([groups[m], groups.pop(c)])
    return groups


def guess_speakers_auto(wav16, lines, max_k=8):
    """Fallback without the add-on: MFCC voice clustering, choosing the number of
    speakers by silhouette score. Rougher than the voice model."""
    from scipy.cluster.hierarchy import fcluster, linkage  # noqa: PLC0415
    feats = mfcc_features(wav16, lines)
    idx = [i for i, f in enumerate(feats) if f is not None and not lines[i].get("character")]
    if len(idx) < 6:
        return 0
    X = np.array([feats[i] for i in idx])
    X = (X - X.mean(0)) / (X.std(0) + 1e-6)
    Xn = X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
    D = 1 - Xn @ Xn.T
    Z = linkage(X, "average", metric="cosine")
    best, best_k = None, 2
    for k in range(2, min(max_k, len(idx) - 1) + 1):
        lab = fcluster(Z, k, "maxclust")
        sil = []
        for i in range(len(idx)):
            same = lab == lab[i]
            if same.sum() < 2:
                sil.append(0.0)
                continue
            a = D[i, same].sum() / (same.sum() - 1)
            b = min(D[i, lab == c].mean() for c in set(lab) if c != lab[i])
            sil.append((b - a) / max(a, b, 1e-9))
        score = float(np.mean(sil))
        if best is None or score > best:
            best, best_k = score, k
    lab = fcluster(Z, best_k, "maxclust")
    order = {}
    for i, l in zip(idx, lab):
        order.setdefault(l, len(order) + 1)
        lines[i]["character"] = SPEAKER_LABEL.format(order[l])
    return best_k


NOT_NAMES = {w.lower() for w in (
    "ja nein oh ah äh ähm hey hallo okay ok gut nun so na naja tja bitte danke also aber und doch nee ne hm hmm "
    "wow ach super klar genau richtig echt mann leute alter schatz liebling yes no yeah yep nope well hi hello "
    "thanks sorry please look listen wait come right sure man dude guys honey sweetie baby god gott okay "
    "there here now then what why who where when how this that oh well wow damn shush quiet stop go "
    # German words that often open a sentence with a comma ("Hier, nimm.", "Juhu, …")
    "hier da dort jetzt dann nur noch schon mal eben gerade bloß halt sicher natürlich wirklich ehrlich "
    "warte wart komm schau guck hör sieh moment augenblick sekunde stimmt verstehe okay gut schön toll prima "
    "juhu hurra yeah huch hoppla mist verdammt scheiße mensch meine himmel herrje oje ohje autsch igitt pfui "
    "nein ja jawohl nee hallo hi tschüss danke bitte entschuldigung sorry verzeihung hm ähm äh hä was wer wie "
    "wo warum wieso weshalb wann und aber oder also gut so tja naja ach oh ah na ok echt klar genau richtig "
    "falsch stopp halt los weiter achtung vorsicht hilfe ruhe leise schnell langsam vielleicht eigentlich "
    "übrigens apropos trotzdem jedenfalls immerhin wenigstens zumindest leider zum ganz alles nichts niemand "
    "aha bye cool digga tut alter krass geil voll mega okidoki servus moin ciao "
    # counting ("One, two, three, four …", "Eins, zwei …") is not calling someone
    "one two three four five six seven eight nine ten eleven twelve twenty hundred first second third "
    "eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf zwanzig hundert erstens zweitens").split()}
NAME_RE = r"[A-ZÄÖÜÀ-Þ][a-zäöüßà-ÿ'-]{1,20}"


def name_hints(lines):
    """Names people call each other ('Ich bitte dich, Alan.', 'Jake, das ist …').
    A name said in a line most likely belongs to whoever answers. Returns
    ({speaker label: [(name, score), …]}, [all names heard])."""
    heard = {}
    votes = {}
    pat_end = re.compile(rf",\s*({NAME_RE})\s*[.!?…]*$")
    pat_start = re.compile(rf"^({NAME_RE})\s*,\s")
    for i, ln in enumerate(lines):
        # ", Alan." at the end is almost always a name; "Juhu, …" at the start often isn't
        names = {}
        for m, weight in ((pat_end.search(ln["text"].strip()), 1.0), (pat_start.search(ln["text"].strip()), 0.6)):
            if m and m[1].lower() not in NOT_NAMES:
                names[m[1]] = max(names.get(m[1], 0.0), weight)
        for nm, weight in names.items():
            heard[nm] = heard.get(nm, 0) + 1
            for j, w in ((i + 1, 1.0), (i - 1, 0.5), (i + 2, 0.3)):
                if 0 <= j < len(lines) and lines[j]["character"]:
                    votes.setdefault(lines[j]["character"], {}).setdefault(nm, 0.0)
                    votes[lines[j]["character"]][nm] += w * weight
            own = ln["character"]
            if own:   # nobody calls themselves by name
                votes.setdefault(own, {}).setdefault(nm, 0.0)
                votes[own][nm] -= 1.0
    # German capitalises every noun: a word that ever follows an article or possessive
    # ('mein Hase', 'der Hase', 'the rabbit') is a thing, not a name
    nouns = set()
    det = re.compile(r"\b(?:der|die|das|den|dem|des|ein|eine|einen|einem|einer|mein|meine|meinen|dein|deine|deinen|"
                     r"sein|seine|ihr|ihre|unser|unsere|kein|keine|the|a|an|my|your|his|her|our|their|this|that)\s+"
                     rf"({NAME_RE})", re.I)
    for ln in lines:
        nouns.update(m[1] for m in det.finditer(ln["text"]) if m[1][0].isupper())
    for nm in nouns & set(heard):
        heard.pop(nm)
        for d in votes.values():
            d.pop(nm, None)
    hints = {spk: sorted(((n, round(v, 2)) for n, v in d.items() if v > 0), key=lambda x: -x[1])
             for spk, d in votes.items()}
    return {k: v for k, v in hints.items() if v}, sorted(heard, key=lambda n: -heard[n])


def auto_names(hints, min_score=1.2):
    """Confident one-to-one name picks from name_hints() (greedy, best first)."""
    pairs = sorted(((sc, spk, nm) for spk, lst in hints.items() for nm, sc in lst), reverse=True)
    used_spk, used_nm, out = set(), set(), {}
    for sc, spk, nm in pairs:
        if sc < min_score or spk in used_spk or nm in used_nm:
            continue
        out[spk] = nm
        used_spk.add(spk)
        used_nm.add(nm)
    return out


# -------------------------------------------------------------- script.tsv

TSV_HEAD = "# DubForge script. Edit freely: change text or character, delete rows, add rows.\n" \
           "# Times are m:ss.mmm (or plain seconds). Rows starting with # are ignored.\n" \
           "# Tip: replace S1, S2 … with the real names (Search & Replace), then run build.\n" \
           "nr\tstart\tend\tcharacter\tcaption\n"


def write_script(path, lines):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(TSV_HEAD)
        for i, ln in enumerate(lines, 1):
            f.write(f"{i}\t{fmt_t(ln['start'])}\t{fmt_t(ln['end'])}\t{ln.get('character', '')}\t"
                    f"{ln['text'].replace(chr(9), ' ')}\n")


def read_script(path):
    lines = []
    with open(path, encoding="utf-8-sig") as f:
        for n, raw in enumerate(f, 1):
            row = raw.rstrip("\n\r")
            if not row.strip() or row.lstrip().startswith("#") or row.startswith("nr\t"):
                continue
            cols = row.split("\t")
            if len(cols) < 5:
                cols = re.split(r"\s*;\s*|\s{2,}", row)   # tolerate CSV-ish saves from spreadsheets
            if len(cols) < 5:
                fail(f"{os.path.basename(path)} line {n}: expected 5 tab-separated columns")
            try:
                a, b = parse_t(cols[1]), parse_t(cols[2])
            except ValueError:
                fail(f"{os.path.basename(path)} line {n}: bad time '{cols[1]}' / '{cols[2]}'")
            if b <= a:
                fail(f"{os.path.basename(path)} line {n}: end is before start")
            lines.append({"start": a, "end": b, "character": cols[3].strip(),
                          "text": "\t".join(cols[4:]).strip()})
    lines.sort(key=lambda l: l["start"])
    return lines


def write_srt(path, lines):
    with open(path, "w", encoding="utf-8") as f:
        h = lambda t: f"{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{t % 60:06.3f}".replace(".", ",")  # noqa: E731
        for i, ln in enumerate(lines, 1):
            who = f"[{ln['character']}] " if ln.get("character") else ""
            f.write(f"{i}\n{h(ln['start'])} --> {h(ln['end'])}\n{who}{ln['text']}\n\n")


# ------------------------------------------------------------------ build

def plan_parts(lines, duration, split_minutes, max_lines):
    """Cut a long video into several packs, each cut placed in the longest pause
    between lines within the last quarter of the allowed part length."""
    if not lines:
        return []
    limit = split_minutes * 60.0 if split_minutes else math.inf
    parts, s, t0 = [], 0, 0.0
    while True:
        j = s
        while j < len(lines) and lines[j]["end"] - t0 <= limit and j - s < max_lines:
            j += 1
        if j >= len(lines):
            parts.append((t0, duration, lines[s:]))
            return parts
        j = max(j, s + 1)
        # the end of everything said so far (lines may overlap: people talk over each other)
        ends, m = [], 0.0
        for ln in lines[s:j + 1]:
            m = max(m, ln["end"])
            ends.append(m)
        end_before = lambda k: ends[k - 1 - s]  # noqa: E731
        if j == s + 1:
            k = j
        else:
            span = max(end_before(j) - t0, 1.0) if limit != math.inf else None
            cands = [k for k in range(s + 1, j + 1)
                     if (span is None and k - s >= (j - s) * 0.75)
                     or (span is not None and end_before(k) - t0 >= span * 0.75)] or [j]
            gap = lambda k: lines[k]["start"] - end_before(k)  # noqa: E731
            k = max(cands, key=lambda k: (gap(k), k))
            if gap(k) < 0:  # nobody pauses late in the part: take the last real pause
                k = max(range(s + 1, j + 1), key=lambda k: (gap(k) >= 0, k if gap(k) >= 0 else gap(k)))
        cut = max((end_before(k) + lines[k]["start"]) / 2, end_before(k))
        parts.append((t0, cut, lines[s:k]))
        s, t0 = k, cut


def encode_lines(tools, proj, lines, out_dir, t0, jobs):
    stellen = 3 if len(lines) >= 100 else 2
    audio = proj.p("audio.wav")

    def one(i):
        ln = lines[i]
        base = str(i + 1).zfill(stellen) + "_" + slug(ln["text"])
        run([tools.ffmpeg, "-v", "error", "-y", "-ss", f"{ln['start']:.3f}", "-t", f"{ln['end'] - ln['start']:.3f}",
             "-i", audio, "-ac", "2", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "192k",
             os.path.join(out_dir, base + ".mp3")])
        ini = (f'[data]\n\ncaption="{ini_text(ln["text"])}"\ndub_timestamps=[{ln["start"] - t0:.3f}]\n'
               f'dub_ends=[{ln["end"] - t0:.3f}]\ndub_characters=["{ini_text(ln.get("character", ""))}"]\n')
        with open(os.path.join(out_dir, base + ".ini"), "w", encoding="utf-8", newline="\n") as f:
            f.write(ini)

    with cf.ThreadPoolExecutor(jobs) as ex:
        list(ex.map(one, range(len(lines))))


def demucs_env(tools):
    env = dict(os.environ)
    env.update({"HF_HOME": tools.hf_home, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
                "HF_HUB_DISABLE_TELEMETRY": "1"})
    p = "http://127.0.0.1:9"   # same no-network guard the game uses
    env.update({"HTTP_PROXY": p, "HTTPS_PROXY": p, "ALL_PROXY": p})
    env.pop("NO_PROXY", None)
    env.pop("no_proxy", None)
    return env


def run_demucs(tools, wav, outdir):
    if not os.path.isfile(tools.python):
        raise RuntimeError("bin/python missing")
    code = "import runpy;runpy.run_module('demucs',run_name='__main__',alter_sys=True)"
    p = run([tools.python, "-c", code, "--two-stems=vocals", "-o", outdir, wav], check=False,
            env=demucs_env(tools))
    nv = os.path.join(outdir, "htdemucs", os.path.splitext(os.path.basename(wav))[0], "no_vocals.wav")
    if p.returncode != 0 or not os.path.isfile(nv):
        raise RuntimeError("Demucs failed:\n" + "\n".join((p.stderr or "").splitlines()[-8:]))
    return nv


def islands_for(lines, t0, t1, pad=0.6, join=1.5):
    out = []
    for ln in lines:
        a, b = max(ln["start"] - pad, t0), min(ln["end"] + pad, t1)
        if out and a - out[-1][1] < join:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def make_backing(tools, proj, lines, t0, t1, mode, out_path, work):
    """_backing_track.ogg for one pack.

    lines  (default) Demucs only on the stretches around lines, original sound
           elsewhere. Demucs runs at ~0.45x realtime on CPU, so for a 40 min episode
           with 5 min of lines this is ~8x less waiting than the in-game Creator.
    full   Demucs over the whole range (what the in-game Creator does).
    duck   no Demucs, lower the volume during lines (in-game fallback).
    none   original sound."""
    audio = proj.p("audio.wav")
    span = ["-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i"]
    enc = ["-ac", "2", "-ar", "44100", "-c:a", "libvorbis", "-q:a", "5", out_path]
    if mode == "none":
        run([tools.ffmpeg, "-v", "error", "-y", *span, audio, *enc])
        return mode
    if mode == "duck":
        f = ",".join(f"volume=enable='between(t,{max(l['start'] - t0 - 0.12, 0):.3f},{l['end'] - t0 + 0.12:.3f})':volume=0.12"
                     for l in lines)
        run([tools.ffmpeg, "-v", "error", "-y", *span, audio, *(["-af", f] if f else []), *enc])
        return mode
    work = own_temp_dir(work)
    try:
        if mode == "full":
            src = os.path.join(work, "full.wav")
            frames, ch, rate = read_frames(audio, t0, t1)
            write_wav(src, ch, rate, [frames])
            nv = run_demucs(tools, src, os.path.join(work, "sep"))
            run([tools.ffmpeg, "-v", "error", "-y", "-i", nv, *enc])
            return mode
        if np is None:
            raise RuntimeError("numpy missing")
        isl = islands_for(lines, t0, t1)
        off, size, ch, rate = wav_data_span(audio)
        pcm = np.memmap(audio, dtype="<i2", mode="r", offset=off, shape=(size // 2 // ch, ch))
        idx = [(int(a * rate), int(b * rate)) for a, b in isl]
        cat = os.path.join(work, "islands.wav")
        write_wav(cat, ch, rate, (np.ascontiguousarray(pcm[a:b]).tobytes() for a, b in idx))
        log(f"    Demucs on {sum(b - a for a, b in isl) / 60:.1f} min of {(t1 - t0) / 60:.1f} min …")
        nv = run_demucs(tools, cat, os.path.join(work, "sep"))
        noff, nsize, nch, nrate = wav_data_span(nv)
        sep = np.memmap(nv, dtype="<i2", mode="r", offset=noff, shape=(nsize // 2 // nch, nch))
        fade = int(rate * 0.08)
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)[:, None]
        spliced = os.path.join(work, "backing.wav")
        s0, s1 = int(t0 * rate), int(t1 * rate)

        def pieces():
            pos, cpos = s0, 0
            for a, b in idx:
                if a > pos:
                    yield np.ascontiguousarray(pcm[pos:a]).tobytes()
                n = b - a
                orig = np.asarray(pcm[a:b], dtype=np.float32)
                rep = np.asarray(sep[cpos:cpos + n], dtype=np.float32)
                if len(rep) < n:
                    rep = np.vstack([rep, orig[len(rep):]])
                f = min(fade, n // 2)
                if f:
                    up, down = ramp[:f], ramp[:f][::-1]
                    rep[:f] = orig[:f] * (1 - up) + rep[:f] * up
                    rep[n - f:] = orig[n - f:] * (1 - down) + rep[n - f:] * down
                yield np.clip(rep, -32768, 32767).astype("<i2").tobytes()
                pos, cpos = b, cpos + n
            if s1 > pos:
                yield np.ascontiguousarray(pcm[pos:s1]).tobytes()

        write_wav(spliced, ch, rate, pieces())
        del sep
        run([tools.ffmpeg, "-v", "error", "-y", "-i", spliced, *enc])
        return mode
    except Cancelled:
        raise
    except Exception as e:  # noqa: BLE001 - fall back like the game does
        log(f"    ⚠ voice removal failed ({str(e).splitlines()[0]}), lowering the volume during lines instead")
        return make_backing(tools, proj, lines, t0, t1, "duck", out_path, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def encode_video(tools, video, a, b, fps, out_path, work, height, quality, jobs, track=0):
    """dub_video.ogv. libtheora is single-threaded (~0.5x realtime at 480p), so the
    range is encoded as N pieces in parallel and joined without re-encoding."""
    work = own_temp_dir(work)
    fps = fps or 25.0
    dur = b - a
    n = max(1, min(jobs, int(dur // 20)))
    frames_total = int(round(dur * fps))
    bounds = [round(frames_total * k / n) for k in range(n + 1)]
    vf = f"scale=-2:min({height}\\,ih),fps={fps:.5f}"
    parts = []

    def piece(k):
        f0, f1 = bounds[k], bounds[k + 1]
        out = os.path.join(work, f"v{k:03d}.ogv")
        run([tools.ffmpeg, "-v", "error", "-y", "-ss", f"{a + f0 / fps:.4f}", "-i", video,
             "-frames:v", str(f1 - f0), "-an", "-sn", "-vf", vf, "-c:v", "libtheora", "-q:v", str(quality),
             "-pix_fmt", "yuv420p", out])
        return out

    try:
        with cf.ThreadPoolExecutor(n) as ex:
            parts = list(ex.map(piece, range(n)))
        lst = os.path.join(work, "list.txt")
        with open(lst, "w", encoding="utf-8") as f:
            for p in parts:
                f.write("file '" + p.replace("\\", "/").replace("'", "'\\''") + "'\n")
        run([tools.ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
             "-ss", f"{a:.3f}", "-t", f"{dur:.3f}", "-i", video,
             "-map", "0:v:0", "-map", f"1:a:{track}", "-c:v", "copy", "-c:a", "libvorbis", "-q:a", "4", "-ac", "2",
             "-shortest", out_path])
    finally:
        shutil.rmtree(work, ignore_errors=True)


def own_temp_dir(base):
    """A new, empty folder that DubForge creates itself (base, base_2, …). Only
    folders made this way are ever removed as a whole."""
    n, d = 1, base
    while os.path.exists(d):
        n += 1
        d = f"{base}_{n}"
    os.makedirs(d)
    return d


PACK_FILE_RE = re.compile(r"^(\d{2,3}_[^\/]*\.(mp3|ini)|dub_video\.ogv|_backing_track\.(ogg|mp3|wav)|_pack_info\.ini|Icon\.png)$")


def replace_pack(folder, new):
    """Swap a freshly built pack in for an older one. Only the old pack's own
    files (game pack format) are removed; anything else stays in the folder."""
    old = own_temp_dir(folder + "__dubforge_alt")
    os.rmdir(old)
    os.replace(folder, old)
    os.replace(new, folder)
    for name in os.listdir(old):
        if PACK_FILE_RE.match(name) and os.path.isfile(os.path.join(old, name)):
            os.remove(os.path.join(old, name))
    if not os.listdir(old):
        os.rmdir(old)
    else:
        log(f"  kept files that are not part of a pack in {old}")


def build(tools, proj, args):
    script = proj.p("script.tsv")
    if not os.path.isfile(script):
        fail(f"{script} not found – run 'prep' first")
    lines = [l for l in read_script(script) if l["text"]]
    if not lines:
        fail("script.tsv has no lines")
    video = proj.meta.get("video", "")
    if not os.path.isfile(video):
        fail(f"source video not found: {video}")
    r0, _r1 = proj.meta["range"]
    duration = proj.meta["duration"]
    if os.path.isfile(proj.p("audio16k.wav")):
        lines = let_ends_ring(lines, proj.p("audio16k.wav"), duration)
    lang = (args.pack_lang or LANGS.get(proj.meta.get("language", ""), "")).upper()
    if lang not in PACK_LANGS:
        fail(f"pack language unknown ('{lang}'), pass --pack-lang (one of {', '.join(sorted(PACK_LANGS))})")
    no_char = sum(1 for l in lines if not l["character"])
    if no_char:
        log(f"  note: {no_char} line(s) without a character")
    title = args.title or proj.meta.get("title") or os.path.splitext(os.path.basename(video))[0]
    parts = plan_parts(lines, duration, args.split_minutes, min(args.max_lines, MAX_LINES))
    out_root = args.out or tools.packs
    os.makedirs(out_root, exist_ok=True)
    jobs = args.jobs or max(2, CPU - 1)
    made = []
    # progress: each part gets a share by video length, split into its steps by measured speeds
    demucs_rate = {"lines": 2.2, "full": 2.2}.get(args.backing, 0.02)
    weights = []
    for t0, t1, plines in parts:
        d = t1 - t0
        isl = sum(b - a for a, b in islands_for(plines, t0, t1)) if args.backing == "lines" else d
        vid = d * 0.53 / max(1, min(jobs, int(d // 20))) + 3
        weights.append((len(plines) * 0.02 + 1, isl * demucs_rate + 1, vid))
    total_w = sum(sum(w) for w in weights)
    done_w = 0.0
    for pi, (t0, t1, plines) in enumerate(parts, 1):
        w_lines, w_back, w_vid = weights[pi - 1]
        f = lambda x: (done_w + x) / total_w  # noqa: E731
        part_lbl = f" (pack {pi} of {len(parts)})" if len(parts) > 1 else ""
        name = title if len(parts) == 1 else f"{title} ({pi}/{len(parts)})"
        folder = os.path.join(out_root, safe_dirname(title if len(parts) == 1 else f"{title} - Part {pi}"))
        if os.path.exists(folder) and not args.force:
            fail(f"pack folder exists: {folder}  (use --force to replace it)")
        tmp = own_temp_dir(folder + "__dubforge_bau")
        t_part = time.time()
        log(f"• Pack {pi}/{len(parts)} '{name}': {len(plines)} lines, {fmt_t(t1 - t0)} video")
        st = time.time()
        with Ticker(f(0), f(w_lines), w_lines, "Cutting line audio" + part_lbl):
            encode_lines(tools, proj, plines, tmp, t0, jobs)
        log(f"    line audio: {time.time() - st:.0f}s")
        st = time.time()
        with Ticker(f(w_lines), f(w_lines + w_back), w_back,
                    ("Removing voices" if args.backing in ("lines", "full") else "Making the backing track") + part_lbl):
            used = make_backing(tools, proj, plines, t0, t1, args.backing, os.path.join(tmp, "_backing_track.ogg"),
                                proj.p("work_backing"))
        log(f"    backing track ({used}): {time.time() - st:.0f}s")
        st = time.time()
        with Ticker(f(w_lines + w_back), f(w_lines + w_back + w_vid), w_vid, "Encoding video" + part_lbl):
            encode_video(tools, video, r0 + t0, r0 + t1, proj.meta.get("fps"), os.path.join(tmp, "dub_video.ogv"),
                         proj.p("work_video"), args.height, args.video_quality, jobs, proj.meta.get("audio_track", 0))
        log(f"    video ({min(jobs, max(1, int((t1 - t0) // 20)))} Theora encoders in parallel): {time.time() - st:.0f}s")
        done_w += w_lines + w_back + w_vid
        if os.path.isfile(proj.p("icon.png")):  # chosen in the app: also the Workshop preview
            shutil.copyfile(proj.p("icon.png"), os.path.join(tmp, "Icon.png"))
        else:
            run([tools.ffmpeg, "-v", "error", "-y", "-ss", f"{r0 + t0 + (t1 - t0) * 0.4:.3f}", "-i", video,
                 "-frames:v", "1", "-vf", "scale=512:-2", os.path.join(tmp, "Icon.png")])
        authors = args.author or "DubForge"
        with open(os.path.join(tmp, "_pack_info.ini"), "w", encoding="utf-8", newline="\n") as f:
            f.write(f'[data]\n\ntitle="{ini_text(name)}"\nicon="Icon.png"\nauthors=["{ini_text(authors)}"]\n'
                    f'language="{lang}"\n')
        if os.path.exists(folder):
            replace_pack(folder, tmp)
        else:
            os.replace(tmp, folder)
        made.append(folder)
        log(f"    done in {time.time() - t_part:.0f}s → {folder}")
    return made


# ------------------------------------------------------------------ prep

def prep(tools, proj, args):
    video = os.path.abspath(args.video)
    if not os.path.isfile(video):
        fail(f"video not found: {video}")
    rng = parse_range(args.range) if args.range else (0.0, None)
    video = adopt_video(proj, video, tools, rng)
    rng = (0.0, None)          # the working copy is exactly the chosen part
    import_media(tools, proj, video, rng, getattr(args, "audio_track", None), args.lang)
    if args.title:
        proj.meta["title"] = args.title
    if args.subs:
        segs = load_subs(args.subs, proj.meta["range"][0] - args.subs_offset)
        proj.meta["language"] = args.lang if args.lang not in (None, "auto") else proj.meta.get("language", "")
        log(f"• {len(segs)} subtitle cues loaded from {os.path.basename(args.subs)}")
    else:
        model, gpu = resolve_quality(getattr(args, "quality", "auto"), args.model)
        if args.lang in (None, "", "auto") and proj.meta.get("track_lang"):
            args.lang = proj.meta["track_lang"]
            log(f"• Language from the sound track: {args.lang}")
        cpu_model = models_paths().get("turbo") or model
        lang = transcribe(tools, proj, args.lang, model, args.prompt, args.whisper_jobs, args.beam, gpu, cpu_model)
        with open(proj.p("transcript.json"), encoding="utf-8") as f:
            segs = json.load(f)["segments"]
        proj.meta["language"] = lang
    report(PREP_SPANS["transcribe"][1], "Cutting into lines")
    lines = build_lines(segs, max_dur=args.max_line_seconds)
    lines = finalize_times(lines, proj.meta["duration"])
    if args.speakers != 0 and not all(l["character"] for l in lines):
        words = [w for sg in segs for w in sg.get("words", [])]
        lines = find_cast(proj, lines, max(args.speakers, 0), getattr(args, "auto_names", True), words)
    script = proj.p("script.tsv")
    if os.path.exists(script) and not args.force:
        script = proj.p("script.new.tsv")
        log("  script.tsv exists, keeping your edits – new suggestion written to script.new.tsv")
    write_script(script, lines)
    write_srt(proj.p("preview.srt"), lines)
    proj.save()
    log(f"• {len(lines)} lines → {script}")
    if len(lines) > MAX_LINES and not args.split_minutes:
        log(f"  note: more than {MAX_LINES} lines. 'build --split-minutes N' makes several packs.")
    return script


def models_paths():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import models  # noqa: PLC0415
    return models.paths()


def resolve_quality(quality, explicit_model=None):
    """'standard' (the game's model) | 'better' (large-v3-turbo) | 'best' (large-v3) |
    'auto' (best installed that is fast here) -> (model path or None, CUDA whisper-cli or None)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import models  # noqa: PLC0415
    p = models.paths()
    # the card must be there *now* and have room: a laptop in Eco mode / on battery
    # has none, and a full card spills into system memory and crawls
    card = models.gpu_status() if p.get("whisper_gpu") else None
    free = card[1] if card else 0
    gpu = p.get("whisper_gpu") if free >= 1300 else None
    if gpu is None and p.get("whisper_gpu"):
        log("• Graphics card not available, speech recognition runs on the processor")
    if explicit_model:
        return explicit_model, gpu
    if quality in (None, "", "auto"):
        if gpu and "large" in p and free >= 2700:
            quality = "best"
        else:
            quality = "better" if ("turbo" in p or "large" in p) else "standard"
    if quality == "best" and gpu and free < 2700 and "turbo" in p:
        log("• Not enough graphics memory for large-v3, using large-v3-turbo")
        quality = "better"
    if quality == "best":
        return p.get("large") or p.get("turbo"), gpu
    if quality == "better":
        return p.get("turbo") or p.get("large"), gpu
    return None, gpu


def find_cast(proj, lines, n_speakers=0, names=True, words=None):
    """Label lines by speaker ('Speaker 1' …), count speakers if n_speakers is 0,
    and name them from how they address each other where that is clear.
    Returns the lines (they may have been split where the speaker changes)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import models  # noqa: PLC0415
    p = models.paths()
    lo, hi = PREP_SPANS["speakers"]
    wav16 = proj.p("audio16k.wav")
    method = None
    if "embedding" in p and np is not None:
        try:
            log(f"• Telling voices apart ({'automatic count' if not n_speakers else n_speakers}) …")
            if "segmentation" in p:
                # speaker changes inside a line (fast back-and-forth): cut there first
                mid = lo + (hi - lo) * 0.6
                turns = diarize(wav16, p["segmentation"], p["embedding"], p["deps"], 0, 0.7, lo, mid)
                lines, trimmed, dropped = fit_to_speech(lines, turns)
                if trimmed or dropped:
                    log(f"  over music: {trimmed} lines fitted to the speech, {dropped} without speech removed")
                before = len(lines)
                lines = split_at_changes(lines, turns, words)
                if len(lines) > before:
                    log(f"  {len(lines) - before} lines split where the speaker changes")
                lo = mid
            found = cluster_speakers(lines, embed_lines(wav16, lines, p["embedding"], p["deps"], lo, hi), n_speakers)
            method = "voice model"
        except Cancelled:
            raise
        except Exception as e:  # noqa: BLE001
            log(f"  voice model failed ({str(e).splitlines()[0]}), using voice matching")
    if method is None and np is not None:
        report(lo, "Telling voices apart")
        if n_speakers:
            guess_speakers(wav16, lines, n_speakers)
            found = n_speakers
        else:
            found = guess_speakers_auto(wav16, lines)
        method = "voice matching"
    if method is None:
        return lines
    unsure = [round(l["start"], 3) for l in lines if l.pop("unsure", False)]
    hints, heard = name_hints(lines)
    picked = auto_names(hints) if names else {}
    for ln in lines:
        if ln["character"] in picked:
            ln["character"] = picked[ln["character"]]
    similar = {picked.get(k, k): [picked.get(v[0], v[0]), v[1]] for k, v in SIMILAR.items()}
    proj.meta["cast"] = {"method": method, "speakers": found, "hints": hints, "heard": heard, "named": picked,
                         "similar": similar}
    proj.meta["unsure"] = unsure
    log(f"• {found} speakers found ({method})" + (f", named from the dialogue: {', '.join(picked.values())}" if picked else "")
        + (f", {len(unsure)} lines to check" if unsure else ""))
    report(hi, "Telling voices apart")
    return lines


# ------------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(prog="dubforge", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--game", help="Dub Together install folder (auto-detected)")
        p.add_argument("--force", action="store_true", help="overwrite script.tsv / existing pack folders")
        p.add_argument("--title", help="pack title (default: video file name)")

    def prep_opts(p):
        p.add_argument("video")
        p.add_argument("--project", help="project folder (default: <video>.dubforge next to the video)")
        p.add_argument("--range", help="only use part of the video, e.g. 2:30-14:05")
        p.add_argument("--lang", default="auto", help="spoken language as Whisper code (de, en, …); default: detect")
        p.add_argument("--subs", help="use an .srt/.vtt subtitle file instead of speech recognition")
        p.add_argument("--audio-track", type=int, help="sound track number, starting at 0 (default: the one in "
                       "--lang, else the file's default track)")
        p.add_argument("--subs-offset", type=float, default=0.0, help="shift subtitle times by N seconds")
        p.add_argument("--model", help="other whisper.cpp ggml model (e.g. ggml-large-v3-turbo-q5_0.bin)")
        p.add_argument("--prompt", help="names / words to help spelling, e.g. 'Charlie, Alan, Jake'")
        p.add_argument("--beam", type=int, default=5, help="Whisper beam size (5, same as the game)")
        p.add_argument("--fast", action="store_const", dest="beam", const=1,
                       help="greedy decoding: ~1.6x faster, line starts wobble by ~0.5 s")
        p.add_argument("--whisper-jobs", type=int, help="parallel Whisper runs (default: cores/6)")
        p.add_argument("--speakers", type=int, default=-1,
                       help="speakers: -1 = detect how many (default), 0 = don't label, N = exactly N")
        p.add_argument("--quality", choices=["auto", "standard", "better", "best"], default="auto",
                       help="speech model: standard = the game's, better = large-v3-turbo, best = large-v3 (add-ons)")
        p.add_argument("--no-names", dest="auto_names", action="store_false",
                       help="don't name speakers from the dialogue")
        p.add_argument("--max-line-seconds", type=float, default=6.0, help="split lines longer than this")

    def build_opts(p):
        p.add_argument("--author", help="author shown in the game")
        p.add_argument("--pack-lang", help="pack language code (GER, ENG, …); default from transcript")
        p.add_argument("--backing", choices=["lines", "full", "duck", "none"], default="lines",
                       help="voice removal: lines (fast, default), full (like the game), duck, none")
        p.add_argument("--split-minutes", type=float, default=0,
                       help="make one pack per N minutes of video (recommended for long videos: 8-15)")
        p.add_argument("--max-lines", type=int, default=MAX_LINES, help="max lines per pack (game limit 500)")
        p.add_argument("--height", type=int, default=480, help="video height (game exports 480)")
        p.add_argument("--video-quality", type=int, default=7, help="Theora quality 0-10 (game: 7)")
        p.add_argument("--jobs", type=int, help="parallel encoders (default: cores-1)")
        p.add_argument("--out", help="output folder (default: <game>/packs)")

    p = sub.add_parser("prep", help="transcribe a video and write an editable script.tsv")
    prep_opts(p)
    common(p)
    p = sub.add_parser("build", help="build pack(s) from a project's script.tsv")
    p.add_argument("project", help="project folder (or the video, if the project sits next to it)")
    build_opts(p)
    common(p)
    p = sub.add_parser("auto", help="prep + build in one go")
    prep_opts(p)
    build_opts(p)
    common(p)
    args = ap.parse_args(argv)

    tools = Tools(args.game)
    t = time.time()
    if args.cmd in ("prep", "auto"):
        proj = Project(args.project or default_project_dir(
            args.video, args.title, parse_range(args.range) if args.range else None))
        script = prep(tools, proj, args)
        if args.cmd == "auto":
            if os.path.basename(script) != "script.tsv":
                fail("script.tsv already existed – edit/merge it, then run 'build'")
            build(tools, proj, args)
    else:
        root = args.project
        if os.path.isfile(root):
            root = default_project_dir(root)
        proj = Project(root)
        if not proj.meta:
            fail(f"no DubForge project in {root}")
        build(tools, proj, args)
    log(f"Finished in {fmt_t(time.time() - t)}.")


if __name__ == "__main__":
    try:
        main()
    except DubForgeError as e:
        print("FEHLER / ERROR: " + str(e), file=sys.stderr, flush=True)
        sys.exit(1)
    except KeyboardInterrupt:
        cancel_all()
        sys.exit(130)
