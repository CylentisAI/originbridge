"""Independent controls for the signed PMK 87 reader, its receipts and every period."""
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
import gzip
from hashlib import sha256
import json

import pytest

from cepa import indonesia_periods as periods, national_data as db
from tools import check_id_periods as builder


def detail(code, day="2026-12-29"):
    return periods.detail(code, date.fromisoformat(day))


def compressed():
    return json.loads(gzip.decompress((db.DATA / periods.FILE).read_bytes()))


def test_replay_transcript_bindings_and_dictionary_compression():
    digest = "c49e867cfb48960b2bc6267367676e2c099c26a0887d2f411514f17da5eb4a74"
    raw = gzip.decompress((db.DATA / periods.FILE).read_bytes())
    assert sha256(raw).hexdigest() == digest
    assert periods.pins() == {periods.FILE: digest}
    data = json.loads(raw)
    assert data["direction"] == "AE to ID" and data["source"] == builder.SOURCE
    assert data["url"] == builder.URL and data["mirror"] == builder.MIRROR
    assert data["labels_sha256"] == builder.LABELS
    assert data["bindings"] == builder.BINDINGS
    assert len(data["profiles"]) == len(set(map(tuple, data["profiles"]))) == 51
    transcript = periods._unpack(data)
    assert builder.digest(transcript) == builder.READING == periods.READING
    assert builder.pack(transcript) == data
    builder.compare(transcript, *map(builder._prior, builder.BINDINGS))


def test_changed_inputs_stop_replay_before_any_table_is_used(tmp_path, monkeypatch):
    # Fail before loading the offline image dependencies or reading any previous tariff.
    def opened_prior(*args):
        pytest.fail("No tariff comparison before confirming the signed file")

    monkeypatch.setattr(builder, "_prior", opened_prior)
    document = tmp_path / "ID.pdf"
    document.write_bytes(b"truncated local copy")
    report = {
        "url": builder.URL,
        "resolved": builder.URL,
        "status": 200,
        "date": "2026-12-29",
        "sha256": builder.SOURCE,
        "size": 28_799_803,
    }
    for override in ({}, {"status": 404}, {"resolved": builder.MIRROR}, {"date": "2026-12-28"}):
        document.with_suffix(".pdf.json").write_text(json.dumps({**report, **override}), encoding="utf-8")
        with pytest.raises(ValueError, match="PMK 87 source"):
            builder._signed_evidence(tmp_path, document)


def test_all_attestations_are_bound_to_printed_positions():
    labels = builder.labels()
    frozen = periods._unpack(compressed())
    entries = {f"{r[0]}.{r[1]}": r for r in frozen["entries"]}
    assert len(entries) == 11_468 and set(r[0] for r in entries.values()) == set(range(7, 490))
    assert len(labels["header_pages"]) == len(set(frozen["headrefs"])) == 36
    assert Counter(r[-1] for r in entries.values()) == {"glyph": 11_258, "visual": 210}
    assert Counter("".join(r[5] for r in entries.values())) == {"W": 118_338, "D": 7149, "V": 661}
    assert len(labels["identity_anchors"]) == 22 and len(labels["identity_labels"]) == 210
    for refs in ("identity_anchors", "identity_labels"):
        for site, label in labels[refs].items():
            serial, code = label.split()
            assert entries[site][2:4] == [serial, code.removeprefix("ex").replace(".", "")]
    assert len(labels["rate_anchors"]) == 360 and len(labels["rate_labels"]) == 661
    for refs in ("rate_anchors", "rate_labels"):
        for position, label in labels[refs].items():
            place, slot = position.rsplit(".", 1)
            index = int(slot) - 3
            assert 0 <= index < 11 and entries[place][4][index] == label
            if refs == "rate_labels":
                assert entries[place][5][index] == "V"
    assert len(frozen["quota"]) == 89
    assert len(set(tuple(row[:3]) for row in frozen["quota"])) == 89
    assert set(row[0] for row in frozen["quota"]) == set(range(490, 499))


def test_every_heading_and_printed_ordinary_period():
    stats = periods.coverage()
    assert stats == {
        "period_lines": 11414,
        "period_ordinary_lines": 11299,
        "period_cells": 124289,
        "period_confirmed": 124289,
        "period_unresolved": 0,
        "period_numeric_cells": 112574,
        "period_mfn_cells": 11715,
        "period_visual_matches": 7730,
        "period_optical_matches": 116559,
        "period_split_markers": 286,
        "period_split_cells": 594,
        "period_quota_main_cells": 979,
        "period_quota_in_cells": 979,
        "period_quota_out_terms": 89,
        "period_quota_pools": 56,
        "period_excluded_locators": 63,
    }
    headings, ordinary, dispositions = Counter(), Counter(), Counter()
    serial = 0
    for code, page, _, label, series, kind in db._rows("ID"):
        x = detail(code)
        headings[kind] += 1
        if kind == "locator":
            assert x is None
            continue
        serial += 1
        assert x["scope"] == "transcription_only" and not x["origin_confirmed"]
        assert x["reading_sha256"] == builder.READING
        assert x["confirmed"] and x["unresolved"] == 0
        assert x["status"] == "corroborated" and x["observed"] == x["series"][3]
        assert x["index"] == 3 and x["column"] == 8
        assert x["code"] == code and x["serial"] == str(serial)
        assert x["page"] == page and x["row"] >= 1 and x["identity_basis"] in {"visual", "glyph"}
        assert x["reviewed"] == len(x["series"]) == len(x["dispositions"]) == 11
        assert x["sources"][0]["page"] == page
        assert all(
            r["url"] == builder.URL + "#page=" + str(r["page"]) and r["sha256"] == builder.SOURCE
            for r in x["sources"]
        )
        if kind in ("split", "quota"):
            assert x["kind"] == kind and not series and bool(label)
            continue
        assert x["kind"] == "ordinary" and not x["splits"] and x["quota"] is None
        dispositions.update(x["dispositions"])
        for value, prior in zip(x["series"], series, strict=True):
            if prior == "MFN":
                assert value == prior
                ordinary["MFN"] += 1
            else:
                assert value.endswith("%") and Decimal(value[:-1]) == Decimal(str(prior))
                ordinary["percentage"] += 1
    assert serial == 11_414
    assert headings == {
        "scan": 11224,
        "transcribed": 51,
        "checked_scan": 24,
        "quota": 89,
        "split": 26,
        "locator": 63,
    }
    assert dispositions == {"visual_match": 7730, "optical_match": 116559}
    assert ordinary == {"MFN": 11715, "percentage": 112574}


def test_annual_cutovers_decimal_readings_and_non_numeric_holds():
    for code in ("18069010", "39013000", "38085919"):
        x = detail(code, "2023-08-31")
        assert x["status"] == "before_entry"
        assert x["observed"] is x["index"] is x["column"] is None
        assert not x["confirmed"] and not any(v["confirmed"] for v in x["splits"])
        assert "September" in periods.guidance(x)[0]
        if x["quota"]:
            q = x["quota"]
            assert not q["confirmed"] and not q["no_quota"]
            assert q["kg"] is q["in_quota"] is q["out_quota"] is None
    states = ["17.1%", "14.3%", "11.4%", "8.6%", "5.7%", "2.9%"] + ["0.0%"] * 5
    for i, observed in enumerate(states):
        for day in (date(2023 + i, 1 if i else 9, 1), date(2023 + i, 12, 31)):
            x = periods.detail("18069010", day)
            assert x["serial"] == "1453" and x["page"] == 62
            assert x["observed"] == observed and x["series"] == states
            assert x["column"] == 5 + i and x["index"] == i
    assert detail("18069010", "2090-01-01")["column"] == 15
    assert detail("01013090", "2023-09-01")["observed"] == "4.0%"
    assert detail("01022919", "2024-01-01")["observed"] == "3.6%"
    assert detail("33021020")["series"] == ["MFN"] * 11
    for code in ("01052020", "02121100", "010130", 1013090, None, "", " 01013090", "０１０１３０９０"):
        assert detail(code) is None
    for when in (None, "2026-09-15", datetime(2026, 9, 15)):
        with pytest.raises(ValueError, match="date"):
            periods.detail("01013090", when)


def test_split_headings_do_not_select_a_child_even_after_the_last_period():
    controls = builder._prior("id-customs-v1.json")["splits"]
    count = 0
    for code, group in controls.items():
        parent = detail(code)
        assert parent["series"] == ["SPLIT"] * 11 and parent["quota"] is None
        for child, prior in zip(parent["splits"], group["alternatives"], strict=True):
            assert child["serial"] == prior["serial"] and child["page"] == prior["page"]
            assert child["kind"] == "subentry" and child["code"] == code
            assert child["dispositions"] == ["visual_match"] * 11
            rates = [Decimal(v.removesuffix("%")) for v in child["series"]]
            assert rates == [Decimal(str(v)) for v in prior["rates"]]
            count += len(rates)
    assert count == 594
    r = detail("38085919", "2023-09-01")
    assert r["page"] == 138 and [s["page"] for s in r["sources"]][:2] == [138, 139]
    assert [(v["serial"], v["page"], v["observed"]) for v in r["splits"]] == [
        ("3223a", 139, "4.0%"),
        ("3223b", 139, "8.0%"),
    ]
    assert len(detail("84798300")["splits"]) == 3
    assert detail("94054140", "2032-12-31")["splits"][1]["observed"] == "5.0%"
    assert detail("94054140", "2033-01-01")["splits"][1]["observed"] == "3.5%"


def test_quota_control_on_each_line_without_inventing_an_allocation():
    groups = Counter()
    pools = set()
    checked = 0
    for code, t in db.ID_TERMS["lines"].items():
        group = t["group"]
        groups[group] += 1
        pool = db.ID_TERMS["pools"][t["pool"]]
        for i in range(11):
            x = periods.detail(code, date(2023 + i, 9, 1))
            q = x["quota"]
            released = i == 10 and group != 2
            assert x["kind"] == "quota" and x["observed"] == ("0.0%" if released else f"TRQ {group}")
            assert q["serial"] == x["serial"] == str(t["serial"]) and q["page"] == t["page"]
            assert q["pool"] == t["pool"] and sorted(q["pool_codes"]) == sorted(pool["codes"])
            pools.add(q["pool"])
            assert q["pool_pages"] == sorted(pool["pages"])
            assert set(q["pool_pages"]) <= {s["page"] for s in x["sources"]}
            assert q["reviewed"] == 11 and q["unresolved"] == 0 and q["dispositions"] == ["visual_match"] * 11
            assert q["no_quota"] is released and q["allocation_confirmed"] is False
            assert q["kg"] == pool["kg"][i] and q["kg_series"] == pool["kg"]
            assert q["out"] == t["out"] and q["out_quota"] == (None if released else t["out"])
            expected = t["in"][i]
            inside = q["in_series"][i]
            if group == 2:
                assert inside == expected == "50% MFN" and q["out_quota"] == "MFN"
            else:
                assert Decimal(inside.removesuffix("%")) == Decimal(str(expected))
            assert q["in_quota"] == (None if released else inside)
            checked += 1
    assert checked == 979 and len(pools) == 56
    assert groups == {1: 27, 2: 33, 3: 14, 4: 15}


def test_merged_cells_and_annex_b_table_3_2_are_single_shared_amounts():
    for code in ("39079950", "39079960", "39079990"):
        q = detail(code, "2023-09-01")["quota"]
        assert q["shared"] and q["pool_pages"] == [492]
        assert q["pool_codes"] == ["39079950", "39079960", "39079990"]
        assert q["kg"] == 1_771_608 and q["full_annual_kg_2023"] == 5_314_823
    q = detail("39013000", "2023-09-01")["quota"]
    assert q["pool_pages"] == [495, 496, 497] and len(q["pool_codes"]) == 14
    assert q["kg"] == 33_333_333 and q["full_annual_kg_2023"] == 100_000_000
    assert q["kg_series"] == [33_333_333, 200_000_000, 300_000_000, 400_000_000] + [521_500_000] * 6 + [None]
    q = detail("39039099", "2023-09-01")["quota"]
    assert q["page"] == 498 and q["pool_pages"] == [497, 498] and len(q["pool_codes"]) == 15
    assert q["kg"] == 16_278_064 and q["full_annual_kg_2023"] == 48_834_193
    assert detail("39031110")["quota"]["pool"] == q["pool"]
    assert detail("32071000", "2053-05-10")["quota"]["kg"] == 1_909_520
    assert detail("69073019", "2023-09-01")["quota"]["kg"] == 2


def test_responses_are_detached_and_guidance_keeps_scope_clear():
    for code, term, ar_term in (
        ("01052020", "on hold", "المراجعة"),
        ("01013090", "Origin", "المنشأ"),
        ("39013000", "allocation", "تخصيصها"),
        ("38085919", "subentry", "الفرعي"),
    ):
        record = detail(code)
        en, ar = periods.guidance(record)
        assert term in en and ar_term in ar
        if not record:
            continue
        baseline = detail(code)
        record["sources"][0]["page"] = 0
        record["series"].clear()
        record["dispositions"].clear()
        if record["splits"]:
            record["splits"][0]["series"].clear()
        if record["quota"]:
            for k in ("pool_codes", "pool_pages", "kg_series", "in_series"):
                record["quota"][k].clear()
        assert detail(code) == baseline
    periods.coverage().clear()
    assert periods.coverage()["period_lines"] == 11414
    assert "allocation" not in periods.guidance(detail("39013000", "2033-01-01"))[0]


def test_malformed_or_reordered_edition_is_rejected(monkeypatch):
    data = compressed()
    first = data["entries"][0]
    original_index = first[4]
    for wrong in (-1, True, len(data["profiles"]), "0"):
        first[4] = wrong
        with pytest.raises(RuntimeError, match="Mismatched"):
            periods._unpack(data)
    first[4] = original_index
    data["entries"].reverse()
    with pytest.raises(RuntimeError, match="Mismatched"):
        periods._unpack(data)
    data["entries"].reverse()
    data["bindings"]["ID.json.gz"] = "f" * 64
    read = db.checked

    def alternate(name, digest):
        return data if name == periods.FILE else read(name, digest)

    periods._edition.cache_clear()
    try:
        with monkeypatch.context() as m:
            m.setattr(db, "checked", alternate)
            with pytest.raises(RuntimeError, match="Mismatched"):
                detail("18069010")
        with monkeypatch.context() as m:
            m.setitem(db.MANIFEST["checks"], periods.FILE, "f" * 64)
            with pytest.raises(RuntimeError, match="checksum"):
                detail("18069010")
    finally:
        periods._edition.cache_clear()


def test_swapped_annual_cells_national_pages_and_split_serials_are_rejected():
    capture = periods._unpack(compressed())
    schedule, customs, ledger, staging = map(builder._prior, builder.BINDINGS)
    item = next(x for x in schedule if x[0] == "18069010")
    item[4][1], item[4][2] = item[4][2], item[4][1]
    with pytest.raises(ValueError, match="period differs"):
        builder.compare(capture, schedule, customs, ledger, staging)
    item[4][1], item[4][2] = item[4][2], item[4][1]
    item[1] += 1
    with pytest.raises(ValueError, match="Different printed page"):
        builder.compare(capture, schedule, customs, ledger, staging)
    item[1] -= 1
    split = customs["splits"]["38085919"]["alternatives"]
    split[0]["serial"], split[1]["serial"] = split[1]["serial"], split[0]["serial"]
    with pytest.raises(ValueError, match="period differs"):
        builder.compare(capture, schedule, customs, ledger, staging)
    capture["entries"][0][0] += 1
    with pytest.raises(ValueError, match="not been independently reproduced"):
        builder.pack(capture)


def test_quota_pool_and_outside_payment_terms_cannot_be_changed():
    capture = periods._unpack(compressed())
    ledger = builder._prior("id-allocations.json")
    row = ledger["lines"]["39013000"]
    pool = ledger["pools"][row["pool"]]
    pool["kg"][0] = 100_000_000
    with pytest.raises(ValueError, match="Quota kg"):
        builder.check_quotas(capture, ledger)
    pool["kg"][0] = 33_333_333
    row["out"] = "MFN"
    with pytest.raises(ValueError, match="out-of-quota"):
        builder.check_quotas(capture, ledger)
    row["out"] = "50% MFN"
    row["pool"] = ledger["lines"]["39031110"]["pool"]
    with pytest.raises(ValueError, match="Quota split"):
        builder.check_quotas(capture, ledger)
