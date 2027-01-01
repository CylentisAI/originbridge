"""Hold customs valuation constant. Keep payer, supplier premium and price adjustment distinct."""
from decimal import Decimal

import pytest
from cepa import economics, commerce_ledger, channel_policy
from cepa.models import ShipmentInput
from cepa.examples import DEMO_SCENARIOS
from cepa.engine import evaluate_shipment
from cepa.reviewer import EvidenceLocator


def sample(term):
    return ShipmentInput.model_validate({**DEMO_SCENARIOS["skincare_india"]["shipment"], "incoterm":term})


@pytest.mark.parametrize("term", commerce_ledger.TERMS)
@pytest.mark.parametrize("extra,transfer", [(0,0), (125.42,0), (-147.94,0), (3000,50)])
def test_seller_price_transfer_depends_on_duty_payer(term, extra, transfer):
    ship = sample(term)
    wish = commerce_ledger.responsibility(commerce_ledger.Terms(incoterm=term))["duty"]
    gross = Decimal("2789.12")
    d = economics.deal(ship, float(gross), extra, transfer)
    assert d["duty_payer"] == wish == ("seller" if term == "DDP" else "buyer")
    assert Decimal(str(d["gross_duty_difference_aed"])) == gross
    assert d["buyer_increment_aed"] == float((0 if term == "DDP" else gross) - transfer)
    budget = (gross if term == "DDP" else 0) - Decimal(str(extra))
    assert d["exporter_increment_aed"] == float(budget + transfer)
    assert d["transfer_to_preserve_exporter_aed"] == max(0, -float(budget))
    assert Decimal(str(d["buyer_increment_aed"])) + Decimal(str(d["exporter_increment_aed"])) == (
        gross - Decimal(str(extra)))


@pytest.mark.parametrize("term", ["DDP","CIP","DAP","FOB","ddp","", "confirm", "DDP?"])
def test_saving_does_not_belong_to_buyer_by_default(term):
    ship = sample(term)
    payer = "seller" if term.upper() == "DDP" else "buyer" if term in ("CIP","DAP","FOB") else None
    v = evaluate_shipment(ship)
    assert v.economics["duty_payer"] == payer
    d = economics.deal(ship, 12000, 1000)
    en, ar = channel_policy.duty_message(d, "12,000")
    assert ("exporter" in en) == ("المصدّر" in ar) == (payer == "seller")
    assert ("Buyer" in en) == ("المشتري" in ar) == (payer == "buyer")
    if not payer:
        assert d["commercial_review"] == "CONFIRM_TERM"
        assert d["buyer_increment_aed"] is d["exporter_increment_aed"] is None
        assert d["share_to_preserve_exporter_pct"] is d["transfer_to_preserve_exporter_aed"] is None
        assert d["combined_net_aed"] == 11000


@pytest.mark.parametrize("page", [True, 2.0, 0, "2", 10000])
def test_typed_receipt_page_only(page):
    locator = dict(item="materials", reference="Test documents")
    assert EvidenceLocator.model_validate(dict(**locator, page=2)).page == 2
    with pytest.raises(ValueError):
        EvidenceLocator.model_validate(dict(**locator, page=page))
