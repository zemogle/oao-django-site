#!/usr/bin/env python3
"""Collect the legacy site's images that API content still links to.

Content from the OAO API refers to some images by relative path, such as
/images/home/parallax-bg.jpg. Those files live in the legacy public/ folder
and on the live site (https://iauoutreach.org). This tool puts them under
media/legacy/ so the new site can serve them. For each path listed in
tools/legacy_assets.txt it:

1. copies the file from the legacy public/ folder, if present there;
2. otherwise downloads it from the live site;
3. reports anything found in neither place.

The API client uses media/legacy/ when a file is there, and falls back to the
live site URL when it is not.

Usage (from the oao-site root):

    python tools/fetch_live_assets.py --legacy ../web-site-oao/public
"""

from __future__ import annotations

import argparse
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def read_manifest(path: Path) -> list[str]:
    paths = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            paths.append(line)
    return paths


def download(url: str, target: Path) -> bool:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = response.read()
    except (urllib.error.URLError, TimeoutError):
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--legacy",
        default=str(PROJECT_ROOT.parent / "web-site-oao" / "public"),
        help="Legacy public/ folder (default: ../web-site-oao/public).",
    )
    parser.add_argument("--live", default="https://iauoutreach.org")
    parser.add_argument(
        "--manifest", default=str(PROJECT_ROOT / "tools" / "legacy_assets.txt")
    )
    parser.add_argument(
        "--media",
        default=str(PROJECT_ROOT / "media" / "legacy"),
        help="Destination folder (MEDIA_ROOT/legacy).",
    )
    args = parser.parse_args(argv)

    legacy = Path(args.legacy).resolve()
    media = Path(args.media)
    copied, downloaded, missing = [], [], []

    for rel in read_manifest(Path(args.manifest)):
        target = media / rel.lstrip("/")
        source = legacy / rel.lstrip("/")
        if source.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            copied.append(rel)
        elif download(args.live.rstrip("/") + urllib.parse.quote(rel), target):
            downloaded.append(rel)
        else:
            missing.append(rel)

    print(f"Copied from legacy public/: {len(copied)}")
    print(f"Downloaded from {args.live}: {len(downloaded)}")
    if missing:
        print("Not found in the legacy repo or on the live site (left out):")
        for rel in missing:
            print(f"  - {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
