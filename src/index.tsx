import React, { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Map as MapIcon,
  ClipboardCheck,
  ShieldCheck,
  ListFilter,
  LogOut,
  Search,
  Download,
  MapPin,
  House,
  Route,
  Building2,
  HardHat,
  ArrowRight,
  CloudCheck,
  RefreshCw,
  ChevronRight,
  X,
  SlidersHorizontal,
  TriangleAlert,
  Camera,
  LockKeyhole,
  LocateFixed,
  Plus,
  Database,
  Rows3,
  Globe,
  MapPinOff,
  CalendarDays,
} from "lucide-react";
import {
  Row,
  api,
  load,
  save,
  authorize,
  login,
  download,
  message,
  date,
  clock,
  name,
  native,
  superuser,
  fmt,
  money,
} from "./api";
import { AtlasMap } from "./Map";
import { Detail, Admin, Proposal } from "./Detail";
import { SyncQueue } from "./Visit";
import "@fontsource-variable/inter";
import "@fontsource/noto-sans-telugu/500.css";
import "./style.css";

function Brand() {
  return (
    <div className="brand">
      <svg
        width="39"
        height="42"
        viewBox="0 0 40 44"
        fill="none"
        strokeLinejoin="round"
        strokeWidth="2.7"
      >
        <path
          stroke="#89e1ca"
          d="M2 30l11 5 14-5 11 5V14L27 9l-14 5-11-5zM13 14v21m14-26v21"
        />
        <path
          fill="#f5b554"
          stroke="#063e41"
          d="M20 1a9 9 0 0 0-9 9c0 6 9 16 9 16s9-10 9-16a9 9 0 0 0-9-9"
        />
        <circle cx="20" cy="10" r="3" fill="#073e40" />
      </svg>
      <div>
        ASR ATLAS<small lang="te">అల్లూరి ప్రగతి పటం</small>
      </div>
    </div>
  );
}
function Entry({ done }: { done: (x: Row) => void }) {
  const [busy, set] = useState(false),
    [error, fail] = useState("");
  return (
    <div className="entry">
      <section>
        <Brand />
        <svg
          className="contour"
          viewBox="0 0 700 740"
          preserveAspectRatio="xMidYMid slice"
          aria-hidden
        >
          {Array.from({ length: 58 }, (_, i) => (
            <path
              key={i}
              fill="none"
              stroke="#80c5ad"
              strokeWidth="1"
              d={Array.from({ length: 181 }, (_, j) => {
                const a = (j * Math.PI) / 90,
                  r =
                    35 +
                    i * 10 +
                    Math.sin(3 * a + i * 0.06) * (0.25 * i + 25) +
                    Math.cos(6 * a + i * 0.04) * 12;
                return (
                  (j ? "L" : "M") +
                  (495 + r * Math.cos(a)) +
                  "," +
                  (520 + r * Math.sin(a) * 0.9)
                );
              }).join("")}
            />
          ))}
        </svg>
        <div>
          <span className="eyebrow">ANDHRA PRADESH</span>
          <h1>
            Alluri Sitharama <br />
            Raju District
          </h1>
          <p>Engineering atlas & field reporting</p>
        </div>
        <small>
          <ShieldCheck /> Private district workspace
        </small>
      </section>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          set(true);
          const d = new FormData(e.currentTarget);
          try {
            done(
              await login(String(d.get("login")), String(d.get("password"))),
            );
          } catch (e: any) {
            fail(e.message);
          } finally {
            set(false);
          }
        }}
      >
        <div className="lock">
          <LockKeyhole />
        </div>
        <h2>Sign in</h2>
        <p>Use your district account to open the atlas.</p>
        <label>
          Username · వినియోగదారు పేరు
          <input autoComplete="username" name="login" required />
        </label>
        <label>
          Password · పాస్‌వర్డ్
          <input
            type="password"
            name="password"
            autoComplete="current-password"
            required
          />
        </label>
        {error && <aside>{error}</aside>}
        <button className="primary" disabled={busy}>
          {busy ? "Signing in…" : "Open atlas"} <ArrowRight />
        </button>
      </form>
    </div>
  );
}
const types: Row = {
  habitation: ["Habitations", House],
  road: ["Roads", Route],
  building: ["Buildings", Building2],
  work: ["Works", HardHat],
  asset: ["Assets", MapPin],
  return: ["Returns", Database],
};
const queues: Row = {
  Access: "Access & coverage",
  Money: "Time & money",
  Weekly: "Weekly evidence",
};
const title: Row = {
  mandal: "Mandal",
  gp: "Gram Panchayat",
  category: "Type",
  officer: "Officer",
};
function App({ user: u, leave }: { user: Row; leave: () => void }) {
  const mobile = matchMedia("(max-width: 760px)").matches;
  const [page, nav] = useState(
    mobile || u.role === "EA" ? "My sites" : "Atlas",
  );
  const [filters, set] = useState<Row>({}),
    [query, search] = useState(""),
    [show, expand] = useState(false),
    [selected, select] = useState("");
  const [result, resultSet] = useState<Row>(),
    [source, sourceSet] = useState<Row[]>([]),
    [refresh, tick] = useState(0),
    [busy, loading] = useState(true),
    [offline, down] = useState(false);
  const [propose, showPropose] = useState(false);
  const current = useRef(0);
  const params = new URLSearchParams(filters).toString();
  function change(key: string, value: any) {
    set((prev) => {
      const next = { ...prev };
      if (value) next[key] = value;
      else delete next[key];
      if (key === "mandal") delete next.gp;
      if (key === "queue") delete next.flag;
      return next;
    });
    select("");
  }
  function move(p: string) {
    nav(p);
    expand(false);
    select("");
    change("queue", p === "Reviews" ? "Access" : "");
  }
  function reset() {
    set({});
    search("");
    select("");
    if (page === "Reviews") nav("Atlas");
  }
  useEffect(() => {
    const handle = setTimeout(() => {
      if ((filters.search || "") !== query) change("search", query);
    }, 300);
    return () => clearTimeout(handle);
  }, [query]);
  useEffect(() => {
    const n = ++current.current;
    loading(true);
    const key = "sites_" + u.id;
    api("atlas?" + params)
      .then(async (r) => {
        if (n !== current.current) return;
        resultSet(r);
        down(false);
        if (!params) {
          sourceSet(r.rows);
          if (native && u.role === "EA") await save(key, r);
        }
      })
      .catch(async (e) => {
        const d = await load(key);
        if (d) {
          resultSet(d);
          sourceSet(d.rows);
        } else message(e);
        down(true);
      })
      .finally(() => {
        if (n === current.current) loading(false);
      });
  }, [params, refresh]);
  useEffect(() => {
    const back = (e: PopStateEvent) => select(e.state?.site || "");
    window.addEventListener("popstate", back);
    return () => window.removeEventListener("popstate", back);
  }, []);
  function pick(id: string) {
    if (!selected) history.pushState({ site: id }, "");
    select(id);
  }
  const rows: Row[] = result?.rows || [];
  const counts = result?.counts || {};
  const sync = () => tick((x) => x + 1);
  function filter(k: string) {
    const opts = Array.from(
      new Set(
        source
          .filter(
            (r) => k !== "gp" || !filters.mandal || r.mandal === filters.mandal,
          )
          .flatMap((r) => r[k])
          .filter(Boolean),
      ),
    ).sort();
    return (
      <label key={k}>
        {title[k] || name(k)}
        <select
          value={filters[k] || ""}
          onChange={(e) => change(k, e.target.value)}
        >
          <option value="">All {title[k] || name(k)}</option>
          {opts.map((v) => (
            <option key={v}>{v}</option>
          ))}
        </select>
      </label>
    );
  }
  const pages: Row = {
    Atlas: MapIcon,
    "My sites": Rows3,
    Reviews: ClipboardCheck,
    Sync: CloudCheck,
    Data: Database,
  };
  const links = Object.keys(pages).filter((k) =>
    k === "Data"
      ? u.role === "Data"
      : k === "Sync"
        ? u.role === "EA"
        : k === "My sites"
          ? mobile || u.role === "EA"
          : true,
  );
  const sorted =
    page === "My sites"
      ? [...rows].sort(
          (a, b) =>
            Number(b.due < u.today) - Number(a.due < u.today) ||
            Number(b.report === "returned") - Number(a.report === "returned") ||
            String(a.due || "z").localeCompare(b.due || "z"),
        )
      : rows;
  const [limit, more] = useState(60);
  useEffect(() => {
    more(60);
    document.querySelector(".scroll")?.scrollTo(0, 0);
  }, [params]);
  const picker = (key: string, v: string) =>
    change(key, filters[key] === v ? "" : v);
  const tabs = (
    <nav>
      {links.map((k) => {
        const Icon = pages[k];
        return (
          <button
            key={k}
            className={page === k ? "active" : ""}
            onClick={() => move(k)}
          >
            <Icon />
            {mobile && k === "Atlas" ? "Map" : k}
          </button>
        );
      })}
    </nav>
  );
  const chips = Object.entries(filters).filter(
    ([k]) => !["search", "queue", "mandal", "gp"].includes(k),
  );
  const approved = result?.release?.approval;
  const grouped = new Map<string, Row[]>();
  if (filters.queue === "Weekly")
    for (const r of rows) {
      const k = [r.department, r.assistant || "No assistant assigned"].join(
        " · ",
      );
      if (!grouped.has(k)) grouped.set(k, []);
      grouped.get(k)!.push(r);
    }
  return (
    <div
      className={
        "app " +
        (selected ? "opened " : "") +
        (page === "Atlas" ? "mapping" : "listing")
      }
    >
      <header>
        <Brand />
        {tabs}
        <div className="spacer" />
        <button className="status" onClick={sync} title="Refresh">
          <RefreshCw className={busy ? "spin" : ""} />
          {offline
            ? "Offline"
            : result
              ? "Synced " + clock(result.as_of)
              : "Connecting"}
        </button>
        <div className="avatar">{u.name[0]}</div>
        <div className="account">
          {u.name} · {u.role}
          <small>
            {[u.mandal, u.department].filter(Boolean).join(" • ") ||
              "Alluri Sitharama Raju District"}
          </small>
        </div>
        <button title="Sign out" onClick={leave}>
          <LogOut />
        </button>
      </header>
      {page === "Data" ? (
        <Admin />
      ) : page === "Sync" ? (
        <SyncQueue
          user={u}
          open={(v: string) => {
            move("My sites");
            pick(v);
          }}
        />
      ) : (
        <>
          <div className="bar">
            <div className="search">
              <Search />
              <input
                aria-label="Search"
                placeholder="Search habitation, asset, work or ID"
                value={query}
                onChange={(e) => search(e.target.value)}
              />
              {query && (
                <button title="Clear search" onClick={() => search("")}>
                  <X />
                </button>
              )}
            </div>
            {filter("mandal")}
            {filter("gp")}
            <button
              className={show ? "tinted" : ""}
              onClick={() => expand(!show)}
            >
              <SlidersHorizontal />
              Filters{chips.length ? " (" + chips.length + ")" : ""}
            </button>
            <div className="spacer" />
            {superuser(u) && (
              <button
                className="primary export"
                onClick={() =>
                  download("export?" + params, "ASR-" + u.today + ".csv").catch(
                    message,
                  )
                }
              >
                <Download /> Export
              </button>
            )}
          </div>
          {show && (
            <div className="filters">
              <div className="line">
                <h3>Filter records</h3>
                <button onClick={reset}>Reset</button>
                <button onClick={() => expand(false)}>
                  <X />
                </button>
              </div>
              <div className="fields">
                {[
                  "mandal",
                  "gp",
                  "department",
                  "agency",
                  "category",
                  "grant",
                  "financial_year",
                  "contractor",
                  "officer",
                  "status",
                  "flag",
                ].map(filter)}
                <label>
                  Reporting Monday
                  <input
                    type="date"
                    step="7"
                    min="1970-01-05"
                    value={filters.week_start || u.week}
                    onChange={(e) => {
                      if (
                        !e.target.value ||
                        new Date(e.target.value).getUTCDay() === 1
                      )
                        change("week_start", e.target.value);
                      else message("Select a Monday");
                    }}
                  />
                </label>
              </div>
              <button className="primary" onClick={() => expand(false)}>
                View {fmt(rows.length)} results
              </button>
            </div>
          )}
          {page === "Reviews" ? (
            <div className="totals queues">
              {Object.entries(queues).map(([k, v]) => (
                <button
                  className={filters.queue === k ? "active" : ""}
                  key={k}
                  onClick={() => change("queue", k)}
                >
                  <ClipboardCheck />
                  {v}
                </button>
              ))}
              {filter("flag")}
            </div>
          ) : (
            <div className="totals">
              {Object.keys(types)
                .filter((k) => !["return", "asset"].includes(k) || counts[k])
                .map((k) => {
                  const [label, Icon] = types[k];
                  return (
                    <button
                      className={filters.kind === k ? "active" : ""}
                      key={k}
                      onClick={() => picker("kind", k)}
                    >
                      <Icon />
                      <b>{fmt(counts[k] || 0)}</b>
                      {label}
                    </button>
                  );
                })}
              <button
                className={"amber " + (filters.screen ? "active" : "")}
                onClick={() => picker("screen", "true")}
              >
                <TriangleAlert />
                <b>{fmt(rows.filter((r) => r.screen).length)}</b>Access
                candidates
              </button>
              <div className="spacer" />
              <button
                onClick={() => picker("unmapped", "true")}
                className={filters.unmapped ? "active" : ""}
              >
                <MapPinOff />
                {fmt(result?.unmapped || 0)} unmapped
              </button>
            </div>
          )}
          <div className="body">
            {page === "Atlas" && (
              <AtlasMap
                rows={rows}
                selected={selected}
                pick={pick}
                user={u}
                refresh={refresh}
                area={(s) => change("mandal", s)}
              />
            )}
            {selected ? (
              <Detail
                key={selected}
                id={selected}
                u={u}
                close={() => select("")}
                open={pick}
                sync={sync}
              />
            ) : (
              <section className="list">
                <div className="listhead">
                  <div className="line">
                    <h3>
                      {page === "Atlas" ? "Register · నమోదు" : page}{" "}
                      <span>{fmt(rows.length)}</span>
                    </h3>
                    {Object.keys(filters).length > 0 ? (
                      <button onClick={reset}>Clear all</button>
                    ) : (
                      <button
                        onClick={() => showPropose(true)}
                        title="Propose missing habitation"
                      >
                        <Plus />
                      </button>
                    )}
                  </div>
                  <small className={approved ? "" : "warning"}>
                    {offline
                      ? "Offline • last receipt " + date(result?.as_of)
                      : !approved
                        ? "Release confirmation pending"
                        : result?.release?.version || "Version unknown"}{" "}
                    · {u.mode}
                  </small>
                  {!source.some((r) => r.kind === "work") && !busy && (
                    <small>
                      Awaiting verified data · Departmental work register
                    </small>
                  )}
                  {result?.approved && (
                    <p>Approved cost · {money(result.approved)}</p>
                  )}
                  {page === "Reviews" && (
                    <small>
                      As of {date(result?.as_of)} ·{" "}
                      {result?.as_of && clock(result.as_of)}. Offline drafts
                      excluded.
                    </small>
                  )}
                </div>
                <div className="scroll">
                  {grouped.size > 0 && (
                    <details open>
                      <summary>
                        Weekly receipts by department and assistant
                      </summary>
                      {Array.from(grouped, ([key, group]) => (
                        <button
                          className="record"
                          key={key}
                          onClick={() => {
                            change("department", group[0].department);
                            change("officer", group[0].assistant);
                          }}
                        >
                          <div>
                            {key}
                            <small>
                              {group.filter((r) => r.received).length} received
                              of {group.length} due ·{" "}
                              {
                                group.filter((r) => r.report === "missing")
                                  .length
                              }{" "}
                              missing
                            </small>
                          </div>
                          <ChevronRight />
                        </button>
                      ))}
                    </details>
                  )}
                  {sorted.slice(0, limit).map((r) => {
                    const Icon = types[r.kind]?.[1] || MapPin;
                    return (
                      <button
                        className={"record " + r.kind}
                        key={r.id}
                        onClick={() => pick(r.id)}
                      >
                        <i>
                          <Icon />
                        </i>
                        <div>
                          <strong>{r.name}</strong>
                          <small>
                            {[r.gp, r.mandal].filter(Boolean).join(" · ")}{" "}
                            {r.code ? " · " + r.code : ""}
                          </small>
                          {page === "Reviews" ? (
                            <>
                              <small className="warning">
                                {r.flag.join(" · ")}
                              </small>
                              <small>
                                {r.owner || "No officer assigned"} ·{" "}
                                {r.action || r.flag[0]} ·{" "}
                                {r.due ? date(r.due) : "Due date pending"}
                              </small>
                              {r.last && (
                                <small>
                                  Last accepted week · {date(r.last)}
                                </small>
                              )}
                            </>
                          ) : (
                            <div className="tags">
                              <span>{name(r.kind)}</span>
                              {r.screen && (
                                <span className="warn">Verify access</span>
                              )}
                              {r.unmapped && <span>Unmapped</span>}
                              {r.report && (
                                <span>
                                  {r.report} · {date(r.due)}
                                </span>
                              )}
                            </div>
                          )}
                        </div>
                        <ChevronRight />
                      </button>
                    );
                  })}
                  {limit < rows.length && (
                    <button className="more" onClick={() => more(limit + 80)}>
                      Show more records
                    </button>
                  )}
                  {!rows.length && (
                    <div className="empty">
                      <LocateFixed />
                      {busy
                        ? "Checking the register…"
                        : filters.kind === "work" || u.role === "EA"
                          ? "Awaiting verified data · Work register and assignments from the department."
                          : "No matching records. Check filters or contact the data administrator."}
                      <button onClick={reset}>Reset filters</button>
                    </div>
                  )}
                </div>
              </section>
            )}
          </div>
        </>
      )}
      {propose && <Proposal close={() => showPropose(false)} u={u} />}
    </div>
  );
}
function Root() {
  const [u, set] = useState<Row>(),
    [msg, notify] = useState("");
  useEffect(() => {
    let timer: number;
    const notice = (e: any) => {
      notify(e.detail);
      clearTimeout(timer);
      timer = window.setTimeout(() => notify(""), 6000);
    };
    window.addEventListener("notice", notice);
    window.addEventListener("expired", () => {
      authorize("");
      set(undefined);
    });
    (async () => {
      const session = await load("session");
      if (session) authorize(session.token);
      if (sessionStorage.getItem("session"))
        try {
          set(await api("me"));
        } catch (e) {
          if (
            session &&
            session.expires > new Date().toISOString() &&
            !navigator.onLine
          )
            set(session.user);
        }
    })().catch(message);
  }, []);
  return (
    <>
      {u ? (
        <App
          user={u}
          leave={async () => {
            await api("logout", {}).catch(() => {});
            authorize("");
            await save("session", null);
            set(undefined);
          }}
        />
      ) : (
        <Entry done={set} />
      )}
      {msg && (
        <button className="notice" onClick={() => notify("")}>
          {msg}
          <X />
        </button>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<Root />);
