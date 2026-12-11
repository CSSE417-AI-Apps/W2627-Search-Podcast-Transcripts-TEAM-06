# Phase 0: Command line search

## Step 2: Download (`s2_download.py`)

For every episode in `data/<folder_name>/episodes.json`, downloads **one** of:

- its **VTT transcript** to `data/<folder_name>/raw_transcripts/<id>.vtt`, if the episode has a `vtt_url`, or
- its **audio** to `data/<folder_name>/audio/<id>.<ext>`, otherwise. The extension comes from `audio_type` (`audio/mpeg` → `.mp3`, `audio/x-m4a` → `.m4a`, ...).

`<id>` is the episode's `id` from `episodes.json`, for example `overunderrated-fe83147f`. Step 3 (Transcribe) reads these files.

### Before you run it

Run step 1 first, so that each podcast has an `episodes.json`:

```
python phase_0_command_line_search/s1_discover.py
```

Run the commands from the repo root. The script only uses the Python standard library, so there is nothing to install.

### Usage

```
python phase_0_command_line_search/s2_download.py [podcast] [--limit N] [--force]
```

| Argument | Meaning |
|---|---|
| `podcast` (optional) | Download only this podcast: its `folder_name` in `data/podcasts.json`, e.g. `tech-wont-save-us`. Without it, every podcast in `podcasts.json` is downloaded. An unknown name prints the valid names and stops. |
| `--limit N` | Download at most **N files in total**. With several podcasts, they take turns (one episode from each, then the next from each, ...), so N is split across them. Skipped episodes don't count toward N. |
| `--force` | Download again even if the audio, VTT or finished transcript already exists. You rarely need this. |

The list of podcasts always comes from `data/podcasts.json`. A folder in `data/` that isn't listed there is ignored.

### Examples

```
# Test run: 2 episodes of one podcast
python phase_0_command_line_search/s2_download.py tech-wont-save-us --limit 2

# One episode from each of 4 podcasts
python phase_0_command_line_search/s2_download.py --limit 4

# Everything that hasn't been downloaded yet
python phase_0_command_line_search/s2_download.py

# See what's already on disk without downloading anything
python phase_0_command_line_search/s2_download.py --limit 0
```

### What it prints

One line per file, then a summary table for **this run**:

```
tech-wont-save-us: 375 episodes, 375 to download, 0 already have files

Downloading 2 files

[1/2] tech-wont-save-us why-the-internet-feels-like-its-falling-apart-w-ti-9076a4a8 (vtt) 106 KB
[2/2] tech-wont-save-us elon-musks-autopilot-put-profit-before-safety-w-ed-fda7fdfc (vtt) 111 KB

podcast            episodes  downloaded  skipped  failed
--------------------------------------------------------
tech-wont-save-us       375           2        0       0

Run time: 0:00:00
Downloaded this run: 0.000 GB
```

- **downloaded**: files fetched in this run.
- **skipped**: episodes that already had a file before this run started.
- **failed**: downloads that failed, plus episodes with no `vtt_url` and no `audio_url`.

With `--limit`, these columns don't add up to `episodes`: the episodes left for a later run aren't counted. The script exits with code 1 if anything failed.

### It never redoes work

Before downloading an episode, the script checks two things, in this order:

1. `data/<folder_name>/transcripts/<id>.json` exists → step 3 already finished this episode, so it's skipped.
2. `audio/<id>.*` or `raw_transcripts/<id>.vtt` exists → already downloaded, so it's skipped.

Check 1 matters on a team. Audio and VTT files are not committed, so after you pull a teammate's transcripts, your `audio/` folder is still empty. The committed transcript is what keeps you from downloading those episodes again.

### If a run stops partway

**Run the same command again, without `--force`.** Finished files are skipped and everything else is downloaded.

Each file is first downloaded to `<name>.part`, then renamed once every byte has arrived. A half-finished file is therefore never mistaken for a finished one. If a run is cut off, any leftover `.part` file is overwritten on the next run.

One bad download (bad URL, timeout) doesn't stop the run: it's printed, counted as failed, and tried again on the next run.

### Long runs

Downloading everything takes hours and many GB (Joe Rogan alone is about 2,800 episodes of audio). Run it so it keeps going and saves a log.

<!-- TODO: compare with the long-run commands in Part C of the Daily Quiz 08 handout -->

**macOS / Linux**, in the background, logging to a file:

```
nohup python -u phase_0_command_line_search/s2_download.py > download.log 2>&1 &
tail -f download.log        # watch progress; Ctrl+C stops watching, not the download
```

On a Mac, add `caffeinate -i` in front of `python` to keep the laptop from sleeping during the run.

**Windows (PowerShell)**, showing output and saving it to a log:

```
python -u phase_0_command_line_search/s2_download.py 2>&1 | Tee-Object -FilePath download.log
```

`-u` turns off Python's output buffering. Without it, a log file can stay empty for a long time even though the script is running.

You can also download in batches, e.g. `--limit 200` a few times; each run continues where the last one stopped.

### What gets committed

Nothing that s2 downloads. `data/*/audio/`, `data/*/raw_transcripts/` and `*.part` are in `.gitignore`. They can always be downloaded again, and only the finished transcripts in `data/*/transcripts/` are committed.
