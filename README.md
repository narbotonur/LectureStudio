<div align="center">

# Lecture Studio

**Local-first desktop workspace that turns lectures into notes, FSRS flashcards, verified study actions, and a prayer-aware weekly plan — wrapped in Calm Glass 2.0.**

[![Download Release](https://img.shields.io/badge/Release-Windows%20x64%20%26%20Chrome%20Adapter-6366F1?style=for-the-badge)](https://github.com/narbotonur/LectureStudio/releases/tag/v2.0.0)
[![Local-First](https://img.shields.io/badge/Privacy-Local--First%20Storage-10B981?style=for-the-badge)](#privacy-by-design)
[![Themes](https://img.shields.io/badge/UI-4%20Calm%20Glass%20Themes-818CF8?style=for-the-badge)](#4-switchable-calm-glass-themes)

<br>

<img src="docs/assets/lecture-studio-demo.gif" alt="Lecture Studio Calm Glass 2.0 walkthrough" width="920">

<sub>Animated tour across the Calm Glass workspace — generated strictly from a temporary, fictional demo profile.</sub>

</div>

---

## Visual Feature Overview

### 1. Daily Focus, `Ctrl+K` Navigation & Startup Greeting

Lecture Studio opens with a gentle **"Say Bismillah to start your day"** greeting, routes quickly through a frameless **`Ctrl+K` Command Palette**, and centers your day around classes, upcoming deadlines, daily routines, and protected prayer blocks.

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/home-today.png" alt="Home and Today dashboard"><br>
      <sub><strong>Home &amp; Today Dashboard</strong> — One glance at pending findings, open deadlines, protected prayer blocks, and daily routines.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/bismillah-intro.png" alt="Say Bismillah welcome card"><br>
      <sub><strong>Bismillah Intro Card</strong> — Animated startup greeting showing the date and next obligatory prayer time.</sub>
      <br><br>
      <img src="docs/assets/command-palette.png" alt="Frameless Ctrl+K Command Palette"><br>
      <sub><strong>Ctrl+K Command Palette</strong> — Instant jump across screens, lectures, transcripts, deadlines, and themes.</sub>
    </td>
  </tr>
</table>

---

### 2. Local Lecture Capture, Speaker Transcript & Quote-Verified Action Review

Record lectures via microphone, dual-source capture, or phone upload (Wi-Fi QR inbox) with a live signal meter. Transcribe locally with `faster-whisper`, double-click passages to seek audio, mark exam hints, extract study notes, and approve deadlines/tasks backed by exact transcript quotes before they enter your schedule.

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/studio-notes.png" alt="Lectures split workspace with notes, highlights and speaker transcript"><br>
      <sub><strong>Split Notes &amp; Speaker Transcript</strong> — Live playback speed (0.5×–2×), speaker labels, searchable transcript, flags, highlights, and one-click flashcards.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/review-actions.png" alt="Review lecture actions with verified source quotes"><br>
      <sub><strong>Quote-Verified Action Review</strong> — Inspect exact transcript timestamps and confidence scores before approving tasks or deadlines into Today.</sub>
    </td>
  </tr>
</table>

- **Tools &amp; Interactive Capture:** Annotate PDF/image slides with ink synchronized to audio timestamps (**Reveal ink with audio**), generate interactive practice quizzes from lectures/PDF/PPTX/DOCX (local Ollama Llama 3.2 or opt-in Gemini), search archived lectures in **Library**, and import phone audio via temporary Wi-Fi QR upload.
- **Audio &amp; Diarization:** Test 5-second audio samples inline, run **Local models** setup for Whisper and speaker separation, rename or merge speaker clusters, and keep edit revision history per lecture. See [speaker model setup](packaging/DIARIZATION.md) and [transcription benchmarks](docs/review_artifacts/TRANSCRIPTION.md).

---

### 3. Flashcards Studio (`FSRS`, `{{c1::cloze}}`, Type-Answer &amp; Quizzes)

Create basic or `{{c1::cloze}}` decks directly inside Lecture Studio, import/export TSV, and review using built-in **FSRS spaced repetition**, **Type-Answer Recall**, **Multiple-Choice Quiz**, **Cram**, or **Weak cards** filtering.

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/flashcards-studio.png" alt="Flashcards Studio deck builder and cloze creator"><br>
      <sub><strong>Flashcards Studio &amp; Quick Card Maker</strong> — Deck mastery progress, due streaks, inline <code>{{c1::cloze}}</code> authoring, tags, and search filter.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/flashcards-fsrs.png" alt="FSRS spaced repetition flip review"><br>
      <sub><strong>FSRS Flip Review</strong> — Dynamic interval scheduling (<code>Again / Hard / Good / Easy</code>) with hints and one-step undo.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/flashcards-type.png" alt="Type-answer active recall mode"><br>
      <sub><strong>Type-Answer Recall</strong> — Active typing verification with instant similarity feedback before grading.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/flashcards-quiz.png" alt="Multiple choice quick quiz mode"><br>
      <sub><strong>Multiple-Choice Quick Quiz</strong> — Smart distractors generated automatically from your deck cards.</sub>
    </td>
  </tr>
</table>

---

### 4. Deep Focus Timer, 100% Local Ambient Audio, GPA Simulator, Routines &amp; Exams Hub

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/gpa-tracker.png" alt="Study timer and Course GPA what-if simulator"><br>
      <sub><strong>Focus Ring &amp; GPA What-If Simulator</strong> — Track real study hours synced to Schedule and preview semester GPA impact in real time.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/study-ambient-audio.png" alt="Local ambient focus soundscape and prayer break nudge"><br>
      <sub><strong>100% Local Ambient Audio &amp; Prayer Break Nudge</strong> — Real-time synthesized <strong>Brown Noise</strong>, <strong>Soft Rain</strong>, and <strong>Pink Noise</strong> (<code>numpy</code> + <code>sounddevice</code>) paired with gentle pre-prayer break cues.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/exams-insights.png" alt="Exams countdown readiness, activity heatmap and Mistake Notebook"><br>
      <sub><strong>Exams &amp; Insights Hub</strong> — 20-week review activity heatmap, exam readiness progress bars, and a <strong>Mistake Notebook</strong> that converts errors directly into flashcards.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/habit-tracker.png" alt="Daily routines tracker with minimum and ideal goals"><br>
      <sub><strong>Daily Routines Tracker</strong> — Set busy-day minimums, normal goals, and ideal targets anchored around prayers and daily schedules.</sub>
    </td>
  </tr>
</table>

---

### 5. Prayer-Aware Schedule, Constraint Planner &amp; Campus Radar

<table>
  <tr>
    <td width="34%" align="center">
      <img src="docs/assets/weekly-planner.png" alt="Today constraint-aware planner"><br>
      <sub><strong>Constraint-Aware Planner</strong> — Suggests study blocks around classes, deadlines, and protected prayer times.</sub>
    </td>
    <td width="33%" align="center">
      <img src="docs/assets/weekly-schedule.png" alt="Weekly Schedule calendar view"><br>
      <sub><strong>Weekly Schedule</strong> — Unified view of classes, study sessions, deadlines, and prayer blocks with <code>.ics</code> export.</sub>
    </td>
    <td width="33%" align="center">
      <img src="docs/assets/campus-radar.png" alt="Local Campus Radar for WeBWorK updates"><br>
      <sub><strong>Campus Radar</strong> — Watches signed-in NU WeBWorK tabs through the optional Chrome adapter and records assignment changes locally.</sub>
    </td>
  </tr>
</table>

---

### 6. Floating Mini Dock, Refined Glass Prayer Widget &amp; Calm Glass Alerts

Minimize Lecture Studio into a non-taskbar **Floating Companion Dock** featuring a pixel-centered **Halo Orb**, live circular **Focus Timer progress arc**, quick **Pause/Resume** and **Ambient Audio** toggles, live recording level meter, and instant university portal shortcuts (**Moodle**, **Registrar**, **MyNU**, **LibCal**). Pair it with the standalone **Refined Glass Prayer Widget** and frameless notifications.

<table>
  <tr>
    <td width="52%" align="center">
      <img src="docs/assets/floating-dock.png" alt="Floating Companion Dock layouts, centered Halo Orb and live focus timer"><br>
      <sub><strong>Floating Mini Dock &amp; Halo Orb</strong> — 3 switchable layouts (<em>Velvet Two-Tier</em>, <em>Ultra-Slim Capsule</em>, <em>Compact Badge</em>), automatic vertical edge rail docking, and live Focus Timer progress ring.</sub>
    </td>
    <td width="48%" align="center">
      <img src="docs/assets/prayer-widget.png" alt="Refined Glass desktop prayer widget in 4 styles and 4 themes"><br>
      <sub><strong>Refined Glass Desktop Prayer Widget</strong> — 4 layouts (<em>Aurora</em>, <em>Focus</em>, <em>Horizon Sky Arc</em>, <em>Ribbon</em>) across 4 glass themes with AlAdhan calculation &amp; desktop pinning.</sub>
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <img src="docs/assets/calm-glass-notifications.png" alt="Calm Glass meeting detection, class countdown and pre-prayer wudu alerts" width="760"><br>
      <sub><strong>Calm Glass Floating Alerts</strong> — Quiet Zoom/Teams/Meet detection prompt, 10-minute class alerts, and configurable pre-prayer wudu reminders.</sub>
    </td>
  </tr>
</table>

---

### 7. 4 Switchable Calm Glass Themes &amp; Live Customization

Switch themes (**Midnight Glass**, **Obsidian Emerald**, **Warm Dusk**, **Daylight Paper**), floating dock styles, and **Harmonic Portal Icon** packs (*Duotone Glass*, *Frosted Gem*, *Adaptive Mono*) live in Settings without restarting.

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/theme-midnight.png" alt="Midnight Glass theme"><br>
      <sub><strong>Midnight Glass</strong> — Deep indigo glass (default dark).</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/theme-emerald.png" alt="Obsidian Emerald theme"><br>
      <sub><strong>Obsidian Emerald</strong> — Calm forest-slate glass.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/assets/theme-dusk.png" alt="Warm Dusk theme"><br>
      <sub><strong>Warm Dusk</strong> — Plum backdrop with amber accents.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/assets/theme-paper.png" alt="Daylight Paper light theme"><br>
      <sub><strong>Daylight Paper</strong> — High-legibility crisp light theme.</sub>
    </td>
  </tr>
  <tr>
    <td width="34%" align="center">
      <img src="docs/assets/exams-paper.png" alt="Exams and Insights Hub in Daylight Paper theme"><br>
      <sub><strong>Light Mode Study Hub</strong> — All charts and flashcards adapt automatically.</sub>
    </td>
    <td width="33%" align="center">
      <img src="docs/assets/settings-dock-picker.png" alt="Settings Floating Dock and Icon Pack selector"><br>
      <sub><strong>Live Dock &amp; Icon Picker</strong> — Switch themes, dock layouts, and icon packs live.</sub>
    </td>
    <td width="33%" align="center">
      <img src="docs/assets/settings-tools.png" alt="Reminders, Prayer Widget launcher, Application Activity and Budget tools"><br>
      <sub><strong>Personal Tools &amp; Alerts</strong> — Bismillah toggle, prayer lead time, app activity, and CSV budget snapshot.</sub>
    </td>
  </tr>
</table>

---

## Privacy by Design

Personal data always stays outside the repository:

- **Windows:** `%LOCALAPPDATA%\Annie\LectureStudio`
- **macOS:** `~/Library/Application Support/Annie/LectureStudio`
- **Custom override:** `ANNIE_DATA_DIR=/absolute/path/outside/the/repository`

Recordings, SQLite databases, transcripts, generated flashcards, private Moodle calendar URLs, OAuth tokens, and API keys are gitignored and excluded from release staging. Credentials are encrypted via Windows DPAPI or macOS Keychain. Only Google Calendar sync, Moodle `.ics` preview, AlAdhan prayer lookup, and opt-in cloud AI features touch the network; all core studio workflows, flashcards, focus timer, and ambient audio synthesis run 100% locally.

Run the public-repository leak &amp; privacy audit before publishing:

```powershell
python tools/audit_public_repo.py
```

---

## Architecture

```mermaid
flowchart LR
    E[Desktop entry points] --> R[Single-instance router]
    R --> UI[PyQt5 Calm Glass workspace]
    R --> DOCK[Floating StudioDock &amp; Halo Orb]
    R --> W[Quiet meeting watcher]
    R --> PW[Standalone Prayer Widget]
    UI --> S[Local recording, Whisper &amp; Flashcards]
    UI --> A[Local numpy/sounddevice Ambient Audio]
    UI --> P[Planner, GPA, Habits &amp; Exams Hub]
    UI --> I[Optional Calendar / Campus Radar / AI]
    W --> R
    S --> D[(Private per-user profile)]
    P --> D
    I --> D
    I --> G[Google Calendar / Moodle / AlAdhan / AI APIs]
```

The codebase cleanly separates PyQt5 views, domain services, platform audio/window integrations, and private user profile storage. For deeper architectural and branch notes, see:

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — module boundaries, security model, and storage design
- [`docs/HACKATHON_SUBMISSION.md`](docs/HACKATHON_SUBMISSION.md) — `meta-hackathon` branch disclosures, quote verification, and reproducible demos
- [`browser/campus-radar/README.md`](browser/campus-radar/README.md) &amp; [`docs/CAMPUS_RADAR_IMPLEMENTATION.md`](docs/CAMPUS_RADAR_IMPLEMENTATION.md) — Chrome extension architecture
- [`packaging/PRAYER_WIDGET.md`](packaging/PRAYER_WIDGET.md) &amp; [`docs/DEMO.md`](docs/DEMO.md) — prayer widget guide and walkthrough checklist

---

## Install &amp; Run

### Prebuilt Releases

Download matching packages from [GitHub Releases](https://github.com/narbotonur/LectureStudio/releases):

- **Windows:** download `LectureStudio-Windows-*.zip`, extract it, and run the app.
- **Apple Silicon Mac:** download the `arm64` `.dmg`.
- **Intel Mac:** download the `x86_64` `.dmg`.

macOS builds are currently unsigned and not notarized; see [`packaging/MACOS.md`](packaging/MACOS.md) for Gatekeeper, microphone, screen recording, and Keychain notes.

### Run from Source

**Windows (Python 3.14):**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r packaging/requirements-studio.txt
.\run_studio.bat
```

**macOS (Python 3.12):**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r packaging/requirements-macos.txt
python tools/build_macos_audio.py
python lecture_studio_entry.py
```

**Launch modes:**

```text
python lecture_studio_entry.py                 Open Lecture Studio
python lecture_studio_entry.py --watch         Quiet meeting and lecture watcher
python lecture_studio_entry.py --prayer-widget Optional desktop prayer widget
python lecture_studio_entry.py --self-test     Isolated offline diagnostics
```

---

## Development &amp; Packaging

```powershell
python tools/check_studio.py
python tools/audit_public_repo.py
python tools/capture_portfolio.py
python tools/build_studio_release.py --stage-only
python tools/build_studio_release.py
python tools/build_studio_macos.py --source-only
```

- Tests and preview renderers always operate on isolated temporary directories (`ANNIE_DATA_DIR` / `TemporaryDirectory`) and never mutate a personal profile.
- Windows releases are packaged natively on Windows; macOS `.app`/`.dmg` artifacts are built on macOS via GitHub Actions with SHA-256 checksums for the in-app updater (see [`packaging/UPDATES.md`](packaging/UPDATES.md)).

---

## Status

Lecture Studio is an actively developed local-first student suite. The Windows workflow is the most heavily exercised path; macOS CI builds are automated while hardware audio permissions continue to evolve. Schedule estimates, readiness percentages, and What-If GPA figures are planning aids rather than official university records.
