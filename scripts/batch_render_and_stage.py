import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(r"f:\Podcast\Faili_Mechul")
sys.path.insert(0, str(ROOT / "scripts"))
from build_rss import build_rss

PLAN_JSON = ROOT / "queue_30_plan.json"
EPISODES_JSON = ROOT / "episodes.json"
RSS_XML = ROOT / "docs" / "karanlik-dosya.xml"
GH_OWNER = "2xdod"
GH_REPO = "faili-mechul-geceler"
BASE_PAGES_URL = f"https://{GH_OWNER}.github.io/{GH_REPO}"
PYTHON_EXE = ROOT / ".venv" / "Scripts" / "python.exe"


def slugify_tr(text: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    s = text.translate(tr_map).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:60]


def upload_release_asset(ep_num: int, title: str, summary: str, mp3_path: Path) -> str:
    tag_name = f"ep-{ep_num:03d}"
    asset_name = f"{ep_num:03d}-{slugify_tr(title)}.mp3"
    staging_mp3 = mp3_path.parent / asset_name
    if staging_mp3 != mp3_path:
        staging_mp3.write_bytes(mp3_path.read_bytes())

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
                f"Bölüm {ep_num}: {title}",
                "--notes",
                summary,
            ],
            check=True,
        )
    return f"https://github.com/{GH_OWNER}/{GH_REPO}/releases/download/{tag_name}/{asset_name}"


def main():
    p = argparse.ArgumentParser(description="Batch render & stage scheduled episodes to GitHub Releases")
    p.add_argument("--max-episodes", type=int, default=30, help="Max episodes to render in this run")
    p.add_argument("--model", default="gemini-3.8-flash-tts")
    p.add_argument("--fallback-models", default="gemini-3.8-flash-lite-tts")
    p.add_argument("--push", action="store_true", help="Commit and push episodes.json + RSS when done")
    args = p.parse_args()

    plan_items = json.loads(PLAN_JSON.read_text(encoding="utf-8"))["scheduled_episodes"]
    data = json.loads(EPISODES_JSON.read_text(encoding="utf-8"))
    by_num = {e["number"]: e for e in data["episodes"]}

    models_to_try = [args.model] + [m.strip() for m in args.fallback_models.split(",") if m.strip()]
    current_model_idx = 0
    rendered_count = 0

    for item in plan_items:
        if rendered_count >= args.max_episodes:
            break
        ep_num = item["number"]
        existing = by_num.get(ep_num)
        if existing and existing.get("audio_url"):
            continue

        script_path = ROOT / item["script_file"]
        meta_path = ROOT / item["meta_file"]
        if not script_path.exists() or not meta_path.exists():
            print(f"[SKIP] EP {ep_num}: senaryo veya meta henuz yok ({script_path.name})")
            continue

        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        title = meta.get("title", item["title"])
        summary = meta.get("summary", item["title"])
        tags = meta.get("tags", [])
        out_mp3 = ROOT / "episodes_audio" / f"ep{ep_num:03d}_{item['slug']}.mp3"

        success_meta = None
        while current_model_idx < len(models_to_try):
            active_model = models_to_try[current_model_idx]
            print(f"\n[BATCH] EP {ep_num} ({title}) -> model={active_model} ...")
            proc = subprocess.run(
                [
                    str(PYTHON_EXE),
                    str(ROOT / "scripts" / "tts_gemini.py"),
                    "--script",
                    str(script_path),
                    "--out",
                    str(out_mp3),
                    "--title",
                    title,
                    "--episode",
                    str(ep_num),
                    "--voice",
                    "Charon",
                    "--host-voice",
                    "Kore",
                    "--model",
                    active_model,
                    "--max-chars",
                    "1950",
                    "--workers",
                    "1",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            print(proc.stdout)
            if proc.returncode == 0:
                m = re.search(r"\[TTS\] TAMAMLANDI:\s*(\{.+\})", proc.stdout)
                if m:
                    success_meta = json.loads(m.group(1))
                    break
            print(proc.stderr[-600:] if proc.stderr else "")
            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            if "GenerateRequestsPerDay" in combined or "RESOURCE_EXHAUSTED" in combined:
                print(f"[QUOTA] {active_model} gunluk kotasi doldu -> siradaki modele geciliyor...")
                current_model_idx += 1
            else:
                print(f"[ERROR] EP {ep_num} beklenmeyen hata, durduruluyor.")
                break

        if not success_meta:
            print("[STOP] Bugunluk tum TTS model kotalari doldu veya hata olustu.")
            break

        audio_url = upload_release_asset(ep_num, title, summary, out_mp3)
        rel_dt = datetime.fromisoformat(item["release_at"])
        entry = {
            "number": ep_num,
            "title": title,
            "summary": summary,
            "tags": tags[:8],
            "guid": f"karanlik-dosya-ep-{ep_num:03d}",
            "pub_date": rel_dt.strftime("%Y-%m-%d"),
            "pub_date_rfc2822": format_datetime(rel_dt),
            "release_at": item["release_at"],
            "duration": success_meta["duration"],
            "size_bytes": success_meta["size_bytes"],
            "audio_url": audio_url,
        }
        by_num[ep_num] = entry
        data["episodes"] = sorted(by_num.values(), key=lambda e: e["number"])
        EPISODES_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        rendered_count += 1
        print(f"[STAGED] EP {ep_num} hazir! Zamanlanan yayin: {item['release_at']} -> {audio_url}")

    build_rss(EPISODES_JSON, RSS_XML, BASE_PAGES_URL)

    total_staged = sum(1 for item in plan_items if by_num.get(item["number"], {}).get("audio_url"))
    print(f"\n[SUMMARY] Bu calismada {rendered_count} yeni bolum seslendirildi. Toplam hazir kuyruk: {total_staged}/30.")

    if args.push and rendered_count > 0:
        subprocess.run(
            ["git", "add", "episodes.json", "docs/karanlik-dosya.xml", "queue_30_plan.json", "scripts_text/"],
            cwd=ROOT,
            check=True,
        )
        subprocess.run(
            ["git", "commit", "-m", f"Stage {rendered_count} pre-produced scheduled episodes ({total_staged}/30 ready)"],
            cwd=ROOT,
            check=True,
        )
        subprocess.run(["git", "push", "origin", "main"], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
