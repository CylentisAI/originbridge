"""The archived presentation is readable only on the offline exercise host.

Never serve a directory, the recording originals, or a request-selected script.
The on-disk archive stays byte-for-byte the same. Runtime links, local fonts,
the distinction between generations and the result of the current test are
the only adaptations.
"""
from pathlib import Path
import re
import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse

from cepa.ops_access import can_demo


router=APIRouter(include_in_schema=False)
ROOT=Path(__file__).resolve().parents[1]/"history"/"b63f6c4"/"submission"
STATIC=Path(__file__).with_name("static")
PICS=frozenset({"hero-dubai-port.jpg","editorial-uae-factory.jpg",
                "live-whatsapp-pivot.png","live-prefiling-pdf.png"})
FONTS="""
@font-face{font-family:'Outfit';font-style:normal;font-weight:100 900;
src:url(/static/vendor/outfit/outfit-latin-wght-normal.woff2) format('woff2')}
@font-face{font-family:'JetBrains Mono';font-style:normal;font-weight:100 800;
src:url(/static/vendor/jetbrains-mono/jetbrains-mono-latin-wght-normal.woff2) format('woff2')}
.archive{font:500 12px/1.3 Outfit,sans-serif;color:#fcdfa0;border:1px solid #927943;
padding:6px 10px;border-radius:7px;background:#191914}
.archive a{color:inherit;text-underline-offset:2px}
:focus-visible{outline:3px solid #cd7b13;outline-offset:3px}
"""
DECK="""
.archive{position:fixed;top:10px;right:10px;z-index:80}
@media(max-width:560px){.nav-bar{flex-wrap:wrap;gap:3px}.nav-bar :is(button,a){padding:6px;font-size:11px}}
"""
PROMPT="""
:root{--ink3:#a9afbf}
.stage{padding-top:max(var(--head,12rem),30vh)}
.eyeline{top:max(var(--head,12rem),30%)}
.btn-play{color:#101115}
.check-card a{text-decoration:underline;text-underline-offset:.18em}
.check-card{overflow-wrap:anywhere}
.bar .controls :disabled{opacity:.58;cursor:default}
@media(max-width:720px){.controls,.bar,.tabs{gap:5px}.tabs .tab,.btn{padding:7px 8px}}
"""
LIVE_CHECK="""const r = await fetch("/api/v1/rulings-validation");
        if (!r.ok) throw Error();
        const x = await r.json();
        if (!x.available || !Number.isInteger(x.total_cases) || !x.total_cases ||
            !Number.isInteger(x.passed) || x.passed<0 || x.passed>x.total_cases) throw Error();
        liveOut.textContent = x.passed + "/" + x.total_cases + " current engineering tests passed. " + x.scope;
      } catch (err) {
        liveOut.textContent = "No result. The local test service could not be verified. Retry the check.";
      } finally {"""


def _guard(request):
    if not can_demo(request) or not ROOT.is_dir():
        raise HTTPException(404,"No local presentation.")


def _render(request,name):
    _guard(request)
    prompt=name=="teleprompter.html"
    body=(ROOT/name).read_text(encoding="utf-8")
    body=re.sub(r'<link[^>]*https://fonts\.[^>]+>',"",body)
    body=body.replace("/deck/","/presenter/deck/").replace(
        '<a href="https://originbridge-web-production.up.railway.app/" target="_blank">',
        '<a href="/" target="_blank" rel="noopener">Local exercise · archived URL ' )
    style=FONTS+(PROMPT if prompt else DECK)
    body=body.replace("</head>",'<style>'+style+'</style></head>',1)
    archive='<span class="archive">Original pitch · historical assumptions · <a href="/operations?tab=studio">Exercise</a></span>'
    if prompt:
        body=body.replace('<div class="tabs">','<div class="tabs">'+archive,1)
        body=body.replace('  let activeTab =',"""
  const header=document.querySelector(".bar");
  const size=()=>document.documentElement.style.setProperty("--head", (header.offsetHeight+14)+"px");
  new ResizeObserver(size).observe(header);
  size();
  let activeTab =""",1)
        body=body.replace('class="stage" id="stage"','class="stage" id="stage" tabindex="0" aria-label="Script"',1)
        body=body.replace('if (e.code === "Space")','if (e.target.matches("input")) return;\n    if (e.code === "Space")',1)
        body=body.replace('    activeTab = name;',"""
    activeTab = name;
    if (name === 'setup' && stage.classList.contains('mirrored')) mirrorBtn.click();
    for (const b of [playBtn,mirrorBtn,spdInput,szInput]) b.disabled=(name==='setup');""",1)
        body=body.replace('    playing = v;', '    playing = v && activeTab !== "setup";',1)
        body=body.replace('stage.scrollTop += (+spdInput.value) * dt;',
            'carry += (+spdInput.value) * dt;\n      const step = Math.floor(carry);\n'
            '      if (step>0) {stage.scrollTop += step; carry-=step;}')
        body=body.replace('let lastTs = 0;', 'let lastTs = 0, carry = 0;')
    else:
        body=body.replace("<body>","<body>"+archive,1)
        # The historical slide supplied 6, 6 and 26 when fields were missing.
        # Ask the current service, show its scope and never synthesize passes.
        start=body.index('const r = await fetch("/api/v1/rulings-validation")')
        end=body.index("} finally {",start)+len("} finally {")
        body=body[:start]+LIVE_CHECK+body[end:]
    nonce=secrets.token_urlsafe(24)
    body=body.replace("<script>",f'<script nonce="{nonce}">')
    return HTMLResponse(body,headers={
        "Content-Security-Policy":f"default-src 'none'; font-src 'self'; img-src 'self' data:; "
            f"style-src 'unsafe-inline'; script-src 'nonce-{nonce}'; connect-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        "X-Robots-Tag":"noindex, nofollow, noarchive",
        "Cache-Control":"private, no-store"})


@router.get("/protocol")
def protocol():
    return FileResponse(STATIC/"protocol.html")


@router.get("/docs")
def docs():
    return FileResponse(STATIC/"docs.html")


@router.get("/presenter")
@router.get("/presenter/")
def teleprompter(request: Request):
    return _render(request,"teleprompter.html")


@router.get("/presenter/deck")
@router.get("/presenter/deck/")
def founder_deck(request: Request):
    return _render(request,"pitch_deck.html")


@router.get("/presenter/deck/OriginBridge_Pitch_Deck.pdf")
def original_pdf(request: Request):
    _guard(request)
    return FileResponse(ROOT/"OriginBridge_Pitch_Deck.pdf",media_type="application/pdf")


@router.get("/presenter/deck/assets/{picture}")
def original_image(request: Request,picture: str):
    _guard(request)
    if picture not in PICS:
        raise HTTPException(404,"Unknown visual.")
    return FileResponse(ROOT/"assets"/picture)
