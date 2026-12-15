import argparse
import json
from pathlib import Path

DATA_DIR = Path("data")


def parse_args():
    """Read the command line arguments: podcast (optional), --limit N, --force."""
    parser = argparse.ArgumentParser(description="Turn each downloaded episode into a transcript.")
    parser.add_argument("podcast", nargs="?", help="only this podcast (its folder_name in data/podcasts.json)")
    parser.add_argument("--limit", type=int, help="transcribe at most N episodes in total")
    parser.add_argument("--force", action="store_true", help="transcribe again even if the transcript exists")
    return parser.parse_args()


def main():
    """Transcribe the episodes."""
    args = parse_args()
    print(f"podcast={args.podcast!r} limit={args.limit!r} force={args.force!r}")


if __name__ == "__main__":
    main()
