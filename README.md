# ASR ATLAS | అల్లూరి ప్రగతి పటం

Local engineering atlas for Alluri Sitharama Raju District. **Evaluation only. Live eligibility unverified.** Keep releases, operational records, accounts, secrets and photographs in the authorised private environment. The source repository does not include them.

## Open on this Windows computer

From PowerShell in this folder, run the following command.

```powershell
.\Start-Atlas.ps1
```

Use the private console prompts to create your own named District and Data evaluation accounts with separate logins. The Data password authorises the initial import. If this computer restricts scripts, use the manual steps below. The local launcher uses the installed project packages, looks in Downloads, and creates an evaluation database under Local AppData outside the project. Open [the loopback app](http://127.0.0.1:8000) and sign in with the District account. Keep that terminal running. This local-only launcher is for inspecting the register. The private deployment runs the worker and supports device access.

## Rebuild locally

Use Python 3.12, Node 24 and npm. Set INPUT_DIR to the protected folder containing the original workbook and KML. Keep staging data and secrets off synchronised drives. Never put evidence in this source folder.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci --no-audit --no-fund
npm.cmd run build
$env:INPUT_DIR = Join-Path $HOME Downloads
$env:ATLAS_HOME = Join-Path $env:LOCALAPPDATA ASRAtlas
.\.venv\Scripts\python.exe -m server.launch
```

The default database is SQLite with local objects for evaluation. Use the Compose profile for PostgreSQL, PostGIS, private S3, TLS and the worker. Never bind the evaluation launcher to a network interface. In a Python environment with the dependencies installed, these are the independent commands.

```sh
python -m server.db
python -m server.security "$DATA_LOGIN" "$DATA_NAME" Data
python -m server.security "$DISTRICT_LOGIN" "$DISTRICT_NAME" District
python -m server.importer
python -m server.importer --user "$DATA_LOGIN" --apply
python -m uvicorn server.main:app --host 127.0.0.1 --no-access-log
python -m server.vision
```

Run the worker in a separate terminal with the same environment. The initial migration is the versioned SQLAlchemy schema in server/db.py and server/001_spatial.sql. An environment marker rejects reuse between test, evaluation and official modes. Set a separate storage root, database, secrets and bucket for each installation.

## Where to start

* **Doli call** — Search the habitation register or open Access candidates. The amber map screen needs verification. In Overview read the separate access record, award dates and damage. Use People to choose a dated assignment, check the name and tap the number. In Actions assign to a named officer and choose a deadline. This also works on a habitation with no linked project.
* **Weekly visit** — A Data administrator imports the verified work and assignment. On Android the EA opens My sites, Capture, Prepare for offline visit. A data administrator checks the new device and authorises it. Prepare again, check the reference and permits before leaving coverage. Take each view, enter measured quantities and submit. On reconnect retry in Sync. A separate AE or AEE opens Reviews, Weekly evidence, then Photos and AI Review. Both decisions and all revisions are retained.
* The district coordination draft stays in the private handover folder. See the [field log](docs/acceptance.md) for the conditional visit windows.
* [Register import guide](docs/import.md) and [generated record schema](docs/record.schema.json) define the validated data exchange.
* Generate the release-specific reconciliation report locally with `python -m server.importer`. Store the output on a protected volume. Null fields remain unconfirmed.
* [Operations](docs/operations.md) covers private deployment, Android, model setup, backup and restore.
* [Acceptance and field log](docs/acceptance.md) distinguishes exercised code paths from missing live proof.

## Repeat developer checks

```sh
python -m server.contract
npm run contract
python -m pytest tests -q
npm run build
npm run android
npm run e2e
```

Use the Python environment on PATH or set PYTHON for the browser test. It needs the original inputs and Chrome on Windows or a locally installed Playwright Chromium. It starts a temporary loopback service with random test credentials, uses an in-memory test database and blocks browser requests to outside hosts. Leave QA_PATH unset to avoid screenshots. Test assets never become operational evidence. Snapshot assertions apply only to the supplied release. The importer recomputes controls independently on each run.

## Implementation map

React, TypeScript and MapLibre share the dashboard and Capacitor web bundle. The generated OpenAPI types and openapi-fetch client live in src. The native Android code is in native. The Android project is regenerated from the locked Capacitor template. FastAPI enforces the same permissions on atlas, export, records and capture operations. SQLAlchemy persists register snapshots, links, assignments, dated events, issues, payments, reporting revisions, signed captures and durable comparison jobs. Source observations remain separate from verified engineering records.
