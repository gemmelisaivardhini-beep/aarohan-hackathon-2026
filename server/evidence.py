import base64
import io
import math
import os
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Annotated, Literal
from uuid import UUID

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Body, HTTPException, Response
from PIL import Image, ImageOps
from pydantic import Field
from shapely.geometry import Point, shape
from shapely.ops import transform
from sqlalchemy import or_, select

from .db import (
    HOME,
    IST,
    MODE,
    Assignment,
    Device,
    Job,
    Part,
    Permit,
    Photo,
    Report,
    audit,
    canonical,
    digest,
    now,
    today,
    uid,
    week,
)
from .records import Amount, Form, Text
from .security import DB, ME, require, reviewer, site_for, valid

router = APIRouter()
PART = 384 * 1024


@lru_cache
def bucket():
    import boto3

    return boto3.client(
        "s3",
        endpoint_url=os.environ["S3_ENDPOINT"],
        region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
    )


def put(key, b):
    if os.getenv("S3_ENDPOINT"):
        bucket().put_object(
            Bucket=os.environ["S3_BUCKET"], Key=MODE + "/" + key, Body=b
        )
    else:
        p = HOME / key
        p.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
        tmp = p.with_suffix("." + uid())
        tmp.write_bytes(b)
        tmp.replace(p)


def read(key):
    if os.getenv("S3_ENDPOINT"):
        return (
            bucket()
            .get_object(Bucket=os.environ["S3_BUCKET"], Key=MODE + "/" + key)["Body"]
            .read()
        )
    return (HOME / key).read_bytes()


def public(key):
    k = serialization.load_der_public_key(base64.b64decode(key, validate=True))
    if not isinstance(k, ec.EllipticCurvePublicKey) or k.curve.name != "secp256r1":
        raise ValueError()
    return k


@router.post("/devices")
def enroll(key: str = Body(embed=True), db=DB, u=ME):
    require(u.role == "EA")
    try:
        public(key)
    except Exception:
        raise HTTPException(422, "Invalid device key")
    d = db.scalar(select(Device).filter_by(key=key))
    if not d:
        d = Device(user=u.id, key=key)
        db.add(d)
        db.flush()
        audit(db, u, "device requested", {"id": d.id})
    require(d.user == u.id)
    return dict(device=d.id, approved=bool(d.approved))


def assignment(db, u, work):
    require(u.role == "EA")
    s = site_for(db, u, work)
    a = db.scalar(
        select(Assignment).where(
            Assignment.user == u.id,
            Assignment.site == s.id,
            Assignment.role == "EA",
            valid(),
        )
    )
    require(a and s.kind == "work" and s.info["status"] in ("ongoing", "stalled"))
    return a


@router.post("/permits/{work}/{device}")
def permits(work: str, device: str, db=DB, u=ME):
    a = assignment(db, u, work)
    d = db.get(Device, device)
    require(d and d.user == u.id and d.approved, "Device approval pending")
    end = (now() + timedelta(days=14)).isoformat()
    batch = [Permit(id=uid(), assignment=a.id, device=d.id, end=end) for _ in range(12)]
    db.add_all(batch)
    audit(db, u, "offline permits", {"device": device, "expires": end}, work)
    return dict(ids=[p.id for p in batch], end=end)


def scope(db, u, pid):
    p = db.scalar(select(Permit).filter_by(id=pid).with_for_update())
    require(p and not p.used, "Permit unavailable", 409)
    d = db.get(Device, p.device)
    a = db.get(Assignment, p.assignment)
    require(
        d.approved
        and d.user == u.id
        and a.user == u.id
        and assignment(db, u, a.site).id == a.id
    )
    return p, d, a


@router.put("/parts/{pid}/{number}")
def upload(
    pid: UUID,
    number: int,
    chunk: bytes = Body(media_type="application/octet-stream"),
    db=DB,
    u=ME,
):
    require(0 <= number < 48 and 0 < len(chunk) <= PART, "Invalid part", 422)
    p, _, _ = scope(db, u, str(pid))
    sha = digest(chunk)
    old = db.scalar(select(Part).filter_by(permit=p.id, number=number))
    if old:
        require(old.sha == sha, "Part changed", 409)
    else:
        put("parts/" + p.id + "/" + sha, chunk)
        db.add(Part(permit=p.id, number=number, sha=sha))
    return sha


class Capture(Form):
    id: UUID
    user: Text
    work: Text
    report: UUID
    permit: UUID
    viewpoint: Text
    component: Text
    captured: int
    fix: int
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    accuracy: float = Field(gt=0)
    sha: Annotated[str, Field(pattern="^[a-f0-9]{64}$")]
    heading: float | None = None


class Proof(Form):
    payload: Annotated[str, Field(min_length=1, max_length=8192)]
    signature: Text


class Quantity(Form):
    item: Text
    unit: Text
    weekly: Amount
    cumulative: Amount
    planned: Amount | None = None


class Submission(Form):
    id: UUID
    work: Text
    prior: str | None = None
    kind: Literal["weekly", "daily"]
    stage: Text
    measurements: list[Quantity] = Field(min_length=1)
    physical: Amount = Field(le=100)
    expenditure: Amount | None = None
    work_done: Text
    stoppage: str = ""
    bottleneck: str = ""
    next_action: Text
    photos: list[Proof] = Field(min_length=1, max_length=24)


def gps(m, s, view):
    result = {"flags": []}
    if m.accuracy > float(os.getenv("GPS_ACCURACY", "30")):
        result["flags"].append("Weak GPS")
    if not s.geom:
        result["flags"].append("Missing geometry")
        return result

    def offset(x, y, z=None):
        return (
            (x - m.lon) * 111195 * math.cos(math.radians(m.lat)),
            (y - m.lat) * 111195,
        )

    g = transform(offset, shape(s.geom))
    result["distance_m"] = round(g.distance(Point(0, 0)), 2)
    if result["distance_m"] > float(os.getenv("GPS_RADIUS", "75")):
        result["flags"].append("Outside site")
    if "chainage_m" in view:
        if g.geom_type == "LineString" and float(view["chainage_m"]) <= g.length:
            result["chainage_distance_m"] = round(
                g.interpolate(float(view["chainage_m"])).distance(Point(0, 0)), 2
            )
            if result["chainage_distance_m"] > float(
                os.getenv("CHAINAGE_RADIUS", "40")
            ):
                result["flags"].append("Check chainage")
        else:
            result["flags"].append("Check chainage geometry")
    return result


def signature(key, proof):
    try:
        public(key).verify(
            base64.b64decode(proof.signature, validate=True),
            proof.payload.encode(),
            ec.ECDSA(hashes.SHA256()),
        )
        return Capture.model_validate_json(proof.payload)
    except Exception:
        raise HTTPException(422, "Invalid capture signature or GPS metadata")


def fingerprint(raw):
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if (
                im.format != "JPEG"
                or im.width * im.height > 32000000
                or min(im.size) < 320
            ):
                raise ValueError()
            grey = ImageOps.exif_transpose(im).convert("L").resize((9, 8))
            return hex(
                sum(
                    (grey.getpixel((x, y)) > grey.getpixel((x + 1, y))) << (8 * y + x)
                    for y in range(8)
                    for x in range(8)
                )
            )
    except Exception:
        raise HTTPException(422, "Invalid camera JPEG")


def verify(db, u, s, b, proof):
    try:
        pid = str(Capture.model_validate_json(proof.payload).permit)
    except Exception:
        raise HTTPException(422, "Missing signed location")
    p, d, a = scope(db, u, pid)
    m = signature(d.key, proof)
    require(m.work == a.site == s.id and m.user == u.id and m.report == b.id)
    require(
        abs(m.fix - m.captured) <= int(os.getenv("FIX_MS", "30000")),
        "Retry with fresh GPS",
        422,
    )
    require(0 < m.captured < 32503680000000, "Invalid timestamp", 422)
    dt = datetime.fromtimestamp(m.captured / 1000, timezone.utc)
    require(
        p.start <= dt.isoformat() <= p.end
        and dt <= now() + timedelta(minutes=2)
        and now() - dt <= timedelta(days=21),
        "Capture outside authorised time",
        422,
    )
    v = next(
        (
            v
            for v in s.info["views"]
            if (v["component"], v["viewpoint"]) == (m.component, m.viewpoint)
        ),
        None,
    )
    require(v, "Unknown viewpoint", 422)
    parts = list(db.scalars(select(Part).filter_by(permit=pid).order_by(Part.number)))
    require(
        parts and [x.number for x in parts] == list(range(len(parts))),
        "Incomplete transfer",
        409,
    )
    raw = b"".join(read("parts/" + pid + "/" + x.sha) for x in parts)
    require(digest(raw) == m.sha, "Altered or incomplete capture", 422)
    require(
        not db.scalar(
            select(Photo.id).where(or_(Photo.sha == m.sha, Photo.id == str(m.id)))
        ),
        "Duplicate capture",
        409,
    )
    fp = fingerprint(raw)
    checks = gps(m, s, v)
    if any(
        (int(fp, 16) ^ int(x, 16)).bit_count() < 5
        for x in db.scalars(select(Photo.fingerprint))
    ):
        checks["flags"].append("Possible near duplicate")
    put("original/" + m.sha, raw)
    p.used = str(m.id)
    return Photo(
        id=p.used,
        report=str(b.id),
        permit=p.id,
        sha=m.sha,
        signature=proof.signature,
        meta={
            **m.export(),
            "payload": proof.payload,
            "overview": v["overview"],
            "chainage_m": v.get("chainage_m"),
        },
        checks=checks,
        fingerprint=fp,
    ), dt.astimezone(IST).date()


def receipt(r):
    return dict(id=r.id, week=r.week, version=r.version, received=r.received)


@router.post("/reports")
def submit(b: Submission, db=DB, u=ME):
    require(u.role == "EA")
    s = site_for(db, u, b.work, True)
    checksum = digest(canonical(b.export()))
    existing = db.get(Report, str(b.id))
    if existing:
        require(
            existing.user == u.id and existing.checksum == checksum,
            "Changed submission",
            409,
        )
        return receipt(existing)
    if s.info["status"] == "stalled" or all(q.weekly == 0 for q in b.measurements):
        require(b.stoppage.strip(), "Explain stoppage or unchanged quantities", 422)
    photos = []
    days = []
    for proof in b.photos:
        photo, day = verify(db, u, s, b, proof)
        photos.append(photo)
        days.append(day)
    require(any(p.meta["overview"] for p in photos), "Fresh overview required", 422)
    start = week(days[0])
    require(
        all(
            week(day) == start and (b.kind != "daily" or day == days[0]) for day in days
        ),
        "Split reporting periods",
        422,
    )
    last = db.scalar(
        select(Report)
        .filter_by(work=s.id, week=str(start), kind=b.kind)
        .order_by(Report.version.desc())
    )
    if b.kind == "weekly":
        if last and last.status == "returned":
            require(last.user == u.id or assignment(db, u, s.id).user == u.id)
        require(
            (not last and not b.prior)
            or (last and last.status == "returned" and last.id == b.prior),
            "Check prior revision",
            409,
        )
    elif b.prior:
        raise HTTPException(422, "Daily log cannot revise weekly submission")
    body = b.export()
    del body["photos"]
    r = Report(
        id=str(b.id),
        work=s.id,
        user=u.id,
        week=str(start),
        kind=b.kind,
        version=1 + (last.version if last else 0),
        prior=b.prior,
        body=body,
        status="submitted",
        checksum=checksum,
    )
    db.add(r)
    db.flush()
    db.add_all(photos)
    db.flush()
    from .vision import enqueue

    if r.kind == "weekly":
        for p in photos:
            enqueue(db, p, r)
    audit(db, u, "submitted", receipt(r), s.id, r.id)
    return receipt(r)


@router.get("/photos/{id}")
def original(id: str, preview: bool = False, db=DB, u=ME):
    p = db.get(Photo, id)
    require(p, "Unavailable", 404)
    r = db.get(Report, p.report)
    site_for(db, u, r.work)
    raw = read("original/" + p.sha)
    require(digest(raw) == p.sha, "Check original integrity", 503)
    if preview:
        from PIL import ImageDraw

        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
        im.thumbnail((1000, 1000))
        ImageDraw.Draw(im).text(
            (8, 8),
            r.week + " | " + p.meta["viewpoint"],
            fill="white",
            stroke_width=2,
            stroke_fill="black",
        )
        buf = io.BytesIO()
        im.save(buf, "JPEG")
        raw = buf.getvalue()
    audit(db, u, "evidence read", {"id": id}, r.work)
    return Response(
        raw, media_type="image/jpeg", headers={"Cache-Control": "private,no-store"}
    )


class Decision(Form):
    decision: Literal["accepted", "returned", "confirm", "correct", "reject"]
    reason: Text
    deadline: date | None = None
    correction: Text | None = None


@router.post("/review/{id}")
def review(id: str, b: Decision, db=DB, u=ME):
    job = None
    if b.decision in ["confirm", "correct", "reject"]:
        job = db.get(Job, id)
        require(job and job.status == "done", "No completed comparison", 409)
        require(b.decision != "correct" or b.correction, "Correction required", 422)
        rid = db.get(Photo, job.photo).report
    else:
        rid = id
    r = db.scalar(select(Report).filter_by(id=rid).with_for_update())
    require(r, "Report unavailable", 404)
    reviewer(u, r)
    site_for(db, u, r.work, True)
    if not job:
        require(r.status == "submitted" and r.kind == "weekly", "Already decided", 409)
        if b.decision == "returned":
            require(
                b.deadline and b.deadline >= today(), "Set correction deadline", 422
            )
        r.status = b.decision
        if r.status == "accepted":
            from .vision import enqueue

            db.flush()
            for p, later in db.execute(
                select(Photo, Report)
                .join(Report)
                .where(
                    Report.work == r.work, Report.kind == "weekly", Report.week > r.week
                )
            ):
                enqueue(db, p, later)
    audit(db, u, "AI review" if job else "engineering review", b.export(), r.work, id)
    return b.export()
