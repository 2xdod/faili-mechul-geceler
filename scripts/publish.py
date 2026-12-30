import argparse
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

from build_rss import build_rss

ROOT = Path(r"f:\Podcast\Faili_Mechul")
EPISODES_JSON = ROOT / "episodes.json"
DOCS_DIR = ROOT / "docs"
RSS_XML = DOCS_DIR / "karanlik-dosya.xml"

GH_OWNER = "2xdod"
GH_REPO = "faili-mechul-geceler"
BASE_PAGES_URL = f"https://{GH_OWNER}.github.io/{GH_REPO}"
ISTANBUL_TZ = timezone(timedelta(hours=3))


def slugify_tr(text: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    s = text.translate(tr_map).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:60]


def publish_episode(
    episode_num: int,
    title: str,
    summary: str,
    tags: list[str],
    mp3_path: Path,
    duration_formatted: str,
    size_bytes: int,
):
    if not mp3_path.exists():
        raise FileNotFoundError(f"MP3 not found: {mp3_path}")

    tag_name = f"ep-{episode_num:03d}"
    asset_name = f"{episode_num:03d}-{slugify_tr(title)}.mp3"
    staging_mp3 = mp3_path.parent / asset_name
    if staging_mp3 != mp3_path:
        staging_mp3.write_bytes(mp3_path.read_bytes())

    print(f"[PUB] Creating/updating GitHub Release {tag_name} with {asset_name} ...")
    res = subprocess.run(
        ["gh", "release", "view", tag_name, "--repo", f"{GH_OWNER}/{GH_REPO}"],
        capture_output=True,
        text=True,
    )
    if res.returncode == 0:
        subprocess.run(
            ["gh", "release", "upload", tag_name, str(staging_mp3), "--clobber", "--repo", f"{GH_OWNER}/{GH_REPO}"],
            check=True,
        )
    else:
        subprocess.run(
            [
                "gh",
                "release",
                "create",
                tag_name,
                str(staging_mp3),
                "--repo",
                f"{GH_OWNER}/{GH_REPO}",
                "--title",
                f"Bölüm {episode_num}: {title}",
                "--notes",
                summary,
            ],
            check=True,
        )

    audio_url = f"https://github.com/{GH_OWNER}/{GH_REPO}/releases/download/{tag_name}/{asset_name}"
    now_ist = datetime.now(ISTANBUL_TZ)

    data = json.loads(EPISODES_JSON.read_text(encoding="utf-8"))
    new_entry = {
        "number": episode_num,
        "title": title,
        "summary": summary,
        "tags": tags[:8],
        "guid": f"karanlik-dosya-ep-{episode_num:03d}",
        "pub_date": now_ist.strftime("%Y-%m-%d"),
        "pub_date_rfc2822": format_datetime(now_ist),
        "duration": duration_formatted,
        "size_bytes": size_bytes,
        "audio_url": audio_url,
    }

    data["episodes"] = [e for e in data["episodes"] if e["number"] != episode_num]
    data["episodes"].append(new_entry)
    data["episodes"].sort(key=lambda e: e["number"])
    EPISODES_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    build_rss(EPISODES_JSON, RSS_XML, BASE_PAGES_URL)

    # Commit & push docs + episodes.json to GitHub Pages
    subprocess.run(["git", "add", "docs/", "episodes.json", "queue.json"], cwd=ROOT, check=True)
    subprocess.run(
        ["git", "commit", "-m", f"Publish Episode {episode_num}: {title}"],
        cwd=ROOT,
        check=True,
    )
    subprocess.run(["git", "push", "origin", "main"], cwd=ROOT, check=True)
    print(f"[PUB] PUBLISHED! RSS: {BASE_PAGES_URL}/karanlik-dosya.xml")
    print(f"[PUB] Audio URL: {audio_url}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--episode", required=True, type=int)
    p.add_argument("--title", required=True)
    p.add_argument("--summary", required=True)
    p.add_argument("--tags", default="", help="Comma-separated tags")
    p.add_argument("--mp3", required=True, type=Path)
    p.add_argument("--duration", required=True)
    p.add_argument("--size", required=True, type=int)
    args = p.parse_args()
    tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    publish_episode(args.episode, args.title, args.summary, tags, args.mp3, args.duration, args.size)


if __name__ == "__main__":
    main()
