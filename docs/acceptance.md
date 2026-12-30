# AAROHAN • live acceptance and field log

**30 December 2026 IST. Status is Unverified for all five live tests.** The submission deadline is 6 January 2027. This log separates local checks from district sign-off. Only the committee chooses live records.

## Handbook coverage

| Page | Implemented path | Local checks | Remaining live proof |
|---|---|---|---|
| 2 | Named roles, jurisdiction, assignment, habitation action, exports | test_api_denial, test_protocol_only, browser.mjs | Confirm the common release and identities. Perform a real call with consent. |
| 3 | Register-first import, candidate overlay, actual KML geometry, links, issues and unmapped list | test_controls, test_reimport, test_shared_and_actions, Chrome candidate export | Verified Doli gaps, approved basemap, unmatched corrections, nil returns and missing habitation approval |
| 4 | Work file, dated personnel, contract, accepted progress, bill allocations and action history | test_bill, test_ratio_and_target, test_shared_and_actions | Reconcile a committee-selected verified work from award to transfer and unpaid bills |
| 5 | Capacitor CameraX plugin, signed GPS manifest, protected drafts, resumable parts, revisions | test_signature, test_missing_gps_gallery_and_model, test_ist, test_protocol_only, web gallery absence | Build and install, test GPS denial, genuine photos, force-stop offline, reconnect and reopen on a second device |
| 6 | Matching-front comparison queue, OpenCV checks, private model adapter, independent decisions | test_pair_selection, disabled AI and invalid output checks | Approved model and genuine weekly pair, supported observations, retake and human decision |
| 7 | Dashboard, filters, action queues, private stack, backup utility | browser.mjs, test_api_denial, test_restore_isolated | Reproduce Compose, TLS and PostGIS, private object checks and full restoration |
| 8 | Five live checks below | Local checks provide rehearsal only | Committee sign-off outstanding |

## Local run record

* Workbook and KML profile via `python -m server.importer`. All workbook control totals agreed. One placemark had no geometry. The 457 screening records are not verified Doli incidents. See reconciliation.json for counts and hashes.
* `python -m pytest tests -q` exercised 12 tests on disposable SQLite databases. The two source regressions retrieved BT_Roads row 4 with 48 vertices and the raw leading space for Schools row 4. Repeat imports kept one active inventory. The protocol test deliberately submitted non-image bytes, checked rejection and then isolated image decoding to exercise receipt retries, returned revision and second-account acceptance. No camera or inference success is inferred from this test.
* `npm run build` compiled TypeScript and the production web bundle. Vite reported a large MapLibre-containing chunk. Test startup speed on the target phone. `npm run android` generated and synchronised the Android project. No APK was compiled.
* `npm run e2e` used loopback Chrome with outbound page requests blocked. It checked sign-in, 11,934 searchable records, the 457-candidate drill-down and export row count, opening the action form, the designated road and school searches, mobile navigation and absence of a web file input. The desktop and 390 px layouts were visually inspected.
* `python -m server.backup` snapshot and restore functions were tested with an isolated in-memory database and opaque bytes including digest verification and protection against overwriting an existing target. No real photo was available. No PostGIS, Docker, MinIO, TLS, Android or model runtime was exercised.
* No email, deployment, evaluation password, visit, sanction, payment, verified Doli record, model output or live comparison was created for this log.

## Five live checks

1. **Atlas and data · Unverified** — Select a field-confirmed unconnected habitation without a linked work. Check village, households, access verification, nearest point, gap and both award dates. Validate damage status. Open a real road and a structure and compare coordinates with the source. Check filtered mapped plus unmapped against the list and export. Count a shared work cost once.
2. **Work and accountability · Unverified** — Select a genuine historic or current work. Read sanction, agreement, ownership, extension, measured progress, bottleneck and transfer proof. Independently recompute a certified bill balance. Check valid dated contacts before deliberately opening the dialler. Assign a dated action to a habitation and reassign an issue. Verify that a sanction alone cannot close damage.
3. **Field evidence · Unverified** — Sign in as the assigned EA. Prepare permits and accepted guide. Deny exact location and camera in turn, then allow both. Ensure gallery and replacement paths are absent. Capture multiple fresh views at the supervised site. Save offline, force-stop, reopen, interrupt upload and lose a final response. Retry and compare the same receipt. Log in on another device, check locations and flag handling, return with a deadline, correct and accept. Record actual times.
4. **Weekly AI · Unverified** — Inspect a baseline with no earlier match. Use the same approved front the following week. Show both originals, dates, locations, uncertainty and the real model result. Review the AI separately from the report. Test an outage and a mismatched viewpoint. Calculate accepted percentage-point change separately.
5. **Deployment · Unverified** — Repeat setup on approved private infrastructure. Prove a denied cross-scope read, an expired session, restricted image access and a matching filtered export. Restore into an empty isolated database and bucket. Verify counts, reports and original hashes, then reopen records under two roles.

## Supervised visits

| Window, conditional on Monday–Sunday IST | Site and viewpoint | Capture and receipt | Reviewer | Status |
|---|---|---|---|---|
| By 3 January 2027 | Awaiting coordinator | Unknown | Unassigned | Unverified |
| 4–5 January 2027 | Repeat the approved component and view | Unknown | Unassigned | Unverified |

Record actual visit and approval times only in the authorised environment. Use a genuine accepted first report before comparison. If unavailable, keep Baseline and declare the live pair missing. Do not substitute handbook artwork, an archived image or an artificial change.

## Known limitations

* Release version, cut-off, confirmed coverage, department rosters, approved contacts, sanctioned histories and real evidence are absent. Screen results and source notes have no authority to establish access, work status or cost. Unknown coverage cannot establish a nil return.
* Local evaluation has no approved raster tiles. It uses the source geometry on a light surface. The map fetches the full scoped geometry on first load. A spatially indexed viewport endpoint is available, but a large release should be load-tested and switched to viewport loading. Hierarchies with multiple divisions per user need confirmed entitlement mapping.
* A matching stable key carries links between snapshots. Resolve changed keys, identical duplicates and unresolved folder names manually. Exact source rows live in staging. Corrections need an external coordinator reference. The program cannot authenticate the reference against an unavailable district approvals system.
* Telugu covers the title and key field labels. Many technical and review labels remain in English. The API contract generates TypeScript request types, but flexible register responses still use generic row objects.
* The mobile flow uses explicit prepare and retry actions. Offline restart, the guide and encrypted drafts have not been validated on a phone. The system uses manual enrolment and does not provide remote hardware attestation. Only same-week corrections are linked automatically. Late corrections and revocation handling require field-policy review.
* Rain and obstruction assessment depend on the approved model. There is no validated accuracy figure, benchmark or inference cost. No unapproved images have been transmitted. The model may be unavailable or wrong. Only engineering decisions change official progress.
* The deployment template needs real certificates, scoped runtime credentials, confirmed tolerances, backups, retention approval and isolated infrastructure testing before official use. See operations.md.
