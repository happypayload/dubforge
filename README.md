# DubForge

DubForge turns your own videos into packs for the game [Dub Together](https://store.steampowered.com/app/5020310/). You pick a video, cut out the part you want, and DubForge writes down what is said, works out who says which line and builds a pack that shows up in the game's pack list. Before building you can fix anything it got wrong in an editor with the video, a timeline and one lane per character.

It runs next to the game and uses the tools the game already ships with (ffmpeg, whisper.cpp, Demucs and the game's own Python), so there is nothing else to install. It does not change any game files.

DubForge is a fan project. It is not made or supported by the developers of Dub Together.

Get it from the [Steam Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3834894024), or download [`dist/DubForge Setup.exe`](dist/) from this repository.

![The editor](docs/images/3-editor.png)

## Requirements

- Windows 10 or 11
- Dub Together, installed through Steam (any Steam library folder works)
- An NVIDIA graphics card is optional. It makes speech recognition several times faster.

## Installing

Run `DubForge Setup.exe`. It needs no administrator rights and installs to `%LOCALAPPDATA%\Programs\DubForge` unless you pick another folder with *Change…*. It adds a Start menu entry, a desktop shortcut if you want one, and an entry under Settings → Apps for uninstalling. Running a newer setup over an existing install updates it in place.

The files are not signed, so Windows may show "Windows protected your PC". Click *More info*, then *Run anyway*.

You can also skip the setup and start `DubForge/DubForge.exe` straight from a copy of this repository.

## Making a pack

![Choosing the part of the video](docs/images/2-new-pack-choose-the-part.png)

Press *New pack* and pick a video file (mp4, mkv, webm, mov, avi and most other formats). The video plays right away with a filmstrip of the whole file underneath. Drag the two handles, or use *Start here* and *End here* (keys I and O), to keep only the scene you need. There are buttons to step one frame at a time and to jump 5, 10, 30 or 60 seconds. Only the part you keep gets copied and analysed, so taking one scene out of a two-hour film is quick.

After *Create pack* DubForge:

1. detects the spoken language,
2. transcribes the speech with the best speech model you have installed,
3. counts the voices and assigns each line to a speaker,
4. names characters where people address each other by name.

The editor opens when that is done. The *Cast* screen shows one card per voice with a few sample lines to listen to. You can type names there, accept a suggested one, or merge two cards that turn out to be the same person.

![Meet the cast](docs/images/5-meet-the-cast.png)

When you are happy with the lines, press *Build pack*. You choose the title, language, author, video quality and the pack icon, which the game also uses as the Workshop picture.

![Build pack](docs/images/6-build-pack.png)

## The editor

The timeline has one lane per speaker plus the waveform. Moving a line to another lane gives it to that speaker. Dragging across empty space in a lane creates a new line, dragging a line's edges retimes it, and Ctrl+scroll zooms. The video and the timeline get most of the window; the line list on the right can be resized or hidden.

Lines from different speakers may overlap, because in the game every take plays on its own. That matters for arguments where people talk over each other. All lines playing at the same moment show as subtitles, and the list marks overlapping lines.

![Right-click menu in the editor](docs/images/4-editor-right-click-menu.png)

Right-clicking a line, a lane, a character or the video opens a menu with more options: split at the playhead and give the rest to someone else, let someone talk over a line, join, rename, merge characters, use the current frame as the pack icon, and fit the video to the window. A character's menu also has *Color*, with twelve presets and a free color picker. Chosen colors are saved with the project and only show in DubForge, since packs have no place for them.

Keyboard shortcuts: Space plays and pauses, Enter plays the selected line, 1 to 9 give the selection to a character, N adds a line and asks who talks, S splits, M joins with the next line, Del deletes, Ctrl+Z and Ctrl+Y undo and redo. Press `?` in the editor for the full list. Everything saves automatically.

## How speakers are found

Speaker detection uses pyannote segmentation and a 3D-Speaker ERes2Net voice model through sherpa-onnx (an optional add-on, see below).

1. The transcript is cut into lines. Over music, speech recognition tends to stretch single words across many seconds or invent words. Lines far too long for their text are checked against where pyannote hears speech: lines with no speech in them are dropped, the others shrink to the speech.
2. Lines are split where the speaker changes in the middle, which happens a lot in fast back-and-forth.
3. Every line gets a voice print and the lines are grouped by voice. Small groups that clearly sound like a larger one are folded into it.
4. When two groups sound close enough that they may be the same person (someone whispering in one scene and shouting in the next), the cast screen offers a one-click merge instead of merging on its own.
5. With *Characters → Exactly N* the groups are merged or split until there are N, cheapest merge first.

On 78 Workshop packs that people labelled by hand (3,985 lines), the automatic grouping leaves about 27 % of lines to fix, either a line to move or a group to merge. With the true number of characters given, that drops to 25.7 %. Raising the grouping threshold or merging close groups automatically made both numbers worse, which is why DubForge suggests merges rather than making them. The benchmark is `tools/bench_packs.py`.

Speakers are told apart by voice only. An actor who voices two characters counts as one voice, and very loud music under the dialogue makes the job harder.

## Speech recognition and add-ons

Without add-ons DubForge uses the same Whisper model as the game. *Settings → Add-ons* offers bigger models and extras. They download from their original publishers into `%LOCALAPPDATA%\DubForge\models`.

![Add-ons](docs/images/8-add-ons.png)

| Add-on | Download | What changes |
|---|---|---|
| Whisper large-v3-turbo | 574 MB | fewer wrong words |
| Whisper large-v3 | 1.08 GB | fewest wrong words, slow without an NVIDIA card |
| whisper.cpp with CUDA 12 | 685 MB | runs speech recognition on an NVIDIA card |
| Speaker detection | 52 MB | counts the characters and assigns lines |

On a 2:15 clip with hand-corrected captions, the game's model got 12.0 % of the words wrong, large-v3-turbo 9.2 % and large-v3 7.8 %.

Before speech recognition starts, DubForge checks that the graphics card is actually available and has enough free memory. Laptops in power-saving mode sometimes switch it off; in that case everything runs on the processor. An 8½-minute 4K video took 1 min 50 s from start to editor with the card and 3 min 24 s without it.

## Long videos and several sound tracks

A full episode or a film can be split into several packs (*Minutes of video per pack* in the build dialog). Each cut goes into a pause and never into a line or into two people talking at once.

For files with more than one audio track, such as dual-language releases, the new-pack screen shows a *Sound track* picker. The preview and the editor play the track you picked, and the pack is made from it.

## Where files go

| What | Where |
|---|---|
| Projects (a copy of the chosen part, the audio, the lines) | `%LOCALAPPDATA%\DubForge\projects`, or the folder set in *Settings → About → Projects folder* |
| Add-ons, settings, log | `%LOCALAPPDATA%\DubForge` |
| Finished packs | the game's `packs` folder |

Source videos are only read. DubForge never writes next to them, renames them or deletes them. Deleting a project or a pack moves DubForge's own files to the Recycle Bin and leaves anything else in the folder alone; on network drives, which have no Recycle Bin, deleting is refused. `tools/test_delete_safety.py` and `tools/test_source_untouched.py` check this.

![My packs](docs/images/7-my-packs.png)

To publish a pack on the Workshop, open the game's Pack Creator, switch to the *Packs* tab and press *WORKSHOP* next to it. DubForge has already filled in the language.

## Languages

The interface is available in English, Russian, German, Spanish, French, Italian and Brazilian Portuguese. It follows the Windows language unless you choose one under *Settings → Language*. The installer follows the Windows language as well.

Each translation is a plain JSON file in `DubForge/ui/lang/` that maps the English text to the translated one. `{0}`, `{1}` and so on are filled in at runtime and have to stay in the translation. A missing entry falls back to English. Captions, character names and titles are never translated. Corrections from native speakers are welcome.

## Without the window

`DubForge Start.bat` asks the same questions in a console window. `DubForge.bat` runs the engine directly; dragging a video onto it does a fully automatic run.

```
DubForge.bat prep  VIDEO   [--lang de] [--speakers 4] [--range 2:30-14:05] [--subs file.srt]
DubForge.bat build PROJECT [--split-minutes 10] [--backing lines|full|duck|none] [--title "..."]
DubForge.bat auto  VIDEO
```

`--subs` uses an existing subtitle file instead of speech recognition, `--speakers 0` skips speaker detection, and `DubForge.bat prep --help` lists everything else.

## How it fits together

| File | Role |
|---|---|
| `DubForge/dubforge.py` | the engine: import, transcription, lines, speakers, pack building, command line |
| `DubForge/dubforge_app.py` | a small local web server for the window, with a random access token per start |
| `DubForge/models.py` | the add-on catalogue and downloader |
| `DubForge/ui/` | the interface (`index.html`, `app.js`, `app.css`), plus `i18n.js` and `lang/` for translations |
| `DubForge/launcher/` | source of `DubForge.exe`, which starts the app with the game's Python |
| `DubForge/installer/` | source of `DubForge Setup.exe` and the script that builds it |
| `tools/` | benchmarks for speech recognition and speaker grouping, and the safety tests |

`DubForge.exe` starts `dubforge_app.py` with the Python interpreter inside the game folder and opens it in a Microsoft Edge app window. The server only listens on 127.0.0.1 and stops a minute after the window closes.

## Building

`DubForge/launcher/build.cmd` compiles `DubForge.exe`, and `DubForge/installer/build_setup.ps1` packs the app into `dist/DubForge Setup.exe`. Both use the C# compiler that comes with Windows (.NET Framework 4.5 or newer), so no SDK is needed.

## License

DubForge's own code is under the [MIT License](LICENSE). The tools and models it uses keep their own licenses (see below).

## Credits

DubForge relies on ffmpeg, whisper.cpp with OpenAI's Whisper models, Silero VAD, Demucs, sherpa-onnx, 3D-Speaker ERes2Net and pyannote segmentation. Each belongs to its authors and is used under its own license.

The screenshots show [Sprite Fright](https://studio.blender.org/films/sprite-fright/), © Blender Foundation, used under CC BY 4.0.
