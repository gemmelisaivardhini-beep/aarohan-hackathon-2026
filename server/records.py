"""Private, transactional departmental return format. Shared by CLI and API."""

import argparse
import getpass
import uuid
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator
from shapely.geometry import shape
from sqlalchemy import or_, select

from .db import (
    Assignment,
    Bill,
    Device,
    Link,
    Payment,
    Session,
    Site,
    Snapshot,
    Stage,
    User,
    audit,
    canonical,
    digest,
    today,
)
from .security import can_own, check, district_data, require, site_for, visible


class Form(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )

    def export(self):
        return self.model_dump(mode="json", exclude_none=True)


Text = Annotated[str, Field(min_length=1, max_length=2000)]
Amount = Annotated[D, Field(ge=0, max_digits=22, decimal_places=6)]
Phone = Annotated[str, Field(pattern=r"^\+?[1-9][0-9]{7,14}$")]


class Source(Form):
    source: Text
    approved_reference: Text
    effective: date


class View(Form):
    component: Text
    viewpoint: Text
    overview: bool
    chainage_m: Amount | None = None
    hint: str = ""


class Work(Source):
    kind: Literal["work"]
    id: Text
    name: Text
    category: Text
    road: bool
    mandal: Text
    gp: str | None = None
    department: Text
    agency: Text
    status: Literal["ongoing", "stalled", "completed", "planned", "cancelled"]
    links: list[str]
    views: list[View]
    geom: dict | None = None
    scheme: str | None = None
    grant: str | None = None
    financial_year: str | None = None
    sanction: str | None = None
    cost: Amount | None = None
    revised_cost: Amount | None = None
    revision_ref: Text | None = None
    tender: str | None = None
    agreement: str | None = None
    agreement_value: Amount | None = None
    departmental: bool = False
    award: date | None = None
    start: date | None = None
    target: date | None = None
    extension: date | None = None
    extension_ref: Text | None = None
    forecast: date | None = None
    completion: date | None = None
    expected_handover: date | None = None
    handover: date | None = None
    recipient: Text | None = None
    proof: Text | None = None
    operational: str | None = None
    blocker: str | None = None
    capacity: str | None = None
    length: str | None = None
    released: Amount | None = None
    expenditure: Amount | None = None
    financial_basis: bool = False
    milestones: list[dict[str, str]] = []

    @model_validator(mode="after")
    def validate_work(self):
        if self.status in ("ongoing", "stalled") and not any(
            v.overview for v in self.views
        ):
            raise ValueError("Set required overview")
        if len({(v.component, v.viewpoint) for v in self.views}) != len(self.views):
            raise ValueError("Duplicate viewpoint")
        if self.revised_cost is not None and not self.revision_ref:
            raise ValueError("Revision reference required")
        if self.extension and not self.extension_ref:
            raise ValueError("Extension reference required")
        if self.handover and not (self.proof and self.recipient):
            raise ValueError("Transfer proof required")
        return self


class Asset(Source):
    kind: Literal["asset", "habitation"]
    id: Text
    name: Text
    mandal: Text
    gp: Text
    department: str | None = None
    category: Text
    parent_scheme: str | None = None
    capacity: str | None = None
    length: str | None = None
    chainage: str | None = None
    operational: str | None = None
    geom: dict | None = None


class Access(Source):
    kind: Literal["access"]
    site: Text
    village: str | None = None
    households: int | None = Field(None, ge=0)
    access: Literal["unknown", "suspected", "unconnected", "connected"]
    doli: Literal["unknown", "suspected", "confirmed", "ruled out"]
    motorable_point: str | None = None
    gap_km: Amount | None = None


class Staff(Source):
    kind: Literal["assignment"]
    site: Text
    login: Text | None = None
    name: Text
    role: Literal["EA", "AE", "AEE", "DEE", "EE", "EE Tribal Welfare", "Contractor"]
    end: date | None = None
    phone: Phone | None = None


class Claim(Source):
    kind: Literal["bill"]
    work: Text
    id: Text
    claim: Amount
    status: Literal["claimed", "certified", "returned"]
    certified: date | None = None
    net: Amount | None = None
    desk: Text
    delay: str | None = None


class Allocation(Source):
    kind: Literal["payment"]
    bill: Text
    id: Text
    amount: Amount
    posted: bool


class Return(Source):
    kind: Literal["return"]
    department: Text
    mandal: Text
    state: Literal["missing", "nil", "received", "incomplete"]


class Crosswalk(Source):
    kind: Literal["crosswalk"]
    site: Text
    placemark: Text


class Approval(Source):
    kind: Literal["device"]
    id: Text
    approved: bool


Record = Annotated[
    Work | Access | Asset | Staff | Claim | Allocation | Return | Crosswalk | Approval,
    Field(discriminator="kind"),
]


def ingest(db, u, obj):
    district_data(u)
    info = obj.export()
    sid = None
    if isinstance(obj, (Work, Asset)):
        if obj.geom:
            g = shape(obj.geom)
            require(
                g.is_valid
                and not g.is_empty
                and g.geom_type in ("Point", "LineString", "Polygon", "MultiLineString")
                and g.bounds[0] >= -180
                and g.bounds[2] <= 180
                and g.bounds[1] >= -90
                and g.bounds[3] <= 90,
                "Invalid geometry",
                422,
            )
        sid = obj.kind + ":" + str(uuid.uuid5(uuid.NAMESPACE_URL, obj.id))
        s = db.get(Site, sid)
        if not s:
            if obj.kind == "habitation":
                require(
                    not db.scalar(
                        select(Site.id).where(
                            visible(u),
                            Site.mandal == obj.mandal,
                            Site.gp == obj.gp,
                            Site.name.ilike(obj.name),
                        )
                    ),
                    "Check duplicate",
                    409,
                )
            s = Site(id=sid, kind=obj.kind, code=obj.id)
            db.add(s)
        elif s.info.get("effective", "") > str(obj.effective):
            raise ValueError("Older revision")
        for f in ("name", "category", "department", "gp", "mandal", "geom"):
            setattr(s, f, getattr(obj, f))
        s.info = {k: v for k, v in info.items() if k not in ("geom", "links")}
        db.flush()
        if isinstance(obj, Work):
            db.query(Link).filter_by(work=sid).delete()
            for id in set(obj.links):
                target = site_for(db, u, id)
                require(target.kind != "work", "Link to an asset or habitation", 422)
                db.add(Link(work=sid, site=id))
    elif isinstance(obj, Staff):
        sid = site_for(db, u, obj.site).id
        person = (
            db.scalar(select(User).where(User.login == obj.login))
            if obj.login
            else None
        )
        require(
            (
                person
                and person.name == obj.name
                and obj.role == person.role
                and can_own(person, db.get(Site, sid))
            )
            or (not obj.login and obj.role == "Contractor"),
            "Check assignment scope and name",
            422,
        )
        require(not obj.end or obj.end >= obj.effective, "Invalid range", 422)
        for prior in db.scalars(
            select(Assignment).where(
                Assignment.site == sid,
                Assignment.role == obj.role,
                Assignment.start <= str(obj.end or date.max),
                or_(Assignment.end.is_(None), Assignment.end >= str(obj.effective)),
            )
        ):
            require(prior.start < str(obj.effective), "Overlapping assignment", 409)
            prior.end = str(obj.effective - timedelta(days=1))
        db.add(
            Assignment(
                site=sid,
                user=person.id if person else None,
                name=obj.name,
                role=obj.role,
                phone=obj.phone,
                start=str(obj.effective),
                end=info.get("end"),
                source=obj.source,
            )
        )
        info.pop("phone", None)
    elif isinstance(obj, Access):
        s = site_for(db, u, obj.site)
        sid = s.id
        require(
            s.kind == "habitation"
            and s.info.get("verified", {}).get("effective", "") <= str(obj.effective),
            "Check habitation and date",
            422,
        )
        s.info = {**s.info, "verified": info}
    elif isinstance(obj, Claim):
        sid = site_for(db, u, obj.work).id
        require(
            db.get(Site, sid).kind == "work"
            and (obj.status != "certified" or (obj.certified and obj.net is not None)),
            "Invalid bill",
            422,
        )
        old = db.get(Bill, obj.id)
        require(
            not old or (old.work == sid and old.info["effective"] <= info["effective"]),
            "Conflicting bill",
            409,
        )
        db.merge(Bill(id=obj.id, work=sid, info=info))
    elif isinstance(obj, Allocation):
        bill = db.get(Bill, obj.bill)
        require(bill, "Unknown bill", 422)
        sid = bill.work
        old = db.get(Payment, obj.id)
        require(
            not old
            or (old.bill == obj.bill and old.info["effective"] <= info["effective"]),
            "Conflicting payment",
            409,
        )
        db.merge(Payment(id=obj.id, bill=obj.bill, info=info))
    elif isinstance(obj, Approval):
        d = db.get(Device, obj.id)
        require(d and d.user != u.id)
        d.approved = int(obj.approved)
    elif isinstance(obj, Crosswalk):
        s = site_for(db, u, obj.site)
        sid = s.id
        row = db.scalar(
            select(Stage).where(
                Stage.batch == s.batch,
                Stage.sheet == "KML",
                Stage.raw["id"].as_string() == obj.placemark,
            )
        )
        require(
            row
            and not row.entity
            and row.raw["geom"]
            and row.raw["geom"]["type"]
            == ("LineString" if s.kind == "road" else "Point"),
            "Check geometry and prior links",
            409,
        )
        s.geom = row.raw["geom"]
        row.entity = sid.split(":")[-1]
        row.match = {"status": "confirmed"}
        s.info = {
            **s.info,
            "review": None,
            "placemark": obj.placemark,
            "folders": row.raw["folders"],
        }
        snap = db.scalar(select(Snapshot).filter_by(batch=s.batch, entity=sid))
        if snap:
            snap.record = {**snap.record, "geom": s.geom, "info": s.info}
    elif isinstance(obj, Return):
        sid = "return:" + digest(canonical([obj.mandal, obj.department]))
        db.merge(
            Site(
                id=sid,
                kind="return",
                name=obj.department,
                category="Coverage",
                department=obj.department,
                mandal=obj.mandal,
                info=info,
            )
        )
    audit(db, u, "register " + obj.kind, info, sid)
    db.flush()
    return sid


def ledger(b, payments):
    posted = sum((D(p["amount"]) for p in payments if p["posted"]), D(0))
    due = D(b["net"]) - posted if b["status"] == "certified" else None
    basis = "certified" if due is not None else "effective"
    return dict(
        **b,
        payments=payments,
        posted=str(posted),
        outstanding=str(due) if due is not None else None,
        overpayment=due is not None and due < 0,
        age_days=(today() - date.fromisoformat(b[basis])).days,
        age_basis=basis,
    )


def progress(info, physical):
    cost = info.get("revised_cost", info.get("cost"))
    spent = info.get("expenditure")
    ratio = None
    if (
        info.get("financial_basis")
        and spent is not None
        and cost is not None
        and D(cost) > 0
    ):
        ratio = str(D(spent) * 100 / D(cost))
    done = physical is not None and D(physical) == 100
    return dict(
        approved=cost,
        financial=ratio,
        physical=physical,
        handover_pending=done and not info.get("handover"),
        delayed=not done
        and not info.get("completion")
        and bool(info.get("target") and info["target"] < str(today())),
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("file", type=Path)
    a.add_argument("login")
    a.add_argument("--apply", action="store_true")
    args = a.parse_args()
    with Session() as db:
        user = db.scalar(select(User).filter_by(login=args.login, active=1))
        if not user or not check(getpass.getpass(), user.password):
            raise ValueError("Login denied")
        for i, line in enumerate(args.file.read_text("utf8").splitlines(), 1):
            try:
                ingest(db, user, TypeAdapter(Record).validate_json(line))
            except Exception as e:
                raise ValueError(
                    f"Row {i}: {type(e).__name__}, import rolled back"
                ) from None
        if args.apply:
            db.commit()
        print(i, "rows", "committed" if args.apply else "validated")
