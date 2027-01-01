# Fujairah and Umm Al Quwain manufacturers

The 30 December 2026 review found 46 additional UAE firms with 68 records. Fujairah contributes 39 factory listings and four firms with direct product pages. Three more manufacturers have product pages in Umm Al Quwain. Two pages concern different product ranges from the same steel mill. Separate sizes and grades describe choices at a firm, so counting them as separate suppliers would inflate coverage.

## Evidence and limits

The [Fujairah Chamber business directory](https://fujairahdirectory.com/directory-2025-2026/) names factories and their lines of business. In its [2025–2026 PDF edition](https://fujairahdirectory.com/directory-2025-2026/Fujairah-Chamber-Business-Directory-2025-2026.pdf), pages 49–54 contain the Factories section. The importer checks the exact PDF digest before opening it. It binds each reviewed company heading to a manufacturing activity in the same column, using separate font and position checks. A new issue requires a separate review. The PDF creation date, 17 November 2026, dates this edition. It does not date individual licence renewals. A later retrieval preserves the date. Only named activities support a product family. For example, a factory that lists plastic pipes still needs to confirm the polymer, pressure class and diameter.

The other eight pages are supplier statements. A listed location can be a branch, business address or plant. The agent still needs confirmation of the manufacturing site for the specific order. The evidence does not establish licence validity, capacity, inventory, pricing, preferential origin, certification, or permission to contact a supplier.

| Manufacturer | Retained evidence |
|---|---|
| [Al Ahli Plastic Industries](https://www.alahliplastics.com/index.php/products/) | Separate descriptions give 200 micron agricultural film and 250 micron sleeves for ductile iron pipes. The sleeves protect the pipes. Each belongs to its own line. Maximum dimensions stay out of the offered sizes. |
| [Emirates Plastic Industries](https://www.epiuae.com/) | Fujairah polypropylene bag production. No bag weight or dimensions are inferred from equipment throughput. |
| [Industrial Quarry & Cement](https://iqc-uae.com/) | The Al Towain address and separate cards support limestone aggregates, sand and road base. Particle size ranges stay intact. A buyer asking for a single size still needs confirmation. |
| United Steel Industries | The [mill table](https://www.usi.ae/wire-rod.html) lists 11 wire rod sizes and five coiled rebar sizes. The [reinforcing bar page](https://www.usi.ae/reinforcement-bar.html) lists B500B. Each dimension stays with its product, with no cross-product of dimensions and selectable grades. |
| [Prime Plastic Industry](https://primeplasticindustry.com/products.html) | UPVC pressure pipes and fittings have separate metric standards. Only the pipes carry the stated 4, 5.8 and 6 metre lengths. |
| [International Plastics Industries & Packing Materials](https://www.interpackuae.com/) | The company describes both manufacturing and trading. Only its five foam packaging groups were selected. No manufacturing role is assigned for its other lines. |
| [Mideast Metals](https://www.mideastmetal.com/tube-mill) | The INOXIUM TUBI mill is in Umm Al Quwain. Each of the three ornamental tube shapes has its own grade list. Its Fujairah business history does not locate this mill there. |

## Reproduction

The provider exposes fixed, public HTTPS GET targets. Parsing and private replay are offline. The HTML parser checks the publisher, location, product specification and section structure. It rejects missing, ambiguous or hidden required blocks. Changed size lists are accepted only when they still satisfy the reviewed units and table structure. HTML is capped at 2,000,000 bytes and the PDF at 4,000,000 bytes. No buyer request or document is sent to a publisher.

Retain the private receipt set, digest index and raw responses separately. The catalogue includes concise facts, source links, locators and digests. It excludes contact details, page images and marketing material. A replay verifies each receipt against its original URL and raw SHA-256 digest. The output is a review candidate.

```shell
python -m tools.discovery.emirates --cache PRIVATE_EMIRATES_DIR --out proposed.json
python -m pytest tests/test_discovery_emirates.py -p no:cacheprovider -q
```

The offline checks cover product, size and location, an Arabic steel query, unavailable specifications, edition ageing, changed and hidden fields, and extraction of new sizes from the mill table.
