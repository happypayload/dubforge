"""Deleting in DubForge must never touch source material. Builds dummy
projects/packs in <work folder> and checks what survives.

    python test_delete_safety.py <work folder>
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "DubForge"))
import dubforge as df  # noqa: E402
import dubforge_app as app  # noqa: E402

work = os.path.abspath(sys.argv[1])
shutil.rmtree(work, ignore_errors=True)
os.makedirs(work)
fails = 0


def check(name, cond):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name, flush=True)


def touch(p, data=b"x" * 100):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)


def make_project(root, video):
    touch(video, b"VIDEO" * 1000)
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, "project.json"), "w", encoding="utf-8") as f:
        json.dump({"video": video}, f)
    for n in ("script.tsv", "audio.wav", "audio16k.wav", "transcript.json", "preview.mp4", "thumb.jpg", "peaks.json"):
        touch(os.path.join(root, n))
    touch(os.path.join(root, "whisper", "chunk_000_0123456789.json"))


# 1. normal project next to its video, plus foreign files inside the folder
video = os.path.join(work, "Episode.mkv")
root = os.path.join(work, "Episode.dubforge")
make_project(root, video)
touch(os.path.join(root, "my notes.txt"))
touch(os.path.join(root, "copy of the episode.mkv"), b"OTHER" * 1000)
res = app.delete_project_files(root, video)
check("source video still there, unchanged", os.path.isfile(video) and os.path.getsize(video) == 5000)
check("foreign .mkv inside the project folder kept", os.path.isfile(os.path.join(root, "copy of the episode.mkv")))
check("foreign notes file kept", os.path.isfile(os.path.join(root, "my notes.txt")))
check("DubForge's own files removed", not any(os.path.exists(os.path.join(root, n)) for n in ("audio.wav", "script.tsv", "preview.mp4", "whisper")))
check("folder kept because foreign files are in it", os.path.isdir(root) and sorted(res["kept"]) == ["copy of the episode.mkv", "my notes.txt"])

# 2. clean project: folder disappears, video stays
video2 = os.path.join(work, "Clean.mkv")
root2 = os.path.join(work, "Clean.dubforge")
make_project(root2, video2)
app.delete_project_files(root2, video2)
check("clean project folder removed", not os.path.exists(root2))
check("its video still there", os.path.isfile(video2))

# 3. video INSIDE the project folder: refuse everything
root3 = os.path.join(work, "Inside.dubforge")
video3 = os.path.join(root3, "preview.mp4")      # even with a DubForge file name
make_project(root3, video3)
try:
    app.delete_project_files(root3, video3)
    check("refuses when the video is inside the project", False)
except df.DubForgeError:
    check("refuses when the video is inside the project", os.path.isfile(video3) and os.path.isfile(os.path.join(root3, "audio.wav")))

# 4. project folder = the video's own folder (e.g. a hand-made project.json next to videos)
video4 = os.path.join(work, "Shows", "S01E01.mkv")
root4 = os.path.join(work, "Shows")
make_project(root4, video4)
touch(os.path.join(root4, "S01E02.mkv"), b"VIDEO" * 1000)
try:
    app.delete_project_files(root4, video4)
    check("refuses when project folder holds the video", False)
except df.DubForgeError:
    check("refuses when project folder holds the video", os.path.isfile(video4) and os.path.isfile(os.path.join(root4, "S01E02.mkv")))

# 5. network location: nothing deleted at all
video5 = os.path.join(work, "Net.mkv")
root5 = os.path.join(work, "Net.dubforge")
make_project(root5, video5)
real = app.is_network
app.is_network = lambda p: True
try:
    app.delete_project_files(root5, video5)
    check("network drive: refuses", False)
except df.DubForgeError:
    check("network drive: refuses, nothing deleted", os.path.isfile(os.path.join(root5, "audio.wav")) and os.path.isfile(video5))
app.is_network = real
check("UNC paths count as network", app.is_network(r"\\nas\share\x.mkv"))

# 6. pack delete keeps foreign files
pack = os.path.join(work, "packs", "My Pack")
for n in ("01_hallo.mp3", "01_hallo.ini", "dub_video.ogv", "_backing_track.ogg", "_pack_info.ini", "Icon.png"):
    touch(os.path.join(pack, n))
touch(os.path.join(pack, "original source.mkv"), b"VIDEO" * 1000)
r = app.delete_pack_files(pack)
check("pack: own files removed, foreign video kept", r["kept"] == ["original source.mkv"] and r["deleted"] == 6)

# 7. replacing a pack keeps foreign files
pack2 = os.path.join(work, "packs", "Second")
for n in ("01_a.mp3", "01_a.ini", "dub_video.ogv", "_pack_info.ini"):
    touch(os.path.join(pack2, n))
touch(os.path.join(pack2, "keep me.mkv"), b"VIDEO" * 1000)
new = os.path.join(work, "packs", "Second__new")
for n in ("01_b.mp3", "01_b.ini", "dub_video.ogv", "_pack_info.ini"):
    touch(os.path.join(new, n))
df.LOG = lambda m: None
df.replace_pack(pack2, new)
kept = [d for d in os.listdir(os.path.join(work, "packs")) if d.startswith("Second__dubforge_alt")]
check("replace: new pack in place", os.path.isfile(os.path.join(pack2, "01_b.mp3")) and not os.path.exists(os.path.join(pack2, "01_a.mp3")))
check("replace: foreign video kept", bool(kept) and os.path.isfile(os.path.join(work, "packs", kept[0], "keep me.mkv")))

print("\nALL PASSED" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
