# UAE supplier discovery

The UAE provider reads public business listings and catalogue facts. Its input is a reviewed source ID and the bytes of that public page. The application searches those facts locally against a component line. A public listing can identify a potential supplier. It does not establish origin, regulatory compliance, factory readiness, live stock, price or permission to contact anyone.

## Coverage and interpretation

The 30 December 2026 snapshot has 50 sources, 611 evidence rows and 514 grouped company names. The groupings are aids for research and may still include different spellings or businesses that share a brand. The UAE-only evidence book has 404 names with current product evidence, of which 178 have a current manufacturer claim. All seven emirates appear. The founder catalogue remains a separate input.

| Public source | What the importer extracts |
| --- | --- |
| UAE Industry Insider [packaging](https://www.uaeindustryinsider.com/directory/packaging), [manufacturing](https://www.uaeindustryinsider.com/directory/manufacturing) and [food](https://www.uaeindustryinsider.com/directory/food-manufacturing) | 389 UAE business cards with a company slug, name, location where supplied and labelled tags. These category pages can discover new businesses. Training, industrial land and unrelated services are excluded. Process-only descriptions count as sector evidence. |
| 40 first-party company pages | 118 rows including product variants. A reviewed name, location context, role wording and individual product anchors must survive refresh. The parser rejects common withdrawal notices and conflicting technical tables. |
| [ICC UAE](https://iccuae.ae/member-details/?member_id=124), [Beautyworld Saudi Arabia](https://exhibitor.beautyworldksa.com/exhibitor-search-en/exhibitor-search.detail.html/innovative-group-fze.html), [SaudiFood Manufacturing](https://www.saudifoodmanufacturing.com/exhibitors/innovative-group-plastic-manufacturing-llc) and two Beautyworld Dubai records | Five additional profiles. [Rasasi](https://beautyworld-dubai.ae.messefrankfurt.com/dubai/en/exhibitor-search.detail.html/rasasi-perfumes-manufacturing-llc.html) and [Sterling](https://beautyworld-dubai.ae.messefrankfurt.com/dubai/en/exhibitor-search.detail.html/sterling-perfumes-industries-llc.html) confirm only names and country. |
| [Ajman Chamber](https://www.ajmanchamber.ae/en/resources) [2021 export directory](https://stajmancmsprod.blob.core.windows.net/uploads/assets/exports_directory_caa827b521.pdf) | 91 historical entries. Publication year keeps them stale on a recent download. Inconsistent copied fields and unusable profiles are excluded. |
| [Ras Al Khaimah Municipality manufacturer list](https://mun.rak.ae/wp-content/uploads/List-of-Certified-Manufacturers-Oct.pdf) | Eight dated certificates, each with reference and expiry. Seven cover ready-mix installation activities. One explicitly names concrete and paving blocks. |

The public [MoIAT open-data service](https://moiat.gov.ae/en/open-data/open-data-apis) and [National ICV](https://moiat.gov.ae/en/open-data/national-icv?icvsupplierscategory=manufacturing) did not yield a usable national register in this run. The supplier set is incomplete. No active registration or national manufacturing licence is inferred.

## Part-level checks

* [Excel Plastics](https://excelplastics.ae/Personal-Care-Packaging) lists airless pump bottles. A request for a 50 mL PET airless pump bottle still lacks evidence of material and volume for that exact item. A material appearing on a jar elsewhere on the page cannot fill that gap.
* [Rawasy preforms](https://www.rawasyplastic.com/category/products/pet-preform/) and [closures](https://www.rawasyplastic.com/category/products/closure/) supply 63 PET preform variants and ten unambiguous closure rows. Material, size, neck finish, length and exact mass stay on one row. A nominal weight with tolerance remains in the source locator. Mixed material choices are skipped.
* [Blue Wave](https://bluewavepack.com/products/pet-preforms) contributes seven preform variants and one closure. It names production in the UAE and India, so each order needs its own factory check.
* [Leminar Global](https://leminar.net/products/mueller-industries/) and [Catalyst Group](https://catalystgroup.ae/trading/) list copper tubes as distributors. A manufacturer-only search excludes both on this evidence.

## Refresh and replay

`tools.discovery.gulf.feeds()` advertises 48 public HTML feeds, each scoped to AE. The shared refresh process accepts only reviewed source IDs and retrieves its own URLs. The three category parsers read company additions and the technical table parsers read new rows. A new business-specific page, a changed table layout or a new PDF edition requires review. Both PDF checksums are pinned in `tools/discovery/gulf_publications.py`. A changed file is rejected before parsing.

The archive tool works on an external private folder. With an existing archive the following commands run offline from the repository root.

```powershell
$archive = Join-Path $HOME 'originbridge-evidence/gulf'
$out = Join-Path $archive 'replay.json'
python -m tools.discovery.gulf_collect --cache $archive --out $out
Get-FileHash -LiteralPath $out, 'cepa/data/discovery/gulf.json' -Algorithm SHA256
python -m pytest -q tests/test_discovery_gulf.py
```

For a new all-source collection, use a separate external folder and explicitly request a public fetch.

```powershell
$target = Join-Path $HOME ('originbridge-evidence/gulf-' + [guid]::NewGuid())
python -m tools.discovery.gulf_collect --fetch --cache $target --out (Join-Path $target 'candidate.json')
```

The full collection stops on the first unavailable or invalid source. It cannot create a complete new manifest from an incomplete result. A replay checks each reviewed URL, content digest, archive path and parser output, retaining original dates. The release was assembled from 45 successful repeat reads and five earlier successful same-day public captures after repeat connections failed. Its local QA receipt records both outcomes. A replay alone cannot establish present availability.

Keep raw pages, `pages.json`, `index.json` and receipts outside the application and public assets. Raw publisher pages may contain contact details. The derived dataset keeps concise business facts, links, dates, source locators and digests. The importer never sends a user's search terms, private documents or supplier conversations to a source. Review each publisher's reuse conditions, including the [directory terms](https://www.uaeindustryinsider.com/terms), before public redistribution. No permission to republish raw pages is implied.
