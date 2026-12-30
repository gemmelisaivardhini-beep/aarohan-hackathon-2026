# Private operations runbook

## Deployment rehearsal

Keep the checkout and the deployment host private. Do not mount Downloads wholesale into a container. Copy only the confirmed releases to a protected read-only input directory. Keep secrets, source documents, TLS private keys, photographs and backups outside the repository and out of cloud-synchronised folders. Prepare an environment file from .env.example on an encrypted volume. Use long independent URL-safe random values for the database and S3 secrets. Restrict access to operators. Set SOURCE_DIR, a private DNS name and the approved VPN bind address. The default gateway only listens on loopback. No public ingress, telemetry, external map provider or remote inference is required.

With Docker Engine and Compose v2, from the project root with ATLAS_ENV pointing to that private environment file, use a dedicated project per environment.

```sh
docker compose --env-file "$ATLAS_ENV" config --quiet
docker compose --env-file "$ATLAS_ENV" up --build -d
docker compose --env-file "$ATLAS_ENV" ps -a
docker compose --env-file "$ATLAS_ENV" exec api python -m server.security "$DATA_LOGIN" "$DATA_NAME" Data
docker compose --env-file "$ATLAS_ENV" exec api python -m server.security "$DISTRICT_LOGIN" "$DISTRICT_NAME" District
docker compose --env-file "$ATLAS_ENV" exec api python -m server.importer
```

Use the import commands in import.md inside the API container with the private paths under /sources. The init container creates the versioned schema and S3 bucket with versioning. Confirm successful exit. The API and worker do not expose ports. Keep the database and object service isolated. Verify the private TLS issuer fingerprint and distribute only its public root certificate through district device management. Use a system-trusted district certificate for managed Android devices. Do not disable TLS verification. If using a different internal issuer replace the Caddy TLS directive and mount its key pair read-only. The tile URL must be an approved HTTPS template with attribution. The supplied web CSP allows same-origin requests. Serve tiles on the same private origin or explicitly allow just the approved host. With no tile approval, the map uses the local register and road lines for context.

Check /health for database response and a recent worker heartbeat. Alert on six minutes without a heartbeat or increasing failed jobs. Inspect worker logs on the private host. Keep access logging off for sensitive routes. Test the reverse proxy size limit, login throttling and the minimum role permissions before allowing use. Do a dependency and image scan against the district baseline before operational use. The Compose template initially grants the services bootstrap database and object credentials. Split migration privileges and replace these with scoped service identities and managed secrets before production. Keep the internal network trusted. The template terminates TLS at the gateway and does not encrypt internal service links independently.

### Named accounts and boundaries

The security command prompts on the terminal and never prints a password. Set real login, name and jurisdiction values before use.

```sh
python -m server.security "$LOGIN" "$FULL_NAME" EA --mandal "$MANDAL" --department "$DEPARTMENT"
python -m server.security "$LOGIN" "$FULL_NAME" AE --mandal "$MANDAL" --department "$DEPARTMENT"
```

Use a different person and login for every role. Valid roles are District, Data, EA, AE, AEE, DEE, EE and EE Tribal Welfare. For the final role quote the name. EA also requires a dated assignment against each work. Reviewers can decide within scope, excluding their own reports. District and supervisory accounts can export and assign within scope. A different supervisor verifies closure. Only a district-wide Data administrator applies departmental imports. Current scope is an intersection of one mandal and one department when supplied. Model wider divisions through an approved department-wide scope only if that accurately represents entitlement. Otherwise wait for the correct scope mapping. Sign out on shared devices. Distribute credentials individually through the approved password manager. No evaluation identities have been issued.

## Android build

Use a workstation with JDK 21, Android SDK 35, build tools, accepted SDK licences and a trusted private hostname. Set VITE_PRIVATE_API to its HTTPS origin without a trailing slash. Only the origin belongs in the app bundle. The app does not need S3 or database credentials.

```powershell
$env:VITE_PRIVATE_API = $env:ATLAS_HTTPS_ORIGIN
npm.cmd ci --no-audit --no-fund
npm.cmd run build
npm.cmd run android
Set-Location android
.\gradlew.bat assembleDebug
```

The expected test package is android/app/build/outputs/apk/debug/app-debug.apk. For managed distribution use the district release keystore outside the source tree and Android Studio's signed build workflow. Regenerate from native/prepare.mjs after editing the Java source. Keep only authorised devices enrolled and require lock screen protection.

Prepare a site online before a trip. A server-issued permit is scoped to a dated assignment and manually enrolled device. The native plugin signs only the bytes returned by CameraX, using a P-256 key in Android Keystore. The JPEG is unchanged and split into 384 KiB encrypted parts. AES-GCM protects queued state in the app no-backup directory. Resume uploads using the same IDs. Idempotency depends on keeping the original report ID and frozen manifest. The server checks assignment, permit, time, GPS, exact hash, signature, JPEG decoding and replay. It evaluates location against the geometry and configured chainage in a local metric approximation. Near matches, missing geometry, weak fixes and out-of-range photos require engineer attention. Retry uncertain locations before submission. Never use a downloaded photo to fill a report.

The initial policy uses Monday through Sunday IST, 30 seconds fix age, 30 m accuracy, 75 m site radius, 40 m chainage radius, 12 permits per preparation, a 14-day capture window, a 21-day receipt age limit, two days for review and 12-hour sign-in tokens. These are implementation defaults awaiting district approval. Keep clocks synchronised. Resume with the same named account after a session expires. Do not clear app storage with drafts outstanding. The local/session and offline restart behaviour still needs testing on hardware. The current correction UI links fresh revisions to a returned report in the same reporting week. An overdue cross-week correction requires an agreed district policy. Do not change a capture time.

Residual risks include a compromised phone, spoofed location or clock, photographing a screen, software-backed Keystore and incorrect human device approval. There is no hardware attestation check. Review originals and suspicious similarities manually. Keep people, documents, numbers and unrelated location data out of photographs. Avoid free-text personal details. Confirm retention rules for captured originals, revoked devices, staging parts, snapshots and audit history.

## Private vision configuration

Default state is disabled. No model weights are bundled. The opt-in profile uses a local Ollama server sharing the worker network namespace on 127.0.0.1 port 11434. Model tag qwen2.5vl:7b is a proposed configuration. Obtain explicit model, licence, hardware and processing approval before using a real pair. Stage the model on a separate approved machine with no district data. Use the pinned runtime and `ollama pull qwen2.5vl:7b` there, record its full digest from /api/tags, verify the district manifest and transfer the complete models directory via approved offline media. An externally mounted directory is unnecessary if importing the archive into the project weights volume as below.

```sh
docker compose --env-file "$ATLAS_ENV" --profile vision create ollama
docker compose --env-file "$ATLAS_ENV" cp "$STAGED_MODELS" ollama:/root/.ollama/models
docker compose --env-file "$ATLAS_ENV" --profile vision up -d
docker compose --env-file "$ATLAS_ENV" exec worker python -m server.vision --requeue
```

Set MODEL and MODEL_SHA to the exact tag and approved digest, and ALLOW_LOCAL_VISION=yes before starting the profile. The worker checks them at inference time. Network egress stays disabled. Reserve an initial 16–32 GB RAM and 15 GB of free disk for this model and runtime, then measure peak usage and throughput on the target host. A GPU requires a separately approved runtime configuration. CPU latency may exceed the 150-second inference timeout. There is no hosted inference fee in this configuration. Budget for storage, backup, hardware, power and operations. Actual cost and throughput are unmeasured.

The worker leases database jobs, compares matching fronts only and persists a version for each pair. A baseline has no generated finding. It records the next requested view. OpenCV checks light and sharpness and aligns only when enough feature matches and overlap support it. The local model receives the earlier and current image in that order, the quality checks and a constrained prompt. Rain, obstruction and scene distractions are model judgements. Claimed quantities are checked after inference. Raw model responses, analysis version, both evidence references and human decisions are retained. Use the requeue command after digest or prompt changes or to retry failures. Manual report review stays available. No model can accept a report, alter measured progress, pay a bill or verify handover.

## Backup and isolated recovery

Run snapshots on a protected schedule and after large imports. Pause writes by stopping the gateway and worker, confirm no other writers, and use an operator account. Save the archive on an encrypted volume with restricted access. A snapshot contains sensitive identities, password hashes, reports, audit data, originals and pending transfer parts. It omits sessions. Keep the approved raw source files, deployment secrets, certificate authority and model weights in their separately controlled archives.

```sh
docker compose --env-file "$ATLAS_ENV" stop gateway worker
docker compose --env-file "$ATLAS_ENV" exec api python -m server.backup snapshot /snapshots/"$ARCHIVE"
docker compose --env-file "$ATLAS_ENV" cp api:/snapshots/"$ARCHIVE" "$PROTECTED_BACKUP_PATH"
docker compose --env-file "$ATLAS_ENV" start worker gateway
```

Use an unused archive name, verify a separate offline checksum and restart the services even if the copy failed. Never overwrite an existing backup. The archive is a compressed logical export. Protect it using district encryption at rest and in transit. Also test the operator's PostgreSQL physical backup and S3 version retention policies.

Restore on a disconnected host with fresh credentials, the same ATLAS_MODE and **empty independent database and object volumes**. Keep the original stack running separately. Do not run the normal migration before restore. Make a private restore-only environment file, use a separate Compose project, start db and objects only, then create the empty versioned bucket through the storage administrator. Mount the protected backup read-only under /sources on that isolated stack.

```sh
docker compose -p asr-recovery --env-file "$RECOVERY_ENV" up -d db objects
docker compose -p asr-recovery --env-file "$RECOVERY_ENV" run --rm --no-deps -e ISOLATED_RESTORE=yes api python -m server.backup restore /sources/"$ARCHIVE"
docker compose -p asr-recovery --env-file "$RECOVERY_ENV" up -d init api worker
```

Compare table counts, all report IDs and manifest checksums. The restore command rereads stored image bytes and checks each SHA-256. Reopen a selected work, timeline, review and original using a scoped account. Check one forbidden record too. Record elapsed time and sign-off. A failed restore requires a fresh isolated target. Do not replace the live database from an unverified restore.
