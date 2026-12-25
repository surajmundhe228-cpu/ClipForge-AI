# ClipForge AI

# ClipForge AI

AI-powered video clipping platform that automatically finds
engaging moments and converts them into vertical short-form videos.

🚀 **[Live Demo](https://dated-zinc-sail-missed.trycloudflare.com/)**

📂 **[Source Code](https://github.com/surajmundhe228-cpu/ClipForge-AI)**

ClipForge AI is a local, free, no-login web app that turns long videos into short,
shareable clips. It analyzes the whole video on your own computer, finds strong moments,
and edits them into vertical or landscape MP4 clips with optional animated captions.

Everything runs locally: there is no cloud account, no paid API and no upload to a
third-party service. Clip generation scores are heuristic rankings from 0 to 100. They
help rank moments, but they do not guarantee views or virality.

---

## Features

### Video input

- Upload a local video file with drag and drop.
- Paste a public video URL from YouTube, Twitch, Kick or a direct video link.
- Supports the upload formats MP4, MOV, MKV, WebM, AVI, M4V, MPEG, MPG and TS.
- Uses public access only. Private, members-only, age-restricted, DRM-protected and
  live streams are rejected.
- Videos without an audio track are accepted and are processed from visual signals.

### Local analysis and moment selection

- Transcribes speech locally with Faster-Whisper and Silero VAD.
- Detects speech blocks and word-level timestamps, then builds natural candidate moments.
- Analyzes audio loudness, onset, spectral flux, reactions and voice activity.
- Analyzes sampled visual frames with OpenCV for motion, face activity, scene changes and
  sharpness.
- Detects the source format (for example gaming, podcast, reaction, educational) and
  adapts the editing strategy.
- Scores candidates from 0 to 100 using hook, entertainment, emotion, unexpectedness,
  shareability, context independence and audio/visual quality.
- Removes duplicate and overlapping moments and keeps only clips above your score
  threshold.
- Optional local Ollama model can review top candidates and improve titles, descriptions,
  hashtags and captions. Rule-based metadata is used when Ollama is not available.

### Editing and export

- Export modes:
  - 1080p vertical (9:16, 1080x1920) - default.
  - 720p vertical (9:16, 720x1280).
  - 1080p landscape (16:9, 1920x1080).
  - Original aspect ratio.
- Smart layouts: tracked crop around the main face or subject, center fill, or the full
  frame over a blurred background for gameplay, reactions, two-person shots and
  ultra-wide sources.
- Optional silence tightening removes long pauses between spoken words without breaking
  audio/video sync.
- Optional subtle zoom effect on tracked clips.
- Five caption styles: Bold creator, Classic white, Highlighted keywords, Minimal
  professional and Dynamic word-by-word.
- **Add Captions to Clips** toggle (default ON). Turn it OFF to export clips without
  burned-in subtitles. Transcription still runs because it is needed for clip selection.
- Outputs MP4 files (H.264 High + AAC, 48 kHz, fast-start) with loudness normalized to
  about -14 LUFS.
- Download one clip or all clips in a ZIP file with a `clip_details.txt` summary.

### Workflow and interface

- Dashboard for starting a new video or file job.
- Live processing view with stage-by-stage progress.
- Results page with clip preview, transcript, caption and hashtags, score breakdown,
  reason for selection, keep/discard feedback, copy caption, download and regenerate.
- Processing history with search, status filters, statistics and job deletion.
- Settings page for processing, output, optional AI features and scoring weights.
- Feedback from keep/discard votes slightly adjusts future scores (at most plus or minus
  4 points).
- Regenerate clips keeps the job options (including caption ON/OFF), reuses cached
  analysis, and avoids previously selected time ranges by default.

---

## Technology stack

| Area | Technologies |
| --- | --- |
| Backend | Python 3.12+, FastAPI, Uvicorn, Pydantic |
| Database | SQLite (WAL mode), local file storage |
| Speech AI | Faster-Whisper, CTranslate2, Silero VAD, PyTorch, torchvision |
| Media analysis | OpenCV, NumPy, SciPy, Pillow |
| Video rendering | FFmpeg and FFprobe via `static-ffmpeg`, ASS subtitles via FFmpeg/libass |
| URL downloads | yt-dlp (public, non-authenticated access only) |
| Frontend | Next.js 16.5 (App Router), React 19.3, TypeScript 5.9, Tailwind CSS 4 |
| UI libraries | Framer Motion, lucide-react |
| Optional local AI | Ollama, Hugging Face Transformers audio classifier, MediaPipe face detection |

Note: `scenedetect` is listed in `requirements.txt`, but the current visual analyzer
uses OpenCV sampled frame differences for scene-change detection. `pyannote.audio` is
listed in `requirements-optional.txt`, but speaker diarization is not wired into the
pipeline yet.

---

## Project architecture

### High-level flow

```text
Browser
  |
  |  http://localhost:3000
  v
Next.js frontend (frontend/)
  |
  |  REST API: http://127.0.0.1:8000/api
  v
FastAPI backend (backend/)
  |
  |-- SQLite database: storage/clipforge.db
  |-- Single background worker queue: backend/workers/queue.py
  |
  v
Processing pipeline (backend/workers/pipeline.py)
  |
  |-- integrations/  -> public URL validation and yt-dlp download
  |-- ai_engine/     -> transcription, audio/visual analysis, scoring, metadata
  |-- video_engine/  -> timeline editing, crop/focus, captions, FFmpeg rendering
  |
  |-- Cached analysis: storage/jobs/<job_id>/cache/
  |-- Temporary files: temp/
  `-- Rendered clips: output/<job_id>/
```

### Project structure

```text
ClipForge-AI/
|-- START_CLIPFORGE.bat          Windows one-click launcher
|-- README.md                    This file
|-- LICENSE                      MIT License for ClipForge AI code
|-- .gitignore                   Local data, secrets, models and build output
|-- requirements.txt             Core Python dependencies
|-- requirements-optional.txt    Optional Python dependencies
|-- package.json                 Root convenience scripts
|-- Dockerfile.backend           Optional backend container image
|-- docker-compose.yml           Optional backend + frontend containers
|-- render.yaml                  Render Blueprint for the cloud deployment
|-- requirements-render.txt      Linux CPU dependencies for Render
|-- .python-version              Pins Python 3.12 for Render
|
|-- backend/
|   |-- main.py                  FastAPI app, CORS, error handlers
|   |-- api/routes.py            REST routes and file streaming
|   |-- core/                    Config, stages, error types
|   |-- database/                SQLite schema and repository helpers
|   |-- models/schemas.py        Request schemas
|   |-- services/                Jobs, settings, capability detection
|   `-- workers/                 Background queue and processing pipeline
|
|-- ai_engine/
|   |-- transcription/           Faster-Whisper transcription and word timings
|   |-- audio_analysis/          Loudness, reactions, VAD, optional classifier
|   |-- visual_analysis/         Sampled frames, motion, faces, scene changes
|   |-- context_analysis/        Rule-based context, metadata, Ollama client
|   |-- moment_detection/        Candidate generation and content-type detection
|   `-- viral_scoring/           Feature scoring and weights
|
|-- video_engine/
|   |-- ingestion/               FFprobe metadata validation
|   |-- editing/                 Silence tightening and timeline mapping
|   |-- cropping/                Layout selection and subject focus
|   |-- subtitles/               ASS caption styles and builder
|   `-- rendering/               FFmpeg render command and output verification
|
|-- integrations/
|   |-- base.py                  URL validation and source adapter interface
|   |-- ytdlp_adapter.py         Shared yt-dlp download adapter
|   |-- youtube/ twitch/ kick/   Platform-specific URL checks
|   `-- direct_upload/           Direct public video URLs
|
|-- frontend/
|   |-- app/                     Dashboard, job, results, history, settings pages
|   |-- components/              Upload panel, job cards, stage timeline, header
|   |-- lib/                     API client, formatting helpers, TypeScript types
|   |-- .env.local.example       Example frontend API URL
|   |-- Dockerfile               Optional frontend container image
|   |-- next.config.ts           Next.js configuration
|   `-- package.json             Frontend dependencies and scripts
|
`-- tests/
    |-- fixtures/demo_clip_source.mp4   Synthetic local test video
    |-- make_fixture.py                 Rebuilds the synthetic fixture (Windows TTS)
    |-- run_fixture_pipeline.py         Runs the full pipeline on the fixture
    `-- inspect_engine.py               Lists moment candidates for a cached job
```

### Local data folders

These folders are created automatically and are excluded from Git:

| Folder | Purpose |
| --- | --- |
| `storage/` | SQLite database, uploaded files, per-job caches and downloaded sources |
| `output/` | Rendered MP4 clips, in one folder per job |
| `temp/` | Render workspaces and temporary ZIP files |
| `models/` | Downloaded Whisper models and model caches |

Deleting these folders resets local history and caches. They are recreated on the next
backend start.

---

## Prerequisites and dependencies

ClipForge AI targets **Windows 10/11**. The following are required:

- **Python 3.12 or newer** (tested with Python 3.13.7). Use the 64-bit installer.
  Python 3.10 or 3.11 cannot install every pinned package in `requirements.txt`
  (`av==19.1.0` requires Python 3.12+).
- **Node.js 20.9 or newer** (tested with Node.js 22.19 and npm 10.9). The Next.js 16
  frontend requires at least Node.js 20.9.
- **FFmpeg and FFprobe.** The Python package `static-ffmpeg` provides them automatically.
  A system FFmpeg installation is optional and can be picked up from `PATH`.
- **Disk space.** Keep at least 5 GB free for models, source copies, temporary files and
  rendered clips. Long or high-resolution videos need more. The backend stops with a
  clear error if free space is too low.
- **Internet access on first run.** Python packages, npm packages and Whisper models are
  downloaded the first time. After that, analysis and rendering run locally.
- **Git** is optional. You can download the repository as a ZIP instead of cloning it.

No separate database server is needed. ClipForge AI uses a local SQLite file.

---

## Complete installation instructions for Windows

You can either let `START_CLIPFORGE.bat` install dependencies automatically on first
run, or install them manually with the steps below. Both methods use the same `.venv`
and `frontend/node_modules` folders.

### 1. Install Python

1. Download Python 3.12 or newer from <https://www.python.org/downloads/>.
2. Run the installer and select **Add python.exe to PATH**.
3. Open a new PowerShell window and verify:

```powershell
python --version
```

### 2. Install Node.js

1. Download the Node.js LTS installer from <https://nodejs.org/>.
2. Keep the option to add Node.js to `PATH` enabled.
3. Open a new PowerShell window and verify:

```powershell
node --version
npm --version
```

### 3. Get the project

Using Git:

```powershell
git clone https://github.com/surajmundhe228-cpu/ClipForge-AI.git
cd ClipForge-AI
```

Or download the repository ZIP from GitHub, extract it, and open PowerShell in the
extracted folder that contains `START_CLIPFORGE.bat`.

### 4. Install Python dependencies

From the project root:

```powershell
python -m venv .venv --system-site-packages
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt` installs the standard PyPI PyTorch build, which is CPU-based by
default. Faster-Whisper still automatically uses CUDA when compatible CUDA libraries are
available on the machine; otherwise it falls back to CPU.

### 5. Install frontend dependencies

```powershell
cd frontend
npm install
cd ..
```

This creates `frontend/node_modules` and uses the exact versions from
`frontend/package-lock.json` where possible.

### 6. Optional environment configuration

The app works without an environment file. To override the backend URL used by the
frontend, copy the example:

```powershell
Copy-Item frontend\.env.local.example frontend\.env.local
```

`frontend/.env.local` is excluded from Git. The default API URL is
`http://127.0.0.1:8000`.

Optional backend environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `CLIPFORGE_STORAGE_DIR` | `storage` | Database, uploads and per-job caches |
| `CLIPFORGE_OUTPUT_DIR` | `output` | Rendered clips |
| `CLIPFORGE_TEMP_DIR` | `temp` | Temporary render workspaces and ZIP files |
| `CLIPFORGE_MODELS_DIR` | `models` | Downloaded Whisper models |
| `CLIPFORGE_DB` | `storage/clipforge.db` | SQLite database path |
| `CLIPFORGE_FRONTEND_URL` | `http://localhost:3000` | Allowed frontend origin |
| `FFMPEG_BINARY` / `FFPROBE_BINARY` | auto-detected | Explicit FFmpeg/FFprobe executable paths |

`CLIPFORGE_ALLOW_LOCAL_URLS` defaults to disabled. Keep it disabled unless you
intentionally need local network URLs.

### 7. Launch with START_CLIPFORGE.bat

Double-click **`START_CLIPFORGE.bat`** in the project root. The launcher:

1. Checks that `python` and `node` are on `PATH`.
2. Creates `.venv` with `--system-site-packages` if it does not exist.
3. Installs `requirements.txt` on the first run if FastAPI is not already importable.
4. Installs `frontend` dependencies on the first run if `node_modules\next` is missing.
5. Opens a backend command window on `http://localhost:8000`.
6. Opens a frontend command window on `http://localhost:3000`.
7. Opens the app in your default browser after a short wait.

Keep both command windows open while you use the app. Close them to stop the backend and
frontend. If you change dependencies later, run the `pip install` or `npm install` steps
again manually.

### 8. Access the application locally

- App: <http://localhost:3000> or <http://127.0.0.1:3000>
- Backend health check: <http://127.0.0.1:8000/api/health>
- FastAPI interactive API docs: <http://127.0.0.1:8000/docs>

The first video job downloads the selected Whisper model from Hugging Face. This can
take a few minutes on the first run.

### Manual launch

Use two PowerShell windows from the project root.

Backend:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Frontend:

```powershell
cd frontend
npm run dev
```

For a production frontend build instead of the development server:

```powershell
cd frontend
npm run build
npm start
```

The frontend listens on `127.0.0.1:3000` in both modes.

---

## Render deployment (public cloud URL)

ClipForge AI can also run on [Render](https://render.com) as two free web services:
a Next.js frontend and a FastAPI backend. The local Windows setup above stays the
same; Render uses its own configuration files.

- **Frontend:** <https://clipforge-ai-frontend.onrender.com>
- **Backend:** <https://clipforge-ai-backend-a1q4.onrender.com>
- **Backend health check:** <https://clipforge-ai-backend-a1q4.onrender.com/api/health>

### Files used for Render

| File | Purpose |
| --- | --- |
| `render.yaml` | Blueprint for both free web services, build commands, start commands and non-secret environment variables |
| `requirements-render.txt` | Linux CPU dependencies without PyTorch/torchvision, using `opencv-python-headless` |
| `.python-version` | Pins Python 3.12 (required by `av==19.1.0`) |
| `frontend/start-render.mjs` | Starts `next start` on `0.0.0.0` and the `PORT` that Render provides |

### Service configuration

| Setting | Backend | Frontend |
| --- | --- | --- |
| Service type | Web Service | Web Service |
| Runtime | Python 3.12 | Node.js 22.19 |
| Plan / region | Free / Oregon | Free / Oregon |
| Root directory | `.` | `frontend` |
| Build command | `pip install --no-cache-dir -r requirements-render.txt`, then download the FFmpeg binaries and the `tiny` Whisper model | `npm ci && npm run build` |
| Start command | `uvicorn backend.main:app --host 0.0.0.0 --port $PORT` | `npm run start:render` |
| Health check | `/api/health` | `/` |

No API key, token or secret is needed. The Render settings use only non-sensitive
environment variables:

| Variable | Service | Value |
| --- | --- | --- |
| `CLIPFORGE_STORAGE_DIR` | Backend | `/tmp/clipforge/storage` |
| `CLIPFORGE_OUTPUT_DIR` | Backend | `/tmp/clipforge/output` |
| `CLIPFORGE_TEMP_DIR` | Backend | `/tmp/clipforge/temp` |
| `CLIPFORGE_DB` | Backend | `/tmp/clipforge/storage/clipforge.db` |
| `CLIPFORGE_FRONTEND_URL` | Backend | `https://clipforge-ai-frontend.onrender.com` (comma-separated list also works) |
| `CLIPFORGE_ALLOW_LOCAL_URLS` | Backend | `0` |
| `CLIPFORGE_DEFAULT_WHISPER_MODEL` | Backend | `tiny` |
| `CLIPFORGE_DEFAULT_PROCESSING_QUALITY` | Backend | `fast` |
| `CLIPFORGE_DEFAULT_EXPORT_MODE` | Backend | `vertical_720` |
| `CLIPFORGE_DEFAULT_COMPUTE_DEVICE` | Backend | `cpu` |
| `CLIPFORGE_CPU_THREADS` | Backend | `1` (Faster-Whisper CPU threads) |
| `CLIPFORGE_FFMPEG_THREADS` | Backend | `1` (FFmpeg render threads) |
| `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`, `NUMEXPR_NUM_THREADS` | Backend | `1` |
| `TOKENIZERS_PARALLELISM` | Backend | `false` |
| `NEXT_PUBLIC_API_URL` | Frontend | `https://clipforge-ai-backend-a1q4.onrender.com` |
| `NODE_VERSION` | Frontend | `22.19.0` |

`CLIPFORGE_FRONTEND_URL` controls CORS on the backend. Add a custom domain to the
comma-separated list if you connect one. `NEXT_PUBLIC_API_URL` is read when the
frontend is built, so change it and redeploy the frontend if the backend URL changes.

### Tested on Render

The deployed free-tier services were tested end to end with
`tests/fixtures/demo_clip_source.mp4` (74 seconds, 1280x720):

- Upload, job creation and polling completed with the defaults (`tiny`, `fast`,
  `vertical_720`, one clip). The captions-ON job took about 2.5 minutes and produced a
  720x1280 MP4 clip (15.1 seconds, 0.97 MB) with burned-in captions.
- **Captions OFF** via Regenerate reused cached analysis and produced a 720x1280 MP4
  clip (12.25 seconds, 0.67 MB) with no burned-in captions. The clip transcript was
  still present.
- Clip streaming returned HTTP 206 for Range requests. Clip download returned HTTP 200
  with a valid H.264/AAC MP4. ZIP download returned HTTP 200 with the MP4 and
  `clip_details.txt`.
- The deployed results page loaded in a browser, fetched the job from the backend and
  streamed the clip.
- The browser warning about the local LLM is expected on Render: titles, scores and
  captions fall back to rule-based analysis. **Open folder** had no visible effect on
  Render; use **Download MP4** or **Download all (ZIP)**.

These results are from one small synthetic fixture. Longer, larger or higher-resolution
videos use more memory and CPU time on the free instance.

### Render free-tier limits

Free Render services have 0.1 CPU, 512 MB RAM and a filesystem that resets on every
spin-down, restart and deploy. They also spin down after 15 minutes without inbound
traffic and take about one minute to wake. The workspace has 750 free instance hours
per month shared by all free web services. Background workers and persistent disks
are not available on the free plan.

Because of these limits:

- Uploaded videos, the SQLite database, caches and rendered clips are stored under
  `/tmp/clipforge` and are lost when the backend restarts or spins down. Download
  clips and ZIP files in the same session that created them.
- A job runs in a background thread inside the backend web service. Keep the job
  page open while it processes so the polling requests keep the service awake.
- The default Whisper model is `tiny`, the fast preset and 720p vertical export to
  reduce memory and CPU use. You can change settings per job, but larger models and
  1080p renders need more RAM and time.
- PyTorch, Transformers, MediaPipe, pyannote and Ollama are not installed on Render.
  Optional audio classification, optional MediaPipe face detection and the local LLM
  review are unavailable there. Rule-based captions, titles and scoring still run.
- The **Open folder** button only works in the local Windows app. On Render, use
  **Download MP4** or **Download all (ZIP)** instead.
- For persistent files, always-on processing or real background workers, the cheapest
  Render option is a paid web service plan with a persistent disk. Check current
  Render pricing before upgrading.

---

## Supported video formats and URL sources

### Upload formats

| Extension | Notes |
| --- | --- |
| `.mp4`, `.m4v`, `.mov` | Common H.264/AAC and other codecs supported by FFmpeg |
| `.mkv`, `.webm`, `.avi` | Decoded locally through FFmpeg |
| `.mpeg`, `.mpg`, `.ts` | Decoded locally through FFmpeg |

The file must contain a video track and must be longer than about 1.5 seconds. The
default upload/download limit is **8 GB** and can be changed in Settings. Files larger
than the limit are rejected. If a codec cannot be decoded, convert the source to
H.264 + AAC MP4 and upload it again.

### URL sources

- **YouTube:** single video, Shorts, live replay or `youtu.be` link. YouTube playlists
  and currently running or upcoming live streams are rejected.
- **Twitch:** public VODs (`twitch.tv/videos/...`) and clips (`clips.twitch.tv/...` or
  `twitch.tv/<channel>/clip/...`).
- **Kick:** public VODs and clips (`kick.com/.../videos/...` or
  `kick.com/.../clips/...`).
- **Direct video URLs:** public `http://` or `https://` links handled by yt-dlp. Links
  outside the named platforms are attempted through the direct video adapter, so
  support depends on yt-dlp.

Rules:

- Only public, finished videos are supported. Private, paid, members-only, age-gated,
  region-locked and DRM-protected content is rejected.
- Localhost and private network URLs are rejected by default.
- Only single videos are processed. Playlists are not supported.
- The download limit uses the same max video size setting as uploads. Videos are
  downloaded at up to 1080p when available.
- If a site changes and extraction fails, update yt-dlp or upload the video file
  instead.

---

## How video processing works

1. **Loading and validation**
   - Uploads are saved to local storage. URL jobs are checked first and downloaded with
     yt-dlp into the job workspace.
   - FFprobe reads duration, dimensions, rotation, frame rate, codecs and audio presence.
   - The backend checks free disk space before starting and before analysis.

2. **Audio extraction**
   - The source audio is converted to a 16 kHz mono WAV file.
   - If there is no audio track, audio analysis and transcription are skipped and visual
     signals are used.

3. **Transcription**
   - Faster-Whisper transcribes the audio in bounded chunks with word timestamps and
     Silero VAD.
   - The language is detected automatically.
   - CUDA is tried when available and usable; otherwise transcription runs on CPU.
   - Results are cached per job so regeneration does not repeat transcription.

4. **Content analysis**
   - Audio analysis measures relative loudness, sudden onset, local variation, spectral
     flux, reactions and speech activity. An optional Transformers audio classifier can
     label events such as laughter, applause, cheering and shouting near reaction peaks.
   - Visual analysis samples frames with OpenCV to estimate motion, face count and face
     activity, scene changes, brightness and sharpness. MediaPipe face detection is used
     when installed and compatible; otherwise OpenCV Haar cascade is used.
   - The source format is classified (gaming, podcast, interview, IRL, reaction,
     educational, commentary or general) to guide editing.
   - Results are cached per job.

5. **Moment finding and scoring**
   - Natural speech blocks and compact sliding windows become candidates, together with
     audio/visual events for videos with little or no speech.
   - Each candidate is scored from 0 to 100 on seven weighted signals: hook,
     entertainment, emotional intensity, unexpectedness, shareability, context
     independence and audio/visual quality. Weights are configurable in Settings.
   - Feedback history adds a small bounded adjustment (maximum plus or minus 4 points).
   - If Ollama is enabled and running, the local model can review the top candidates and
     refine titles, descriptions, hashtags and captions. Otherwise rule-based metadata
     is used.
   - Candidates are deduplicated, filtered by the minimum score, and limited by the max
     clips and duration settings. If no candidate passes the threshold, the job fails
     with a clear "no strong moments" message instead of producing filler clips.
   - A job returns at most **6 clips** and may return fewer than requested.

6. **Editing**
   - The renderer chooses a layout from the export mode, source aspect ratio, content
     type and detected faces: tracked crop, fill, or full frame over a blurred
     background.
   - For tracked layouts, sampled frames locate the main face or subject and create a
     smoothed focus path and optional gentle zoom.
   - When silence tightening is on, clear gaps longer than the configured threshold
     between spoken words are cut, up to a maximum of 35% of the clip. Captions and
     focus points are remapped to the new timeline so audio/video/caption sync stays
     intact. Clips with no word timings are not cut.

7. **Captions**
   - Captions are generated as an ASS subtitle file from word-level timestamps.
   - You can choose one of five styles. Captions can highlight keywords, highlight the
     current word with a small pop effect, or show one dynamic word at a time.
   - If **Add Captions to Clips** is OFF, no subtitle file is created and no subtitles
     are burned into the MP4. Transcription still runs for analysis and clip selection.

8. **Rendering and verification**
   - FFmpeg renders the final MP4 with H.264 High video, AAC audio at 192 kbps and 48 kHz,
     loudness normalization to about -14 LUFS, and fast-start metadata for web playback.
   - Sources without audio receive a silent stereo audio track.
   - Each output is checked with FFprobe for valid dimensions and readable media before
     it is saved.
   - Clips are stored in `output/<job_id>/`; metadata and scores are stored in SQLite.
   - Temporary render workspaces are removed unless **Keep temp files** is enabled.

9. **Results and regeneration**
   - The results page streams clips from the backend, so seeking works through HTTP
     Range requests.
   - **Regenerate** reuses the downloaded source and cached analysis, keeps the job
     options (including the caption setting), excludes previously selected ranges by
     default, and creates a new selection up to the max clips setting.

---

## Optional AI models and features

The core app works without any optional model setup. Whisper is required for speech
transcription and is downloaded automatically from Hugging Face on first use.

### Whisper speech models

Choose the model in Settings or in the job's advanced options:

| Model | General guidance |
| --- | --- |
| `tiny` | Fastest, lowest accuracy; useful for tests |
| `base` | Default balance of speed and accuracy |
| `small` | Better accuracy, slower on CPU |
| `medium` | Higher accuracy, much slower on CPU |
| `large-v3` | Best accuracy in the list, needs a strong machine and more disk/RAM |

The first use of a model downloads it into `models/whisper/` using the Hugging Face
cache format. No Hugging Face token is needed for these Faster-Whisper models. The
`models/` folder is excluded from Git. Once downloaded, transcription runs offline.

### Local LLM with Ollama (optional)

Ollama improves titles, descriptions, hashtags and captions, and can review top
candidates. It is not required.

1. Install Ollama from <https://ollama.com/>.
2. Pull a model, for example:

   ```powershell
   ollama pull llama3.2:3b
   ```

3. Make sure Ollama is running at <http://127.0.0.1:11434>.
4. In ClipForge AI, open **Settings -> Local AI**, enable **Enable local LLM**, set the
   Ollama URL and model name, and save.

If Ollama is not running or the model is missing, ClipForge AI uses rule-based analysis
and shows a note in the results page. The configured model does not have to be
`llama3.2:3b`; the app uses the configured model if installed, or another local model
when available.

### Transformers audio event classifier (optional)

This adds labels such as laughter, applause, cheering and shouting around strong audio
reaction peaks.

```powershell
.\.venv\Scripts\python.exe -m pip install transformers
```

Then enable **Audio classifier (optional)** in **Settings -> Local AI** and save. The
default model is `MIT/ast-finetuned-audioset-10-10-0.4593` and is downloaded from
Hugging Face the first time it is used. The first run can take time and needs disk space.
If the package or model is unavailable, analysis continues with acoustic signals and a
warning.

### MediaPipe face detection (optional)

MediaPipe can replace the OpenCV Haar cascade for face detection when your installed
MediaPipe version provides the `solutions.face_detection` API.

```powershell
.\.venv\Scripts\python.exe -m pip install mediapipe
```

No setting is required; ClipForge AI detects MediaPipe at startup and falls back to
OpenCV Haar cascade automatically if it is missing or incompatible.

### Optional requirements file

`requirements-optional.txt` lists the optional Python packages. Speaker diarization
with `pyannote.audio` is **not implemented in the current pipeline**; its Settings
toggle is a placeholder and does not change analysis. The optional packages are not
needed for the normal workflow. Install only the packages you plan to use, as shown
above.

---

## Settings overview

Settings are saved locally in SQLite and apply to future jobs. Per-job quick options on
the dashboard override saved defaults for that job only.

- **Processing:** Whisper model, compute device, processing quality, subtitle style,
  Add Captions to Clips, max clips, minimum viral score, min/max clip duration, remove
  silence, zoom effect.
- **Output:** export mode, max upload size, keep temp files, use past feedback.
- **Local AI:** enable local LLM, Ollama URL and model, LLM candidate count, audio
  classifier, diarization placeholder.
- **Score weights:** adjust the seven scoring weights. The Settings page shows the
  current total against 100.
- **Capabilities:** shows detected FFmpeg, Faster-Whisper, OpenCV, MediaPipe, Transformers,
  yt-dlp, Local LLM, GPU and free disk status.

---

## Troubleshooting common errors

### `[ERROR] Python was not found on PATH`

Install Python 3.12 or newer, select **Add python.exe to PATH** during setup, open a
new terminal and run `python --version`.

### `[ERROR] Node.js was not found on PATH`

Install Node.js 20.9 or newer from <https://nodejs.org/>, reopen the terminal and run
`node --version`.

### Python dependency installation fails

- Confirm `python --version` reports 3.12 or newer (3.13 tested) and use 64-bit Python.
- Upgrade pip and retry:
  ```powershell
  .\.venv\Scripts\python.exe -m pip install --upgrade pip
  .\.venv\Scripts\python.exe -m pip install -r requirements.txt
  ```
- A stable internet connection is needed for large packages such as PyTorch. Free disk
  space before retrying.
- Do not install `requirements-optional.txt` unless you need the optional features; it
  contains packages that may not support every Python version.

### Frontend dependency installation or build fails

- Confirm `node --version` is 20.9 or newer.
- Delete `frontend/node_modules` and retry:
  ```powershell
  cd frontend
  npm install
  npm run build
  ```
- Make sure port 3000 is free and no old ClipForge frontend window is still running
  before running a production build.

### "Backend is not reachable" in the browser

- Keep the backend command window open and confirm it is listening on port 8000.
- Open <http://127.0.0.1:8000/api/health>; it should return `{"status":"ok", ...}`.
- Check `frontend/.env.local` if you changed the API URL. The default is
  `http://127.0.0.1:8000`.
- Close old ClipForge windows if a previous backend is holding port 8000, then launch
  `START_CLIPFORGE.bat` again.

### `FFmpeg is not available`

- Reinstall the Python requirements so `static-ffmpeg` can provide the binaries:
  ```powershell
  .\.venv\Scripts\python.exe -m pip install -r requirements.txt
  ```
- Or install FFmpeg and FFprobe system-wide and add their `bin` folder to `PATH`.
- You can also set `FFMPEG_BINARY` and `FFPROBE_BINARY` to full executable paths.

### Whisper model download or load fails

- The first use needs internet access to Hugging Face. Check your connection, proxy or
  firewall, then retry.
- Choose a smaller model (`tiny` or `base`) in Settings.
- Make sure the drive holding `models/` has free space and is writable.
- If a model download was interrupted, remove the incomplete folder under
  `models/whisper/` and try again.

### Video URL download fails

- Use a public, finished single video link. Private, members-only, age-restricted,
  region-locked, DRM-protected, live and playlist links are not supported.
- Confirm the link works in a private browser window without logging in.
- Update yt-dlp if a site changed; then retry:
  ```powershell
  .\.venv\Scripts\python.exe -m pip install -U yt-dlp
  ```
- If the site still fails, upload the video file manually.

### No strong moments found

The minimum score or duration settings may be too strict for this video, or the video
may not contain strong candidates. Lower **Minimum viral score** or **Min clip
duration** in Settings, or try a video with more speech, reactions or action. The app
prefers returning no clips over returning weak filler clips.

### Rendering fails or is very slow

- Free disk space: the backend needs room for the source, analysis caches and rendered
  clips.
- Try the **Fast** quality preset.
- Convert unusual codecs to H.264 + AAC MP4 before uploading.
- Check the backend window for the FFmpeg error. You can enable **Keep temp files** in
  Settings for debugging, then turn it off again.

### GPU/CUDA errors

- ClipForge AI tries CUDA for transcription when available and falls back to CPU
  automatically. A CUDA warning does not stop the job.
- `requirements.txt` installs the default PyPI PyTorch build. Using an NVIDIA GPU
  requires compatible CUDA libraries and a matching PyTorch/CTranslate2 setup.
- To force CPU processing, set **Compute device** to `cpu` in Settings.

### Visual analysis stopped at the time limit

Visual analysis on long videos has a 20-minute safety limit. If it reaches the limit,
the job continues with partial visual data and adds a warning. Audio, speech and the
available visual frames are still used.

### Job was interrupted

If the backend closes while a job is processing, the job is marked failed with
`INTERRUPTED` on the next backend start. Open the job and click **Try again** or
**Regenerate** to run it again. Cached analysis is reused when it is still valid.

### A caption style looks different from expected

Caption styles use the fonts `Arial`, `Arial Black` and `Segoe UI`, which are normally
available on Windows. If a font is missing, FFmpeg/libass substitutes another font.
Install the font or use another style.

---

## Known limitations

- **Local single-user app.** There is no login, cloud sync, multi-user support or
  remote access control. It is designed to run on `127.0.0.1`.
- **One job at a time.** A single background worker processes the queue sequentially.
  Starting another job waits until the current job finishes.
- **Heuristic scores.** Scores from 0 to 100 rank moments using heuristics and optional
  local models. They are not predictions or guarantees of virality.
- **Fewer clips than requested.** Only moments above the score threshold are kept. A
  video can produce fewer clips than the max clips setting, or no clips at all.
- **CPU performance.** Transcription and rendering can be slow on CPU, especially with
  medium or large Whisper models and long videos. Visual analysis is capped at 20
  minutes and may return partial visual data on very long sources.
- **Public URL limits.** Only public, finished, non-DRM single videos are supported.
  Live streams and playlists are rejected. Site changes can break extraction until
  yt-dlp is updated.
- **No manual editor.** There is no timeline trimmer, manual clip boundary editor or
  caption text editor. You can regenerate clips, choose settings, keep/discard clips and
  download the results.
- **Captions depend on transcription.** Caption timing and wording come from
  Faster-Whisper word timestamps. Accuracy varies by language, audio quality and model
  size. There are five built-in styles and no custom font picker.
- **Speaker diarization is not implemented.** The Settings toggle and the
  `pyannote.audio` entry in `requirements-optional.txt` are placeholders for future
  work and do not affect clipping.
- **MediaPipe compatibility varies.** Optional MediaPipe face detection only works when
  the installed version provides `solutions.face_detection`; otherwise OpenCV Haar
  cascade is used.
- **Optional AI model size.** Ollama models and the Transformers audio classifier need
  extra disk space, RAM and download time. They are not bundled with this repository.
- **No publishing integration.** ClipForge AI downloads local MP4 and ZIP files. It does
  not upload or schedule posts to social platforms.
- **Windows is the primary target.** `START_CLIPFORGE.bat` and the documented
  installation steps target Windows 10/11. The Python and Node code can run on other
  systems with manual commands, but that path is not covered by the launcher.
- **Docker is optional.** Docker files are included for container use, but the Windows
  launcher is the primary supported setup.

---

## Future improvements

- Wire real speaker diarization into the pipeline, or remove the placeholder toggle.
- Add an editable clip timeline and caption editor.
- Add more caption styles, font choices and language-specific line rules.
- Support more URL platforms and add clearer guidance when yt-dlp extraction changes.
- Add batch jobs, parallel workers and resumable processing.
- Offer a GPU setup helper and broader hardware detection.
- Add an automated test suite and continuous integration checks.
- Add optional export presets and direct publishing integrations.
- Improve long-video performance and memory usage.
- Package a one-click Windows installer or portable build.

---

## Tests and development helpers

The repository does not currently include a formal pytest suite. It includes diagnostic
scripts for local verification:

- `tests/fixtures/demo_clip_source.mp4` is a synthetic 2.6 MB test video generated
  locally with spoken lines, pauses, motion and scene changes.
- `tests/make_fixture.py` rebuilds the fixture. It uses Windows `System.Speech` TTS and
  the project's FFmpeg.
- `tests/run_fixture_pipeline.py [whisper_model] [quality]` runs the full backend
  pipeline directly on the fixture and prints the job status, clip metadata and output
  paths. Defaults are `tiny` and `fast`.
- `tests/inspect_engine.py <job_id>` re-runs the moment engine on a cached job and lists
  candidate and selected scores.

Useful checks:

```powershell
# Python syntax check
.\.venv\Scripts\python.exe -m compileall backend ai_engine video_engine integrations tests

# Run the full local pipeline on the synthetic fixture
.\.venv\Scripts\python.exe tests\run_fixture_pipeline.py tiny fast

# Frontend production build (includes TypeScript checking)
cd frontend
npm run build
```

The default test run creates a new job in local storage and rendered clips in
`output/`. Delete the test job from Processing history when finished, or use temporary
`CLIPFORGE_*` directory environment variables to isolate test data.

---

## Optional Docker setup

Docker files are included as an optional alternative to the Windows launcher:
`Dockerfile.backend`, `frontend/Dockerfile` and `docker-compose.yml`. From the project
root, with Docker Desktop running:

```powershell
docker compose up --build
```

Then open <http://localhost:3000>. The compose file mounts `storage/`, `output/` and
`models/` from the project folder. Docker is not required for normal use and is not
validated by `START_CLIPFORGE.bat`.

---

## License

ClipForge AI source code is released under the **MIT License**. See [LICENSE](LICENSE).
Copyright (c) 2026 Suraj Mundhe.

This license applies only to the ClipForge AI source code in this repository.
Third-party libraries, dependencies, AI models, model weights, FFmpeg binaries, fonts
and other external components remain under their own licenses and terms. No third-party
AI model weights are included in the repository; Whisper, Ollama and optional classifier
models are downloaded separately by the user.
