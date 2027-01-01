"""Independent Customs page anchors, with the missing code kept explicit."""
from collections import Counter
from datetime import date
from hashlib import sha256

import pytest

from cepa import indonesia_customs as customs, indonesia_law as law, national_data as db


def filing(code):
    return customs.detail(code, date(2026, 12, 29))["law"]["classification"]


def test_optical_anchor_counts_separate_searchable_and_contextual_pages():
    digest = sha256((db.DATA / law.CHAPTERS).read_bytes()).hexdigest()
    assert digest == customs.pins()[law.CHAPTERS]
    chapter = db.checked(law.CHAPTERS, digest)
    assert chapter["checked"] == "2026-12-29" and chapter["registry_sha256"] == law.PINS[law.REGISTER]
    assert chapter["ordinary_sha256"] == law.PINS[law.DATA]
    assert len(chapter["rows"]) == 1323 and chapter["missing"] == {"02109300": [2, 3]}
    pages = Counter()
    status = Counter()
    readings = Counter()
    latest = (0, 0, 0)
    sources = db.checked(law.REGISTER, law.PINS[law.REGISTER])
    for code, (page, number, reading) in chapter["rows"].items():
        ch = int(code[:2])
        assert latest < (ch, page, number)
        latest = (ch, page, number)
        label = filing(code)
        version = sources[f"chapter{ch:02}"]
        assert label["customs_row"] == number and label["customs_page"] == page
        assert label["customs_reading"] == reading and number >= 1
        assert any(
            s["url"] == version["url"] + f"#page={page}" and s["sha256"] == version["sha256"]
            for s in label["sources"]
        )
        pages[ch, page] += 1
        readings[reading] += 1
        status[label["customs_match"]] += 1
    assert len(pages) == 39 and sum(pages.values()) == 1323
    assert [pages[2, i] for i in (1, 2, 3)] == [42, 37, 3]
    assert readings == {"dual": 1049, "single": 202, "context": 72}
    assert status == {"scan": 1251, "context": 72}
    assert set(chapter["rows"]) == {
        r[0] for r in db._rows("ID") if r[-1] != "locator" and r[0] < "16" and r[0] != "02109300"
    }


@pytest.mark.parametrize(
    "code,page,row,read",
    [
        ("01012100", 1, 3, "dual"),
        ("01069000", 2, 26, "dual"),
        ("02109290", 2, 53, "dual"),
        ("02109910", 3, 2, "dual"),
        ("03011191", 1, 4, "single"),
        ("03011193", 1, 6, "context"),
        ("15030090", 1, 12, "context"),
        ("15180039", 4, 49, "context"),
        ("33049990", 1, None, None),
    ],
)
def test_examples_show_page_context_without_inferring_classification(code, page, row, read):
    label = filing(code)
    assert label["customs_page"] == page and label["customs_row"] == row
    assert label["customs_reading"] == read
    if read == "context":
        assert label["customs_match"] == "context"
        assert "unclear" in label["summary"][0] and "غير واضحة" in label["summary"][1]
    else:
        assert label["customs_match"] == ("text" if read is None else "scan")
    if code == "03011193":
        assert "Siamese" in label["path"][-1]["en"]


def test_omitted_row_is_linked_to_the_two_pages_and_the_actual_signed_instruments():
    entry = customs.detail("02109300", date(2026, 12, 29))
    label = entry["law"]["classification"]
    assert entry["serial"] == 133 and label["customs_match"] == "missing"
    assert label["customs_page"] is label["customs_row"] is label["customs_reading"] is None
    assert "reptiles" in label["path"][-1]["en"]
    assert all("02109300" in line and "133" in line for line in label["summary"])
    sources = db.checked(law.REGISTER, law.PINS[law.REGISTER])
    for key, page in [
        ("chapter02", 2),
        ("chapter02", 3),
        ("pmk26", 234),
        ("pmk87", 11),
        ("pmk62", 79),
        ("pmk50", 50),
        ("labels", 13),
    ]:
        assert any(
            ref["sha256"] == sources[key]["sha256"] and ref["page"] == page for ref in label["sources"]
        )
    assert entry["law"]["ordinary"]["pct"] == 5 and entry["law"]["comparison"]["preference"] == 0
    assert not entry["law"]["origin_verified"] and not entry["use_for_pricing"]


@pytest.mark.parametrize("kind", ["page", "missing", "edition"])
def test_wrong_scan_or_overwritten_omission_fails_closed(monkeypatch, kind):
    original = db.checked

    def changed(name, wanted):
        data = original(name, wanted)
        if name == law.CHAPTERS:
            if kind == "page":
                data["rows"]["01012100"][0] = 99
            elif kind == "missing":
                data["rows"]["02109300"] = [2, 54, "dual"]
            else:
                data["registry_sha256"] = "0" * 64
        return data

    law._edition.cache_clear()
    monkeypatch.setattr(db, "checked", changed)
    with pytest.raises(RuntimeError, match="Customs"):
        filing("02109300")
    law._edition.cache_clear()
