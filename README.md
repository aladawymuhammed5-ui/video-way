<img src="assets/brand/videoway.png" width="76" alt="VideoWay">

# VideoWay · فيديو واي

**Turn an Arabic script into a vertical video.** Write a hook, time each line and render a 1080 × 1920 MP4. Chromium shapes the Arabic text before it reaches the video encoder.

[الدليل العربي](README.ar.md) · [Design system](DESIGN-SYSTEM.md) · [Changelog](CHANGELOG.md) · [Windows setup](#windows-setup) · [Try the sample](#try-the-sample) · [MCP](README-MCP.md) · [Roadmap](ROADMAP.md)

| Rendered sample | Local editor · واجهة عربية |
|:---:|:---:|
| <img src="assets/sample.gif" width="178" alt="Arabic copy animated from the included shrimp-price example"> | <img src="assets/editor.png" width="665" alt="VideoWay editor: vertical tool rail, grouped toolbar, preview, properties panel and timeline"> |

The editor opens on a **projects screen** — a card per project with a
thumbnail, length and when you last touched it. **New project** asks for a
name and where to start from: blank, from a file on your machine, or from a
pinned flow. **Export video** asks for the file name and frame rate, tells you
roughly how long it will take, and opens the result when it is done. A
six-step tour runs on first launch.

The animation is a reduced preview of the 11-second sample MP4. It needs no footage, account or AI model.

[Download the sample MP4](https://github.com/aladawymuhammed5-ui/video-way/releases/tag/v0.1.0-preview)

## Windows quick start

[Download ZIP](https://github.com/aladawymuhammed5-ui/video-way/archive/refs/heads/main.zip) · [Ask a question or share a reel](https://github.com/aladawymuhammed5-ui/video-way/discussions) · [Contribute](CONTRIBUTING.md)

Extract the ZIP to a permanent writable folder. Double-click **Setup-VideoWay.cmd**. Setup checks Python, Node and FFmpeg, asks before installing missing tools via WinGet, then downloads Python dependencies and Chromium. Internet required. If prompted, run setup again after the tools install. Use **VideoWay Editor** on the desktop or **Launch-VideoWay.cmd** afterwards. Keep the folder in place. For manual setup see below.

## Windows setup

Install [Git](https://git-scm.com/downloads), [Python](https://www.python.org/downloads/), [Node.js with npm](https://nodejs.org/) and [FFmpeg](https://ffmpeg.org/download.html). Check that `ffmpeg`, `ffprobe` and `npx` work in PowerShell. Tested on Windows with Python 3.14 and Node 24.

```powershell
git clone https://github.com/aladawymuhammed5-ui/video-way.git
cd video-way
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -X utf8 app.py --selftest
.\.venv\Scripts\python.exe -X utf8 app.py
```

The app opens at http://localhost:8760 by default. Keep the terminal open. First launch seeds missing `reels.json` and `polish.json` from the samples and preserves existing files.

## Try the sample

In another PowerShell window in the same folder, run these commands after setup. The first prints a local HTML path. Open it in your browser to preview the motion. The second exports `_out/shrimp-price.mp4`.

```powershell
.\.venv\Scripts\python.exe -X utf8 make_reels.py --preview shrimp-price
.\.venv\Scripts\python.exe -X utf8 make_reels.py shrimp-price
```

Edit the hook in [the sample](reels.sample.json) **in your local reels.json** and render again. Add another string to `hooks` to export a variant for each opening. The first export may download HyperFrames 0.10.21 through npx. Install dependencies and cache models before working offline.

## Choose a workflow

| Goal | Start here |
|---|---|
| Switch layouts | [Template library](templates/README.md) |
| Cut clips and arrange layers | [Timeline](README-TIMELINE.md) |
| Adjust footage | [Color controls](README-COLOR.md) |
| Add captions or isolate a speaker | [Optional model setup](README.ar.md#models) |
| Connect an AI client | [MCP tools](README-MCP.md) |

Automatic transcription requires FFmpeg with the Whisper filter. Check with `ffmpeg -filters | findstr whisper`. A text-only render does not need it. Review what an external AI client shares before connecting it.

## Help improve VideoWay

[Report a reproducible problem](https://github.com/aladawymuhammed5-ui/video-way/issues/new/choose) or [see the contribution guide](CONTRIBUTING.md). If VideoWay helps you publish a reel, star the repository to find it again.
