"""Schema v1. Each deployment has its own database, private bucket and identities."""

import hashlib
import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import (
    JSON,
    ForeignKey,
    UniqueConstraint,
    create_engine,
    event,
    text,
)
from sqlalchemy import Column as C
from sqlalchemy import Integer as I
from sqlalchemy import String as S
from sqlalchemy.orm import declarative_base, sessionmaker

IST = ZoneInfo("Asia/Kolkata")


def now():
    return datetime.now(timezone.utc)


def stamp():
    return now().isoformat()


def today():
    return now().astimezone(IST).date()


def week(d=None):
    d = d or today()
    return d - timedelta(days=d.weekday())


def uid():
    return str(uuid.uuid4())


def digest(b):
    return hashlib.sha256(b).hexdigest()


def canonical(obj):
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()


HOME = Path(os.getenv("ATLAS_HOME", Path.home() / ".asr-atlas"))
MODE = os.getenv("ATLAS_MODE", "evaluation")
if MODE not in ["evaluation", "official", "test"]:
    raise RuntimeError("Invalid environment")
HOME = HOME / MODE
HOME.mkdir(exist_ok=True, parents=True, mode=0o700)
URL = os.getenv("DATABASE_URL", f"sqlite:///{(HOME / 'atlas.sqlite').as_posix()}")
if URL == "sqlite://" and MODE == "test":
    from sqlalchemy.pool import StaticPool

    engine = create_engine(
        URL, connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
else:
    engine = create_engine(URL, pool_pre_ping=True)
PG = engine.dialect.name == "postgresql"
if MODE == "official" and not (
    PG and os.getenv("S3_ENDPOINT") and os.getenv("S3_BUCKET")
):
    raise RuntimeError("Official records require PostGIS and private object storage")
if not PG:

    @event.listens_for(engine, "connect")
    def setup(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=15000")
        conn.execute("PRAGMA journal_mode=WAL")


Session = sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()


def pk():
    return C(S, primary_key=True, default=uid)


def ref(table, optional=False):
    return C(S, ForeignKey(table + ".id"), index=True, nullable=optional)


def val():
    return C(S, nullable=False)


def data():
    return C(JSON, nullable=False, default=dict)


def timestamp():
    return C(S, default=stamp, nullable=False)


class Batch(Base):
    __tablename__ = "batch"
    id = pk()
    created = timestamp()
    meta = data()
    summary = data()
    active = C(I, default=0)


class Stage(Base):
    __tablename__ = "stage"
    id = pk()
    batch = ref("batch")
    sheet = val()
    row = C(I)
    raw = data()
    error = C(S)
    entity = C(S, index=True)
    match = data()


class Snapshot(Base):
    __tablename__ = "inventory_snapshot"
    id = pk()
    batch = ref("batch")
    entity = val()
    record = data()
    __table_args__ = (UniqueConstraint("batch", "entity"),)


class Site(Base):
    __tablename__ = "site"
    id = pk()
    batch = ref("batch", True)
    kind = C(S, index=True, nullable=False)
    name = val()
    code = C(S, index=True)
    mandal = C(S, index=True)
    gp = C(S, index=True)
    department = C(S, index=True)
    category = C(S, index=True)
    geom = C(JSON(none_as_null=True))
    info = data()


class Link(Base):
    __tablename__ = "link"
    id = pk()
    work = ref("site")
    site = ref("site")
    __table_args__ = (UniqueConstraint("work", "site"),)


class User(Base):
    __tablename__ = "account"
    id = pk()
    login = C(S, unique=True)
    name = val()
    role = val()
    password = val()
    mandal = C(S)
    department = C(S)
    active = C(I, default=1)


class Token(Base):
    __tablename__ = "token"
    id = pk()
    user = ref("account")
    expires = val()


class Assignment(Base):
    __tablename__ = "assignment"
    id = pk()
    site = ref("site")
    user = ref("account", True)
    name = val()
    role = val()
    start = val()
    end = C(S)
    phone = C(S)
    source = val()


class Event(Base):
    __tablename__ = "event"
    id = pk()
    site = ref("site", True)
    user = ref("account")
    created = timestamp()
    kind = C(S, index=True)
    body = data()
    parent = C(S, index=True)


class Bill(Base):
    __tablename__ = "bill"
    id = pk()
    work = ref("site")
    info = data()


class Payment(Base):
    __tablename__ = "payment"
    id = pk()
    bill = ref("bill")
    info = data()


class Issue(Base):
    __tablename__ = "issue"
    id = pk()
    site = ref("site")
    owner = ref("account")
    author = ref("account")
    kind = val()
    cause = val()
    action = val()
    due = val()
    status = val()
    info = data()
    created = timestamp()


class Device(Base):
    __tablename__ = "device"
    id = pk()
    user = ref("account")
    key = C(S, unique=True)
    approved = C(I, default=0)


class Permit(Base):
    __tablename__ = "permit"
    id = pk()
    assignment = ref("assignment")
    device = ref("device")
    start = timestamp()
    end = val()
    used = C(S, unique=True)


class Part(Base):
    __tablename__ = "part"
    id = pk()
    permit = ref("permit")
    number = C(I)
    sha = val()
    created = timestamp()
    __table_args__ = (UniqueConstraint("permit", "number"),)


class Report(Base):
    __tablename__ = "report"
    id = pk()
    work = ref("site")
    user = ref("account")
    week = val()
    kind = val()
    version = C(I)
    prior = ref("report", True)
    status = val()
    received = timestamp()
    body = data()
    checksum = val()
    __table_args__ = (UniqueConstraint("work", "week", "kind", "version"),)


class Photo(Base):
    __tablename__ = "photo"
    id = pk()
    report = ref("report")
    permit = ref("permit")
    sha = C(S, unique=True)
    signature = val()
    meta = data()
    checks = data()
    fingerprint = val()


class Job(Base):
    __tablename__ = "comparison"
    id = pk()
    photo = ref("photo")
    earlier = ref("photo", True)
    version = val()
    pair = C(S, unique=True)
    status = val()
    attempts = C(I, default=0)
    next = timestamp()
    result = data()
    created = timestamp()


class Control(Base):
    __tablename__ = "control"
    id = pk()
    info = data()


def audit(db, u, kind, body, site=None, parent=None):
    db.add(Event(user=u.id, kind=kind, body=body, site=site, parent=parent))


def asdict(o, exclude=()):
    return {
        k.name: getattr(o, k.name) for k in o.__table__.columns if k.name not in exclude
    }


def migrate():
    with engine.begin() as c:
        if PG:
            c.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        Base.metadata.create_all(c)
        if PG:
            c.exec_driver_sql(Path(__file__).with_name("001_spatial.sql").read_text())
    with Session.begin() as db:
        obj = db.get(Control, "schema")
        if not obj:
            db.add(Control(id="schema", info={"mode": MODE, "version": 1}))
        elif obj.info != {"mode": MODE, "version": 1}:
            raise RuntimeError("Wrong environment or schema")


if __name__ == "__main__":
    migrate()
