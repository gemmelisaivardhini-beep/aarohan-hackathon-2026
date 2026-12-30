import csv
import io
import json
import os
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal as D
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from shapely.geometry import shape
from sqlalchemy import select, text
from sqlalchemy.orm import defer

from .db import (
    PG,
    Assignment,
    Batch,
    Bill,
    Event,
    Issue,
    Job,
    Link,
    Payment,
    Photo,
    Report,
    Site,
    User,
    asdict,
    audit,
    now,
    stamp,
    today,
    uid,
    week,
)
from .records import Form, Text, ledger, progress
from .security import DB, ME, SUPERVISORS, can_own, require, site_for, valid, visible

router = APIRouter()


def financials(db, ids):
    bills = defaultdict(list)
    payments = defaultdict(list)
    if ids:
        for p in db.scalars(select(Payment).join(Bill).where(Bill.work.in_(ids))):
            payments[p.bill].append(p.info)
        for b in db.scalars(select(Bill).where(Bill.work.in_(ids))):
            bills[b.work].append(ledger(b.info, payments[b.id]))
    return bills


def assignments(db, ids, d=None):
    people = defaultdict(list)
    for a in db.scalars(select(Assignment).where(Assignment.site.in_(ids), valid(d))):
        people[a.site].append(a)
    return people


def latest(reports):
    return max(
        (r for r in reports if r.status == "accepted" and r.kind == "weekly"),
        key=lambda r: r.week,
        default=None,
    )


class Filters(Form):
    search: str = ""
    kind: str = ""
    mandal: str = ""
    gp: str = ""
    department: str = ""
    agency: str = ""
    category: str = ""
    grant: str = ""
    financial_year: str = ""
    contractor: str = ""
    officer: str = ""
    status: str = ""
    week_start: date | None = None
    queue: str = ""
    flag: str = ""
    unmapped: bool = False
    screen: bool = False

    def matches(self, row):
        for k, v in self.export().items():
            if not v or k == "week_start":
                continue
            if k == "search":
                if (
                    v.casefold()
                    not in " ".join(
                        str(row.get(f) or "")
                        for f in ("name", "code", "gp", "mandal", "habitation")
                    ).casefold()
                ):
                    return False
            elif k in ("queue", "officer", "flag"):
                if v not in row[k]:
                    return False
            elif row.get(k) != v:
                return False
        return True


def active(db):
    return db.scalar(select(Batch).where(Batch.active == 1))


def inspection(db, u, f):
    start = f.week_start or week()
    require(start.weekday() == 0, "Select a Monday", 422)
    end = start + timedelta(days=6)
    rows = []
    bywork = defaultdict(list)
    byissue = defaultdict(list)
    links = defaultdict(list)
    sites = list(
        db.execute(
            select(Site, Site.geom.is_(None))
            .options(defer(Site.geom))
            .where(visible(u))
            .order_by((Site.kind == "habitation").desc(), Site.name, Site.id)
        )
    )
    ids = {s.id for s, _ in sites}
    works = {s.id: s for s, _ in sites if s.kind == "work"}
    for link in db.scalars(select(Link).where(Link.work.in_(works))):
        links[link.site].append(works[link.work])
    for r in db.scalars(
        select(Report)
        .where(
            Report.work.in_(works), Report.kind == "weekly", Report.week <= str(start)
        )
        .order_by(Report.version.desc())
    ):
        bywork[r.work].append(r)
    for i in db.scalars(
        select(Issue)
        .where(Issue.site.in_(ids), Issue.status != "closed")
        .order_by(Issue.due)
    ):
        byissue[i.site].append(i)
    issues = {
        p.id: p.name
        for p in db.scalars(
            select(User).where(
                User.id.in_({i.owner for group in byissue.values() for i in group})
            )
        )
    }
    people = assignments(db, ids)
    money = financials(db, list(works))
    comparisons = defaultdict(list)
    for p, j, r in db.execute(
        select(Photo, Job, Report)
        .join(Job, Job.photo == Photo.id)
        .join(Report, Photo.report == Report.id)
        .where(Report.work.in_(works), Report.week == str(start))
        .order_by(Job.created.desc())
    ):
        comparisons[r.id].append((p, j))
    disputed = set(
        db.scalars(
            select(Event.parent).where(
                Event.kind == "AI review",
                Event.body["decision"].as_string().in_(["correct", "reject"]),
            )
        )
    )
    for s, unmapped in sites:
        x = s.info
        staff = people[s.id]
        a = x.get("verified", {})
        flags = {}
        due = None
        action = None
        owner = None

        def add(group, flag):
            flags[flag] = group

        if x.get("review"):
            add("Access", x["review"])
        if s.kind == "habitation":
            if "screen" in x and a.get("access", "unknown") in ["unknown", "suspected"]:
                add("Access", "Verify access")
            if a.get("access") == "unconnected":
                add("Access", "Unconnected")
            if a.get("doli") in ("suspected", "confirmed"):
                add("Access", "Doli " + a["doli"])
            if not links[s.id]:
                add("Access", "No linked work")
            if not any(w.info["road"] for w in links[s.id]):
                add("Access", "No road work")
        if s.kind == "return" and x["state"] in ["missing", "incomplete"]:
            add("Access", x["state"] + " return")
        details = {}
        if s.kind == "work":
            if unmapped:
                add("Access", "Unmapped work")
            accepted = latest(bywork[s.id])
            physical = accepted.body["physical"] if accepted else None
            details = progress(x, physical)
            if details["delayed"]:
                add("Money", "Past original target")
            if details["handover_pending"]:
                add("Money", "Handover pending")
            if x.get("extension"):
                add("Money", "Extension")
            if x["status"] == "stalled":
                add("Money", "Stalled")
            if any(D(b["outstanding"] or 0) > 0 for b in money[s.id]):
                add("Money", "Unpaid bill")
            if any(b["overpayment"] for b in money[s.id]):
                add("Money", "Reconcile payments")
            current = next((r for r in bywork[s.id] if r.week == str(start)), None)
            if current or (
                x["status"] in ("ongoing", "stalled")
                and x.get("start", x["effective"]) <= str(end)
            ):
                due = str(end)
                state = (
                    current.status
                    if current
                    else ("missing" if end < today() else "due")
                )
                details.update(
                    report=state,
                    received=current.received if current else None,
                    last=accepted.week if accepted else None,
                )
                add("Weekly", state)
                if current:
                    if state == "returned":
                        ev = db.scalar(
                            select(Event).filter_by(
                                parent=current.id, kind="engineering review"
                            )
                        )
                        if ev:
                            due = ev.body["deadline"]
                    if state == "submitted" and now() - datetime.fromisoformat(
                        current.received
                    ) > timedelta(days=int(os.getenv("REVIEW_DAYS", "2"))):
                        add("Weekly", "Review overdue")
                    seen = set()
                    for p, j in comparisons[current.id]:
                        if p.id in seen:
                            continue
                        seen.add(p.id)
                        if p.checks["flags"]:
                            add("Weekly", "Check evidence")
                        if j.status != "done":
                            add("Weekly", j.status)
                        if j.id in disputed:
                            add("Weekly", "Disputed")
            action = x.get("blocker")
        for i in reversed(byissue[s.id]):
            if i.kind == "damage":
                add("Access", "Open damage")
            if i.due < str(today()):
                add("Money", "Overdue action")
            owner = issues.get(i.owner)
            due = i.due
            action = i.action
        row = dict(
            id=s.id,
            name=s.name,
            code=s.code,
            kind=s.kind,
            mandal=s.mandal,
            gp=s.gp,
            category=s.category,
            department=s.department,
            assistant=next((p.name for p in staff if p.role == "EA"), None),
            parent_scheme=x.get("parent_scheme"),
            habitation=x.get("observation", {}).get("Habitation"),
            unmapped=unmapped,
            screen="screen" in x,
            status=x.get("status")
            or x.get("state")
            or a.get("access")
            or x.get("observation", {}).get("Condition / status")
            or "unknown",
            flag=list(flags),
            queue=sorted(set(flags.values())),
            officer=[p.name for p in staff if p.role != "Contractor"],
            contractor=next((p.name for p in staff if p.role == "Contractor"), None),
            owner=owner or next((p.name for p in staff if p.role == "EA"), None),
            due=due,
            action=action,
            **{k: x.get(k) for k in ("agency", "grant", "financial_year")},
            **details,
        )
        if f.matches(row):
            rows.append({k: v for k, v in row.items() if v is not None})
    b = active(db)
    costs = [D(r["approved"]) for r in rows if r.get("approved") is not None]
    return dict(
        rows=rows,
        counts=Counter(r["kind"] for r in rows),
        unmapped=sum(r["unmapped"] for r in rows),
        approved=str(sum(costs)) if costs else None,
        week_start=str(start),
        as_of=stamp(),
        filters=f.export(),
        release=dict(id=b.id, imported=b.created, **b.meta) if b else None,
    )


@router.get("/atlas")
def atlas(filters: Annotated[Filters, Query()], db=DB, u=ME):
    return inspection(db, u, filters)


@router.get("/export")
def export(filters: Annotated[Filters, Query()], db=DB, u=ME):
    require(u.role in SUPERVISORS)
    result = inspection(db, u, filters)
    buf = io.StringIO()
    w = csv.writer(buf)
    for k, v in result.items():
        if k != "rows":
            w.writerow([k, json.dumps(v, ensure_ascii=False)])
    fields = sorted(set().union(*(r.keys() for r in result["rows"])))
    w.writerow(fields)

    def safe(x):
        s = str(x or "")
        return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s

    for r in result["rows"]:
        w.writerow(safe(r.get(f)) for f in fields)
    audit(db, u, "export", filters.export())
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv")


@router.get("/geometry")
def geometry(bbox: str = "", db=DB, u=ME):
    q = select(Site.id, Site.kind, Site.geom, Site.mandal).where(
        visible(u), Site.geom.is_not(None)
    )
    box = None
    if bbox:
        from shapely.geometry import box as rectangle

        try:
            w, s, e, n = map(float, bbox.split(","))
            box = rectangle(w, s, e, n)
        except Exception:
            raise HTTPException(422, "Invalid viewport")
        if PG:
            q = q.where(text("shape && ST_MakeEnvelope(:w,:s,:e,:n,4326)")).params(
                w=w, s=s, e=e, n=n
            )
    return dict(
        type="FeatureCollection",
        features=[
            dict(type="Feature", geometry=g, properties=dict(id=id, kind=k, mandal=m))
            for id, k, g, m in db.execute(q)
            if box is None or PG or box.intersects(shape(g))
        ],
    )


def brief(s):
    return dict(
        id=s.id,
        name=s.name,
        code=s.code,
        kind=s.kind,
        award=s.info.get("award"),
        road=s.info.get("road"),
    )


@router.get("/site/{id}")
def detail(id: str, on: date | None = None, db=DB, u=ME):
    s = site_for(db, u, id)
    day = str(on or today())
    people = [
        {
            **asdict(a, ("phone",)),
            "current": a.start <= day and (not a.end or day <= a.end),
            "phone": a.phone
            if a.start <= day and (not a.end or day <= a.end) and u.role != "Data"
            else None,
        }
        for a in db.scalars(
            select(Assignment)
            .where(Assignment.site == id)
            .order_by(Assignment.start.desc())
        )
    ]
    target = (
        select(Link.site).where(Link.work == id)
        if s.kind == "work"
        else select(Link.work).where(Link.site == id)
    )
    related = [
        brief(x)
        for x in db.scalars(select(Site).where(visible(u), Site.id.in_(target)))
    ]
    components = []
    if s.info.get("parent_scheme"):
        components = [
            brief(x)
            for x in db.scalars(
                select(Site).where(
                    visible(u),
                    Site.id != id,
                    Site.info["parent_scheme"].as_string() == s.info["parent_scheme"],
                )
            )
        ]
    reports = list(
        db.scalars(
            select(Report)
            .where(Report.work == id)
            .order_by(Report.week.desc(), Report.version.desc())
        )
    )
    photos = list(
        db.scalars(select(Photo).where(Photo.report.in_([r.id for r in reports])))
    )
    jobs = list(
        db.scalars(
            select(Job)
            .where(Job.photo.in_([p.id for p in photos]))
            .order_by(Job.created.desc())
        )
    )
    events = list(
        db.scalars(
            select(Event)
            .where(Event.site == id, Event.kind != "evidence read")
            .order_by(Event.created.desc())
        )
    )
    problems = list(db.scalars(select(Issue).where(Issue.site == id)))
    staff = {
        x.id: x.name
        for x in db.scalars(
            select(User).where(
                User.id.in_(
                    {e.user for e in events}
                    | {i.owner for i in problems}
                    | {r.user for r in reports}
                )
            )
        )
    }
    accepted = [r for r in reports if r.status == "accepted" and r.kind == "weekly"]
    last = accepted[0] if accepted else None
    delta = None
    if len(accepted) > 1:
        before = accepted[1]
        delta = dict(
            start=before.week,
            end=last.week,
            points=str(D(last.body["physical"]) - D(before.body["physical"])),
        )
    return dict(
        **asdict(s),
        components=components,
        people=people,
        related=related,
        bills=financials(db, [id])[id],
        reports=[asdict(r, ("checksum",)) for r in reports],
        photos=[
            {
                **asdict(p, ("signature", "permit", "meta", "fingerprint")),
                "meta": {k: v for k, v in p.meta.items() if k != "payload"},
            }
            for p in photos
        ],
        jobs=[asdict(j) for j in jobs],
        issues=[asdict(i) for i in problems],
        history=[asdict(e) for e in events],
        staff=staff,
        last=last.id if last else None,
        delta=delta,
        progress=progress(s.info, last.body["physical"] if last else None),
    )


class Task(Form):
    owner: Text
    cause: Text
    action: Text
    due: date
    kind: Literal["action", "damage"]
    affected: str = ""
    passability: str = ""
    damage_date: date | None = None
    notes: str = ""


@router.get("/owners/{site}")
def owners(site: str, db=DB, u=ME):
    require(u.role in SUPERVISORS)
    s = site_for(db, u, site)
    return [
        dict(id=x.id, name=x.name, role=x.role)
        for x in db.scalars(select(User))
        if can_own(x, s)
        and x.role != "Data"
        and (
            x.role != "EA"
            or db.scalar(
                select(Assignment.id).where(
                    Assignment.site == site, Assignment.user == x.id, valid()
                )
            )
        )
    ]


@router.post("/actions/{site}")
def action(site: str, b: Task, id: str | None = None, db=DB, u=ME):
    require(
        b.owner in [o["id"] for o in owners(site, db, u)],
        "Select a responsible officer",
        422,
    )
    require(
        b.due >= today()
        and (
            b.kind != "damage"
            or b.affected
            and b.passability
            and b.damage_date
            and b.damage_date <= today()
        ),
        "Check dates and damage details",
        422,
    )
    i = (
        db.get(Issue, id)
        if id
        else Issue(id=uid(), site=site, author=u.id, kind=b.kind)
    )
    require(i and i.site == site and i.kind == b.kind and i.status != "closed")
    i.info = b.export()
    i.due = str(b.due)
    i.cause = b.cause
    i.action = b.action
    i.owner = b.owner
    i.status = "open"
    db.add(i)
    audit(db, u, "reassigned" if id else "raised", i.info, site, i.id)
    return i.id


class Closure(Form):
    evidence: Text
    inspection: Text
    repair: str = ""
    restored: bool = False


@router.post("/close/{id}")
def close(id: str, b: Closure, db=DB, u=ME):
    i = db.get(Issue, id, with_for_update=True)
    require(
        i
        and i.status != "closed"
        and u.role in SUPERVISORS
        and u.id not in (i.owner, i.author)
    )
    site_for(db, u, i.site)
    require(
        i.kind != "damage" or b.restored and b.repair, "Verify restoration first", 422
    )
    i.status = "closed"
    audit(db, u, "closure verified", b.export(), i.site, id)
    return id
