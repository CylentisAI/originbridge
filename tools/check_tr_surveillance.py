"""Check the complete original 2026/37 HTML against every published threshold.

From the repository root run python -m tools.check_tr_surveillance <saved-gazette.htm>.
Use the original downloaded bytes. The browser's Save Page operation can change them.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import re

from cepa.import_surveillance import SOURCE, _LIMITS


class Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = {}
        self.row = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        if tag == "td":
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == "td" and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        if tag == "tr" and len(self.row) == 3:
            national, _, minimum = self.row
            self.row = []
            if re.fullmatch(r"\d{4}(?:\.\d{2}){4}", national):
                code = national.replace(".", "")
                if code in self.items:
                    raise ValueError(f"Repeated item {national}")
                self.items[code] = int(minimum)


def verify(file):
    src = file.read_bytes()
    if sha256(src).hexdigest() != SOURCE["sha256"]:
        raise ValueError("Different source bytes. Check edition, scope and exceptions before importing.")
    parser = Table()
    parser.feed(src.decode("windows-1254"))
    parser.close()
    if parser.items != _LIMITS:
        raise ValueError("The code list or gross-weight thresholds differ.")
    print(len(parser.items), "verified import-surveillance items", SOURCE["url"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    verify(cli.parse_args().file)
