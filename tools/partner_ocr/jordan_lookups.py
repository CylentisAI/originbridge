"""Rebuild the Jordan Customs classification leads from saved anonymous searches.

Run this offline on search HTML files and adjacent .html.json receipts. The
printed agreement and two undated public websites are separate authorities.
Never join on a guessed suffix or take a duty amount from the search screen.
"""
from __future__ import annotations
import argparse
from hashlib import sha256
import json
from pathlib import Path


DIRECTORY = Path(__file__).resolve().parents[2] / "cepa/data/partners"
SITES = {"tariff":"https://asytrade.customs.gov.jo/customs/tariff",
         "integrated":"https://services.customs.gov.jo/JCcits/Search_Cits.aspx?parent=search"}


def read(root, site, hs):
    from bs4 import BeautifulSoup
    path = root / f"jo-{site}-{hs}.html"
    raw=path.read_bytes()
    meta=json.loads(path.with_suffix(".html.json").read_bytes())
    tariff=site=="tariff"
    expected=SITES[site]+("/search" if tariff else "")
    query=meta["parameters"]["tariff"] if tariff else meta["query"]
    if (meta["url"]!=expected or meta["resolved"]!=expected or meta["status"]!=200 or
            query!=hs or len(raw)!=meta["bytes"] or sha256(raw).hexdigest()!=meta["sha256"]):
        raise ValueError("Jordan Customs receipt mismatch "+str(path))
    soup=BeautifulSoup(raw,"html.parser")
    tr=soup.select("table tr") if tariff else soup.select_one("table").select("tr")[1:]
    found={}
    for i,r in enumerate(tr,1):
        fields=[" ".join(x.get_text(" ",strip=True).split()) for x in r.select("td")]
        if len(fields)!=(4 if tariff else 5):
            continue
        code=fields[1].replace(" ","")
        if (not code.startswith(hs) or code in found or len(code)!=11 or not code.isascii()
                or not code.isdigit() or not fields[2]):
            raise ValueError("Check customs code or description "+code)
        found[code]={"label_ar":fields[2],"cell":fields[3],"row":i}
    return found, {"file":path.name,"sha256":meta["sha256"],"checked":meta["checked"],
                   "query":hs,"source_url":SITES[site]}


# These are working translations. Keep the Arabic from both responses.
ENGLISH = {
    "72131000000": "Indentations, ribs, grooves or other deformations produced during rolling",
    "03035700000": "Frozen swordfish (Xiphias gladius)",
    "03045700000": "Rays and skates (Rajidae)",
    "21022000100": "Inactive yeast",
    "21022000900": "Other dead single-cell microorganisms",
    "21012010000": "Tea or maté extracts and preparations for factory use as inputs, not in retail packaging",
    "21012090000": "Other tea or maté extracts and preparations",
    "85415900000": "Other semiconductor devices",
    "37050010000": "Educational or news material",
    "37050020000": "Other microfilm",
    "37050090000": "Exposed and developed photographic plates and film, excluding cinema film",
    "48192000100": "Folding non-corrugated cartons or boxes for agricultural products",
    "48192000900": "Other folding non-corrugated cartons or boxes",
    "22030010000": "Beer, alcohol content up to 10%",
    "22030020000": "Beer, over 10% and up to 20%",
    "22030090000": "Beer, over 20%",
    "22041010000": "Sparkling wine, alcohol up to 10%",
    "22041020000": "Sparkling wine, alcohol over 10% and up to 20%",
    "22041090000": "Sparkling wine, alcohol over 20%",
    "22042110000": "Other wine or grape must with fermentation stopped or prevented by alcohol, containers up to 2 L, alcohol up to 10%",
    "22042120000": "Other wine or grape must with fermentation stopped or prevented by alcohol, containers up to 2 L, alcohol over 10% and up to 20%",
    "22042190000": "Other wine or grape must with fermentation stopped or prevented by alcohol, containers up to 2 L, alcohol over 20%",
    "22042210000": "Other wine or grape must with fermentation stopped or prevented by alcohol, containers over 2 L up to 10 L, alcohol up to 10%",
    "22042220000": "Other wine or grape must with fermentation stopped or prevented by alcohol, containers over 2 L up to 10 L, alcohol over 10% and up to 20%",
    "22042290000": "Other wine or grape must with fermentation stopped or prevented by alcohol, containers over 2 L up to 10 L, alcohol over 20%",
    "22042910000": "Other wine or grape must with fermentation stopped or prevented by alcohol, alcohol up to 10%",
    "22042920000": "Other wine or grape must with fermentation stopped or prevented by alcohol, alcohol over 10% and up to 20%",
    "22042990000": "Other wine or grape must with fermentation stopped or prevented by alcohol, alcohol over 20%",
    "22043010000": "Other grape must, alcohol up to 10%",
    "22043020000": "Other grape must, alcohol over 10% and up to 20%",
    "22043090000": "Other grape must, alcohol over 20%",
    "22051010000": "Vermouth and other flavoured fresh grape wine, alcohol up to 10%",
    "22051020000": "Vermouth and other flavoured fresh grape wine, alcohol over 10% and up to 20%",
    "22051090000": "Vermouth and other flavoured fresh grape wine, alcohol over 20%",
    "22059010000": "Other vermouth and flavoured fresh grape wine, alcohol up to 10%",
    "22059020000": "Other vermouth and flavoured fresh grape wine, alcohol over 10% and up to 20%",
    "22059090000": "Other vermouth and flavoured fresh grape wine, alcohol over 20%",
    "22060010000": "Other fermented drinks or mixtures including fermented drinks, alcohol up to 10%",
    "22060020000": "Other fermented drinks or mixtures including fermented drinks, alcohol over 10% and up to 20%",
    "22060090000": "Other fermented drinks or mixtures including fermented drinks, alcohol over 20%",
    "22082010000": "Spirits distilled from wine or grape marc, alcohol up to 10%",
    "22082020000": "Spirits distilled from wine or grape marc, alcohol over 10% and up to 20%",
    "22082090000": "Spirits distilled from wine or grape marc, alcohol over 20%",
    "22083010000": "Whiskies, alcohol up to 10%",
    "22083020000": "Whiskies, alcohol over 10% and up to 20%",
    "22083090000": "Whiskies, alcohol over 20%",
    "22084010000": "Rum and other spirits distilled from fermented sugar-cane products, alcohol up to 10%",
    "22084020000": "Rum and other spirits distilled from fermented sugar-cane products, alcohol over 10% and up to 20%",
    "22084090000": "Rum and other spirits distilled from fermented sugar-cane products, alcohol over 20%",
    "22085010000": "Gin and geneva, alcohol up to 10%",
    "22085020000": "Gin and geneva, alcohol over 10% and up to 20%",
    "22085090000": "Gin and geneva, alcohol over 20%",
    "22086010000": "Vodka, alcohol up to 10%",
    "22086020000": "Vodka, alcohol over 10% and up to 20%",
    "22086090000": "Vodka, alcohol over 20%",
    "22087010000": "Liqueurs and cordials, alcohol up to 10%",
    "22087020000": "Liqueurs and cordials, alcohol over 10% and up to 20%",
    "22087090000": "Liqueurs and cordials, alcohol over 20%",
    "22089091000": "Other spirits, alcohol up to 10%",
    "22089092000": "Other spirits, alcohol over 10% and up to 20%",
    "22089099000": "Other spirits, alcohol over 20%",
    "22089050000": "Undenatured ethyl alcohol imported by factories as an input or for medical use. Check the full wording."
}


def build(root):
    rows={}
    sources={}
    for hs in sorted({c[:6] for c in ENGLISH}):
        first,source=read(root,"tariff",hs)
        second,other=read(root,"integrated",hs)
        if not first or set(first)!=set(second):
            raise ValueError("Unmatched Jordan portal results "+hs)
        sources[hs]=[source,other]
        for code,item in first.items():
            result=second[code]
            if result["label_ar"]!=item["label_ar"] or code in rows:
                raise ValueError("Check current Arabic classification "+code)
            rows[code]={"label_ar":item["label_ar"],"label_en":ENGLISH[code],"unit":item["cell"],
                        "display_duty":result["cell"],"rows":[item["row"],result["row"]],
                        "effective_on":None,"apply_rate":False}
    if set(rows)!=set(ENGLISH):
        raise ValueError("Check translations and Jordan Customs edition")
    # The first portal produced no row. The second returned no usable table.
    empty,receipt=read(root,"tariff","844159")
    if empty:
        raise ValueError("Recheck out-of-order 8441590000")
    return {"sources":sources,"items":rows,"no_rows":[receipt]}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("directory",type=Path)
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    package=build(args.directory)
    path=DIRECTORY/"jo-candidates.json"
    content=json.dumps(package,ensure_ascii=False,indent=2)+"\n"
    if args.write:
        path.write_text(content,encoding="utf8",newline="\n")
    elif content.encode()!=path.read_bytes():
        raise SystemExit("Jordan Customs observations differ")
    print("Two portals agree on",len(package["items"]),"items. No automatic classifications.")
