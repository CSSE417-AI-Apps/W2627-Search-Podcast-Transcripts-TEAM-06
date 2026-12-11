# Podcast Transcript Search

Find podcast episodes by what was said in them. Type a question or topic, and the search
returns the episodes (and the moments in them) whose transcripts mean something similar,
even if they don't use the same words.

CSSE 417 (Designing and Building AI Systems), Project 1, Team 06.

## Podcasts

The podcasts to search are listed in [data/podcasts.json](data/podcasts.json). Right now:
Distractible, Joe Rogan Experience and Rotten Mango.

## Project phases

| Phase | Folder | What it is |
| --- | --- | --- |
| 0 | [phase_0_command_line_search/](phase_0_command_line_search/) | One Python script per step, run from the command line |
| 1 | `phase_1_local_flask_app/` | A Flask search website that runs locally (not started) |
| 2 | `app/` | The same website deployed on Firebase (not started) |
| 3 | | Automatic updates when new episodes come out (not started) |

## Setup

You need Python 3.12 or later. Step 1 uses only the standard library, so there is nothing
to install yet.

```
git clone <this repo's URL>
cd W2627-Search-Podcast-Transcripts-TEAM-06
```

## Phase 0: command line search

Run the scripts in order from the `phase_0_command_line_search/` folder. Each one reads
what the step before it wrote in `data/`.

| Step | Script | Status |
| --- | --- | --- |
| 1. Discover | `s1_discover.py` | Done |
| 2. Download | `s2_download.py` | Not started |
| 3. Transcribe | `s3_transcribe.py` | Not started |
| 4. Chunk | `s4_chunk.py` | Not started |
| 5. Index | `s5_index.py` | Not started |
| 6. Search | `s6_search.py` | Not started |

### Step 1: Discover

Downloads each podcast's RSS feed and writes `data/<folder_name>/show.json` (show info)
and `data/<folder_name>/episodes.json` (one entry per episode, trailers left out).

```
cd phase_0_command_line_search
python s1_discover.py                          # all podcasts, using feeds already downloaded
python s1_discover.py --refresh                # download the feeds again to get new episodes
python s1_discover.py --podcast distractible   # just one podcast
```

The feeds themselves (`feed.xml`) are large and can be downloaded again, so they are not
committed to git. The first run on a fresh clone downloads them.
