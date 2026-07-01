# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Run the app
python main.py

# Install dependencies
pip install -r requirements.txt

# Quick test — fetch info for a URL (no GUI)
python -c "from downloader import Downloader; d=Downloader(); info=d.fetch_info('URL', cookies_from='firefox'); print(info.title, len(info.formats), 'format groups')"

# Quick test — download a video (no GUI)
python -c "from downloader import Downloader; d=Downloader(); d.download('URL', 'G:/Downloads', group_key='360', ext_pref='mp4', cookies_from='firefox')"

# Run tests (if added)
python -m unittest discover tests
```

## Architecture Overview

Four modules, single responsibility:

```
main.py              → entry point, imports + runs App
app.py (~1290 lines) → GUI (tkinter/ttk), 4-tab Notebook, settings/history persistence
downloader.py        → yt-dlp Python API wrapper (VideoInfo, FormatGroup, Downloader)
queue.py             → task lifecycle + concurrency control (DownloadTask, DownloadQueue, TaskStatus)
```

### Module Boundaries

| Module | Owns | Never touches |
|--------|------|---------------|
| `app.py` | UI widgets, settings.json, history.json, threading orchestration | yt-dlp directly, download logic |
| `downloader.py` | yt-dlp YoutubeDL instances, format classification, progress hooks | UI, file I/O beyond output files |
| `queue.py` | Task list, semaphore-based concurrency, pause/resume/cancel state | yt-dlp, UI |

`app.py` bridges them: it spawns threads that call `downloader.download()`, registers tasks with the queue, and uses `root.after()` to push UI updates back to the main thread.

## Critical Environment Details

- **ffmpeg** is required for format merging. Installed via winget at:
  `C:\Users\Michael\AppData\Local\Microsoft\WinGet\Links`
  Set via `ydl_opts['ffmpeg_location']` in `downloader.py` download method.

- **Node.js** is required for yt-dlp's YouTube n-challenge solver. Both `fetch_info()` and `download()` must pass `'js_runtimes': {'node': {}}` to every `YoutubeDL` instance. This is the most common bug — the dict uses `{}` (runtime → config dict), not `[]` (list).

- **Browser cookies** are required for age-restricted or bot-protected videos. Use `'cookiesfrombrowser': ('firefox',)` — NOT `'cookiefile': 'firefox'`. Supported browsers: firefox, chrome, edge, brave, opera, safari.

- **Pillow** is needed for thumbnail display in the GUI (`pip install pillow`).

## Key Data Flow: Fetch → Download

1. `App._fetch_info()` (triggered by URL paste or button click, debounced 400ms via `StringVar.trace_add('write')`)
2. Runs in a daemon thread: calls `Downloader.fetch_info(url, cookies_from, proxy)`
3. Returns a `VideoInfo` object containing `formats` (list of `FormatGroup`)
4. `App._on_info_fetched()` updates UI: title labels, thumbnail (PIL), quality combobox
5. User clicks download → `App._start_download()` creates `DownloadTask` via `Queue.add_task()`
6. `App._process_queue()` checks semaphore, calls `App._execute_task()`
7. `_execute_task()` spawns a daemon thread calling `Downloader.download()` with progress/status callbacks
8. Callbacks update the `DownloadTask` fields; `App._schedule_poll()` (every 300ms via `root.after()`) reads those fields and updates the UI progress bar

## Key Patterns & Pitfalls

### yt-dlp `js_runtimes` MUST be in both fetch_info AND download

`fetch_info()` uses `_get_base_opts()` which includes it. `download()` builds its own `ydl_opts` dict — it MUST also include `'js_runtimes': {'node': {}}`. Missing it causes "Requested format is not available" at download time even though fetch works fine.

### Format selector logic

```python
audio  → 'bestaudio[ext={fmt}]/bestaudio'
best   → 'bestvideo+bestaudio/best'
N      → f'bestvideo[height<={N}]+bestaudio/best[height<={N}]/best'
```

Format classification groups raw formats into: best, 2160, 1440, 1080, 720, 480, 360, audio.

### Thread safety

- yt-dlp calls run in daemon threads — never touch tkinter widgets from these threads
- UI updates go through `root.after(0, lambda: ...)` to the main thread
- `Downloader._cancel_events` uses `threading.Lock` for concurrent access
- `DownloadQueue` uses `threading.Lock` + `threading.Semaphore(max_concurrent)`
- `DownloadTask._pause_event` is a `threading.Event` for pause/resume signaling

### Queue concurrency

`DownloadQueue` uses a Semaphore to cap concurrent downloads (default 2, configurable 1-5). `_process_queue()` pops waiting tasks up to the limit. When a task completes/fails/cancels, `_process_queue()` is called again to start the next waiting task.

### Settings persistence

- `settings.json`: flat key-value, schema in `DEFAULT_SETTINGS` (app.py:19-34)
- `history.json`: array of records, max 200 entries, each with timestamp/title/url/quality/format/size/path/filename
- Both auto-created on first run

### Cancellation flow

- UI calls `Downloader.cancel(task_id)` which sets a `threading.Event`
- The progress hook checks `cancel_event.is_set()` and raises Exception if cancelled
- `download()` catches the exception and returns False
- Queue updates task status to CANCELLED
