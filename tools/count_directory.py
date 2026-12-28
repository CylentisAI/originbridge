"""Recount a prospecting list without collecting contact details.

Optional research dependencies only: beautifulsoup4 and requests.
The public page changes. Run on demand, never during a shipment.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from bs4 import BeautifulSoup

URL = "https://fiata.org/directory/ae/"


def normal(text):
    return " ".join(text.upper().split())


def counts(html):
    page = BeautifulSoup(html, "html.parser")
    groups = [node for node in page.select("main section")
              if node.h2 and node.h2.get_text(strip=True) == "Individual Members"]
    if len(groups) != 1:
        raise ValueError("Directory layout changed or this is not the full directory")
    data, dubai, segment = [], [], []
    for listing in groups[0].select("li:has(h3)"):
        name = normal(listing.h3.get_text())
        address = listing.find("dt", string="Postal Address")
        location = address.find_next_sibling("dd") if address else None
        parts = location.select("div") if location else []
        city = normal(parts[-1].get_text()) if len(parts) >= 2 else ""
        data.append((name, city))
        if city == "DUBAI":
            dubai.append(name)
            if re.search("JEBEL ALI|JAFZA", normal(location.get_text(" "))):
                segment.append(name)
    if not data or not dubai or not segment:
        raise ValueError("Check source coverage and field labels manually")
    content = "\n".join(sorted(name + " | " + city for name, city in data))
    return {
        "source": URL,
        "scope": "Prospect-list upper bounds. No buyer qualification, contact or demand inferred.",
        "member_entries": len(data), "distinct_names": len({x for x, _ in data}),
        "dubai_entries": len(dubai), "dubai_distinct_names": len(set(dubai)),
        "jebel_ali_or_jafza_dubai_entries": len(segment),
        "jebel_ali_or_jafza_dubai_distinct_names": len(set(segment)),
        "sorted_name_city_sha256": hashlib.sha256(content.encode()).hexdigest(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", type=Path, help="Optional local copy of the public FIATA UAE page")
    args = parser.parse_args()
    if args.html:
        source = args.html.read_bytes()
    else:
        import requests
        response = requests.get(URL, timeout=30)
        response.raise_for_status()
        source = response.content
    print(json.dumps(counts(source), indent=2))
