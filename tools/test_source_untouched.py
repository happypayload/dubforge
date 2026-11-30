"""A new project must leave the source folder untouched and live in DubForge's
projects folder with its own copy of the video. Deleting it removes the copy,
never the source.

    python test_source_untouched.py <test folder> <any short video>
"""
import argparse
import os
import shutil
import sys

work, sample = os.path.abspath(sys.argv[1]), sys.argv[2]
shutil.rmtree(work, ignore_errors=True)
src_dir = os.path.join(work, "source folder")
os.makedirs(src_dir)
os.environ["DUBFORGE_PROJECTS_DIR"] = os.path.join(work, "projects")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "DubForge"))
import dubforge as df  # noqa: E402
import dubforge_app as app  # noqa: E402

video = os.path.join(src_dir, "Episode 01.ogv")
shutil.copyfile(sample, video)
with open(os.path.join(src_dir, "notes.txt"), "w") as f:
    f.write("mine")


def snapshot(folder):
    return sorted((n, os.path.getsize(os.path.join(folder, n)), os.path.getmtime(os.path.join(folder, n)))
                  for n in os.listdir(folder))


fails = 0


def check(name, cond):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name, flush=True)


before = snapshot(src_dir)
tools = df.Tools(None)
df.LOG = lambda m: None
args = argparse.Namespace(video=video, range=None, lang="auto", subs=None, subs_offset=0.0, model=None, prompt=None,
                          beam=5, whisper_jobs=None, speakers=-1, max_line_seconds=6.0, title=None, force=False,
                          split_minutes=0, quality="standard", auto_names=True, audio_track=None)
root = df.default_project_dir(video)
proj = df.Project(root)
df.prep(tools, proj, args)

check("source folder unchanged (names, sizes, times)", snapshot(src_dir) == before)
check("project lives in the projects folder", os.path.dirname(root) == os.environ["DUBFORGE_PROJECTS_DIR"])
check("project works on its own copy", os.path.dirname(proj.meta["video"]) == root and proj.meta["source"] == video)
check("working copy has the whole video",
      abs(tools.probe(proj.meta["video"])["duration"] - tools.probe(video)["duration"]) < 0.5)

# a cut part becomes its own project with only that part
cut_root = df.default_project_dir(video, None, (10.0, 30.0))
check("a part of the same video is a separate project", cut_root != root)
cut = df.Project(cut_root)
df.prep(tools, cut, argparse.Namespace(**{**vars(args), "range": "10-30"}))
check("the part's working copy is only that part", abs(cut.meta["duration"] - 20.0) < 0.3)
check("source folder still unchanged", snapshot(src_dir) == before)
app.delete_project_files(cut_root, cut.meta["source"], cut.meta["video"])
check("same video reopens the same project", df.default_project_dir(video) == root)
check("lines were made", os.path.isfile(proj.p("script.tsv")))

res = app.delete_project_files(root, proj.meta["source"], proj.meta["video"])
check("project folder gone (copy included)", not os.path.exists(root))
check("source video still there", os.path.isfile(video) and snapshot(src_dir) == before)

shutil.rmtree(work, ignore_errors=True)
print("\nALL PASSED" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
