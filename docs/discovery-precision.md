# Product specifications in OriginBridge discovery

The 30 December 2026 snapshot contains 14 public pages from nine businesses in Chile, South Korea, the UAE and India. It adds 54 product statements and one seller-location record alongside the wider discovery directories. This module updates items on known publishers' pages. The separate directory importers discover new firms.

The relevant unit of evidence is one sellable assembly, one catalogue section or one stated manufacturing option. A match means the supplier's own page states the requested attributes. A supplier still needs to confirm drawings, required quantities, current terms, maker, origin, compliance and availability. All new entries have listed status. These pages confer no registry clearance or contact permission.

## How to check the findings

| Request | Published evidence | Limit |
| --- | --- | --- |
| 50 mL airless PET bottle with pump | [Reachem size selector](https://reachem.cl/producto/frasco-airless-transparente-diferentes-tamanos/) ties 50 cc to product 37104, variation 37106, SKU `FRA01010001`. The description includes a dispensing pump and white cap. [Reachem's profile](https://reachem.cl/quienes-somos/) identifies its Chilean supply business. | One assembly. The 30 and 120 cc variants have different SKUs. The country identifies the seller. The maker and stock remain unknown. |
| 50 mL airless pumps and containers | LUXEPACK KOREA lists [PETG P000CMGD](https://en.luxepackkorea.com/product/airless-essence-pump-30-50mldc/43423/?cate_no=1465&display_group=1) and PP [P00000IE](https://en.luxepackkorea.com/product/pp-white-n-jumbo-airless-bottle-153050ml-silver-line-foil/213/), [P00000JL](https://en.luxepackkorea.com/product/pp-white-jumbo-airless-bottlewhite-airless-pump-50ml/246/) and [P00000JK](https://en.luxepackkorea.com/product/pp-white-jumbo-airless-bottlegold-line-cap-airless-pump-50ml/245/display/1/). | A code can cover several capacities. Each record preserves its size and dimensions. Pump polymer stays separate from bottle polymer. PETG and PP both conflict with a PET bottle requirement. |
| PP or PETG airless bottles | DOOCO catalogue cards [page 1](https://dooco.co.kr/en/product/by%20Packaging?tag=Airless&page=1&limit=16&menu_id=5) and [page 2](https://dooco.co.kr/en/product/by%20Packaging?tag=Airless&page=2&limit=16&menu_id=5) supply model numbers and volumes. | Only cards specifying the bottle material qualify. Inclusion of a pump is unconfirmed. |
| UAE architectural aluminium extrusions | [KATCO](https://katco.ae/products) lists 6063 T5/T6 and mill finish for sliding window series. [Dinco](https://dinco.ae/aluminium-extruded-sections/) identifies 6063-T6 in the page title. | These supplier listings leave manufacturer identity open. KATCO's curtain wall range has no grade here. Dinco's exact cross-section is unknown. No inference from hidden text. |
| Aluminium curtain wall sections | [RAC Extrusions](https://racextrusions.in/product/aluminium-structural-glazing/) provides a 2026 table including section 2373 with a 100 × 50 mm profile and 2.00 mm wall. | Each drawing section keeps its own geometry. The 6063 T6 and mill finish options are recorded separately, pending approval of the specific drawing. |
| Valve body castings | [Magnus Sourcing](https://magnussourcing.com/parts/valve-body-castings/) lists machining stages across its network. [Parikh Metacast](https://www.parikhmet.com/outlet-valve-body-castings-manufacturer-india.php) shows examples with specific nominal sizes or classes. [Raimac Technocast](https://raimactechnocast.com/valve-components/) describes custom casting options. | The network range does not establish a DN80 product. The examples do not establish a finished valve kit or compatibility with a buyer's drawing. |

## Updating and auditing

The shared public collector fetches only the configured URLs. It does not send searches, client information or a bill of materials to these sites. The reader parses one response of at most 2,000,000 bytes without scripts, form submission or secondary lookups. Changed tables, missing required fields and ambiguous variants fail validation. Catalogue items flagged unavailable in the captured Reachem selector are skipped. Prices and stock states are omitted.

Supplier pages remain the property of their publishers. The application stores short factual descriptions, public identifiers, URLs, page or row locators and SHA-256 digests. Keep the original responses and receipts in the private review directory. The publisher revision, where available, is the dated page revision. The checked date belongs to the observation and stays unchanged on replay.

For local audit, point `PRIVATE_DIR` at the precision capture containing `receipts.json`, `index.json` and the files named by digest. This command validates the receipt URLs and bytes and generates a proposed JSON file offline. Replaying a capture does not update the pinned snapshot.

```shell
python -m tools.discovery.precision --cache PRIVATE_DIR --out proposed.json
python -m pytest -p no:cacheprovider -q tests/test_discovery_precision.py
```

The regression cases exercise size-to-code binding, material conflicts, hidden and contradictory text, changed catalogues, seller restrictions, assembly and component separation and the distinction between a section number and a finish option.
