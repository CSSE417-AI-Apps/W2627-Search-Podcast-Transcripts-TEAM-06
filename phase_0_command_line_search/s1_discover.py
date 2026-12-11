"""Step 1: Discover.

For each podcast in data/podcasts.json:
  1. Download its RSS feed to data/<folder_name>/feed.xml (skipped if it already exists,
     unless you run with --refresh).
  2. Parse the feed and write two files in data/<folder_name>/:
     show.json (show info) and episodes.json (the list of episodes).
     Values are cleaned (plain-text descriptions, YYYY-MM-DD dates, durations in seconds),
     trailers are dropped, and each episode gets an "id" like "overunderrated-1a2b3c4d".
     Episodes already in episodes.json keep their id, even if their title changes.

If one podcast fails (e.g. its feed can't be downloaded), the error is printed and the
others are still processed. The script exits with code 1 if any podcast failed.

Usage:
  python s1_discover.py                          # use the saved feeds
  python s1_discover.py --refresh                # download the feeds again to pick up new episodes
  python s1_discover.py --podcast distractible   # only one podcast (its folder_name)
"""

import argparse
import hashlib
import html
import json
import re
import sys
import unicodedata
from collections import Counter
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PODCASTS_FILE = DATA_DIR / "podcasts.json"

# RSS feeds use XML namespaces for extension tags like <itunes:duration> and
# <content:encoded>. ElementTree needs this prefix -> URL map to find them.
NAMESPACES = {
    "itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd",
    "content": "http://purl.org/rss/1.0/modules/content/",
    "podcast": "https://podcastindex.org/namespace/1.0",  # "Podcasting 2.0" tags, e.g. <podcast:transcript>
}


def download_feed(feed_url, feed_path, refresh=False):
    """Download the feed to feed_path, unless it is already there and refresh is False."""
    if feed_path.exists() and not refresh:
        print(f"  feed already downloaded (use --refresh to get new episodes): {feed_path}")
        return
    print(f"  downloading {feed_url}")
    # Some hosts reject Python's default User-Agent, so send a generic one.
    request = urllib.request.Request(feed_url, headers={"User-Agent": "podcast-search-student-project"})
    with urllib.request.urlopen(request, timeout=60) as response:
        feed_bytes = response.read()
    feed_path.parent.mkdir(parents=True, exist_ok=True)
    feed_path.write_bytes(feed_bytes)  # bytes, so the XML's own encoding declaration is kept
    print(f"  saved {len(feed_bytes):,} bytes to {feed_path}")


def text_of(element, tag):
    """Return the text of a child tag (e.g. "title" or "itunes:duration"), or None if missing."""
    child = element.find(tag, NAMESPACES)
    if child is None or child.text is None:
        return None
    return child.text.strip()


def html_to_text(html_text):
    """Turn an HTML snippet into plain text: tags removed, entities decoded, one paragraph per line."""
    if html_text is None:
        return None
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", html_text, flags=re.IGNORECASE)  # keep paragraph breaks
    text = re.sub(r"<[^>]+>", "", text)  # drop every other tag
    text = html.unescape(text)  # &amp; -> &, &#8217; -> ’
    text = text.replace("\xa0", " ")  # non-breaking spaces are common in these feeds
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line) or None


def parse_duration(raw):
    """Convert "3646", "56:32" or "00:56:32" to a number of seconds, or None if it can't be read."""
    if raw is None:
        return None
    try:
        seconds = 0
        for part in raw.split(":"):  # each colon moves the earlier parts up one unit (h -> m -> s)
            seconds = seconds * 60 + float(part)
        return int(seconds)
    except ValueError:
        return None


def parse_pub_date(raw):
    """Convert an RSS date like "Tue, 08 Dec 2026 06:10:00 -0000" to "2026-12-08" (YYYY-MM-DD).

    The time and time zone are dropped, so the date is the one written in the feed.
    """
    if raw is None:
        return None
    try:
        return parsedate_to_datetime(raw).date().isoformat()
    except (TypeError, ValueError):
        return None


def to_int(raw):
    """Convert a string like "12" to an int, or None if it is missing or not a number."""
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def slugify(title, max_length=50):
    """Make a short, filename-safe version of a title: "#2593 - Dave Stewart" -> "2593-dave-stewart"."""
    ascii_title = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")
    return slug[:max_length].rstrip("-") or "episode"


def make_episode_id(title, guid):
    """Build an id that is readable (title slug) and unique (short hash of the feed's guid)."""
    # Hash the guid instead of using it directly: guids are not always UUIDs (some are URLs),
    # and a hash is always 8 safe characters.
    short_hash = hashlib.sha1(guid.encode("utf-8")).hexdigest()[:8]
    return f"{slugify(title)}-{short_hash}"


def find_vtt_url(item):
    """Return the URL of the episode's WebVTT transcript, or None if the feed doesn't list one.

    Feeds list transcripts as <podcast:transcript url="..." type="text/vtt"/>. An episode can have
    several (e.g. VTT and SRT), so look for the one whose type is VTT.
    """
    for transcript in item.findall("podcast:transcript", NAMESPACES):
        if transcript.get("type") == "text/vtt":
            return transcript.get("url")
    return None


def parse_episode(item):
    """Turn one <item> element into an episode dict with cleaned values."""
    enclosure = item.find("enclosure")  # the audio file
    title = text_of(item, "title")
    audio_url = enclosure.get("url") if enclosure is not None else None
    guid = text_of(item, "guid") or audio_url or title  # guid is optional in RSS, so fall back
    content_encoded = text_of(item, "content:encoded")
    return {
        "id": make_episode_id(title, guid),
        "guid": guid,
        "title": title,
        "pub_date": parse_pub_date(text_of(item, "pubDate")),
        "description": html_to_text(text_of(item, "description") or content_encoded),
        "content_encoded": content_encoded,  # original HTML, kept as-is
        "audio_url": audio_url,
        "audio_type": enclosure.get("type") if enclosure is not None else None,
        "vtt_url": find_vtt_url(item),  # None for every episode of our current three shows
        "duration_seconds": parse_duration(text_of(item, "itunes:duration")),
        "episode_number": to_int(text_of(item, "itunes:episode")),
        "season": to_int(text_of(item, "itunes:season")),
        "episode_type": text_of(item, "itunes:episodeType"),  # full, trailer, or bonus
        "link": text_of(item, "link"),
    }


def load_existing_ids(episodes_path):
    """Return {guid: id} from an earlier episodes.json, or {} if there isn't one yet."""
    if not episodes_path.exists():
        return {}
    episodes = json.loads(episodes_path.read_text(encoding="utf-8"))
    return {episode["guid"]: episode["id"] for episode in episodes}


def parse_feed(feed_path, podcast, existing_ids):
    """Parse feed.xml into (show, episodes): show info for show.json and the episode list
    for episodes.json. Trailers are left out.

    existing_ids maps guid -> id from the last run. An episode that already has an id keeps it,
    even if its title changed, so files that later steps saved under that id stay matched.
    """
    channel = ET.parse(feed_path).getroot().find("channel")
    image = channel.find("itunes:image", NAMESPACES)
    episodes = [parse_episode(item) for item in channel.findall("item")]
    episodes = [episode for episode in episodes if episode["episode_type"] != "trailer"]

    for episode in episodes:
        if episode["guid"] in existing_ids:
            episode["id"] = existing_ids[episode["guid"]]  # only brand-new episodes get a new id

    # Later steps name files by id, so two episodes with the same id would overwrite each other.
    id_counts = Counter(episode["id"] for episode in episodes)  # one pass: {id: how many times}
    duplicates = {episode_id for episode_id, count in id_counts.items() if count > 1}
    if duplicates:
        raise ValueError(f"duplicate episode ids in {feed_path}: {sorted(duplicates)}")

    show = {
        "folder_name": podcast["folder_name"],
        "title": podcast["title"],
        "feed_url": podcast["feed_url"],
        "description": html_to_text(text_of(channel, "description")),
        "author": text_of(channel, "itunes:author"),
        "image_url": image.get("href") if image is not None else None,
        "link": text_of(channel, "link"),
        "episode_count": len(episodes),
    }
    return show, episodes


def write_json(path, data):
    """Write data to path as readable UTF-8 JSON."""
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def discover_podcast(podcast, refresh):
    """Run both parts of the step (download the feed, write show.json and episodes.json) for one podcast."""
    podcast_dir = DATA_DIR / podcast["folder_name"]
    feed_path = podcast_dir / "feed.xml"
    episodes_path = podcast_dir / "episodes.json"
    download_feed(podcast["feed_url"], feed_path, refresh=refresh)

    show, episodes = parse_feed(feed_path, podcast, load_existing_ids(episodes_path))
    write_json(podcast_dir / "show.json", show)
    write_json(episodes_path, episodes)
    print(f"  wrote show.json and {len(episodes)} episodes to episodes.json in {podcast_dir}")


def main():
    # Read the podcast list first so --podcast can only be one of its folder names.
    podcasts = json.loads(PODCASTS_FILE.read_text(encoding="utf-8"))
    folder_names = [podcast["folder_name"] for podcast in podcasts]

    parser = argparse.ArgumentParser(description="Download podcast RSS feeds and write show.json and episodes.json.")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="download every feed again, even if feed.xml already exists (to pick up new episodes)",
    )
    parser.add_argument(
        "--podcast",
        choices=folder_names,  # argparse rejects any other name and lists the valid ones
        help="only process this podcast (its folder_name in data/podcasts.json); default: all of them",
    )
    args = parser.parse_args()

    if args.podcast:
        podcasts = [podcast for podcast in podcasts if podcast["folder_name"] == args.podcast]

    failed = []
    for podcast in podcasts:
        print(podcast["title"])
        try:
            discover_podcast(podcast, args.refresh)
        # OSError covers network failures (urllib's URLError and timeouts are subclasses of it),
        # ParseError a feed that isn't valid XML, ValueError the duplicate-id check in parse_feed.
        # If the download or parse fails, nothing is written, so the old feed.xml, show.json
        # and episodes.json stay as they were.
        except (OSError, ET.ParseError, ValueError) as error:
            print(f"  FAILED: {error}")
            failed.append(podcast["title"])

    if failed:
        print(f"\n{len(failed)} of {len(podcasts)} podcasts failed: {', '.join(failed)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
