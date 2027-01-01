import json
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

ISTANBUL_TZ = timezone(timedelta(hours=3))
ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"
ATOM_NS = "http://www.w3.org/2005/Atom"

ET.register_namespace("itunes", ITUNES_NS)
ET.register_namespace("atom", ATOM_NS)


def normalize_duration(dur: str) -> str:
    parts = str(dur).strip().split(":")
    if len(parts) == 2:
        return f"00:{parts[0].zfill(2)}:{parts[1].zfill(2)}"
    if len(parts) == 3:
        return f"{parts[0].zfill(2)}:{parts[1].zfill(2)}:{parts[2].zfill(2)}"
    return str(dur)


def is_released(ep: dict, now_ist: datetime, include_future: bool = False) -> bool:
    if not ep.get("audio_url"):
        return False
    if include_future:
        return True
    rel = ep.get("release_at")
    if not rel:
        return True
    rel_dt = datetime.fromisoformat(rel)
    if rel_dt.tzinfo is None:
        rel_dt = rel_dt.replace(tzinfo=ISTANBUL_TZ)
    return rel_dt <= now_ist


def existing_guids(output_xml: Path) -> list[str]:
    if not output_xml.exists():
        return []
    try:
        tree = ET.parse(output_xml)
        return [g.text.strip() for g in tree.findall("./channel/item/guid") if g.text]
    except Exception:
        return []


def build_rss(
    episodes_json: Path,
    output_xml: Path,
    base_pages_url: str,
    include_future: bool = False,
    only_if_changed: bool = False,
) -> bool:
    data = json.loads(episodes_json.read_text(encoding="utf-8"))
    show = data["show"]
    episodes = data["episodes"]
    now_ist = datetime.now(ISTANBUL_TZ)

    published = [ep for ep in episodes if is_released(ep, now_ist, include_future=include_future)]
    published.sort(key=lambda e: e["number"], reverse=True)

    new_guids = [ep.get("guid", f"{show['slug']}-ep-{ep['number']:03d}") for ep in published]
    if only_if_changed and existing_guids(output_xml) == new_guids:
        print(f"[RSS] Degisiklik yok ({len(published)} aktif bolum yayinda).")
        return False

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")

    feed_url = f"{base_pages_url.rstrip('/')}/{show['slug']}.xml"
    cover_url = f"{base_pages_url.rstrip('/')}/cover/{show['slug']}-artwork-3000.jpg"

    ET.SubElement(channel, "title").text = show["name"]
    ET.SubElement(channel, "link").text = base_pages_url.rstrip("/")
    ET.SubElement(channel, "language").text = show.get("language", "tr")
    ET.SubElement(channel, "description").text = show.get(
        "description",
        "Karanlıkta kalmış gerçek suç dosyaları, çözülemeyen gizemler ve tarihe gömülmüş faili meçhul vakalar. Her Perşembe ve Pazar yeni bir dosya.",
    )
    ET.SubElement(channel, "lastBuildDate").text = format_datetime(now_ist)

    atom_link = ET.SubElement(channel, f"{{{ATOM_NS}}}link")
    atom_link.set("href", feed_url)
    atom_link.set("rel", "self")
    atom_link.set("type", "application/rss+xml")

    ET.SubElement(channel, f"{{{ITUNES_NS}}}author").text = show.get("author", "Podcast Stüdyosu")
    ET.SubElement(channel, f"{{{ITUNES_NS}}}type").text = show.get("type", "episodic")
    ET.SubElement(channel, f"{{{ITUNES_NS}}}explicit").text = "true" if show.get("explicit") else "false"

    owner = ET.SubElement(channel, f"{{{ITUNES_NS}}}owner")
    ET.SubElement(owner, f"{{{ITUNES_NS}}}name").text = show.get("author", "Podcast Stüdyosu")
    ET.SubElement(owner, f"{{{ITUNES_NS}}}email").text = show.get("owner_email", "col.pemin534@gmail.com")

    ET.SubElement(channel, f"{{{ITUNES_NS}}}image", {"href": cover_url})
    ET.SubElement(channel, f"{{{ITUNES_NS}}}category", {"text": show.get("category", "True Crime")})

    for ep in published:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = ep["title"]
        ET.SubElement(item, "description").text = ep.get("summary", ep["title"])
        ET.SubElement(item, f"{{{ITUNES_NS}}}summary").text = ep.get("summary", ep["title"])
        ET.SubElement(item, f"{{{ITUNES_NS}}}episode").text = str(ep["number"])
        ET.SubElement(item, f"{{{ITUNES_NS}}}explicit").text = "false"

        if ep.get("duration"):
            ET.SubElement(item, f"{{{ITUNES_NS}}}duration").text = normalize_duration(ep["duration"])

        guid = ET.SubElement(item, "guid", {"isPermaLink": "false"})
        guid.text = ep.get("guid", f"{show['slug']}-ep-{ep['number']:03d}")

        pub_str = ep.get("pub_date_rfc2822")
        if not pub_str:
            if ep.get("release_at"):
                dt = datetime.fromisoformat(ep["release_at"])
            else:
                dt = datetime.fromisoformat(ep["pub_date"]).replace(tzinfo=ISTANBUL_TZ)
            pub_str = format_datetime(dt)
        ET.SubElement(item, "pubDate").text = pub_str

        ET.SubElement(
            item,
            "enclosure",
            {
                "url": ep["audio_url"],
                "length": str(ep.get("size_bytes", 0)),
                "type": "audio/mpeg",
            },
        )

    output_xml.parent.mkdir(parents=True, exist_ok=True)
    tree = ET.ElementTree(rss)
    ET.indent(tree, space="  ")
    tree.write(output_xml, encoding="utf-8", xml_declaration=True)
    staged_future = sum(1 for ep in episodes if ep.get("audio_url") and not is_released(ep, now_ist))
    print(f"[RSS] Generated {output_xml} with {len(published)} live episodes ({staged_future} scheduled in queue).")
    return True


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--episodes", type=Path, default=Path("episodes.json"))
    p.add_argument("--output", type=Path, default=Path("docs/karanlik-dosya.xml"))
    p.add_argument("--base-url", type=str, default="https://2xdod.github.io/faili-mechul-geceler")
    p.add_argument("--include-future", action="store_true")
    p.add_argument("--only-if-changed", action="store_true")
    args = p.parse_args()
    build_rss(
        args.episodes,
        args.output,
        args.base_url,
        include_future=args.include_future,
        only_if_changed=args.only_if_changed,
    )
