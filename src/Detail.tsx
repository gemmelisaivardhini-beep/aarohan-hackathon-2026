import React, { useState, useEffect } from "react";
import {
  api,
  Row,
  message,
  superuser,
  fmt,
  money,
  date,
  name,
  clock,
  native,
} from "./api";
import { Visit, localSite } from "./Visit";
import {
  ArrowLeft,
  Phone,
  Copy,
  ChevronRight,
  Plus,
  Check,
  Camera,
  ClipboardCheck,
  ZoomIn,
  X,
} from "lucide-react";

function Fields({ data }: { data: Row }) {
  return (
    <dl>
      {Object.entries(data).map(([k, v]) => (
        <React.Fragment key={k}>
          <dt>{name(k)}</dt>
          <dd>
            {v == null || v === ""
              ? "Unknown"
              : typeof v === "boolean"
                ? v
                  ? "Yes"
                  : "No"
                : typeof v === "object"
                  ? JSON.stringify(v)
                  : String(v)}
          </dd>
        </React.Fragment>
      ))}
    </dl>
  );
}
const clean = (x: Row, skip: string[]) =>
  Object.fromEntries(Object.entries(x).filter(([k]) => !skip.includes(k)));
function Contact({ s, role }: { s: Row; role: string }) {
  const a = s.people.find((x: Row) => x.role === role && x.current),
    [open, set] = useState(false);
  const unavailable =
    role === "Contractor" && s.info.departmental
      ? "Departmental execution"
      : !a
        ? "No officer assigned"
        : !a.phone
          ? "Number pending verification"
          : "";
  return (
    <div className="person">
      <strong>{role === "EA" ? "Engineering Assistant" : role}</strong>
      <small>{a?.name || unavailable}</small>
      <button disabled={!!unavailable} onClick={() => set(!open)}>
        <Phone />
        {a && unavailable
          ? unavailable
          : "Call " + (role === "EA" ? "Engineering Assistant" : role)}
      </button>
      {open && !unavailable && (
        <div className="line">
          <a href={"tel:" + a.phone}>
            {a.name} · {a.role} · {a.phone}
          </a>
          {!native && (
            <button
              onClick={() =>
                navigator.clipboard
                  .writeText(a.phone)
                  .then(() => message("Number copied"))
                  .catch(message)
              }
            >
              <Copy />
            </button>
          )}
        </div>
      )}
    </div>
  );
}
function Editor({
  children,
  submit,
  label = "Save",
}: {
  children: React.ReactNode;
  submit: (body: Row) => Promise<any>;
  label?: string;
}) {
  const [busy, set] = useState(false);
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        const f = e.currentTarget;
        set(true);
        try {
          await submit(
            Object.fromEntries(
              [...new FormData(f)].filter(([, v]) => v !== ""),
            ),
          );
          f.reset();
        } catch (e) {
          message(e);
        } finally {
          set(false);
        }
      }}
    >
      {children}
      <button className="primary" disabled={busy}>
        <Check />
        {label}
      </button>
    </form>
  );
}
function input(
  k: string,
  label = name(k),
  value = "",
  type = "text",
  required = true,
) {
  return (
    <label key={k}>
      {label}
      <input name={k} type={type} defaultValue={value} required={required} />
    </label>
  );
}
export function Proposal({ close, u }: { close: () => void; u: Row }) {
  return (
    <div className="modal">
      <section>
        <div className="line">
          <h3>Propose missing habitation</h3>
          <button onClick={close}>
            <X />
          </button>
        </div>
        <Editor
          label="Submit for approval"
          submit={async (b) => {
            message(await api("propose", b));
            close();
          }}
        >
          {input("mandal", "Mandal", u.mandal)}
          {input("gp", "Gram Panchayat")}
          {input("name", "Habitation · ఆవాసం")}
          {input("reason", "Source and reason")}
        </Editor>
      </section>
    </div>
  );
}
function Actions({ s, u, reload }: { s: Row; u: Row; reload: () => void }) {
  const [owners, set] = useState<Row[]>([]),
    [item, edit] = useState<Row>({}),
    [kind, choose] = useState("action");
  useEffect(() => {
    if (superuser(u))
      api("owners/" + s.id)
        .then(set)
        .catch(message);
  }, [s.id]);
  return (
    <>
      {s.issues.map((i: Row) => (
        <article key={i.id}>
          <h4>
            {name(i.kind)} · {i.status}
          </h4>
          <Fields
            data={{
              ...i.info,
              owner: s.staff[i.owner],
              raised: date(i.created),
            }}
          />
          {i.status !== "closed" && superuser(u) && (
            <>
              <button
                onClick={() => {
                  edit(i);
                  choose(i.kind);
                }}
              >
                Reassign
              </button>
              {![i.owner, i.author].includes(u.id) && (
                <details>
                  <summary>Verify closure</summary>
                  <Editor
                    submit={async (b) => {
                      await api("close/" + i.id, {
                        ...b,
                        restored: b.restored === "on",
                      });
                      reload();
                    }}
                  >
                    {input("inspection")}
                    {input("evidence")}
                    {i.kind === "damage" && (
                      <>
                        {input("repair")}
                        <label>
                          <input name="restored" type="checkbox" required />{" "}
                          Restoration verified
                        </label>
                      </>
                    )}
                  </Editor>
                </details>
              )}
            </>
          )}
        </article>
      ))}
      {superuser(u) && (
        <article key={item.id || "new"}>
          <h4>{item.id ? "Reassign" : "New follow-up · తదుపరి చర్య"}</h4>
          <Editor
            label="Assign action"
            submit={async (b) => {
              await api("actions/" + s.id + (item.id ? "?id=" + item.id : ""), {
                ...b,
                kind,
              });
              edit({});
              choose("action");
              reload();
              message("Action recorded");
            }}
          >
            <label>
              Type
              <select
                disabled={!!item.id}
                value={kind}
                onChange={(e) => choose(e.target.value)}
              >
                <option value="action">Action</option>
                <option value="damage">Damage</option>
              </select>
            </label>
            {kind === "damage" && (
              <>
                {input(
                  "affected",
                  "Affected stretch or asset",
                  item.info?.affected,
                )}
                {input(
                  "damage_date",
                  "Damage date",
                  item.info?.damage_date,
                  "date",
                )}
                {input("passability", "Passability", item.info?.passability)}
              </>
            )}
            {input("cause", "Cause", item.cause)}
            {input("action", "Next action", item.action)}
            <label>
              Responsible officer · అధికారి
              <select name="owner" required defaultValue={item.owner || ""}>
                <option value="">Select officer</option>
                {owners.map((p) => (
                  <option value={p.id} key={p.id}>
                    {p.name} · {p.role}
                  </option>
                ))}
              </select>
            </label>
            {input("due", "Due date · గడువు", item.due, "date")}
            {input("notes", "Notes", "", "text", false)}
          </Editor>
        </article>
      )}
      <h4>History · చరిత్ర</h4>
      {s.history.map((e: Row) => (
        <details key={e.id}>
          <summary>
            {name(e.kind)} · {date(e.created)} · {s.staff[e.user]}
          </summary>
          <Fields data={e.body} />
        </details>
      ))}
      {!s.history.length && <p>No recorded actions</p>}
    </>
  );
}
function Photo({ p, box }: { p: Row; box?: number[] }) {
  const [url, set] = useState(""),
    [zoom, show] = useState(false);
  useEffect(() => {
    let src = "";
    api("photos/" + p.id, undefined, true)
      .then((blob) => {
        src = URL.createObjectURL(blob);
        set(src);
      })
      .catch(message);
    return () => URL.revokeObjectURL(src);
  }, [p.id]);
  return (
    <>
      <button className="photo" onClick={() => show(true)}>
        {url ? <img src={url} /> : <Camera />}
        {box && (
          <i
            style={{
              left: box[0] * 100 + "%",
              top: box[1] * 100 + "%",
              width: (box[2] - box[0]) * 100 + "%",
              height: (box[3] - box[1]) * 100 + "%",
            }}
          />
        )}
        <ZoomIn />
      </button>
      {zoom && (
        <div className="zoom" onClick={() => show(false)}>
          <button>
            <X />
            Close
          </button>
          <img src={url} />
        </div>
      )}
    </>
  );
}
function Decide({
  id,
  ai,
  reload,
}: {
  id: string;
  ai?: boolean;
  reload: () => void;
}) {
  const [choice, set] = useState(ai ? "confirm" : "accepted");
  return (
    <Editor
      label="Record decision"
      submit={async (b) => {
        await api("review/" + id, { ...b, decision: choice });
        reload();
        message("Decision saved");
      }}
    >
      <label>
        {ai ? "AI finding" : "Engineering decision"}
        <select value={choice} onChange={(e) => set(e.target.value)}>
          {(ai
            ? ["confirm", "correct", "reject"]
            : ["accepted", "returned"]
          ).map((k) => (
            <option value={k} key={k}>
              {name(k)}
            </option>
          ))}
        </select>
      </label>
      {input("reason")}
      {choice === "returned" &&
        input("deadline", "Correction deadline", "", "date")}
      {choice === "correct" && input("correction")}
    </Editor>
  );
}
function Evidence({
  s,
  u,
  ai,
  reload,
}: {
  s: Row;
  u: Row;
  ai: boolean;
  reload: () => void;
}) {
  const [split, set] = useState(50);
  return (
    <>
      {!s.reports.length && (
        <aside>
          Awaiting verified data · Weekly site evidence from the Engineering
          Assistant.
        </aside>
      )}
      {s.reports.map((r: Row) => {
        const photos = s.photos.filter((p: Row) => p.report === r.id);
        const allowed = ["AE", "AEE"].includes(u.role) && r.user !== u.id;
        const missing = s.info.views.filter(
          (v: Row) =>
            !photos.some(
              (p: Row) =>
                v.viewpoint === p.meta.viewpoint &&
                v.component === p.meta.component,
            ),
        );
        const findings = new Set(
          photos
            .map(
              (p: Row) =>
                s.jobs.find((j: Row) => j.photo === p.id)?.result.observation
                  ?.finding,
            )
            .filter(Boolean),
        );
        return (
          <article key={r.id}>
            <h4>
              {date(r.week)} · {r.kind} v{r.version} · {r.status}
            </h4>
            <small>
              {s.staff[r.user]} · Received {date(r.received)}{" "}
              {clock(r.received)}
            </small>
            {missing.length > 0 && (
              <aside>
                Missing views ·{" "}
                {missing.map((v: Row) => v.viewpoint).join(", ")}
              </aside>
            )}
            {findings.size > 1 && (
              <aside>Mixed findings · check individual views</aside>
            )}
            {photos.map((p: Row) => {
              const j = s.jobs.find((j: Row) => j.photo === p.id),
                a = j?.result.observation,
                old = s.photos.find((x: Row) => x.id === j?.earlier);
              return (
                <div key={p.id}>
                  <h4>
                    {p.meta.component} · {p.meta.viewpoint}
                  </h4>
                  {ai && old && (
                    <>
                      <div className="compare">
                        <Photo p={old} />
                        <Photo p={p} box={a?.box} />
                      </div>
                      <div className="swipe">
                        <Photo p={old} />
                        <div
                          style={{
                            clipPath: "inset(0 " + (100 - split) + "% 0 0)",
                          }}
                        >
                          <Photo p={p} />
                        </div>
                      </div>
                      <input
                        type="range"
                        aria-label="Swipe comparison"
                        value={split}
                        onChange={(e) => set(+e.target.value)}
                      />
                      <small>
                        Earlier · {date(old.meta.captured)} · {old.meta.lat},{" "}
                        {old.meta.lon} · {j.result.elapsed_days} days apart
                      </small>
                      {j.result.missing_previous_week && (
                        <aside>Previous week missing</aside>
                      )}
                    </>
                  )}
                  {(!ai || !old) && <Photo p={p} />}
                  <small>
                    {date(p.meta.captured)} · {clock(p.meta.captured)} ·{" "}
                    {p.meta.lat}, {p.meta.lon} ±{fmt(p.meta.accuracy)} m
                  </small>
                  <Fields data={p.checks} />
                  {ai && j && (
                    <>
                      <h4>
                        {j.status} · {a?.finding}
                      </h4>
                      {j.status === "Baseline" && (
                        <aside>
                          Repeat this view the week of{" "}
                          {date(j.result.next_view)}
                        </aside>
                      )}
                      {a && (
                        <>
                          <Fields data={a} />
                          <aside>
                            {(
                              {
                                "No visible change":
                                  "Check curing, underground activity or work on another front.",
                                "Possible damage": "Request a site inspection.",
                                "Cannot compare":
                                  "Retake from the accepted position.",
                              } as Row
                            )[a.finding] ||
                              "Check against engineering measurements."}
                            {j.result.check_claim
                              ? " Review the mismatch with reported quantities."
                              : ""}
                          </aside>
                        </>
                      )}
                      <small>
                        {j.version} · {date(j.result.analysis_time)}
                      </small>
                      {s.history
                        .filter((h: Row) => h.parent === j.id)
                        .map((h: Row) => (
                          <Fields key={h.id} data={h.body} />
                        ))}
                      {allowed && a && <Decide ai id={j.id} reload={reload} />}
                    </>
                  )}
                </div>
              );
            })}
            <Fields data={clean(r.body, ["id", "work"])} />
            {s.history
              .filter(
                (h: Row) =>
                  h.parent === r.id && h.kind === "engineering review",
              )
              .map((h: Row) => (
                <Fields key={h.id} data={h.body} />
              ))}
            {!ai &&
              allowed &&
              r.status === "submitted" &&
              r.kind === "weekly" && <Decide id={r.id} reload={reload} />}
          </article>
        );
      })}
    </>
  );
}
function Overview({ s, open }: { s: Row; open: (id: string) => void }) {
  const x = s.info,
    hab = s.kind === "habitation",
    work = s.kind === "work";
  const awards = (road: boolean) =>
    s.related
      .filter((w: Row) => w.award && (!road || w.road))
      .map((w: Row) => w.award)
      .sort()
      .pop();
  return (
    <>
      {hab && (
        <>
          {x.screen && (
            <aside>
              <strong>Field verification required</strong>
              <p>500 m map screen · {x.screen.category}</p>Nearest BT / CC / WBM
              road · {x.screen.distanceKm} km. This is a map distance.
            </aside>
          )}
          <h4>Access · రహదారి సౌకర్యం</h4>
          {!x.verified && (
            <aside>
              Awaiting verified data · Access and Doli register from Tribal
              Welfare.
            </aside>
          )}
          <Fields
            data={{
              village: null,
              households: null,
              access: "Unknown",
              doli: "Unknown",
              motorable_point: null,
              gap_km: null,
              ...x.verified,
              last_award: awards(false) || "No linked award",
              last_road_award: awards(true) || "No linked road award",
            }}
          />
        </>
      )}
      {!work && (
        <>
          <h4>Work history · పనుల చరిత్ర</h4>
          {!s.related.length && <p>No linked work</p>}
          {!s.related.some((r: Row) => r.road) && <p>No road work</p>}
          <small>Coverage subject to departmental returns.</small>
        </>
      )}
      {s.related.map((r: Row) => (
        <button className="related" key={r.id} onClick={() => open(r.id)}>
          {r.name}
          <ChevronRight />
        </button>
      ))}
      {x.parent_scheme && (
        <>
          <h4>Scheme components · {x.parent_scheme}</h4>
          {s.components?.map((c: Row) => (
            <button className="related" key={c.id} onClick={() => open(c.id)}>
              {c.name}
              <ChevronRight />
            </button>
          ))}
        </>
      )}
      {s.issues
        .filter((i: Row) => i.status === "open")
        .map((i: Row) => (
          <aside key={i.id}>
            {name(i.kind)} · {i.cause} · {s.staff[i.owner]} · {date(i.due)}
          </aside>
        ))}
      <h4>{work ? "Contract & timeline" : "Register details"}</h4>
      <Fields
        data={{
          department: s.department,
          category: s.category,
          ...(x.observation || {}),
          ...clean(x, ["observation", "screen", "verified", "views"]),
        }}
      />
      {work && (
        <>
          <h4>Required views</h4>
          {x.views.map((v: Row, i: number) => (
            <Fields data={v} key={i} />
          ))}
          <h4>Latest accepted measurements</h4>
          <Fields
            data={
              s.reports.find((r: Row) => r.id === s.last)?.body || {
                measurements: "Awaiting accepted report",
              }
            }
          />
        </>
      )}
    </>
  );
}
export function Detail({
  id,
  u,
  close,
  open,
  sync,
}: {
  id: string;
  u: Row;
  close: () => void;
  open: (id: string) => void;
  sync: () => void;
}) {
  const [s, set] = useState<Row>(),
    [tab, choose] = useState("Overview"),
    [error, fail] = useState(""),
    [day, when] = useState(u.today);
  function read() {
    api("site/" + encodeURIComponent(id) + "?on=" + day)
      .then(set)
      .catch(async (e) => {
        const cached = await localSite(u, id);
        if (cached) set(cached);
        else fail(e.message);
      });
  }
  function reload() {
    read();
    sync();
  }
  useEffect(read, [id, day]);
  const work = s?.kind === "work";
  return (
    <section className="file">
      <button onClick={close}>
        <ArrowLeft /> Back to results
      </button>
      {!s ? (
        <aside>{error || "Opening record…"}</aside>
      ) : (
        <>
          <div className="pin">
            <small>
              {name(s.kind)} · {s.code || s.category}
            </small>
            <h2>{s.name}</h2>
            <small>
              {s.gp} · {s.mandal}
            </small>
            {work && (
              <>
                <p>
                  Accepted ·{" "}
                  {s.progress.physical != null
                    ? s.progress.physical + "%"
                    : "Unavailable"}{" "}
                  · Target {date(s.info.target)}
                </p>
                {s.delta && (
                  <small>
                    {s.delta.points} percentage points · {date(s.delta.start)}{" "}
                    to {date(s.delta.end)}
                  </small>
                )}
                <small>
                  {s.info.blocker || "No blocker recorded"}{" "}
                  {s.progress.handover_pending ? " · Handover pending" : ""}
                </small>
              </>
            )}
            <div className="contacts">
              {work && <Contact role="Contractor" s={s} />}
              <Contact role="EA" s={s} />
            </div>
          </div>
          <div className="tabs">
            {(work
              ? [
                  "Overview",
                  "Money",
                  "People",
                  "Photos",
                  "AI Review",
                  "Actions",
                  ...(u.role === "EA" ? ["Capture"] : []),
                ]
              : ["Overview", "People", "Actions"]
            ).map((t) => (
              <button
                key={t}
                className={tab === t ? "active" : ""}
                onClick={() => choose(t)}
              >
                {t}
              </button>
            ))}
          </div>
          <div className="details">
            {tab === "Overview" && <Overview s={s} open={open} />}
            {tab === "People" && (
              <>
                <label>
                  Assignments on
                  <input
                    type="date"
                    value={day}
                    onChange={(e) => when(e.target.value)}
                  />
                </label>
                {[
                  "EA",
                  "AE",
                  "AEE",
                  "DEE",
                  "EE",
                  "EE Tribal Welfare",
                  ...(work ? ["Contractor"] : []),
                ].map((r) => (
                  <Contact key={r} role={r} s={s} />
                ))}
                <h4>Assignment history</h4>
                {s.people.map((a: Row) => (
                  <Fields
                    key={a.id}
                    data={clean(a, ["id", "user", "phone", "site"])}
                  />
                ))}
              </>
            )}
            {tab === "Money" && (
              <>
                <Fields
                  data={{
                    approved: money(s.progress.approved),
                    expenditure: money(s.info.expenditure),
                    released: money(s.info.released),
                    financial_progress:
                      s.progress.financial == null
                        ? "Unavailable"
                        : fmt(s.progress.financial) + "%",
                    basis: "Expenditure ÷ current approved cost",
                    as_of: date(s.info.effective),
                  }}
                />
                {!s.bills.length && (
                  <aside>
                    Awaiting verified data · Bill register from accounts
                  </aside>
                )}
                {s.bills.map((b: Row) => (
                  <article key={b.id}>
                    <h4>
                      {b.status === "certified"
                        ? "Outstanding " + money(b.outstanding)
                        : "Uncertified claim " + money(b.claim)}
                    </h4>
                    <Fields data={b} />
                  </article>
                ))}
              </>
            )}
            {["Photos", "AI Review"].includes(tab) && (
              <Evidence s={s} ai={tab === "AI Review"} u={u} reload={reload} />
            )}
            {tab === "Capture" && <Visit s={s} u={u} done={reload} />}
            {tab === "Actions" && <Actions s={s} u={u} reload={reload} />}
          </div>
          {tab !== "Capture" && work && u.role === "EA" && (
            <button
              className="primary sticky"
              onClick={() => choose("Capture")}
            >
              <Camera />
              Capture · ఫోటో తీయండి
            </button>
          )}
        </>
      )}
    </section>
  );
}
export function Admin() {
  const [d, set] = useState<Row>(),
    [txt, edit] = useState("");
  function reload() {
    api("imports").then(set).catch(message);
  }
  useEffect(reload, []);
  return (
    <section className="sheet">
      <h2>Data administration</h2>
      <p>
        Use a coordinator-approved register record. Keep the original release
        read-only.
      </p>
      <Editor
        label="Validate and apply"
        submit={async () => {
          await api("records", JSON.parse(txt));
          edit("");
          reload();
          message("Record saved");
        }}
      >
        <textarea
          aria-label="Approved JSON record"
          rows={8}
          required
          value={txt}
          onChange={(e) => edit(e.target.value)}
          placeholder="Approved JSON record · see the private import guide"
        />
      </Editor>
      {d &&
        Object.keys(d).map((k) => (
          <details key={k}>
            <summary>
              {name(k)} · {d[k].length}
            </summary>
            {d[k].map((r: Row, i: number) => (
              <Fields data={r} key={i} />
            ))}
          </details>
        ))}
    </section>
  );
}
