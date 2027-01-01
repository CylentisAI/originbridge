# Industrial flanges and instrument manifolds

The local 30 December 2026 capture covers twelve company pages and eight businesses. Four list stainless steel flanges and four list instrument manifolds. Each of the UAE, Australia and India has an option for each component. There are 63 catalogue records, including 55 with a supplier SKU, series or model identifier. Several models offer a choice of materials.

For the valve example, the request is **Stainless Flange & Manifold Sub-Assembly**. The eight firms provide leads for separate parts. None of these pages establishes a complete joined unit. A flanged instrument connection does not establish that the seller supplies a standalone flange. The manufacturer, assembly drawing, mating connections, service conditions, grade, quantities and commercial terms still need independent confirmation.

## Evidence by market

| Location | Publisher and page | Scope |
| --- | --- | --- |
| UAE | Indus Hydraulics [weld neck](https://indushydraulics.com/p/316-stainless-steel-weld-neck-raised-face-flange), [slip-on](https://indushydraulics.com/p/316-stainless-steel-slip-on-raised-face-flange) and [threaded](https://indushydraulics.com/p/316-stainless-steel-threaded-raised-face-flange) | The distributor's product metadata and specification tables agree on three 316 families. `IH-PF-WNRF-316` identifies a Class 150 weld neck family. A specific size and schedule remain open. |
| UAE | [Arabian Pipeline Supply FZCO](https://apsfzco.ae/product/flanges/) | The opening statement lists stainless forged flanges. The detailed table covers carbon steel, so its sizes and classes are excluded. |
| UAE | [Accutech Middle East FZCO](https://www.accutech.ae/details/1257) | Remote five-valve instrument manifold `A5VMR2`. The materials panel offers stainless options. |
| UAE | [Belfast Controls Equipment Trading](https://belfastcontrols.com/product/5-valve-manifold-5d-series/) | Direct-mount five-valve series `MS5D` with 316/316L body. The listing does not identify a specific ordered configuration. |
| Australia | Thornado [Class 150](https://thornado.com.au/product/ansi-150-r-f-slip-on-flange-ss316/) and [Class 300](https://thornado.com.au/product/ansi-300-r-f-slip-on-flange-ss316/) | The dimension tables support 28 slip-on flange SKUs. The 80 mm Class 150 item is `7701.02.80`. The DN80 Class 300 item is `7702.02.80`. Only the latter table explicitly labels DN. |
| Australia | S & S Engineering Supplies [direct mount](https://ssengg.com.au/index.php/mechanical/valves/manifold-valves/a-2vm-d-1-manifold-valve) and [DP gauge](https://www.ssengg.com.au/index.php/mechanical/valves/manifold-valves/a-3vm-r-dp-3-manifold-valve) | The Australian seller identifies product codes `A2VMD1` and `A3VMRDP3`. Its business-type table includes exporter. Its location does not establish where these models were made. |
| India | [Aptek Instrumentation](https://aptekvalves.com/manifold-valves.php) | Twenty instrument manifold models have an explicit material row. Each abbreviated model with only weight information is omitted. Models appearing on sellers' sites may refer to the same design. |
| India | [JPS Metal & Alloys](https://www.jpsmetal.in/products/flanges/stainless-steel-flanges/) | Seven forged flange grades agree between the supply statement and the ASTM A182 table. No size, pressure class or form is inferred across the range. |

## Review and refresh

The collector uses fixed public GET addresses and sends no client search, part list or drawing. It parses one response at a time, limited to two million bytes. Changed page structures, conflicting material fields, missing identifiers and ambiguous dimensions block import. Each catalogue entry remains a supplier claim. The agent does not infer stock, a shipment's origin, preferential tariff treatment, registry approval or permission to contact anyone. Supplier location is independent of manufacturing origin.

The material on these pages belongs to the publishers. The catalogue retains concise factual attributes, locators, identifiers, source links, observation dates and response digests. Full captures and receipts stay in the private review directory. [Indus terms](https://indushydraulics.com/terms) permit procurement evaluation and reserve redistribution rights. No publisher photographs, drawings, price tables, contact details or published marketing copy are included.

Replay the original receipts and raw responses in a private directory outside the application. The replay checks URLs and SHA-256 digests and retains original dates. The Thornado rows also retain the publisher's dated revision.

```shell
python -m tools.discovery.fittings --cache PRIVATE_FITTINGS_DIR --out proposed.json
python -m pytest tests/test_discovery_fittings.py -p no:cacheprovider -q
```

The local tests check model-level attribution, cross-table size alignment, omitted sibling specs, explicit material choices, standalone part boundaries and the absence of an assembly claim.
