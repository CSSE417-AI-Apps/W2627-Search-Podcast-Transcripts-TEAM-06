"""Step 2: Download.

For each episode in data/<folder_name>/episodes.json, download either:
  - its VTT transcript to data/<folder_name>/raw_transcripts/<id>.vtt, if it has a vtt_url, or
  - its audio to data/<folder_name>/audio/<id>.<ext> (.mp3, .m4a, ...), otherwise.

An episode is skipped (never downloaded twice) if data/<folder_name>/transcripts/<id>.json
exists (step 3 already finished it), or if its audio or VTT is already downloaded.

The script works in two passes:
  1. Plan: read every episodes.json and decide what each episode needs. No network yet.
  2. Download: fetch the planned files one at a time, printing [i/total] after each.
Planning first is what lets the progress messages show the real total.

One bad episode never stops the run: a failed download is printed, counted, and retried
on the next run. Files are downloaded to <name>.part and renamed only when complete, so
an interrupted download never looks finished.

Usage:
  python s2_download.py                        # every podcast in data/podcasts.json
  python s2_download.py tech-wont-save-us      # only one podcast (its folder_name)
  python s2_download.py --limit 6              # 6 episodes in total, spread over the podcasts
  python s2_download.py --force                # download again even if files already exist
"""

import argparse
import http.client
import json
import sys
import time
import urllib.request
from itertools import zip_longest
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PODCASTS_FILE = DATA_DIR / "podcasts.json"

# Read and write downloads in 1 MB pieces, so a 200 MB episode never sits in memory at once.
CHUNK_SIZE = 1024 * 1024

# Feed MIME type -> file extension. Every episode we have so far is audio/mpeg.
AUDIO_EXTENSIONS = {
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/x-m4a": ".m4a",
    "audio/mp4": ".m4a",
    "audio/aac": ".aac",
    "audio/ogg": ".ogg",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
}


def audio_extension(audio_type, audio_url):
    """Pick the file extension for an episode's audio from its MIME type (or, failing that, its URL)."""
    if audio_type in AUDIO_EXTENSIONS:
        return AUDIO_EXTENSIONS[audio_type]
    url_suffix = Path(audio_url.split("?")[0]).suffix.lower()  # drop "?query" before reading ".mp3"
    return url_suffix or ".audio"


def existing_audio(audio_dir, episode_id):
    """Return the episode's finished audio file (any extension), or None. .part files don't count."""
    for path in audio_dir.glob(f"{episode_id}.*"):
        if path.suffix != ".part":
            return path
    return None


def plan_podcast(podcast_dir, episodes, force):
    """Decide what each episode needs. Return (downloads, skipped, failed).

    downloads is a list of dicts (episode id, kind "vtt" or "audio", url, destination path),
    newest episode first, the order of episodes.json.
    """
    downloads, skipped, failed = [], 0, 0
    for episode in episodes:
        episode_id = episode["id"]
        vtt_path = podcast_dir / "raw_transcripts" / f"{episode_id}.vtt"

        if not force:
            # Check the furthest-along result first: a finished transcript means step 3 is done.
            if (podcast_dir / "transcripts" / f"{episode_id}.json").exists():
                skipped += 1
                continue
            if vtt_path.exists() or existing_audio(podcast_dir / "audio", episode_id):
                skipped += 1
                continue

        if episode.get("vtt_url"):
            downloads.append({"id": episode_id, "kind": "vtt", "url": episode["vtt_url"], "dest": vtt_path})
        elif episode.get("audio_url"):
            ext = audio_extension(episode.get("audio_type"), episode["audio_url"])
            dest = podcast_dir / "audio" / f"{episode_id}{ext}"
            downloads.append({"id": episode_id, "kind": "audio", "url": episode["audio_url"], "dest": dest})
        else:
            print(f"  WARNING: {episode_id} has no vtt_url and no audio_url")
            failed += 1
    return downloads, skipped, failed


def round_robin(lists, limit):
    """Interleave lists (A1, B1, C1, A2, B2, ...) and keep at most limit items (all if limit is None).

    This is how --limit spreads N downloads over the podcasts: when one runs out, the others fill in.
    """
    interleaved = [item for group in zip_longest(*lists) for item in group if item is not None]
    return interleaved if limit is None else interleaved[:limit]


def download_file(url, dest):
    """Download url to dest through a .part file and return the number of bytes written."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest.with_name(dest.name + ".part")
    # Some hosts reject Python's default User-Agent, so send a generic one (same as s1).
    request = urllib.request.Request(url, headers={"User-Agent": "podcast-search-student-project"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, part_path.open("wb") as part_file:
            expected = response.headers.get("Content-Length")
            written = 0
            while chunk := response.read(CHUNK_SIZE):
                part_file.write(chunk)
                written += len(chunk)
        # urllib does not complain if the server closes the connection early, so check ourselves.
        if expected is not None and written != int(expected):
            raise OSError(f"incomplete download: got {written:,} of {int(expected):,} bytes")
        part_path.replace(dest)  # the rename only happens once every byte has arrived
        return written
    finally:
        part_path.unlink(missing_ok=True)  # after a success the .part is already gone; after a failure, clean up


def format_size(num_bytes):
    """Format a byte count for the logs: 812 KB, 54.3 MB, 1.20 GB."""
    if num_bytes >= 1024**3:
        return f"{num_bytes / 1024**3:.2f} GB"
    if num_bytes >= 1024**2:
        return f"{num_bytes / 1024**2:.1f} MB"
    return f"{num_bytes / 1024:.0f} KB"


def print_summary(stats, elapsed_seconds, total_bytes):
    """Print one row per podcast, then the total run time and GB downloaded."""
    name_width = max([len("podcast")] + [len(name) for name in stats])
    header = f"{'podcast':<{name_width}}  {'episodes':>8}  {'downloaded':>10}  {'skipped':>7}  {'failed':>6}"
    print("\n" + header)
    print("-" * len(header))
    for name, row in stats.items():
        print(
            f"{name:<{name_width}}  {row['episodes']:>8}  {row['downloaded']:>10}"
            f"  {row['skipped']:>7}  {row['failed']:>6}"
        )
    minutes, seconds = divmod(int(elapsed_seconds), 60)
    hours, minutes = divmod(minutes, 60)
    print(f"\nRun time: {hours}:{minutes:02d}:{seconds:02d}")
    print(f"Downloaded this run: {total_bytes / 1024**3:.3f} GB")


def main():
    parser = argparse.ArgumentParser(description="Download each episode's VTT transcript, or its audio if it has none.")
    parser.add_argument("podcast", nargs="?", help="only this podcast (its folder_name in data/podcasts.json)")
    parser.add_argument("--limit", type=int, help="download at most N episodes in total, spread over the podcasts")
    parser.add_argument("--force", action="store_true", help="download again even if the file or transcript exists")
    args = parser.parse_args()

    # The list of podcasts always comes from podcasts.json, never from the folders in data/.
    podcasts = json.loads(PODCASTS_FILE.read_text(encoding="utf-8"))
    if args.podcast:
        valid_names = [podcast["folder_name"] for podcast in podcasts]
        if args.podcast not in valid_names:
            print(f"Unknown podcast '{args.podcast}'. Valid names: {', '.join(valid_names)}")
            sys.exit(1)
        podcasts = [podcast for podcast in podcasts if podcast["folder_name"] == args.podcast]

    start_time = time.perf_counter()

    # Pass 1: plan.
    stats = {}  # folder_name -> counts for the summary table
    planned = []  # one list of downloads per podcast
    for podcast in podcasts:
        name = podcast["folder_name"]
        episodes_path = DATA_DIR / name / "episodes.json"
        if not episodes_path.exists():
            print(f"{name}: no episodes.json yet, run s1_discover.py first")
            continue
        episodes = json.loads(episodes_path.read_text(encoding="utf-8"))
        downloads, skipped, failed = plan_podcast(DATA_DIR / name, episodes, args.force)
        for download in downloads:
            download["podcast"] = name
        planned.append(downloads)
        stats[name] = {"episodes": len(episodes), "downloaded": 0, "skipped": skipped, "failed": failed}
        print(f"{name}: {len(episodes)} episodes, {len(downloads)} to download, {skipped} already have files")

    to_download = round_robin(planned, args.limit)
    print(f"\nDownloading {len(to_download)} files\n")

    # Pass 2: download, one file at a time.
    total_bytes = 0
    for number, download in enumerate(to_download, start=1):
        prefix = f"[{number}/{len(to_download)}] {download['podcast']} {download['id']} ({download['kind']})"
        try:
            size = download_file(download["url"], download["dest"])
        # OSError covers urllib's URLError/HTTPError, timeouts and disk errors; HTTPException
        # covers a broken HTTP response (e.g. IncompleteRead on a chunked transfer).
        except (OSError, http.client.HTTPException) as error:
            print(f"{prefix} FAILED: {error}")
            stats[download["podcast"]]["failed"] += 1
            continue
        total_bytes += size
        stats[download["podcast"]]["downloaded"] += 1
        print(f"{prefix} {format_size(size)}")

    print_summary(stats, time.perf_counter() - start_time, total_bytes)
    if any(row["failed"] for row in stats.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
