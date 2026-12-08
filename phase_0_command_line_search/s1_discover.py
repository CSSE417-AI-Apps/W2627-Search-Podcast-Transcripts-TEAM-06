"""Step 1: Discover.

For each podcast in data/podcasts.json:
  1. Download its RSS feed to data/<folder_name>/feed.xml (skipped if it already exists).
  2. Parse the feed and write data/<folder_name>/show.json with show info and an episode list.
"""

import json
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PODCASTS_FILE = DATA_DIR / "podcasts.json"

# RSS feeds use XML namespaces for extension tags like <itunes:duration> and
# <content:encoded>. ElementTree needs this prefix -> URL map to find them.
NAMESPACES = {
    "itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd",
    "content": "http://purl.org/rss/1.0/modules/content/",
}


def download_feed(feed_url, feed_path):
    """Download the feed to feed_path, unless it is already there."""
    if feed_path.exists():
        print(f"  feed already downloaded: {feed_path}")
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


def parse_episode(item):
    """Turn one <item> element into an episode dict."""
    enclosure = item.find("enclosure")  # the audio file
    return {
        "guid": text_of(item, "guid"),
        "title": text_of(item, "title"),
        "pub_date": text_of(item, "pubDate"),
        "description": text_of(item, "description"),
        "content_encoded": text_of(item, "content:encoded"),
        "audio_url": enclosure.get("url") if enclosure is not None else None,
        "audio_type": enclosure.get("type") if enclosure is not None else None,
        "duration": text_of(item, "itunes:duration"),  # raw string: "3646" or "00:56:32" depending on host
        "episode_number": text_of(item, "itunes:episode"),
        "season": text_of(item, "itunes:season"),
        "episode_type": text_of(item, "itunes:episodeType"),  # full, trailer, or bonus
        "link": text_of(item, "link"),
    }


def parse_feed(feed_path, podcast):
    """Parse feed.xml into the show dict that gets saved as show.json."""
    channel = ET.parse(feed_path).getroot().find("channel")
    image = channel.find("itunes:image", NAMESPACES)
    episodes = [parse_episode(item) for item in channel.findall("item")]
    return {
        "folder_name": podcast["folder_name"],
        "title": podcast["title"],
        "feed_url": podcast["feed_url"],
        "description": text_of(channel, "description"),
        "author": text_of(channel, "itunes:author"),
        "image_url": image.get("href") if image is not None else None,
        "link": text_of(channel, "link"),
        "episode_count": len(episodes),
        "episodes": episodes,
    }


def main():
    podcasts = json.loads(PODCASTS_FILE.read_text(encoding="utf-8"))
    for podcast in podcasts:
        print(podcast["title"])
        podcast_dir = DATA_DIR / podcast["folder_name"]
        feed_path = podcast_dir / "feed.xml"
        download_feed(podcast["feed_url"], feed_path)

        show = parse_feed(feed_path, podcast)
        show_path = podcast_dir / "show.json"
        show_path.write_text(json.dumps(show, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  wrote {show['episode_count']} episodes to {show_path}")


if __name__ == "__main__":
    main()
