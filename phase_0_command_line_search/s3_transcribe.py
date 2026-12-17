import argparse
import html
import json
import os
import platform
import re
import site
import sys
import time
from pathlib import Path

# data/ is next to this script's folder, so the script works from any current directory.
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PODCASTS_FILE = DATA_DIR / "podcasts.json"

# A job's "status"
STATUS_NOT_STARTED = "not started"
STATUS_DONE = "done"
STATUS_FAILED = "failed"

# A non-job's "reason"
SKIP_REASON_HAS_TRANSCRIPT = "already has a transcript"
SKIP_REASON_NO_INPUTS = "no VTT or audio downloaded"

# Where a transcript's text came from
SOURCE_VTT = "vtt"
SOURCE_WHISPER = "whisper"

WHISPER_MODEL_NAME = "large-v3-turbo"  # the model check_whisper.py tested
TEST_AUDIO = Path(__file__).resolve().parent / "hello_world.wav"  # short clip to check Whisper works on a device
WHISPER_SPEED = 10  # GUESS: seconds of audio transcribed per second of run time; measure and correct
MAX_SEGMENT_CHARS = 500  # GUESS: longest piece of text kept as one segment of a transcript
PLAN_LIST_MAX_JOBS = 10  # print_plan lists each episode only when there are at most this many jobs

# A job is one episode we plan to transcribe:
#   {"podcast": folder_name, "episode": episode id,
#    "transcript_path": Path, "vtt_path": Path or None, "audio_path": Path or None,
#    "duration_seconds": int (from episodes.json, 0 if unknown),
#    "status": STATUS_NOT_STARTED, STATUS_DONE or STATUS_FAILED}
# A non-job is one episode we skip, and why:
#   {"podcast": folder_name, "episode": episode id,
#    "reason": SKIP_REASON_HAS_TRANSCRIPT or SKIP_REASON_NO_INPUTS}


def parse_args():
    """Read the command line arguments: podcast (optional), --limit N, --force."""
    parser = argparse.ArgumentParser(description="Turn each downloaded episode into a transcript.")
    parser.add_argument("podcast", nargs="?", help="only this podcast (its folder_name in data/podcasts.json)")
    parser.add_argument("--limit", type=int, help="transcribe at most N episodes in total")
    parser.add_argument("--force", action="store_true", help="transcribe again even if the transcript exists")
    return parser.parse_args()


def choose_podcasts(podcast_name):
    """Return the podcasts to work on, from data/podcasts.json.

    All of them if podcast_name is None, otherwise only the one with that folder_name.
    Exits with the list of valid names if podcast_name isn't one of them.
    """
    podcasts = json.loads(PODCASTS_FILE.read_text(encoding="utf-8"))
    if podcast_name is None:
        return podcasts

    chosen = [podcast for podcast in podcasts if podcast["folder_name"] == podcast_name]
    if not chosen:
        valid_names = [podcast["folder_name"] for podcast in podcasts]
        print(f"Unknown podcast '{podcast_name}'. Valid names: {', '.join(valid_names)}")
        sys.exit(1)
    return chosen


def plan_podcast(folder_name, force, jobs, non_jobs):
    """Decide what to do with each episode of one podcast.

    Appends a job to jobs for each episode to transcribe, and a non-job to non_jobs
    for each episode to skip (with the reason). Returns nothing.
    Episodes stay in the order of episodes.json (newest first).
    """
    podcast_dir = DATA_DIR / folder_name
    episodes_path = podcast_dir / "episodes.json"
    if not episodes_path.exists():
        print(f"{folder_name}: no episodes.json yet, run s1_discover.py first")
        return
    episodes = json.loads(episodes_path.read_text(encoding="utf-8"))

    for episode in episodes:
        episode_id = episode["id"]
        transcript_path = podcast_dir / "transcripts" / f"{episode_id}.json"

        if transcript_path.exists() and not force:
            non_jobs.append({"podcast": folder_name, "episode": episode_id, "reason": SKIP_REASON_HAS_TRANSCRIPT})
            continue

        vtt_path = podcast_dir / "raw_transcripts" / f"{episode_id}.vtt"
        if not vtt_path.exists():
            vtt_path = None
        audio_path = find_audio(podcast_dir / "audio", episode_id)

        if vtt_path is None and audio_path is None:
            non_jobs.append({"podcast": folder_name, "episode": episode_id, "reason": SKIP_REASON_NO_INPUTS})
            continue

        jobs.append({
            "podcast": folder_name,
            "episode": episode_id,
            "transcript_path": transcript_path,
            "vtt_path": vtt_path,      # used first when there is one
            "audio_path": audio_path,  # only needed when there's no VTT
            "duration_seconds": episode.get("duration_seconds") or 0,  # 0 if the feed didn't say
            "status": STATUS_NOT_STARTED,
        })


def find_audio(audio_dir, episode_id):
    """Return the episode's downloaded audio file (any extension), or None.

    Ignores .part files, which are unfinished downloads from s2_download.py.
    """
    for path in audio_dir.glob(f"{episode_id}.*"):
        if path.suffix != ".part":
            return path
    return None


def print_plan(podcasts, jobs, non_jobs):
    """Print, for each podcast, how many episodes will be transcribed and how many skipped.

    If there are only a few jobs (PLAN_LIST_MAX_JOBS or fewer), also list each one.
    """
    names = [podcast["folder_name"] for podcast in podcasts]
    name_width = max([len("podcast")] + [len(name) for name in names])
    header = f"{'podcast':<{name_width}}  {'transcribe':>10}  {'has transcript':>14}  {'no inputs':>9}"
    print("\n" + header)
    print("-" * len(header))
    for name in names:
        to_do = sum(1 for job in jobs if job["podcast"] == name)
        done = sum(1 for n in non_jobs if n["podcast"] == name and n["reason"] == SKIP_REASON_HAS_TRANSCRIPT)
        no_inputs = sum(1 for n in non_jobs if n["podcast"] == name and n["reason"] == SKIP_REASON_NO_INPUTS)
        print(f"{name:<{name_width}}  {to_do:>10}  {done:>14}  {no_inputs:>9}")

    if 0 < len(jobs) <= PLAN_LIST_MAX_JOBS:
        print("\nEpisodes to transcribe:")
        for job in jobs:
            source = SOURCE_VTT if job["vtt_path"] else SOURCE_WHISPER
            print(f"  {job['podcast']:<{name_width}}  {source:<7}  {job['episode']}")
    print(f"\n{len(jobs)} episodes to transcribe")


def print_estimate(jobs):
    """Print a rough estimate of how long transcribing these jobs will take.

    Only Whisper jobs count: turning a VTT file into a transcript takes about no time.
    """
    whisper_jobs = [job for job in jobs if job["vtt_path"] is None]
    audio_seconds = sum(job["duration_seconds"] for job in whisper_jobs)
    estimate_seconds = audio_seconds / WHISPER_SPEED
    print(
        f"Whisper: {len(whisper_jobs)} episodes, {format_duration(audio_seconds)} of audio, "
        f"about {format_duration(estimate_seconds)} at {WHISPER_SPEED}x real time"
    )


def format_duration(seconds):
    """Format a number of seconds as h:mm:ss, e.g. 3725 -> 1:02:05."""
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}"


def load_whisper_model(jobs):
    """Load and return the Whisper model, or None if no job needs audio transcribed.

    Tries each device from whisper_devices(), best first, and keeps the first one that
    can really transcribe the test clip. Exits if none works.
    """
    if all(job["vtt_path"] is not None for job in jobs):
        return None  # every job has a VTT (or there are no jobs): no need to spend time loading Whisper

    add_nvidia_dll_dirs()  # before faster-whisper loads, so it can find the CUDA libraries

    # Imported here, not at the top, so planning and VTT-only runs work without faster-whisper installed.
    from faster_whisper import WhisperModel

    for device, compute_type in whisper_devices():
        print(f"Loading Whisper {WHISPER_MODEL_NAME} on {device} ({compute_type}) ...")
        try:
            model = WhisperModel(WHISPER_MODEL_NAME, device=device, compute_type=compute_type)
            # Loading can succeed on cuda even when the CUDA libraries are missing; the error only
            # comes on the first transcribe. So test on a short clip before trusting this device.
            segments, _ = model.transcribe(str(TEST_AUDIO), language="en")
            list(segments)  # transcribe() is lazy: the work happens while we read the segments
        except Exception as error:
            print(f"Whisper didn't work on {device} ({error}).")
            continue
        print(f"Whisper is ready on {device}.")
        return model
    print("Whisper didn't work on any device.")
    sys.exit(1)


def add_nvidia_dll_dirs():
    """On Windows, let faster-whisper find the CUDA DLLs that pip installs into .venv.

    pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*" puts them in
    site-packages/nvidia/<library>/bin, which Windows doesn't search on its own.
    Does nothing on other systems, or if those packages aren't installed.
    UNTESTED: the packages aren't installed on any laptop yet.
    """
    if platform.system() != "Windows":
        return
    for site_dir in site.getsitepackages():
        for bin_dir in Path(site_dir).glob("nvidia/*/bin"):
            os.add_dll_directory(str(bin_dir))
            # Also put it on PATH: some DLLs are loaded the old way, which ignores add_dll_directory.
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ["PATH"]


def whisper_devices():
    """Return the (device, compute_type) pairs to try, best first (same order as check_whisper.py).

    An NVIDIA GPU (cuda) is fastest, but it also needs the CUDA 12 libraries installed.
    Apple silicon Macs have a built-in GPU (mps). GPUs are fast with 16-bit floats.
    The CPU works everywhere and is fast with 8-bit integers, so it is always the last choice.
    """
    import ctranslate2  # the engine faster-whisper runs on; installed with it

    devices = []
    if ctranslate2.get_cuda_device_count() > 0:
        devices.append(("cuda", "float16"))
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        # device="auto" never picks the Apple silicon GPU, so ask for mps by name
        devices.append(("mps", "float16"))
    devices.append(("cpu", "int8"))
    return devices


def transcribe_job(k, jobs, whisper_model):
    """Write the transcript for jobs[k] and set its status to "done" or "failed".

    Uses the VTT file if the job has one, otherwise runs whisper_model on the audio.
    A failure is printed and recorded, never raised, so one bad episode doesn't stop the run.
    Ctrl+C (KeyboardInterrupt) is not caught here: it goes up to main().
    """
    job = jobs[k]
    prefix = f"[{k + 1}/{len(jobs)}] {job['podcast']} {job['episode']}"
    job_start = time.perf_counter()
    try:
        transcript = {"podcast": job["podcast"], "episode": job["episode"]}
        if job["vtt_path"] is not None:
            transcript["source"] = SOURCE_VTT
            segments = vtt_segments(job["vtt_path"])
        else:
            transcript["source"] = SOURCE_WHISPER
            transcript["model"] = WHISPER_MODEL_NAME  # only Whisper transcripts have a model
            segments = whisper_segments(whisper_model, job["audio_path"])
        if not segments:
            raise ValueError("no text found")  # don't save an empty transcript that would be skipped next run
        transcript["duration_seconds"] = job["duration_seconds"]
        transcript["segments"] = merge_segments(segments)
        write_json(job["transcript_path"], transcript)
    except Exception as error:
        job["status"] = STATUS_FAILED
        print(f"{prefix} FAILED: {error}")
        return

    job["status"] = STATUS_DONE
    elapsed = time.perf_counter() - job_start
    if transcript["source"] == SOURCE_VTT:
        print(f"{prefix} done from VTT ({len(transcript['segments'])} segments)")
    else:
        speed = job["duration_seconds"] / elapsed if elapsed > 0 else 0
        print(
            f"{prefix} done: {format_duration(job['duration_seconds'])} of audio "
            f"in {format_duration(elapsed)} ({speed:.1f}x real time)"
        )


def vtt_segments(vtt_path):
    """Read a WebVTT file and return its cues as [{"start", "end", "text"}, ...].

    A cue is an optional id line, a timing line ("00:01:02.500 --> 00:01:05.000 ..."),
    then one or more lines of text, ending at a blank line. Header, NOTE, STYLE and
    REGION blocks have no timing line, so they are skipped.
    """
    text = vtt_path.read_text(encoding="utf-8-sig")  # utf-8-sig also removes a BOM at the start
    segments = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        timing_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing_index is None:
            continue  # WEBVTT header, NOTE, STYLE or REGION
        start_text, end_text = lines[timing_index].split("-->")
        end_text = end_text.split()[0]  # drop cue settings like "align:start position:10%"
        cue_text = " ".join(lines[timing_index + 1:])
        cue_text = html.unescape(re.sub(r"<[^>]+>", "", cue_text)).strip()  # drop <v Name>, <i>, ... then &amp; -> &
        if cue_text:
            segments.append({"start": vtt_seconds(start_text), "end": vtt_seconds(end_text), "text": cue_text})
    return segments


def vtt_seconds(timestamp):
    """Turn a VTT timestamp into seconds: "01:02:03.500" -> 3723.5, "02:03.500" -> 123.5."""
    seconds = 0.0
    for part in timestamp.strip().replace(",", ".").split(":"):  # some files use "," like SRT
        seconds = seconds * 60 + float(part)
    return seconds


def whisper_segments(whisper_model, audio_path):
    """Run Whisper on one audio file and return its segments as [{"start", "end", "text"}, ...]."""
    segments, _ = whisper_model.transcribe(
        str(audio_path),
        language="en",                     # every show is English; skips language detection
        vad_filter=True,                   # skip silence and music: faster, fewer invented lines
        condition_on_previous_text=False,  # stops one mistake from repeating for minutes
    )
    # transcribe() is lazy: the real work happens in this loop, as each segment is read.
    return [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in segments if s.text.strip()]


def merge_segments(segments):
    """Join neighbouring segments until the next one would go past MAX_SEGMENT_CHARS.

    Each merged segment keeps the start of its first piece and the end of its last.
    A single segment longer than MAX_SEGMENT_CHARS is kept whole, never cut.
    """
    merged = []
    for segment in segments:
        if merged and len(merged[-1]["text"]) + 1 + len(segment["text"]) <= MAX_SEGMENT_CHARS:
            merged[-1]["text"] += " " + segment["text"]
            merged[-1]["end"] = round(segment["end"], 2)
        else:
            merged.append({"start": round(segment["start"], 2), "end": round(segment["end"], 2), "text": segment["text"]})
    return merged


def write_json(path, data):
    """Write data to path as JSON, through a .part file renamed only when complete.

    So an interrupted run never leaves a half-written transcript that the next run would skip.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    part_path = path.with_name(path.name + ".part")
    try:
        part_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        part_path.replace(path)
    finally:
        part_path.unlink(missing_ok=True)  # after a success the .part is already gone


def print_summary(podcasts, jobs, non_jobs, start_time):
    """Print a table per podcast (done, failed, skipped) and the total run time.

    "not started" counts jobs the run never reached, which happens after Ctrl+C.
    """
    names = [podcast["folder_name"] for podcast in podcasts]
    name_width = max([len("podcast")] + [len(name) for name in names])
    header = (
        f"{'podcast':<{name_width}}  {'done':>5}  {'failed':>6}  {'not started':>11}"
        f"  {'has transcript':>14}  {'no inputs':>9}"
    )
    print("\n" + header)
    print("-" * len(header))
    for name in names:
        statuses = [job["status"] for job in jobs if job["podcast"] == name]
        reasons = [n["reason"] for n in non_jobs if n["podcast"] == name]
        print(
            f"{name:<{name_width}}  {statuses.count(STATUS_DONE):>5}  {statuses.count(STATUS_FAILED):>6}"
            f"  {statuses.count(STATUS_NOT_STARTED):>11}"
            f"  {reasons.count(SKIP_REASON_HAS_TRANSCRIPT):>14}  {reasons.count(SKIP_REASON_NO_INPUTS):>9}"
        )
    print(f"\nRun time: {format_duration(time.perf_counter() - start_time)}")


def main():
    """Transcribe the episodes."""
    args = parse_args()
    start_time = time.perf_counter()
    podcasts = choose_podcasts(args.podcast)
    jobs = []
    non_jobs = []
    for podcast in podcasts:
        plan_podcast(podcast["folder_name"], args.force, jobs, non_jobs)
    if args.limit is not None:
        jobs = jobs[: args.limit]
    print_plan(podcasts, jobs, non_jobs)
    print_estimate(jobs)
    whisper_model = load_whisper_model(jobs)
    try:
        for k in range(len(jobs)):
            transcribe_job(k, jobs, whisper_model)
    except KeyboardInterrupt:
        print("Interrupted by user. Exiting...")
    print_summary(podcasts, jobs, non_jobs, start_time)
    if any(job["status"] == STATUS_FAILED for job in jobs):
        sys.exit(1)  # like s2_download.py: tells whoever ran the script that something failed


if __name__ == "__main__":
    main()
