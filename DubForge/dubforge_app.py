#!/usr/bin/env python3
"""DubForge desktop app: a local web UI around dubforge.py.

Starts a small HTTP server on 127.0.0.1 (random port, random access token) and
opens the UI in an Edge app window. Only one instance runs: starting it again
just opens another window onto the running one. The server quits on its own a
while after the last window is closed and no job is running.
"""
import argparse
import base64
import hashlib
import http.server
import json
import mimetypes
import os
import re
import secrets
import shutil
import socketserver
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor as ThreadPool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dubforge as df  # noqa: E402
import models  # noqa: E402

UI_DIR = os.path.join(HERE, "ui")
DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "DubForge")
os.makedirs(DATA_DIR, exist_ok=True)
STATE_FILE = os.path.join(DATA_DIR, "app.json")
SERVER_FILE = os.path.join(DATA_DIR, "server.json")
DEFAULT_PORT = 47801   # fixed, so the window keeps its preferences between starts
LOG_FILE = os.path.join(DATA_DIR, "app.log")
BROWSER_OK = {".mp4", ".m4v", ".webm", ".mov"}
IDLE_QUIT_S = 60


def applog(msg):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


# ------------------------------------------------------------ persistent state

class Store:
    """Recent projects and settings in %LOCALAPPDATA%\\DubForge\\app.json."""

    def __init__(self):
        self.lock = threading.Lock()
        self.data = {"projects": {}, "settings": {"author": "", "split_minutes": 12, "backing": "lines",
                                                  "speakers": 4, "quality": "standard", "ui_lang": "",
                                                  "projects_dir": ""}}
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                d = json.load(f)
            self.data["projects"].update(d.get("projects", {}))
            self.data["settings"].update(d.get("settings", {}))
        except (OSError, ValueError):
            pass

    def save(self):
        with self.lock:
            tmp = STATE_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, STATE_FILE)

    @staticmethod
    def pid(path):
        return hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode()).hexdigest()[:12]

    def add_project(self, path):
        pid = self.pid(path)
        self.data["projects"][pid] = {"path": os.path.abspath(path), "opened": time.time()}
        self.save()
        return pid

    def project_path(self, pid):
        p = self.data["projects"].get(pid)
        if not p:
            raise df.DubForgeError("unknown project")
        return p["path"]


# --------------------------------------------------------------------- jobs

class Job:
    def __init__(self, kind, title):
        self.id = secrets.token_hex(4)
        self.kind, self.title = kind, title
        self.state = "running"
        self.progress, self.label = 0.0, "Starting …"
        self.log = []
        self.result, self.error = None, None
        self.started, self.ended = time.time(), None

    def view(self):
        return {"id": self.id, "kind": self.kind, "title": self.title, "state": self.state,
                "progress": round(self.progress, 4), "label": self.label, "log": self.log[-40:],
                "result": self.result, "error": self.error,
                "elapsed": round((self.ended or time.time()) - self.started, 1)}


class Jobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.current = None

    def busy(self):
        return self.current is not None and self.current.state == "running"

    def start(self, kind, title, fn):
        with self.lock:
            if self.busy():
                raise df.DubForgeError("Another job is still running. Wait for it or cancel it first.")
            job = Job(kind, title)
            self.current = job
        df.CANCEL.clear()

        def on_log(msg):
            job.log.append(msg.strip())
            applog(f"[{kind}] {msg.strip()}")

        def on_progress(frac, label):
            # never move backwards: estimators and real milestones mix
            job.progress = max(job.progress, frac)
            if label:
                job.label = label

        def work():
            df.LOG, df.PROGRESS = on_log, on_progress
            try:
                job.result = fn()
                job.progress, job.state = 1.0, "done"
                job.label = "Done"
            except df.Cancelled:
                job.state, job.label = "cancelled", "Cancelled"
            except df.DubForgeError as e:
                job.state, job.error = "error", str(e)
            except Exception as e:  # noqa: BLE001
                job.state, job.error = "error", str(e).strip() or e.__class__.__name__
                applog(traceback.format_exc())
            finally:
                job.ended = time.time()
                df.LOG = df.PROGRESS = None
        threading.Thread(target=work, daemon=True).start()
        return job


# ------------------------------------------------------------------ helpers

def ps(script, timeout=600):
    """Run a PowerShell snippet (for native dialogs / shell actions), return stdout."""
    p = subprocess.run(["powershell.exe", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-Command", script],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       creationflags=df.NO_WINDOW)
    return p.stdout.strip()


def ps_quote(s):
    return "'" + s.replace("'", "''") + "'"


def app_window():
    """HWND of the DubForge app window (Edge/Chrome window titled 'DubForge'), or 0."""
    if os.name != "nt":
        return 0
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if buf.value == "DubForge" and cls.value.startswith("Chrome_WidgetWin"):
            found.append(hwnd)
            return False
        return True
    user32.EnumWindows(cb, 0)
    return found[0] if found else 0


def pick_file(title, filt, initial=""):
    """Native Open dialog, owned by the DubForge window so it always opens in
    front of it (a dialog from a background process otherwise lands behind)."""
    init = f"$d.InitialDirectory = {ps_quote(initial)};" if initial and os.path.isdir(initial) else ""
    owner = app_window()
    out = ps("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Add-Type -AssemblyName System.Windows.Forms;"
             "$d = New-Object System.Windows.Forms.OpenFileDialog;"
             f"$d.Title = {ps_quote(title)}; $d.Filter = {ps_quote(filt)}; {init}"
             f"$h = [IntPtr]{owner};"
             "if ($h -ne [IntPtr]::Zero) { $o = New-Object System.Windows.Forms.NativeWindow; $o.AssignHandle($h) }"
             "else { $o = New-Object System.Windows.Forms.Form; $o.TopMost = $true; $o.ShowInTaskbar = $false;"
             "  $o.StartPosition = 'Manual'; $o.Location = New-Object Drawing.Point(-32000, -32000); $o.Show(); $o.Activate() }"
             "$r = $d.ShowDialog($o);"
             "if ($o -is [System.Windows.Forms.NativeWindow]) { $o.ReleaseHandle() }"
             "if ($r -eq 'OK') { $d.FileName }")
    return out or None


# ------------------------------------------------------------- safe deleting
#
# DubForge never deletes a folder as a whole and never deletes anything it did
# not create itself. Every file is checked against an exact list of DubForge's
# own file names; everything else (source videos, subtitles, anything the user
# put there) is left alone, and a folder is only removed once it is empty.
# Media files are refused outright unless they are DubForge's own outputs.

PROJECT_FILES = {"project.json", "project.json.tmp", "script.tsv", "script.tsv.tmp", "script.new.tsv",
                 "script.old.tsv", "preview.srt", "audio.wav", "audio16k.wav", "audio16k.wav.langprobe.wav",
                 "transcript.json", "peaks.json", "thumb.jpg", "preview.mp4", "preview.part.mp4",
                 "icon.png", "icon.tmp.png", "icon_auto.png"}
PROJECT_SUBDIRS = {"whisper": re.compile(r"chunk_\d{3}_[0-9a-f]{10}\.(json|wav)$"),
                   "work_backing": re.compile(r"(full|islands|backing)\.wav$|sep$"),
                   "work_video": re.compile(r"(v\d{3}\.ogv|list\.txt)$")}
PACK_FILE = re.compile(r"^(\d{2,3}_[^\\/]*\.(mp3|ini)|dub_video\.ogv|_backing_track\.(ogg|mp3|wav)|_pack_info\.ini|Icon\.png)$")
MEDIA_EXT = {".mkv", ".mp4", ".m4v", ".mov", ".avi", ".webm", ".wmv", ".flv", ".ts", ".mpg", ".mpeg", ".ogv",
             ".srt", ".vtt", ".ass", ".mp3", ".ogg", ".wav", ".flac", ".m4a", ".aac"}


def same_or_inside(path, folder):
    path, folder = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(folder))
    return path == folder or path.startswith(folder.rstrip("\\/") + os.sep)


def pick_folder(title, initial=""):
    """Native folder picker, owned by the DubForge window (see pick_file)."""
    init = f"$d.SelectedPath = {ps_quote(initial)};" if initial and os.path.isdir(initial) else ""
    owner = app_window()
    out = ps("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Add-Type -AssemblyName System.Windows.Forms;"
             "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
             f"$d.Description = {ps_quote(title)}; $d.ShowNewFolderButton = $true; {init}"
             f"$h = [IntPtr]{owner};"
             "if ($h -ne [IntPtr]::Zero) { $o = New-Object System.Windows.Forms.NativeWindow; $o.AssignHandle($h) }"
             "else { $o = New-Object System.Windows.Forms.Form; $o.TopMost = $true; $o.ShowInTaskbar = $false;"
             "  $o.StartPosition = 'Manual'; $o.Location = New-Object Drawing.Point(-32000, -32000); $o.Show(); $o.Activate() }"
             "$r = $d.ShowDialog($o);"
             "if ($o -is [System.Windows.Forms.NativeWindow]) { $o.ReleaseHandle() }"
             "if ($r -eq 'OK') { $d.SelectedPath }")
    return out or None


DEFAULT_PROJECTS_DIR = df.PROJECTS_DIR


def apply_projects_dir(settings):
    """Where new projects go: the folder chosen in Settings, else the default.
    Existing projects keep their own place (the list stores each one's path)."""
    if not os.environ.get("DUBFORGE_PROJECTS_DIR"):
        df.PROJECTS_DIR = settings.get("projects_dir") or DEFAULT_PROJECTS_DIR


def check_projects_dir(path):
    """A folder new projects may go to: local (deleting needs the Recycle Bin)
    and writable."""
    path = os.path.abspath(path)
    if is_network(path):
        raise df.DubForgeError("Network drives can't hold projects: Windows has no Recycle Bin there.")
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".dubforge_write_test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
    except OSError:
        raise df.DubForgeError("DubForge can't write to this folder.") from None
    return path


def is_network(path):
    """True for UNC paths and mapped network drives: those have no Recycle Bin,
    Windows would delete permanently there."""
    p = os.path.abspath(path)
    if p.startswith("\\\\"):
        return True
    if os.name == "nt" and len(p) > 1 and p[1] == ":":
        import ctypes
        return ctypes.windll.kernel32.GetDriveTypeW(p[:3]) == 4   # DRIVE_REMOTE
    return False


def to_recycle_bin(path):
    """Move one file or one empty folder to the Recycle Bin. Refuses on network
    locations (no Recycle Bin there) instead of deleting permanently."""
    if is_network(path):
        raise df.DubForgeError("network location: no Recycle Bin")
    kind = "DeleteDirectory" if os.path.isdir(path) else "DeleteFile"
    ps("Add-Type -AssemblyName Microsoft.VisualBasic;"
       f"[Microsoft.VisualBasic.FileIO.FileSystem]::{kind}({ps_quote(path)},'OnlyErrorDialogs','SendToRecycleBin')")
    return not os.path.exists(path)


def project_own_files(root, protected):
    """DubForge's own files in a project folder, by exact name. `protected`
    (the source video and its folder) can never be part of the result."""
    out = []
    for name in os.listdir(root):
        full = os.path.join(root, name)
        if os.path.isfile(full) and (name in PROJECT_FILES or re.fullmatch(r"video\.part\.[a-z0-9]{2,5}", name)):
            out.append(full)
        elif os.path.isdir(full) and name in PROJECT_SUBDIRS:
            for sub in os.listdir(full):
                if PROJECT_SUBDIRS[name].fullmatch(sub) and os.path.isfile(os.path.join(full, sub)):
                    out.append(os.path.join(full, sub))
    video = protected[0] if protected else ""
    video_dir = protected[1] if len(protected) > 1 else ""
    for p in out:
        # never the video itself, never anything that contains it, never the video's own folder
        if video and (same_or_inside(p, video) or same_or_inside(video, p)):
            raise df.DubForgeError("refusing: the source video would be affected")
        if video_dir and same_or_inside(video_dir, p):
            raise df.DubForgeError("refusing: the video's folder would be affected")
    return out


def delete_project_files(root, source_video, own_copy=""):
    """Remove a project's own files. Local drive: to the Recycle Bin. Network
    drive: nothing is deleted at all. The source video is never touched;
    `own_copy` is DubForge's copy of it inside the project (video.<ext>)."""
    if not os.path.isfile(os.path.join(root, "project.json")):
        raise df.DubForgeError("Not a DubForge project folder.")
    protected = [source_video, os.path.dirname(source_video)] if source_video else []
    if source_video and same_or_inside(source_video, root):
        raise df.DubForgeError("This project can't be deleted.")
    if is_network(root):
        raise df.DubForgeError("Projects on network drives can't be deleted. It was removed from the list.")
    files = project_own_files(root, protected)
    copy_ok = (own_copy and os.path.dirname(os.path.abspath(own_copy)) == os.path.abspath(root)
               and re.fullmatch(r"video\.[a-z0-9]{2,5}", os.path.basename(own_copy)) and os.path.isfile(own_copy)
               and not (source_video and same_or_inside(own_copy, source_video)))
    if copy_ok:
        files.append(own_copy)
    for f in files:
        if os.path.splitext(f)[1].lower() in MEDIA_EXT and os.path.basename(f) not in PROJECT_FILES \
                and not (copy_ok and f == own_copy) \
                and not any(os.path.basename(os.path.dirname(f)) == d for d in PROJECT_SUBDIRS):
            raise df.DubForgeError(f"refusing to delete media file {f}")
        to_recycle_bin(f)
    # folders only go once they are empty, so anything foreign keeps them alive
    for d in [os.path.join(root, s) for s in PROJECT_SUBDIRS] + [root]:
        if os.path.isdir(d) and not os.listdir(d):
            os.rmdir(d)
    left = os.listdir(root) if os.path.isdir(root) else []
    return {"deleted": len(files), "kept": left}


def delete_pack_files(folder):
    """Remove one pack (game pack format files only) to the Recycle Bin."""
    if is_network(folder):
        raise df.DubForgeError("Packs on network drives can't be deleted.")
    files = [os.path.join(folder, n) for n in os.listdir(folder)
             if os.path.isfile(os.path.join(folder, n)) and PACK_FILE.match(n)]
    for f in files:
        to_recycle_bin(f)
    if not os.listdir(folder):
        os.rmdir(folder)
    return {"deleted": len(files), "kept": os.listdir(folder) if os.path.isdir(folder) else []}


def open_in_explorer(path, select=False):
    args = ["explorer.exe", "/select," + path] if select else ["explorer.exe", path]
    subprocess.Popen(args, creationflags=df.NO_WINDOW)


def steam_appid(game_dir):
    steamapps = os.path.dirname(os.path.dirname(game_dir))
    try:
        for f in os.listdir(steamapps):
            if f.startswith("appmanifest_") and f.endswith(".acf"):
                with open(os.path.join(steamapps, f), encoding="utf-8", errors="replace") as fh:
                    txt = fh.read()
                if re.search(r'"installdir"\s+"Dub Together"', txt):
                    return re.search(r'"appid"\s+"(\d+)"', txt)[1]
    except (OSError, TypeError):
        pass
    return None


def read_ini_value(text, key):
    m = re.search(rf'^{key}\s*=\s*(.+)$', text, re.M)
    if not m:
        return ""
    v = m[1].strip()
    if v.startswith("["):
        v = v.strip("[]").split(",")[0].strip()
    return v.strip('"')


# ---------------------------------------------------------------- the server

class App:
    def __init__(self, game=None):
        self.tools = df.Tools(game)
        if os.environ.get("DUBFORGE_PACKS_DIR"):   # advanced: build somewhere else than <game>\packs
            self.tools.packs = os.environ["DUBFORGE_PACKS_DIR"]
        self.store = Store()
        apply_projects_dir(self.store.data["settings"])
        self.jobs = Jobs()
        self.token = secrets.token_urlsafe(18)
        self.last_ping = time.time()
        self.appid = steam_appid(self.tools.game)
        self.dl = models.Downloader()
        self.picked = set()
        self.strips = {}
        self.gpu = models.has_nvidia()

    # ---- projects
    def project(self, pid):
        proj = df.Project(self.store.project_path(pid))
        if not proj.meta:
            raise df.DubForgeError("This project folder is gone or broken.")
        return proj

    def project_summary(self, pid, entry):
        path = entry["path"]
        meta_path = os.path.join(path, "project.json")
        out = {"id": pid, "path": path, "opened": entry.get("opened", 0), "exists": os.path.isfile(meta_path)}
        if not out["exists"]:
            return out
        try:
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            out["exists"] = False
            return out
        lines, chars = 0, set()
        tsv = os.path.join(path, "script.tsv")
        if os.path.isfile(tsv):
            try:
                ls = df.read_script(tsv)
                lines, chars = len(ls), {l["character"] for l in ls if l["character"]}
            except df.DubForgeError:
                pass
        out.update({"title": meta.get("title") or os.path.splitext(os.path.basename(meta.get("video", "")))[0],
                    "video": meta.get("video", ""), "duration": meta.get("duration", 0),
                    "language": meta.get("language", ""), "lines": lines, "characters": len(chars),
                    "ready": os.path.isfile(tsv), "thumb": os.path.isfile(os.path.join(path, "thumb.jpg")),
                    "built": meta.get("built", [])})
        return out

    def project_detail(self, pid):
        proj = self.project(pid)
        tsv = proj.p("script.tsv")
        lines = df.read_script(tsv) if os.path.isfile(tsv) else []
        video = proj.meta.get("video", "")
        ext = os.path.splitext(video)[1].lower()
        has_proxy = os.path.isfile(proj.p("preview.mp4"))
        tracks = 1
        if os.path.isfile(video):
            try:
                tracks = len(self.tools.probe(video).get("tracks") or []) or 1
            except Exception:  # noqa: BLE001
                pass
        return {"id": pid, "audio_tracks": tracks, "path": proj.root, "meta": proj.meta, "lines": lines,
                "has_new_suggestion": os.path.isfile(proj.p("script.new.tsv")),
                "video_exists": os.path.isfile(video), "video_direct": ext in BROWSER_OK,
                "has_proxy": has_proxy, "has_icon": os.path.isfile(proj.p("icon.png")), "pack_lang": df.LANGS.get(proj.meta.get("language", ""), "")}

    def peaks(self, pid):
        proj = self.project(pid)
        cache = proj.p("peaks.json")
        if os.path.isfile(cache) and os.path.getmtime(cache) >= os.path.getmtime(proj.p("audio16k.wav")):
            with open(cache, encoding="utf-8") as f:
                return json.load(f)
        en, hop = df.frame_energy(proj.p("audio16k.wav"), hop=0.05)
        np = df.np
        top = float(np.percentile(en, 99.5)) or 1.0
        vals = np.clip(np.sqrt(en / top), 0, 1) * 255
        data = {"rate": 1 / hop, "b64": base64.b64encode(vals.astype("uint8").tobytes()).decode()}
        with open(cache, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return data

    def save_lines(self, pid, lines, unsure=None, colors=None):
        proj = self.project(pid)
        if unsure is not None:
            proj.meta["unsure"] = [round(float(t), 3) for t in unsure]
        if colors is not None:   # speaker -> "#rrggbb"
            proj.meta["colors"] = {str(n): c for n, c in colors.items() if re.fullmatch(r"#[0-9a-f]{6}", str(c))}
        if unsure is not None or colors is not None:
            proj.save()
        clean = []
        for l in lines:
            a, b = float(l["start"]), float(l["end"])
            if b - a < 0.05:
                continue
            clean.append({"start": round(a, 3), "end": round(b, 3), "character": str(l.get("character", "")).strip(),
                          "text": " ".join(str(l.get("text", "")).split())})
        clean.sort(key=lambda l: l["start"])
        tmp = proj.p("script.tsv.tmp")
        df.write_script(tmp, clean)
        os.replace(tmp, proj.p("script.tsv"))
        df.write_srt(proj.p("preview.srt"), clean)
        return len(clean)

    # ---- packs folder
    def packs(self):
        root = self.tools.packs
        out = []
        if not os.path.isdir(root):
            return out
        for name in sorted(os.listdir(root), key=str.lower):
            d = os.path.join(root, name)
            info = os.path.join(d, "_pack_info.ini")
            if not os.path.isfile(info) or name.endswith("__dubforge_bau"):
                continue
            try:
                txt = open(info, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            files = os.listdir(d)
            size = sum(os.path.getsize(os.path.join(d, f)) for f in files if os.path.isfile(os.path.join(d, f)))
            icon = read_ini_value(txt, "icon")
            icon_f = os.path.join(d, os.path.basename(icon)) if icon else ""
            icon_v = 0
            if icon_f and os.path.isfile(icon_f):
                st = os.stat(icon_f)
                icon_v = int(st.st_mtime * 1000) ^ st.st_size  # changes when the picture is replaced
            out.append({"name": name, "icon_v": icon_v, "title": read_ini_value(txt, "title") or name,
                        "language": read_ini_value(txt, "language"), "authors": read_ini_value(txt, "authors"),
                        "lines": sum(1 for f in files if f.endswith(".ini") and not f.startswith("_")),
                        "size": size, "modified": os.path.getmtime(info),
                        "icon": bool(icon and os.path.isfile(os.path.join(d, icon)))})
        return out

    # ---- pack icon (the game also uploads it as the Workshop preview)
    def _to_icon(self, args, out):
        """ffmpeg input args -> 512 px wide PNG at out, written atomically."""
        tmp = out[:-4] + ".tmp.png"
        df.run([self.tools.ffmpeg, "-v", "error", "-y", *args, "-frames:v", "1", "-vf", "scale=512:-2", tmp])
        os.replace(tmp, out)

    def project_icon(self, pid):
        proj = self.project(pid)
        if os.path.isfile(proj.p("icon.png")):
            return proj.p("icon.png")
        auto = proj.p("icon_auto.png")
        if not os.path.isfile(auto):  # what the build picks when nothing was chosen
            r0, r1 = proj.meta["range"]
            self._to_icon(["-ss", f"{r0 + (r1 - r0) * 0.4:.3f}", "-i", proj.meta["video"]], auto)
        return auto

    def set_project_icon(self, b):
        proj = self.project(b["id"])
        out = proj.p("icon.png")
        if b.get("reset"):
            if os.path.isfile(out):
                os.remove(out)
        elif b.get("at") is not None:
            r0, r1 = proj.meta["range"]
            t = min(max(float(b["at"]), 0.0), max(r1 - r0 - 0.05, 0.0))
            self._to_icon(["-ss", f"{r0 + t:.3f}", "-i", proj.meta["video"]], out)
        else:
            f = pick_file("Pick an image for the pack", "Images|*.png;*.jpg;*.jpeg;*.webp;*.bmp|All files|*.*")
            if not f:
                return {"ok": False}
            self._to_icon(["-i", f], out)
        return {"ok": True, "custom": os.path.isfile(out)}

    def set_pack_icon(self, name):
        d = self.pack_dir(name)
        f = pick_file("Pick an image for the pack", "Images|*.png;*.jpg;*.jpeg;*.webp;*.bmp|All files|*.*")
        if not f:
            return {"ok": False}
        self._to_icon(["-i", f], os.path.join(d, "Icon.png"))
        info = os.path.join(d, "_pack_info.ini")
        txt = open(info, encoding="utf-8", errors="replace").read()
        if read_ini_value(txt, "icon") != "Icon.png":
            txt = re.sub(r'^icon\s*=.*$', 'icon="Icon.png"', txt, flags=re.M) if re.search(r'^icon\s*=', txt, re.M) \
                else txt.rstrip("\n") + '\nicon="Icon.png"\n'
            open(info, "w", encoding="utf-8", newline="\n").write(txt)
        return {"ok": True}

    def pack_dir(self, name):
        root = os.path.abspath(self.tools.packs)
        d = os.path.abspath(os.path.join(root, name))
        if os.path.dirname(d) != root or not os.path.isfile(os.path.join(d, "_pack_info.ini")):
            raise df.DubForgeError("not a pack folder")
        return d

    # ---- jobs
    def start_prep(self, body):
        video = body.get("video", "")
        if not os.path.isfile(video):
            raise df.DubForgeError("Video not found.")
        rng = ""
        if body.get("from") or body.get("to"):
            rng = f"{body.get('from') or ''}-{body.get('to') or ''}"
        root = df.default_project_dir(video, (body.get("title") or "").strip() or None,
                                      df.parse_range(rng) if rng else None)
        pid = self.store.add_project(root)
        args = argparse.Namespace(
            video=video, range=rng or None, lang=body.get("lang") or "auto", subs=body.get("subs") or None,
            subs_offset=0.0, model=None, prompt=body.get("prompt") or None, beam=1 if body.get("fast") else 5,
            whisper_jobs=None, max_line_seconds=6.0, quality=body.get("quality") or "auto", auto_names=True,
            audio_track=None if body.get("track") in (None, "") else int(body["track"]),
            speakers=-1 if body.get("speakers") in (None, "", "auto") else int(body["speakers"]),
            title=body.get("title") or None, force=bool(body.get("force")), split_minutes=0)

        def work():
            proj = df.Project(root)
            script = df.prep(self.tools, proj, args)
            if os.path.basename(script) != "script.tsv":
                df.log("Kept your edited script; the new suggestion is in script.new.tsv")
            self.make_thumb(proj)
            return {"project": pid}
        return self.jobs.start("prep", body.get("title") or os.path.basename(video), work)

    def make_thumb(self, proj):
        try:
            v, (r0, r1) = proj.meta["video"], proj.meta["range"]
            df.run([self.tools.ffmpeg, "-v", "error", "-y", "-ss", f"{r0 + (r1 - r0) * 0.3:.2f}", "-i", v,
                    "-frames:v", "1", "-vf", "scale=360:-2", proj.p("thumb.jpg")])
        except Exception:  # noqa: BLE001 - a missing thumbnail is fine
            pass

    # ---- preview of a picked source video (before any project exists)
    def picked_path(self, path):
        if os.path.normcase(os.path.abspath(path)) not in self.picked:
            raise df.DubForgeError("not a picked video")
        return path

    def strip(self, path, n):
        """Thumbnails across the whole video, made in the background; the UI
        loads them one by one as they appear."""
        info = self.tools.probe(path)
        dur = info["duration"]
        key = hashlib.sha1(f"{os.path.abspath(path)}|{os.path.getmtime(path)}|{n}".encode()).hexdigest()[:16]
        folder = os.path.join(DATA_DIR, "cache", "strip_" + key)
        times = [round(dur * (i + 0.5) / n, 2) for i in range(n)]
        if key not in self.strips:
            self.strips[key] = folder
            os.makedirs(folder, exist_ok=True)

            def make(i):
                out = os.path.join(folder, f"{i:03d}.jpg")
                if os.path.isfile(out):
                    return
                subprocess.run([self.tools.ffmpeg, "-v", "error", "-y", "-ss", f"{times[i]:.2f}", "-i", path,
                                "-frames:v", "1", "-vf", "scale=-2:108", "-q:v", "6", out + ".tmp.jpg"],
                               creationflags=df.NO_WINDOW, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if os.path.isfile(out + ".tmp.jpg"):
                    os.replace(out + ".tmp.jpg", out)

            def work():
                # coarse to fine (every 8th, then every 4th, …), so a rough strip shows up first
                order = sorted(range(n), key=lambda i: next(k for k in (8, 4, 2, 1) if i % k == 0) * -1)
                with ThreadPool(min(8, df.CPU)) as ex:
                    list(ex.map(make, order))
            threading.Thread(target=work, daemon=True).start()
        return {"key": key, "times": times, "duration": dur}

    def start_proxy(self, pid):
        proj = self.project(pid)

        def work():
            v = proj.meta["video"]
            dur = self.tools.probe(v)["duration"]
            tmp = proj.p("preview.part.mp4")
            cpu = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "27"]
            gpu = ["-c:v", "h264_nvenc", "-preset", "p2", "-cq", "28"] if models.gpu_status() else None

            def make(enc):
                df.run_ffmpeg_progress([self.tools.ffmpeg, "-v", "error", "-y", "-i", v, "-map", "0:v:0",
                                        "-map", f"0:a:{proj.meta.get('audio_track', 0)}?",
                                        "-vf", "scale=-2:min(480\\,ih)", *enc, "-pix_fmt", "yuv420p",
                                        "-g", "50", "-c:a", "aac", "-b:a", "128k", "-ac", "2", "-movflags", "+faststart", tmp],
                                       dur, 0.0, 1.0, "Making a preview copy of the video")
            try:
                make(gpu or cpu)
            except RuntimeError:
                if not gpu:
                    raise
                make(cpu)  # the graphics card's encoder failed: the processor does it
            os.replace(tmp, proj.p("preview.mp4"))
            return {"project": pid}
        return self.jobs.start("proxy", "Preview video", work)

    def build_targets(self, pid, body):
        proj = self.project(pid)
        lines = [l for l in df.read_script(proj.p("script.tsv")) if l["text"]]
        title = body.get("title") or proj.meta.get("title") or os.path.splitext(os.path.basename(proj.meta["video"]))[0]
        parts = df.plan_parts(lines, proj.meta["duration"], float(body.get("split_minutes") or 0),
                              df.MAX_LINES)
        names = [df.safe_dirname(title if len(parts) == 1 else f"{title} - Part {i}") for i in range(1, len(parts) + 1)]
        return title, parts, names

    def start_build(self, pid, body):
        proj = self.project(pid)
        q = {"small": (360, 5), "standard": (480, 7), "high": (720, 8)}.get(body.get("quality"), (480, 7))
        title, _parts, _names = self.build_targets(pid, body)
        args = argparse.Namespace(
            title=title, author=body.get("author") or None, pack_lang=body.get("pack_lang") or None,
            backing=body.get("backing") or "lines", split_minutes=float(body.get("split_minutes") or 0),
            max_lines=df.MAX_LINES, height=q[0], video_quality=q[1], jobs=None, out=self.tools.packs,
            force=bool(body.get("force")))
        if body.get("title"):
            proj.meta["title"] = body["title"]
            proj.save()

        def work():
            made = df.build(self.tools, proj, args)
            proj.meta["built"] = [os.path.basename(m) for m in made]
            proj.meta["built_at"] = time.time()
            proj.save()
            return {"project": pid, "packs": [os.path.basename(m) for m in made]}
        return self.jobs.start("build", title, work)


def make_handler(app):
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        # -- plumbing
        def send_json(self, obj, code=200):
            data = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def authed(self, q):
            tok = self.headers.get("X-Token") or (q.get("t") or [""])[0]
            return secrets.compare_digest(tok, app.token)

        def body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}") if n else {}

        def send_file(self, path, ctype=None, cache=False):
            if not os.path.isfile(path):
                return self.send_json({"error": "not found"}, 404)
            size = os.path.getsize(path)
            ctype = ctype or mimetypes.guess_type(path)[0] or "application/octet-stream"
            rng = self.headers.get("Range")
            a, b = 0, size - 1
            if rng:
                m = re.match(r"bytes=(\d*)-(\d*)", rng)
                if m:
                    if m[1]:
                        a = int(m[1])
                        b = int(m[2]) if m[2] else size - 1
                    elif m[2]:
                        a = max(0, size - int(m[2]))
                b = min(b, size - 1)
                if a > b:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(b - a + 1))
            self.send_header("Cache-Control", "max-age=3600" if cache else "no-cache")
            self.end_headers()
            try:
                with open(path, "rb") as f:
                    f.seek(a)
                    left = b - a + 1
                    while left > 0:
                        chunk = f.read(min(1 << 20, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
            except (ConnectionError, OSError):
                pass

        def send_stream(self, path, t, track, audio_only=False):
            """Live-converted preview (H.264 360p, fragmented MP4) from second t,
            for formats the window can't play itself. Seeking = a new stream.
            audio_only: just one sound track as MP3, played next to the file
            itself (the window always plays a file's default track)."""
            if audio_only:
                args = [app.tools.ffmpeg, "-v", "error", "-ss", f"{max(t, 0):.3f}", "-i", path,
                        "-map", f"0:a:{track}", "-vn", "-sn", "-dn", "-c:a", "libmp3lame", "-b:a", "160k",
                        "-ac", "2", "-ar", "44100", "-f", "mp3", "pipe:1"]
                ctype = "audio/mpeg"
            else:
                card = models.gpu_status()
                enc = (["-c:v", "h264_nvenc", "-preset", "p1", "-cq", "30"] if card
                       else ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-tune", "zerolatency"])
                args = [app.tools.ffmpeg, "-v", "error", "-ss", f"{max(t, 0):.3f}", "-i", path,
                        "-map", "0:v:0", "-map", f"0:a:{track}?", "-sn", "-dn", "-vf", "scale=-2:360",
                        *enc, "-g", "48", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ac", "2",
                        "-f", "mp4", "-movflags", "frag_keyframe+empty_moov+default_base_moof", "pipe:1"]
                ctype = "video/mp4"
            proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                    creationflags=df.NO_WINDOW)
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            try:
                while True:
                    chunk = proc.stdout.read(64 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
            except (ConnectionError, OSError):
                pass
            finally:
                proc.kill()
                proc.wait()

        # -- routes
        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            path = u.path
            if not path.startswith("/api/"):
                rel = "index.html" if path in ("/", "") else path.lstrip("/")
                full = os.path.abspath(os.path.join(UI_DIR, rel))
                if not full.startswith(os.path.abspath(UI_DIR) + os.sep):
                    return self.send_json({"error": "no"}, 403)
                return self.send_file(full)
            if not self.authed(q):
                return self.send_json({"error": "forbidden"}, 403)
            try:
                arg = (q.get("id") or [""])[0]
                if path == "/api/state":
                    j = app.jobs.current
                    return self.send_json({"version": df.VERSION, "game": app.tools.game, "packs_dir": app.tools.packs,
                                           "projects_dir": df.PROJECTS_DIR,
                                           "projects_dir_default": DEFAULT_PROJECTS_DIR,
                                           "settings": app.store.data["settings"], "steam": bool(app.appid),
                                           "job": j.view() if j else None,
                                           "langs": sorted(df.LANGS.items()), "pack_langs": sorted(df.PACK_LANGS)})
                if path == "/api/projects":
                    items = [app.project_summary(pid, e) for pid, e in app.store.data["projects"].items()]
                    items.sort(key=lambda p: -p.get("opened", 0))
                    return self.send_json(items)
                if path == "/api/project":
                    return self.send_json(app.project_detail(arg))
                if path == "/api/peaks":
                    return self.send_json(app.peaks(arg))
                if path == "/api/job":
                    j = app.jobs.current
                    return self.send_json(j.view() if j else None)
                if path == "/api/addons":
                    items = [
                        {**{k: v for k, v in it.items() if k != "files"}, "id": mid,
                         "size": sum(f[2] for f in it["files"]), "installed": models.installed(mid),
                         "available": not it.get("needs_nvidia") or bool(app.gpu)}
                        for mid, it in models.CATALOG.items()]
                    return self.send_json({"items": items, "gpu": app.gpu, "download": app.dl.view(),
                                           "qualities": quality_options(app.gpu)})
                if path == "/api/packs":
                    return self.send_json(app.packs())
                if path == "/api/probe":
                    v = (q.get("path") or [""])[0]
                    if not os.path.isfile(v):
                        raise df.DubForgeError("Video not found.")
                    info = app.tools.probe(v)
                    info.update({"name": os.path.basename(v), "size": os.path.getsize(v)})
                    return self.send_json(info)
                if path == "/api/existing":
                    v = (q.get("path") or [""])[0]
                    a, b = (q.get("from") or [""])[0], (q.get("to") or [""])[0]
                    rng = df.parse_range(f"{a}-{b}") if (a or b) else None
                    root = df.default_project_dir(v, None, rng)
                    return self.send_json({"exists": os.path.isfile(os.path.join(root, "script.tsv"))})
                if path == "/api/source":
                    v = app.picked_path((q.get("path") or [""])[0])
                    ext = os.path.splitext(v)[1].lower()
                    ctype = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/mp4", ".webm": "video/webm",
                             ".mkv": "video/webm", ".ogv": "video/ogg"}.get(ext, "application/octet-stream")
                    return self.send_file(v, ctype)
                if path in ("/api/stream", "/api/streamaudio"):
                    return self.send_stream(app.picked_path((q.get("path") or [""])[0]),
                                            float((q.get("at") or ["0"])[0]), int((q.get("track") or ["0"])[0]),
                                            audio_only=path == "/api/streamaudio")
                if path == "/api/strip":
                    v = app.picked_path((q.get("path") or [""])[0])
                    return self.send_json(app.strip(v, int((q.get("n") or ["48"])[0])))
                if path == "/api/stripimg":
                    folder = app.strips.get((q.get("key") or [""])[0])
                    if not folder:
                        return self.send_json({"error": "unknown"}, 404)
                    f = os.path.join(folder, f"{int((q.get('i') or ['0'])[0]):03d}.jpg")
                    for _ in range(120):          # wait until the background job made it
                        if os.path.isfile(f):
                            break
                        time.sleep(0.25)
                    return self.send_file(f, "image/jpeg", cache=True)
                if path == "/api/thumb":
                    return self.send_file(os.path.join(app.store.project_path(arg), "thumb.jpg"), "image/jpeg")
                if path == "/api/projaudio":  # the chosen sound track, as used for the lines
                    return self.send_file(app.project(arg).p("audio.wav"), "audio/wav")
                if path == "/api/projicon":
                    return self.send_file(app.project_icon(arg), "image/png")
                if path == "/api/packicon":
                    d = app.pack_dir((q.get("name") or [""])[0])
                    txt = open(os.path.join(d, "_pack_info.ini"), encoding="utf-8", errors="replace").read()
                    icon = os.path.basename(read_ini_value(txt, "icon"))
                    return self.send_file(os.path.join(d, icon), cache=True)
                if path == "/api/video":
                    proj = app.project(arg)
                    which = (q.get("v") or ["src"])[0]
                    f = proj.p("preview.mp4") if which == "proxy" else proj.meta["video"]
                    ext = os.path.splitext(f)[1].lower()
                    ctype = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/mp4", ".webm": "video/webm"}.get(ext)
                    return self.send_file(f, ctype)
                return self.send_json({"error": "unknown"}, 404)
            except df.DubForgeError as e:
                return self.send_json({"error": str(e)}, 400)
            except Exception as e:  # noqa: BLE001
                applog(traceback.format_exc())
                return self.send_json({"error": str(e)}, 500)

        def do_POST(self):
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            if not self.authed(q):
                self.close_connection = True  # its body is left unread
                return self.send_json({"error": "forbidden"}, 403)
            try:
                b = self.body()
                p = u.path
                if p == "/api/ping":
                    app.last_ping = time.time()
                    return self.send_json({"ok": True})
                if p == "/api/pick":
                    kind = b.get("kind")
                    if kind == "video":
                        f = pick_file("Pick a video", "Videos|*.mp4;*.mkv;*.webm;*.mov;*.avi;*.m4v;*.ogv;*.ts;*.wmv;*.flv|All files|*.*")
                        if f:
                            app.picked.add(os.path.normcase(os.path.abspath(f)))
                    elif kind == "subs":
                        f = pick_file("Pick a subtitle file", "Subtitles|*.srt;*.vtt|All files|*.*")
                    elif kind == "project":
                        f = pick_file("Open a DubForge project (project.json)", "DubForge project|project.json")
                        if f:
                            pid = app.store.add_project(os.path.dirname(f))
                            return self.send_json({"path": f, "project": pid})
                    elif kind == "relink":
                        proj = app.project(b["id"])
                        f = pick_file("Where is the video now?", "Videos|*.*")
                        if f:
                            proj.meta["video"] = os.path.abspath(f)
                            proj.save()
                    else:
                        raise df.DubForgeError("bad kind")
                    return self.send_json({"path": f})
                if p == "/api/prep":
                    return self.send_json(app.start_prep(b).view())
                if p == "/api/proxy":
                    return self.send_json(app.start_proxy(b["id"]).view())
                if p == "/api/build/check":
                    title, parts, names = app.build_targets(b["id"], b)
                    exists = [n for n in names if os.path.exists(os.path.join(app.tools.packs, n))]
                    return self.send_json({"title": title, "packs": [
                        {"name": n, "lines": len(pl), "seconds": round(t1 - t0, 1)}
                        for n, (t0, t1, pl) in zip(names, parts)], "exists": exists})
                if p == "/api/build":
                    return self.send_json(app.start_build(b["id"], b).view())
                if p == "/api/addons/get":
                    if app.jobs.busy():
                        raise df.DubForgeError("Wait until the current job is done.")
                    try:
                        app.dl.start(b["id"])
                    except (ValueError, RuntimeError) as e:
                        raise df.DubForgeError(str(e)) from e
                    return self.send_json(app.dl.view())
                if p == "/api/addons/cancel":
                    app.dl.cancel.set()
                    return self.send_json({"ok": True})
                if p == "/api/addons/remove":
                    if app.dl.busy():
                        raise df.DubForgeError("Wait until the download is done.")
                    app.dl.remove(b["id"])
                    return self.send_json({"ok": True})
                if p == "/api/cancel":
                    df.cancel_all()
                    return self.send_json({"ok": True})
                if p == "/api/save":
                    return self.send_json({"saved": app.save_lines(b["id"], b["lines"], b.get("unsure"), b.get("colors"))})
                if p == "/api/projects_dir":   # where new projects go
                    if os.environ.get("DUBFORGE_PROJECTS_DIR"):
                        raise df.DubForgeError("The projects folder is set by DUBFORGE_PROJECTS_DIR.")
                    if b.get("reset"):
                        chosen = ""
                    else:
                        f = pick_folder(b.get("title") or "Choose a folder for new projects", df.PROJECTS_DIR)
                        if not f:
                            return self.send_json({"ok": False})
                        chosen = check_projects_dir(f)
                    app.store.data["settings"]["projects_dir"] = chosen
                    app.store.save()
                    apply_projects_dir(app.store.data["settings"])
                    return self.send_json({"ok": True, "projects_dir": df.PROJECTS_DIR})
                if p == "/api/settings":
                    app.store.data["settings"].update({k: v for k, v in b.items() if k in app.store.data["settings"]})
                    app.store.save()
                    return self.send_json(app.store.data["settings"])
                if p == "/api/project/meta":
                    proj = app.project(b["id"])
                    for k in ("title", "language"):
                        if k in b:
                            proj.meta[k] = b[k]
                    proj.save()
                    return self.send_json({"ok": True})
                if p == "/api/project/opened":
                    app.store.add_project(app.store.project_path(b["id"]))
                    return self.send_json({"ok": True})
                if p == "/api/project/forget":
                    app.store.data["projects"].pop(b["id"], None)
                    app.store.save()
                    return self.send_json({"ok": True})
                if p == "/api/project/trash":
                    root = app.store.project_path(b["id"])
                    try:
                        with open(os.path.join(root, "project.json"), encoding="utf-8") as f:
                            meta = json.load(f)
                        source = meta.get("source") or meta.get("video", "")
                        own_copy = meta.get("video", "") if meta.get("source") else ""
                    except (OSError, ValueError):
                        raise df.DubForgeError("Not a DubForge project folder.") from None
                    if not source:
                        raise df.DubForgeError("This project can't be deleted.")
                    app.store.data["projects"].pop(b["id"], None)   # off the list in any case
                    app.store.save()
                    res = delete_project_files(root, source, own_copy)
                    applog(f"project data deleted: {root} ({res['deleted']} files, kept {res['kept']}); video kept: {source}")
                    return self.send_json({"ok": True, **res})
                if p == "/api/project/suggestion":
                    proj = app.project(b["id"])
                    new = proj.p("script.new.tsv")
                    if b.get("use") and os.path.isfile(new):
                        shutil.copyfile(proj.p("script.tsv"), proj.p("script.old.tsv"))
                        os.replace(new, proj.p("script.tsv"))
                    elif os.path.isfile(new):
                        os.remove(new)
                    return self.send_json({"ok": True})
                if p == "/api/icon":
                    return self.send_json(app.set_project_icon(b))
                if p == "/api/pack/icon":
                    return self.send_json(app.set_pack_icon(b["name"]))
                if p == "/api/pack/trash":
                    folder = app.pack_dir(b["name"])
                    res = delete_pack_files(folder)
                    applog(f"pack deleted: {folder} ({res['deleted']} files, kept {res['kept']})")
                    return self.send_json({"ok": True, **res})
                if p == "/api/open":
                    what = b.get("what")
                    if what == "packs":
                        os.makedirs(app.tools.packs, exist_ok=True)
                        open_in_explorer(app.tools.packs)
                    elif what == "pack":
                        open_in_explorer(app.pack_dir(b["name"]))
                    elif what == "projects":
                        os.makedirs(df.PROJECTS_DIR, exist_ok=True)
                        open_in_explorer(df.PROJECTS_DIR)
                    elif what == "project":
                        open_in_explorer(app.store.project_path(b["id"]))
                    elif what == "video":
                        open_in_explorer(app.project(b["id"]).meta["video"], select=True)
                    elif what == "game":
                        if app.appid:
                            os.startfile(f"steam://rungameid/{app.appid}")
                        else:
                            subprocess.Popen([os.path.join(app.tools.game, "DubTogether.exe")], cwd=app.tools.game)
                    return self.send_json({"ok": True})
                if p == "/api/shortcut":
                    exe = os.path.join(HERE, "DubForge.exe")
                    target = exe if os.path.isfile(exe) else os.path.join(HERE, "DubForge App.bat")
                    icon = os.path.join(HERE, "ui", "icon.ico")
                    ps("$s = (New-Object -ComObject WScript.Shell).CreateShortcut("
                       "[Environment]::GetFolderPath('Desktop') + '\\DubForge.lnk');"
                       f"$s.TargetPath = {ps_quote(target)}; $s.WorkingDirectory = {ps_quote(HERE)};"
                       f"$s.IconLocation = {ps_quote(icon)}; $s.Save()")
                    return self.send_json({"ok": True})
                return self.send_json({"error": "unknown"}, 404)
            except df.DubForgeError as e:
                return self.send_json({"error": str(e)}, 400)
            except Exception as e:  # noqa: BLE001
                applog(traceback.format_exc())
                return self.send_json({"error": str(e)}, 500)
    return H


def quality_options(gpu):
    """Speech model choices for the new-pack form, with what is installed."""
    p = models.paths()
    fast = bool(p.get("whisper_gpu"))
    return [
        {"id": "standard", "name": "Standard", "detail": "Whisper small", "ok": True},
        {"id": "better", "name": "Better", "detail": "Whisper large-v3-turbo" + (" · graphics card" if fast else ""),
         "ok": "turbo" in p},
        {"id": "best", "name": "Best", "detail": "Whisper large-v3" + (" · graphics card" if fast else ""),
         "ok": "large" in p},
    ]


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = False


# ------------------------------------------------------------- the window

def find_edge():
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe")):
        if os.path.isfile(p):
            return p
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")):
        if os.path.isfile(p):
            return p
    return None


def open_window(url):
    browser = find_edge()
    if browser:
        prof = os.path.join(DATA_DIR, "window")
        subprocess.Popen([browser, f"--app={url}", f"--user-data-dir={prof}", "--window-size=1440,920",
                          "--no-first-run", "--no-default-browser-check", "--disable-features=Translate",
                          "--autoplay-policy=no-user-gesture-required"], creationflags=df.NO_WINDOW)
    else:
        import webbrowser
        webbrowser.open(url)


def running_instance():
    try:
        with open(SERVER_FILE, encoding="utf-8") as f:
            info = json.load(f)
        req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/ping", data=b"{}", method="POST",
                                     headers={"X-Token": info["token"], "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=2).read()
        return info
    except Exception:  # noqa: BLE001
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game")
    ap.add_argument("--no-window", action="store_true", help="only start the server (for testing)")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--allow", action="append", default=[], help="testing: treat this video as picked")
    ap.add_argument("--isolated", action="store_true",
                    help="testing: run next to an open DubForge without taking it over")
    a = ap.parse_args()

    inst = None if a.isolated else running_instance()
    if inst:
        if not a.no_window:
            open_window(f"http://127.0.0.1:{inst['port']}/?t={inst['token']}")
        print(f"http://127.0.0.1:{inst['port']}/?t={inst['token']}", flush=True)
        return

    try:
        app = App(a.game)
    except df.DubForgeError as e:
        applog(str(e))
        ps("Add-Type -AssemblyName PresentationFramework;"
           f"[System.Windows.MessageBox]::Show({ps_quote(str(e))}, 'DubForge') | Out-Null")
        sys.exit(1)
    app.picked.update(os.path.normcase(os.path.abspath(v)) for v in a.allow)
    try:
        srv = Server(("127.0.0.1", a.port or DEFAULT_PORT), make_handler(app))
    except OSError:   # taken by something else: any free port
        srv = Server(("127.0.0.1", 0), make_handler(app))
    port = srv.server_address[1]
    if not a.isolated:
        with open(SERVER_FILE, "w", encoding="utf-8") as f:
            json.dump({"port": port, "token": app.token, "pid": os.getpid()}, f)
    url = f"http://127.0.0.1:{port}/?t={app.token}"
    applog(f"server on {port}, game {app.tools.game}")
    print(url, flush=True)

    def watchdog():
        while True:
            time.sleep(5)
            if not app.jobs.busy() and time.time() - app.last_ping > IDLE_QUIT_S:
                applog("no window for a while, quitting")
                srv.shutdown()
                return
    threading.Thread(target=watchdog, daemon=True).start()
    if not a.no_window:
        open_window(url)
    try:
        srv.serve_forever()
    finally:
        try:
            with open(SERVER_FILE, encoding="utf-8") as f:
                if json.load(f).get("pid") == os.getpid():
                    os.remove(SERVER_FILE)
        except (OSError, ValueError):
            pass


if __name__ == "__main__":
    main()
