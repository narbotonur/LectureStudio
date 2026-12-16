# Lecture Studio

Local-first desktop workspace for turning lectures into an organized study system.

[Download the Windows x64 release and the optional Chrome adapter](https://github.com/narbotonur/LectureStudio/releases/tag/v1.0.0).

## Local lecture library and speaker analysis

On **Home**, choose **Set up recording**, **Import audio**, or **Open lecture library**. The
**Quick guide** walks through recording, checking the transcript, and reopening your work. **Lectures**
contains Notes, Transcript, Flashcards, Review, and file tools. **Plan** contains schedules,
deadlines, and Campus Radar. **Study** contains the timer, grades, routines, and interactive labs.

Open **Lectures → Library** to search archived transcripts, notes and cards. Lecture details, edits
and audio links are saved per lecture. In **Transcript**, double-click a
passage to play its recording from that time. Right-click a passage to edit its text or change its
speaker. **Lectures → Tools → Open revision history** opens the local edit history.

Use **Test audio** beside the recording controls to record and play a five-second sample from the
selected source. The **Local models** tab can prepare the configured Whisper model and install the
optional speaker models. Studio also accepts an existing local model folder.

In **Transcript**, choose a speaker to see their passages, play a short voice sample, rename a group
or merge duplicate groups. Use **Unassigned** and **Overlapping speech** to review passages that
need attention. Select one or more passages and click **Assign** to correct their label. See the
[speaker model setup](packaging/DIARIZATION.md) for supported runtimes and manual installation.

Press **Ctrl+F** in **Transcript** to find phrases in the visible passages. **F3** moves to the
next match and **Shift+F3** moves back. The player marks the current passage and offers speeds
from **0.5× to 2×**. Use **Bookmarks** to name the current audio position or a selected passage.
Bookmarks are saved with the lecture. Jumping from a bookmark preserves the playback state.

Back up the whole per-user profile folder while Studio is closed before upgrading. Version 1
transcripts reopen in Studio 0.9 and are saved in version 2 on editing. If an old transcript has no
audio link, choose **Link audio** and select the original file. Restore the profile backup to use
the older app with the previous data format.

## Practice, phone files, and personal tools

- **Lectures → Tools → Practice from sources** uses selected lectures, text-readable PDFs,
  PowerPoint, Word, or text files. Answer each question, reveal its source quote, and retry missed
  questions. Practice uses excerpts. Select Ollama with the Llama 3.2 model for on-device
  generation, or explicitly choose Gemini to send the selected excerpts to that provider.
- **Lectures → Tools → Draw on lecture slides** opens a blank canvas or an attached PDF/image.
  Draw while recording, or seek to a point in stored audio before drawing. **Reveal ink with
  audio** follows annotated pages and shows strokes as playback reaches them.
- **Plan → Export calendar** saves local classes and open deadlines from the selected date range
  as an iCalendar snapshot for another calendar app.
- **Lectures → Tools → Receive files from phone** opens a temporary upload link and QR code.
  Use the same trusted Wi-Fi or hotspot. Received recordings can go straight to transcription
  and supported documents can go straight to practice. The receiver stops when the inbox closes.
- **Settings → Application activity** optionally measures foreground app time while Studio is open.
  It stores app names and daily totals on this computer.
- **Settings → Personal budget** imports selected CSV statements with a signed amount column, lets
  you categorize transactions, and compares spending with monthly limits per currency.

## Hackathon development branch

**Hackathon release** [v0.8.0 for Windows and Chrome](https://github.com/narbotonur/LectureStudio/releases/tag/v0.8.0).
For the new-work disclosure, reproducible demo and submission copy, start with the
[hackathon reviewer guide](docs/HACKATHON_SUBMISSION.md). Use source tag `v0.8.0`
to reproduce this release; `main` can still point to the pre-hackathon baseline.

The `meta-hackathon` branch adds a timestamped lecture-to-action workflow:
transcript → verified source quotes → Review → approved local deadlines and study
actions → Today. New work is measured against tag `pre-hackathon-baseline`
(`f2fd428`); the original lecture recorder, trackers and calendar predate the event.

- Today combines the loaded schedule, reviewable study suggestions and routines.
- Campus Radar watches selected NU WeBWorK courses through an optional local Chrome
  extension, records source-backed assignment changes and requests Windows alerts.
  Keep Chrome, a signed-in course tab and the explicitly enabled desktop receiver
  running. See [setup and boundaries](browser/campus-radar/README.md) and
  [implementation evidence](docs/CAMPUS_RADAR_IMPLEMENTATION.md). Gmail and advance
  deadline reminders are not connected yet.
- Review uses Muse Spark with a Meta Model API key supplied in Settings → Accounts and setup.
  Quote/timestamp checks establish where the text was transcribed; the user checks
  ASR accuracy and the model's interpretation before approving.
- Optional Muse Voice sends selected audio to Meta. Local Whisper remains the default
  and fallback; Russian and Kazakh are not in Meta Voice's evaluated language list.
- Recording saves audio while a cold local model prepares. Automatic legacy notes
  are disabled by default, so a completed transcript is available immediately.
  Timestamped transcripts are saved locally and reopen through Lectures → Library.
- Routines support busy-day minimums, normal and ideal goals, separate durations,
  context anchors and quick check-ins. Existing records migrate additively.
- Academics accepts inline scores such as `17/20` or `85%` and has a what-if preview.

Try the isolated fictional Review demo: `python tools/demo_lecture_actions.py`.
Run the complete offline workflow and capture previews:
`python tools/capture_hackathon.py`. These use fixed model responses and temporary
profiles; they are not live Meta demonstrations.

The daily delivery plan and work ownership are in [HACKATHON_WORK.md](docs/HACKATHON_WORK.md).
See [transcription validation](docs/review_artifacts/TRANSCRIPTION.md) for the
measured local fixture, diagnosed CUDA limitation and remaining live checks.

Lecture Studio records and transcribes classes, turns raw material into notes and
flashcards, and keeps planning, grades, habits, deadlines, and focused study time
in one calm desktop app. It is a standalone project: the old voice assistant is
not required or started.

<p align="center">
  <img src="docs/assets/lecture-studio-demo.gif" alt="Lecture Studio demo" width="920">
</p>

## What it does

- Records a microphone or supported phone audio source with a live level meter.
- Transcribes locally with `faster-whisper`; AI note generation is optional.
- Combines a transcript, personal highlights, and slide analysis into study notes.
- Creates flashcards and exam-preparation guides from PDF, PPTX, DOCX, and images.
- Shows a Google Calendar-style weekly schedule and tracks focused study sessions.
- Tracks course components, target grades, credit-weighted GPA, and study habits.
- Builds a review-first weekly plan around classes, prayer times, Jumuah, habits,
  grade gaps, and confirmed deadlines.
- Detects Teams, Zoom, and Google Meet sessions from a quiet background watcher.
- Checks GitHub Releases and downloads verified Windows or macOS updates.

<table>
  <tr>
    <td width="50%"><img src="docs/assets/studio-notes.png" alt="Recording and study notes"><br><sub>Recording and study notes</sub></td>
    <td width="50%"><img src="docs/assets/weekly-planner.png" alt="Constraint-aware weekly planner"><br><sub>Constraint-aware weekly planner</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/gpa-tracker.png" alt="Course and GPA tracker"><br><sub>Course and GPA tracker</sub></td>
    <td width="50%"><img src="docs/assets/habit-tracker.png" alt="Habit tracker"><br><sub>Habit tracker</sub></td>
  </tr>
</table>

All screenshots are generated from a fictional, temporary profile by
[`tools/capture_portfolio.py`](tools/capture_portfolio.py). No personal calendar,
recording, account, or university data is used.

## Privacy by design

Personal data lives outside the repository:

- Windows: `%LOCALAPPDATA%\Annie\LectureStudio`
- macOS: `~/Library/Application Support/Annie/LectureStudio`
- Development override: `ANNIE_DATA_DIR=/absolute/path/outside/the/repository`

Recordings, databases, generated notes, model weights, private Moodle calendar
URLs, API keys, and Google OAuth credentials are ignored by Git and excluded from
release staging. Credentials are protected with Windows DPAPI or macOS Keychain.
Google Calendar, Moodle preview, prayer-time lookup, and optional AI features are
the only network-facing integrations; the core trackers work locally.

Run the repository audit before publishing:

```powershell
python tools/audit_public_repo.py
```

## Install

The simplest installation is a matching package from
[GitHub Releases](https://github.com/narbotonur/LectureStudio/releases).

- Windows: download `LectureStudio-Windows-*.zip`, extract it, and run the app.
- Apple Silicon Mac: download the `arm64` DMG.
- Intel Mac: download the `x86_64` DMG.

macOS builds are currently unsigned and not notarized. Review the release notes
and follow [`packaging/MACOS.md`](packaging/MACOS.md) for Gatekeeper, microphone,
screen-capture, and Keychain permissions. Each user connects their own Google
account and supplies their own credentials; credentials must never be shared.

### Run from source

Windows (Python 3.14):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r packaging/requirements-studio.txt
.\run_studio.bat
```

macOS (Python 3.12):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r packaging/requirements-macos.txt
python tools/build_macos_audio.py
python lecture_studio_entry.py
```

Useful modes:

```text
python lecture_studio_entry.py                 Open Studio
python lecture_studio_entry.py --watch         Quiet meeting and lecture watcher
python lecture_studio_entry.py --prayer-widget Optional desktop prayer widget
python lecture_studio_entry.py --self-test     Isolated offline diagnostics
```

## Architecture

```mermaid
flowchart LR
    E[Desktop entry points] --> R[Single-instance router]
    R --> UI[PyQt5 workspace]
    R --> W[Quiet watcher]
    UI --> S[Recording and transcription]
    UI --> P[Planning and study tools]
    UI --> I[Optional integrations]
    W --> R
    S --> D[(Private local profile)]
    P --> D
    I --> D
    I --> G[Google Calendar / Moodle / AI APIs]
```

The application separates UI pages, domain services, OS integrations, and
private profile storage. The watcher routes a detected meeting to the existing
Studio process instead of opening a duplicate window. See
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for module boundaries, data flow,
security decisions, and platform-specific code.

## Development and releases

```powershell
python tools/check_studio.py
python tools/capture_portfolio.py
python tools/build_studio_release.py --stage-only
python tools/build_studio_release.py
python tools/build_studio_macos.py --source-only
```

Windows packages are built on Windows. Native macOS bundles and DMGs are built on
macOS through the manual GitHub Actions workflow. Both builders create SHA-256
files used by the in-app updater. Publishing steps are documented in
[`packaging/UPDATES.md`](packaging/UPDATES.md).

The test suite always uses a temporary profile. Do not point tests or demo tools
at an authenticated profile. Before opening a pull request, run the full check and
the public-repository audit.

## Portfolio demo

[`docs/DEMO.md`](docs/DEMO.md) contains a 60-90 second walkthrough, recording
checklist, and a concise project description suitable for a portfolio page.

## Status

Lecture Studio is an actively developed student project. The Windows path is the
most exercised; macOS packaging is tested in CI, while microphone permissions and
hardware behavior still need validation on real Macs. Planning and GPA values are
estimates, not official academic records.
