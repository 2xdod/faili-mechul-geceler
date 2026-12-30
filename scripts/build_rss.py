import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from pathlib import Path

ISTANBUL_TZ = timezone(timedelta(hours=3))
ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"
ATOM_NS = "http://www.w3.org/2005/Atom"

ET.register_namespace("itunes", ITUNES_NS)
ET.register_namespace("atom", ATOM_NS)


def build_rss(episodes_json: Path, output_xml: Path, base_pages_url: str):
    data = json.loads(episodes_json.read_text(encoding="utf-8"))
    show = data["show"]
    episodes = data["episodes"]

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")

    feed_url = f"{base_pages_url.rstrip('/')}/{show['slug']}.xml"
    cover_url = f"{base_pages_url.rstrip('/')}/cover/{show['slug']}-artwork-3000.jpg"

    ET.SubElement(channel, "title").text = show["name"]
    ET.SubElement(channel, "link").text = base_pages_url.rstrip("/")
    ET.SubElement(channel, "language").text = show.get("language", "tr")
    ET.SubElement(channel, "description").text = show.get(
        "description",
        "Karanlıkta kalmış gerçek suç dosyaları, çözülemeyen gizemler ve tarihe gömülmüş faili meçhul vakalar. Her hafta yeni bir dosya.",
    )
    ET.SubElement(channel, "lastBuildDate").text = format_datetime(datetime.now(ISTANBUL_TZ))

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

    # Include only episodes that have a valid audio_url
    published = [ep for ep in episodes if ep.get("audio_url")]
    published.sort(key=lambda e: e["number"], reverse=True)

    for ep in published:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = ep["title"]
        ET.SubElement(item, "description").text = ep.get("summary", ep["title"])
        ET.SubElement(item, f"{{{ITUNES_NS}}}summary").text = ep.get("summary", ep["title"])
        ET.SubElement(item, f"{{{ITUNES_NS}}}episode").text = str(ep["number"])
        ET.SubElement(item, f"{{{ITUNES_NS}}}explicit").text = "false"

        if ep.get("duration"):
            ET.SubElement(item, f"{{{ITUNES_NS}}}duration").text = str(ep["duration"])

        guid = ET.SubElement(item, "guid", {"isPermaLink": "false"})
        guid.text = ep.get("guid", f"{show['slug']}-ep-{ep['number']:03d}")

        pub_str = ep.get("pub_date_rfc2822")
        if not pub_str:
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
    print(f"[RSS] Generated {output_xml} with {len(published)} episodes.")


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--episodes", type=Path, default=Path(r"f:\Podcast\Faili_Mechul\episodes.json"))
    p.add_argument("--output", type=Path, default=Path(r"f:\Podcast\Faili_Mechul\docs\karanlik-dosya.xml"))
    p.add_argument("--base-url", type=str, required=True)
    args = p.parse_args()
    build_rss(args.episodes, args.output, args.base_url)
