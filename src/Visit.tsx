import React, { useEffect, useState } from "react";
import { Camera, RefreshCw, CloudCheck, Trash2, Plus } from "lucide-react";
import {
  api,
  Row,
  message,
  load,
  native,
  Field,
  save,
  date,
  fmt,
  Submission,
} from "./api";

const key = (u: Row, s: Row) =>
  "work_" +
  u.id +
  "_" +
  btoa(unescape(encodeURIComponent(s.id)))
    .replaceAll("+", "-")
    .replaceAll("/", "_")
    .replaceAll("=", "");
const initial = () => ({
  id: crypto.randomUUID(),
  photos: [],
  kind: "weekly",
  measurements: [{ item: "", unit: "", weekly: "", cumulative: "" }],
});
export async function localSite(u: Row, id: string) {
  return (await load(key(u, { id })))?.site;
}
const guide = (id: string) => "guide_" + id;
async function cache(photo: Row) {
  const blob = await api(
    "photos/" + photo.id + "?preview=true",
    undefined,
    true,
  );
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let data = "";
  for (let i = 0; i < bytes.length; i += 8192)
    data += String.fromCharCode(...bytes.subarray(i, i + 8192));
  await Field.store({ key: guide(photo.id), value: btoa(data) });
}
function CameraThumb({ p }: { p: Row }) {
  const [url, set] = useState("");
  useEffect(() => {
    let src = "";
    (async () => {
      const parts = [];
      for (let i = 0; i < p.parts; i++) parts.push(await readPart(p, i));
      src = URL.createObjectURL(new Blob(parts, { type: "image/jpeg" }));
      set(src);
    })().catch(message);
    return () => URL.revokeObjectURL(src);
  }, [p.payload]);
  return url ? <img className="thumb" src={url} /> : null;
}
async function readPart(p: Row, n: number) {
  const result = await Field.part({ id: JSON.parse(p.payload).id, number: n });
  return Uint8Array.from(atob(result.bytes), (c) => c.charCodeAt(0));
}
export function Visit({ s, u, done }: { s: Row; u: Row; done: () => void }) {
  const [d, set] = useState<Row>(),
    [busy, wait] = useState(false),
    [view, choose] = useState(0);
  const k = key(u, s),
    views = s.info.views || [],
    v = views[view];
  const previous = s.photos.filter((p: Row) => p.report === s.last);
  const prev = previous.find(
    (p: Row) =>
      p.meta.component === v?.component && p.meta.viewpoint === v?.viewpoint,
  );
  const capture = d?.photos?.length
    ? JSON.parse(d.photos[0].payload).captured
    : Date.now();
  const local = new Date(capture + 19800000);
  local.setUTCDate(local.getUTCDate() - ((local.getUTCDay() + 6) % 7));
  const currentWeek = local.toISOString().slice(0, 10);
  const prior = s.reports.find(
    (r: Row) =>
      r.kind === "weekly" && r.status === "returned" && r.week === currentWeek,
  );
  useEffect(() => {
    if (native)
      load(k)
        .then((x) => set(x || { ...initial(), site: s, ids: [] }))
        .catch(message);
  }, [k]);
  if (!native)
    return (
      <aside>
        Use the enrolled Android app for camera-only reporting. The dashboard
        has no photo upload.
      </aside>
    );
  if (!d) return <p>Reading protected drafts…</p>;
  async function persist(next: Row) {
    set(next);
    await save(k, next);
  }
  function update(patch: Row) {
    persist({ ...d, ...patch, site: s }).catch(message);
  }
  async function run(job: () => Promise<void>) {
    wait(true);
    try {
      await job();
    } catch (e) {
      message(e);
    } finally {
      wait(false);
    }
  }
  async function provision() {
    const device = await api("devices", await Field.enroll());
    if (!device.approved)
      throw Error("Device approval pending · " + device.device);
    const pack = await api(
      "permits/" + encodeURIComponent(s.id) + "/" + device.device,
      {},
    );
    for (const photo of previous) await cache(photo);
    await persist({ ...d, site: s, ...pack });
    message("Ready offline until " + date(pack.end));
  }
  async function snap() {
    const [permit, ...ids] = d!.ids;
    if (!permit) throw Error("Prepare offline permits first");
    if (Date.parse(d!.end) < Date.now())
      throw Error("Permit expired. Prepare again before capture.");
    const proof = await Field.capture({
      user: u.id,
      permit,
      report: d!.id,
      work: s.id,
      component: v.component,
      viewpoint: v.viewpoint,
      guide: prev ? guide(prev.id) : "",
      hint: [
        v.hint,
        prev ? "Match " + prev.meta.lat + ", " + prev.meta.lon : "",
      ]
        .filter(Boolean)
        .join(" · "),
    });
    await persist({
      ...d,
      ids,
      site: s,
      photos: [...d!.photos, { ...proof, sent: 0 }],
    });
  }
  async function sync() {
    let current: Row = { ...d, pending: true };
    const b: Submission = current.frozen || {
      id: current.id,
      kind: current.kind,
      work: s.id,
      prior: current.kind === "weekly" ? prior?.id : null,
      stage: current.stage,
      measurements: current.measurements,
      physical: current.physical,
      expenditure: current.expenditure || null,
      work_done: current.work_done,
      stoppage: current.stoppage || "",
      bottleneck: current.bottleneck || "",
      next_action: current.next_action,
      photos: current.photos.map(({ payload, signature }: Row) => ({
        payload,
        signature,
      })),
    };
    current.frozen = b;
    await persist(current);
    for (const p of current.photos) {
      const permit = JSON.parse(p.payload).permit;
      while (p.sent < p.parts) {
        await api("parts/" + permit + "/" + p.sent, await readPart(p, p.sent));
        p.sent++;
        await persist({ ...current });
      }
    }
    const receipt = await api("reports", b).catch(async (err) => {
      // Only a definite validation rejection permits editing. A network loss can
      // mean the server already received this exact manifest.
      if (err.status === 422) {
        await persist({ ...current, pending: false, frozen: undefined });
      }
      throw err;
    });
    if (receipt.id !== current.id) throw Error("Receipt mismatch");
    await persist({
      ...initial(),
      ids: current.ids,
      end: current.end,
      site: s,
      receipt,
    });
    for (const p of current.photos)
      await Field.discard({ id: JSON.parse(p.payload).id });
    message("Received · " + receipt.week + " · revision " + receipt.version);
    done();
  }
  const input = (x: string, label: string, required = true, num = false) => (
    <label key={x}>
      {label}
      <input
        value={d[x] ?? ""}
        type={num ? "number" : "text"}
        min={num ? 0 : undefined}
        max={x === "physical" ? 100 : undefined}
        step="any"
        required={required}
        onChange={(e) => update({ [x]: e.target.value })}
      />
    </label>
  );
  return (
    <form
      className="visit"
      onSubmit={(e) => {
        e.preventDefault();
        run(sync);
      }}
    >
      <h3>Weekly visit · వారపు నివేదిక</h3>
      <p>
        Week of {date(currentWeek)} · Due{" "}
        {date(Date.parse(currentWeek) + 6 * 86400000)} IST
      </p>
      {d.pending && (
        <aside>
          Pending sync · {d.photos.length} photos kept on device. Retry after
          reconnecting.
        </aside>
      )}
      {d.receipt && <small>Last receipt {date(d.receipt.received)}</small>}
      <fieldset disabled={busy || d.pending}>
        <button type="button" onClick={() => run(provision)}>
          <CloudCheck />
          Prepare for offline visit
        </button>
        <small>
          {d.ids.length} permits ·{" "}
          {d.end ? "Valid until " + date(d.end) : "Device approval required"}
        </small>
        <label>
          Viewpoint · వీక్షణ స్థానం
          <select value={view} onChange={(e) => choose(+e.target.value)}>
            {views.map((x: Row, i: number) => (
              <option key={i} value={i}>
                {x.component} · {x.viewpoint} {x.overview ? "· Overview" : ""}
              </option>
            ))}
          </select>
        </label>
        <p>
          {v?.hint}{" "}
          {prev ? "Match the last accepted view" : "No accepted guide yet"}
        </p>
        <button
          type="button"
          className="primary"
          onClick={() => run(snap)}
          disabled={!v || !d.ids.length}
        >
          <Camera /> Take photo · ఫోటో తీయండి
        </button>
        {d.photos.map((p: Row, i: number) => {
          const m = JSON.parse(p.payload);
          return (
            <div className="line" key={m.id}>
              <CameraThumb p={p} />
              <div>
                {m.viewpoint} · ±{fmt(m.accuracy)} m
                <small>
                  {p.sent}/{p.parts} parts synced
                </small>
              </div>
              <button
                type="button"
                title="Remove and retake"
                onClick={() =>
                  run(async () => {
                    await persist({
                      ...d,
                      photos: d.photos.filter((_: any, j: number) => j !== i),
                    });
                    await Field.discard({ id: m.id });
                  })
                }
              >
                <Trash2 />
              </button>
            </div>
          );
        })}
        <label>
          Report type
          <select
            value={d.kind}
            onChange={(e) => update({ kind: e.target.value })}
          >
            <option value="weekly">Weekly</option>
            <option value="daily">Daily log</option>
          </select>
        </label>
        {input("stage", "Stage · దశ")}
        {d.measurements.map((q: Row, i: number) => (
          <div className="fields" key={i}>
            {["item", "unit", "weekly", "cumulative"].map((x, j) => (
              <label key={x}>
                {
                  [
                    "Measurement · కొలత",
                    "Unit · ప్రమాణం",
                    "This week",
                    "To date",
                  ][j]
                }
                <input
                  required
                  type={j > 1 ? "number" : "text"}
                  min={0}
                  step="any"
                  value={q[x]}
                  onChange={(e) =>
                    update({
                      measurements: d.measurements.map((m: Row, n: number) =>
                        n === i ? { ...m, [x]: e.target.value } : m,
                      ),
                    })
                  }
                />
              </label>
            ))}
          </div>
        ))}
        <button
          type="button"
          onClick={() =>
            update({
              measurements: [...d.measurements, initial().measurements[0]],
            })
          }
        >
          <Plus />
          Measurement
        </button>
        {input("physical", "Cumulative progress % · పురోగతి", true, true)}
        {input("expenditure", "Expenditure ₹ · వ్యయం", false, true)}
        {input("work_done", "Work done · చేసిన పని")}
        {input(
          "stoppage",
          "Stoppage reason",
          s.info.status === "stalled" ||
            d.measurements.every((m: Row) => Number(m.weekly) === 0),
        )}
        {input("bottleneck", "Bottleneck", false)}
        {input("next_action", "Next action · తదుపరి చర్య")}
      </fieldset>
      <small>Draft saved privately on this phone</small>
      <button
        className="primary sticky"
        disabled={busy || d.photos.length === 0}
      >
        <RefreshCw />
        {busy ? "Working…" : d.pending ? "Retry sync" : "Submit & sync"}
      </button>
    </form>
  );
}
export function SyncQueue({
  user,
  open,
}: {
  user: Row;
  open: (id: string) => void;
}) {
  const [sites, set] = useState<Row[]>([]);
  useEffect(() => {
    (async () => {
      const list = await load("sites_" + user.id);
      set(
        (
          await Promise.all(
            (list?.rows || []).map((r: Row) => load(key(user, r))),
          )
        ).filter(Boolean),
      );
    })().catch(message);
  }, []);
  return (
    <section className="sheet">
      <h2>Sync · సమకాలీకరణ</h2>
      {!sites.length && <aside>No prepared sites on this device</aside>}
      {sites.map((d) => (
        <button className="record" key={d.id} onClick={() => open(d.site.id)}>
          <CloudCheck />
          <div>
            {d.site.name}
            <small>
              {d.pending
                ? "Pending sync"
                : d.photos.length
                  ? "Draft"
                  : d.receipt
                    ? "Received"
                    : "Prepared"}{" "}
              · {d.photos.length} photos
            </small>
          </div>
        </button>
      ))}
    </section>
  );
}
