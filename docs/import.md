# Import and reconciliation

## Common release

Use only the district-approved files. Confirm the two SHA-256 digests with the coordinator before official load. With INPUT_DIR set, run a dry run first. The path options are independent.

```sh
python -m server.importer --book "$BOOK" --kml "$KML"
python -m server.importer --book "$BOOK" --kml "$KML" --apply --user "$DATA_LOGIN" --version "$VERSION" --coverage "$COVERAGE" --cutoff "$CUTOFF" --approval "$REFERENCE"
python -m server.importer --user "$DATA_LOGIN" --rollback "$PRIOR_BATCH_ID"
```

Omit unknown optional arguments. Approval is mandatory in official mode. Applying and switching use a district-wide Data password. A failed transaction leaves the active release unchanged. Reapplying identical source checksums reuses the same batch. Switching to another existing batch reactivates that inventory. Approved operational history persists. Do a rehearsal before switching, particularly for changed codes or locations.

The workbook is opened read-only without evaluating formulas or following links. Row 3 supplies headers. The Index counts, GP totals, building and road type totals are checked against detail only. The second mandal breakdown on Road_Summary is excluded. Inspect stage.error, stage.raw and stage.match for row-level evidence. Source identifiers stay distinct from internal keys. The stable inventory UUID includes type, code, administrative context, habitation and point or endpoints. Exact duplicate keys also carry an occurrence ordinal. A moved or recoded feature needs coordinator review before carrying its historical links over. Changed identities and changing duplicate order are not automatically resolved.

KML is parsed locally with entity protection. The full folder chain, ID, raw name, plain description, archive reference strings and parsed geometry are staged. The crosswalk requires compatible geometry and context, exact normalised code for assets and endpoint or point separation under 5 m. Folder numbers and GP suffixes are removed. A mandal spelling variation is allowed only with GP and geometry corroboration. Road direction can reverse. Ambiguous candidates stay unresolved. The 5 m rule is for import matching only. It is unrelated to GPS acceptance. Do not copy KML attachment references into a report.

The dry run reports register totals, missing identifiers, screen links, placemark matches and unmapped roads. The screen records distance to BT, CC or WBM independently of verified access. Unmatched objects are available in Data. Coordinate or code corrections require an approved crosswalk or corrected common release. Never create an unsourced line.

## Departmental returns

Generate the JSON schema with `python -m server.contract`. Use Data to validate and save one approved object or use UTF-8 JSON Lines in the private folder. There is no evidence upload via either path.

```sh
python -m server.records "$PRIVATE_JSONL" "$DATA_LOGIN"
python -m server.records "$PRIVATE_JSONL" "$DATA_LOGIN" --apply
```

The first run validates the entire file and rolls back. The second commits atomically. Rows are ordered by dependency. Files are never executed. Dates use YYYY-MM-DD and quantities are decimal strings with explicit units. For internal IDs use the id column in an authorised filtered export or the authenticated API. Keep register references, approval and effective date on every record. An authorised approval reference is a staff attestation, not a digital approval from the coordinator.

| kind | Information and handling |
|---|---|
| habitation, asset | Use a confirmed official id, location, category and verified GeoJSON if available. Keep a parent_scheme for related JJM components. For a missing habitation use the plus button first, resolve possible duplicates and obtain a coordinator reference before the Data administrator records it. |
| access | Target a habitation site UUID. Set access and doli independently, plus verified gap, motorable point, village and households when supplied. |
| work | Use a distinct official work id. links holds internal asset and habitation IDs. Send the complete dated revision, including the full list of links and required views. Supply actual verified geometry, department, category, agency and road classification. An active or stalled work requires an overview. A view is identified by component and viewpoint. Keep chainage_m measured from the first vertex of the approved alignment. Review the schema for contract, sanction, timeline, operational and handover fields. |
| assignment | Use the target internal site, matching named account login, name and role. Contractors have no login. A newer appointment closes the preceding one. Only include a phone when approved. Store dialable digits beginning with a nonzero digit and optional plus. |
| bill, payment | Use globally distinct register IDs. A bill targets an internal work ID, a payment targets a bill ID. Certification needs date and net. Only posted allocations reduce the balance. Nonzero negative balances are reconciliation exceptions. |
| return | Record an expected departmental return for a mandal as missing, incomplete, nil or received. A missing roster cannot prove nil coverage. |
| crosswalk | Use the unmatched KML placemark identifier and workbook site. Verify the geometry, reference and source before saving. |
| device | The EA must first request enrolment. Check the device and the account in person, use the pending device ID and set approved explicitly. A new record can revoke it. |

Sources and corrections are recorded as dated events. Keep the original files on a protected volume. For a revised common release, get the new checksums from the district coordinator and run the controls again. Never send a local change to another team independently.
