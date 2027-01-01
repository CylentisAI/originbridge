# National evidence review register

The primary index and source names are under cepa/data/partners/. Use Python json.load(gzip.open('cepa/data/partners/KR.json.gz','rt',encoding='utf8')) to inspect raw rows. Each row is [code, page_or_sheet_reference, base_as_printed, category, period_cells, review_flag]. Source PDFs / original spreadsheets are under ../full-review-20261229/research with corresponding filenames from sources.json. Do not edit indexes or originals. Keep your own downloaded supporting documents with hashes. Report any errors to me.

Your reviewed-N.json file is an object keyed by territory key in sources.json (e.g. KR). Each value is shaped as follows. Use valid JSON, nulls and empty arrays for unverified facts, precise row matching against the index including string/int locator type. Include primary URLs for every citation.

```json
{
 "entry":"YYYY-MM-DD",
 "entry_source":"https://...",
 "nomenclature":"HS 2022",
 "staging":"Concise sourced explanation of the periods and category mechanics.",
 "limitations":"Safeguards, special conditions, doubts or missing verification.",
 "references":[{"title":"Official rules, staging, implementing text etc","url":"https://...","where":"article, PDF p. or sheet"}],
 "checks":[
  {"code":"01234567", "locator":42, "label":"Government row description, short paraphrase",
   "base":"5", "category":"A", "periods":["0","0"],
   "staging_verified":true, "stage_note":"Mechanics and references to above.",
   "rule_verified":false, "rule_note":"HS rule or missing rule evidence. Include source reference and HS edition."}
 ]
}
```

If the printed rate/category or any applicable condition differs from an indexed row or a row is not verifiable, report it in your notes rather than silently certifying it. Staging_verified applies to the specified line alone and requires clear year mechanics and entry date for the covered base treatment. Rule_verified requires confirmation of operative legal rule for the exact heading and version, not actual shipment eligibility. Never use evidence flags for automatic preference estimates. Record only field validation and support. No determination of legal origin. Describe sampling method in accompanying docs/national-N.md. May use original URLs multiple times. Additional fields allowed.
