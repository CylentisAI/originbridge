"""The same offline field roles must hold for Arabic, English and mixed exporter notes."""

import pytest

from cepa.origins import normalize_country
from cepa.intake import (
    _offline_parse_messy_text,
    detect_corridor,
    parse_messy_text_to_shipment,
    parse_uploaded_file,
)


WORKSPACE = """السلام عليكم، شحنة مصل للعناية بالبشرة HS ٣٣٠٤٩٩٩٠ من مدينة دبي الصناعية إلى مومباي في الهند. قيمة التصدير ٥٨٠٬٠٠٠ درهم.
- مركّب ببتيدات HS ٢٩٣٦٫٩٠ من فرنسا ١٩٥٬٠٠٠ درهم
- عبوات بمضخة HS ٣٩٢٣٫٣٠ من الصين ١٣٥٬٠٠٠ درهم
- مثبّت بوليمري HS ٣٤٠٢٫٤٢ من ألمانيا ٦٢٬٠٠٠ درهم
- عطر العود HS ٣٣٠٢٫٩٠ من الإمارات ٤٨٬٠٠٠ درهم"""


def parse(note):
    shipment, meta = parse_messy_text_to_shipment(note, use_live_llm=False)
    assert meta["mode"] == "offline_parser"
    assert all(not row.origin_verified and not row.swappable for row in shipment.bom_lines)
    return shipment


def test_arabic_workspace_note_matches_text_upload():
    ship = parse(WORKSPACE)
    uploaded, _ = parse_uploaded_file(WORKSPACE.encode("utf-8-sig"), "رسالة.txt")
    assert ship.product_hs_code == "33049990"
    assert ship.destination_corridor == "UAE-IN"
    assert ship.fob_value_aed == 580000 and ship.ex_works_value_aed is None
    assert [(r.hs_code, r.cost_aed, r.origin_country) for r in ship.bom_lines] == [
        ("2936.90", 195000, "FR"),
        ("3923.30", 135000, "CN"),
        ("3402.42", 62000, "DE"),
        ("3302.90", 48000, "AE"),
    ]
    assert uploaded.bom_lines == ship.bom_lines
    assert uploaded.product_hs_code == ship.product_hs_code
    assert uploaded.destination_corridor == ship.destination_corridor
    assert uploaded.fob_value_aed == ship.fob_value_aed


@pytest.mark.parametrize("heading", [
    "المنتج النهائي، الرمز الجمركي ٣٣٠٤٩٩٩٠",
    "الرمز الجمركي للمنتج: ۳۳۰۴۹۹۹۰",
    "شحنة مصل للبشرة رمز النظام المنسق ٣٣٠٤٩٩٩٠",
    "نصدر مصل البشرة رمز التعرفة الجمركية ٣٣٠٤٩٩٩٠",
    "رمز المنتج النهائي هو 33049990",
    "المنتج HS code: 33049990",
    "Shipping serum code 33049990",
    "Exporting skincare serum HS 33049990",
    "Finished product HS 33049990",
])
def test_equivalent_product_headings_and_explicit_values(heading):
    ship = parse(f"{heading} إلى أستراليا. قيمة التصدير ٦٥٠٬٠٠٠ د.إ.؛ سعر المصنع 600 ألف درهم\n"
                 "عبوات من الصين الرمز الجمركي ٣٩٢٣٫٣٠ | ١٢٠٬٠٠٠٫٥٠ درهم")
    assert ship.product_hs_code == "33049990"
    assert ship.fob_value_aed == 650000 and ship.ex_works_value_aed == 600000
    assert ship.destination_corridor == "UAE-AU"
    row, = ship.bom_lines
    assert (row.hs_code, row.cost_aed, row.origin_country) == ("3923.30", 120000.5, "CN")


@pytest.mark.parametrize("label", [
    "قيمة الشحنة", "إجمالي قيمة الفاتورة", "فوب", "قيمة التصدير",
    "شحنة إلى الهند بقيمة", "لدي شحنة إلى الهند قيمتها",
    "FOB", "Export value", "Total invoice", "Invoice total", "Shipment total", "Export total",
])
def test_total_cannot_become_a_material(label):
    ship = parse(f"{label} ٦٥٠٬٠٠٠ درهم، عبوات من الصين HS 392330 AED 90,000، "
                 "عطر من فرنسا رمز البند ۳۳۰۲۹۰ | ٢٠٬٠٠٠ درهم؛ إجمالي المواد ١١٠٬٠٠٠ درهم.")
    assert ship.fob_value_aed == 650000 and not ship.product_hs_code
    assert [(x.origin_country, x.cost_aed) for x in ship.bom_lines] == [("CN", 90000), ("FR", 20000)]


@pytest.mark.parametrize("label", [
    "إجمالي المواد", "التكلفة الإجمالية للمواد", "مجموع التكاليف", "المجموع",
    "ضريبة القيمة المضافة", "الشحن", "التأمين", "Total materials", "Materials subtotal",
    "مصاريف النقل", "رسوم الشحن", "القيمة الجمركية", "أجور التوصيل",
])
def test_no_subtotal_freight_or_tax_double_counting(label):
    ship = parse(f"قيمة التصدير ٢٠٠٠ درهم\nمادة خام ١٢٣٤٫٥٦ درهم\n- {label} ١٢٣٤٫٥٦ درهم")
    row, = ship.bom_lines
    assert row.cost_aed == 1234.56 and not row.hs_code


def test_timestamped_chat_preserves_field_labels_and_unverified_origins():
    ship = parse(
        "[٢٦/١٢/٢٠٢٦، ٠٢:٢٢ م] محمد: شحنة مصل HS ٣٣٠٤٩٩٩٠ إلى الهند\n"
        "[٢٦/١٢/٢٠٢٦، ٠٢:٢٣ م] قيمة الشحنة: ٥٨٠٬٠٠٠ درهم\n"
        "[٢٦/١٢/٢٠٢٦، ٠٢:٢٤ م] محمد: عبوات من الصين HS ٣٩٢٣٣٠ بتكلفة ١٣٥٬٠٠٠ درهم\n"
        "[٢٦/١٢/٢٠٢٦، ٠٢:٢٥ م] خالد: عطر من دبي €42k المنشأ غير معروف"
    )
    assert ship.product_hs_code == "33049990" and ship.destination_corridor == "UAE-IN"
    assert ship.fob_value_aed == 580000
    bottle, perfume = ship.bom_lines
    assert bottle.hs_code == "3923.30" and bottle.origin_country == "CN"
    assert perfume.origin_country is None
    assert perfume.currency == "EUR" and perfume.cost_foreign == 42000


def test_no_shipment_facts_filled_from_a_component_or_decimal_cost():
    ship = parse("FOB AED 5000\nعبوات من الهند HS ٣٩٢٣٣٠ AED 1200\nعطر من دبي AED 1000.40")
    assert ship.destination_corridor == "UAE-UNSET" and ship.product_hs_code == ""
    assert ship.bom_lines[0].hs_code == "3923.30" and ship.bom_lines[0].origin_country == "IN"
    assert not ship.bom_lines[1].hs_code and ship.bom_lines[1].origin_country is None


def test_partial_chat_intake_can_ask_for_missing_values():
    draft = _offline_parse_messy_text("شحنة حلوى رمز النظام المنسق ١٨٠٦٣٢ إلى صربيا")
    assert draft["destination_corridor"] == "UAE-RS" and draft["product_hs_code"] == "180632"
    assert draft["fob_value_aed"] is None and not draft["bom_lines"]
    draft = _offline_parse_messy_text("المنتج HS ٣٣٠٤٩٩٩٠ درهم\nعبوات ٩٠٠ درهم")
    assert draft["fob_value_aed"] is None and len(draft["bom_lines"]) == 1


@pytest.mark.parametrize("note", [
    "قيمة الشحنة ٦٥٠٬٠٠٠\nعبوات من الصين ١٢٠٬٠٠٠ درهم",
    "قيمة الشحنة ٦٥٠٬٠٠٠، عبوات ١٢٠٬٠٠٠ درهم",
    "قيمة الشحنة ٦٥٠٬٠٠٠، عبوات AED ١٢٠٬٠٠٠",
    "عبوات ١٢٠٬٠٠٠ درهم، قيمة الشحنة ٦٥٠٬٠٠٠",
    "FOB 650000, bottles AED 120000",
    "FOB AED 650000, AED 120k",
    "FOB AED 1000.00; FOB 1000.01 AED",
    "FOB 1000 AED; سعر المصنع ٨٠٠٫٠٠ درهم؛ EXW AED 800.01",
    "قيمة الشحنة ٦٥٠٬٠٠٠ درهم؛ قيمة التصدير AED 500,000",
    "FOB AED 650,000 سعر المصنع 500,000 درهم",
    "فوب ٦٥٠٬٠٠٠ درهم؛ عبوات HS 392330 درهم",
    "فوب ٦٥٠٬٠٠٠ درهم؛ عبوات HS 392330",
    "فوب ٦٥٠٬٠٠٠ درهم؛ عبوات HS 392330 $20 HS 330299",
    "فوب ٦٥٠٬٠٠٠ درهم؛ رمز المنتج 33049990؛ المنتج HS ١٨٠٦٣٢",
    "شحنة مصل HS 33049990 AED 650,000",
    "قيمة الشحنة ١٢،٣٤ درهم",
    "فوب ٥٠٠ إلى ٦٠٠ درهم",
    "فوب ٦٠٠ درهم تقريباً",
    "فوب ٦٠٠ درهم للوحدة",
    "إجمالي المواد ١٢٠٬٠٠٠ درهم",
    "شحنة إلى الهند، عبوات بقيمة ١٢٠٬٠٠٠ درهم",
    "شحنة إلى الهند بقيمة ١٢٠٬٠٠٠ درهم؛ عبوات ١٢،٣٤ درهم",
    "قيمة الشحنة ٦٥٠٠٠٠، عبوات HS ٣٩٢٣٣٠ من الصين AED 120000",
])
def test_ambiguous_or_incomplete_amounts_fail_closed(note):
    with pytest.raises(ValueError):
        parse(note + "\nعطر HS 330290 من فرنسا ٣٠ درهم")


@pytest.mark.parametrize(("destination", "code"), [
    ("الهند", "IN"), ("سيدني", "AU"), ("إسطنبول", "TR"), ("جاكرتا", "ID"),
    ("بوسان", "KR"), ("ماليزيا", "MY"), ("هانوي", "VN"), ("تشيلي", "CL"),
    ("نيوزيلندا", "NZ"), ("العقبة", "JO"), ("بلغراد", "RS"), ("موريشيوس", "MU"),
    ("كوستاريكا", "CR"), ("تبليسي", "GE"), ("كمبوديا", "KH"), ("أذربيجان", "AZ"),
    ("أوكرانيا", "UA"), ("حيفا", "IL"), ("كازاخستان", "EAEU"), ("كينشاسا", "CD"),
    ("كينيا", "KE"), ("الفلبين", "PH"), ("نيجيريا", "NG"), ("الغابون", "GA"),
    ("سيراليون", "SL"), ("جمهورية أفريقيا الوسطى", "CF"),
])
def test_arabic_destination_labels_are_routing_hints_only(destination, code):
    assert detect_corridor(f"الوجهة: {destination}، شحنة تجريبية") == f"UAE-{code}"


@pytest.mark.parametrize("text", [
    "شحنة من الأردن إلى ناميبيا", "مادة من الهند", "شحنة إلى الهند أو أستراليا",
    "شحنة إلى كوريا الشمالية", "Shipment from India to Namibia", "Shipment to India or Australia",
])
def test_unclear_destination_is_not_inferred_from_origin(text):
    assert detect_corridor(text) == "UAE-UNSET"



@pytest.mark.parametrize("claim", [
    "مخزن الإمارات", "المخازن في الإمارات", "مستودع في الصين", "الموزّع من فرنسا",
    "من مكتبنا في الإمارات", "الوكيل في الصين", "مقر المورد فرنسا", "المورّد: الإمارات",
    "بلد الشحن الهند", "ميناء التصدير في الإمارات", "دولة المورد الصين",
    "تُشحن من الإمارات", "شُحنت من الصين", "شحنها عبر فرنسا", "مرسلة من الهند",
    "مشحونة من الإمارات", "يُرسل من ألمانيا", "المورّد في الإمارات",
    "الشحن من الإمارات", "صدرت من الإمارات", "التعبئة في الصين", "مغلفة في الهند",
    "مصنوعة في الهند؟", "الإمارات أو الصين", "الصين والإمارات", "الإمارات وفرنسا",
    "قد تكون من الإمارات، المنشأ قيد التحقق", "ليست من الإمارات", "لم تصنع في الصين",
    "UAE?", "China warehouse", "Dispatched from UAE", "Shipping from India",
    "consigned via France", "ship-from Germany", "supplier based in China",
    "Supplier: UAE", "Repacked in UAE", "Labelled in China",
])
def test_dispatch_address_or_ambiguous_country_is_not_a_manufacturing_claim(claim):
    assert normalize_country(claim, free_text=True) is None
    item, = parse("قيمة الشحنة ١٠٠٠ درهم\nعبوات HS ٣٩٢٣٣٠ " + claim + " ١٠٠ درهم").bom_lines
    assert item.origin_country is None
    assert not item.origin_verified


@pytest.mark.parametrize(("claim", "expected"), [
    ("صُنعت في الإمارات", "AE"), ("المنشأ الصين", "CN"), ("صناعة فرنسا", "FR"),
    ("Made in Germany", "DE"), ("بلد المنشأ الهند", "IN"),
])
def test_positive_claim_stays_an_unverified_hint(claim, expected):
    item, = parse("FOB AED 1000\nعبوات HS 392330 " + claim + " AED 100").bom_lines
    assert item.origin_country == expected and not item.origin_verified
