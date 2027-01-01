"""Structural tripwires are separate from behavioural and visual acceptance.

The expected paths, symbols and control IDs are extracted from the three
immutable archives. Do not update these from the running workspace. Explicit
moves keep a reviewer aware of any change to the implementation or surface.
"""
import ast
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import re

import pytest
from starlette.routing import Match

from cepa.web_app import app


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "tests/fixtures/interface-history.json").read_bytes().replace(b"\r\n", b"\n")
HISTORY = json.loads(SOURCE)
ORIGINAL = "Original-b63f6c4"
MOVES = {
    "agent_runtime." + name: "case_store." + name for name in (
        "InvalidStateTransitionError", "PermissionGateError", "init_runtime_db", "list_cases", "get_case",
        "get_case_pack_artifacts", "find_latest_case_by_phone",
    )
}
MOVES.update({
    "agent_runtime.make_sample_supplier_quote_pdf": "quotes.make_sample_supplier_quote_pdf",
    "intake.normalize_country": "origins.normalize_country",
    "web_app.deck_frames_redirect": "web_app.deck_redirect",
    "web_app.pitch_deck_pdf": "web_app.pitch_pdf",
    # /teleprompter still follows the subsequent public release's redirect.
    # The physical prompter is a separate local-only route, not a public deck.
    "web_app.filming_teleprompter": "presentation.teleprompter",
    "web_app.get_rulings_validation": "web_app.get_benchmark",
    "web_app.v1_check_origin": "web_app.run_agent_endpoint",
    # The old direct send helper is replaced by the consent-aware Graph transport.
    "whatsapp_adapter.send_whatsapp_reply": "whatsapp_graph.Graph.send",
})
FOUNDER_UI = (
    "cepa/static/workspace/app.js", "cepa/static/workspace/index.html",
    "cepa/static/conversation.html", "cepa/static/channel-view.js",
)


def test_unmodified_baseline_fixture():
    assert sha256(SOURCE).hexdigest() == "0b7d931345d63d0fef8760ab5b689067532b807dc6b4dba40ce25a0a16374166"
    assert set(HISTORY) == {ORIGINAL, "Improved-2b3cad8", "WhatsApp-b2e3f2a"}


def lab_endpoints():
    # The handset lab has a private environment. Never import it into the app.
    tree = ast.parse((ROOT / "tools/handsets/server.py").read_text(encoding="utf8"))
    return {
        f"{d.func.attr.upper()} {d.args[0].value}" for f in tree.body
        for d in getattr(f, "decorator_list", ())
        if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
        and isinstance(d.func.value, ast.Name) and d.func.value.id == "lab"
    }


@pytest.mark.parametrize("label", sorted(HISTORY))
def test_every_historical_route_is_still_registered(label):
    found = {f"{method} {r.path}" for r in app.routes for method in getattr(r, "methods", ())}
    assert set(HISTORY[label]["http"]) <= found
    assert set(HISTORY[label]["lab"]) <= lab_endpoints()
    # FastAPI may keep included routers nested. Match the actual request.
    for target in ("/presenter/", "/presenter/deck/", "/presenter/deck/OriginBridge_Pitch_Deck.pdf",
                   "/workspace", "/whatsapp", "/desk", "/protocol", "/markets", "/operations", "/industry"):
        scope = dict(type="http", method="GET", path=target, headers=[])
        assert any(r.matches(scope)[0] == Match.FULL for r in app.routes), target


@pytest.mark.parametrize("label", sorted(HISTORY))
def test_every_historical_definition_has_an_importable_callable(label):
    for rel, names in HISTORY[label]["definitions"].items():
        for name in names:
            path = f"{Path(rel).stem}.{name}"
            target = MOVES.get(path, path) if label == ORIGINAL else path
            module, *attrs = target.split(".")
            obj = import_module("cepa." + module)
            for attr in attrs:
                obj = getattr(obj, attr)
            assert callable(obj), (label, path, target)


@pytest.mark.parametrize("label", sorted(HISTORY))
def test_controls_still_exist_on_their_intended_surface(label):
    for rel, controls in HISTORY[label]["controls"].items():
        sources = [rel]
        if label == ORIGINAL:
            sources = FOUNDER_UI if rel.startswith("cepa/") else ["history/b63f6c4/" + rel]
        text = "\n".join((ROOT / s).read_text(encoding="utf8") for s in sources)
        literals = set(re.findall(r"""\bid=["']([a-zA-Z0-9_-]+)""", text))
        if label == ORIGINAL and rel.startswith("cepa/"):
            # The handset reads its approved actions from the Python service.
            actions = (ROOT / "cepa/founder_replay.py").read_text(encoding="utf8")
            assert "r.button" in text and "sample_choices" in text
            literals.update(re.findall(r"""add\(["'](btn-sim-[\w-]+)["']""", actions))
            literals.update(re.findall(r"""["'](btn-case-approve-[\w-]+)["']""", text))
        assert set(controls) <= literals, (label, rel, sorted(set(controls) - literals))
