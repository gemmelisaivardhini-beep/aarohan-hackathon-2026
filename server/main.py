import json
import os
import secrets
import time
from collections import defaultdict, deque
from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ConfigDict
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from . import evidence
from .atlas import active, router
from .db import (
    MODE,
    Batch,
    Control,
    Device,
    Event,
    Site,
    Stage,
    Token,
    User,
    asdict,
    audit,
    digest,
    now,
    today,
    week,
)
from .records import Form, Record, Text, ingest
from .security import DB, ME, check, district_data, require

app = FastAPI(title="ASR Atlas", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://localhost"],
    allow_headers=["Authorization", "Content-Type"],
    allow_methods=["GET", "POST", "PUT"],
)
app.include_router(evidence.router, prefix="/api")
app.include_router(router, prefix="/api")
attempts = defaultdict(deque)


@app.middleware("http")
async def limit(req: Request, call_next):
    if int(req.headers.get("content-length", "0")) > 550000:
        return Response(status_code=413)
    if req.url.path == "/api/login":
        q = attempts[req.client.host]
        t = time.monotonic()
        while q and q[0] < t - 60:
            q.popleft()
        if len(q) >= 20:
            return JSONResponse({"detail": "Retry in one minute"}, 429)
        q.append(t)
    resp = await call_next(req)
    resp.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
        }
    )
    return resp


@app.exception_handler(RequestValidationError)
async def invalid(_, exc):
    return JSONResponse(
        {
            "detail": ", ".join(
                ".".join(str(s) for s in err["loc"]) + " " + err["msg"]
                for err in exc.errors()[:3]
            )
        },
        422,
    )


@app.exception_handler(IntegrityError)
async def conflict(_r, _e):
    return JSONResponse({"detail": "Conflicting revision or duplicate identifier"}, 409)


@app.get("/health")
def health(db=DB):
    db.execute(text("SELECT 1"))
    h = db.get(Control, "worker")
    return {"database": "ok", "worker": h.info["at"] if h else None}


class Login(Form):
    model_config = ConfigDict(str_strip_whitespace=False)
    login: Text
    password: str


def profile(u):
    return dict(
        **asdict(u, ("password", "active")),
        mode=MODE,
        week=str(week()),
        today=str(today()),
        basemap=os.getenv("PRIVATE_TILES", ""),
        attribution=os.getenv("TILE_CREDIT", ""),
    )


@app.post("/api/login")
def login(b: Login, db=DB):
    u = db.scalar(select(User).where(User.login == b.login, User.active == 1))
    require(u and check(b.password, u.password), "Check name and password", 401)
    token = secrets.token_urlsafe(36)
    expires = (now() + timedelta(hours=12)).isoformat()
    db.add(Token(id=digest(token.encode()), user=u.id, expires=expires))
    audit(db, u, "signed in", {})
    return dict(token=token, expires=expires, user=profile(u))


@app.get("/api/me")
def me(u=ME):
    return profile(u)


@app.post("/api/logout")
def logout(authorization: str = Header(""), db=DB, u=ME):
    db.delete(db.get(Token, digest(authorization.removeprefix("Bearer ").encode())))
    return True


@app.get("/api/imports")
def imports(db=DB, u=ME):
    district_data(u)
    b = active(db)
    return dict(
        batches=[asdict(x) for x in db.scalars(select(Batch))],
        devices=[
            dict(id=x.id, owner=db.get(User, x.user).name, approved=x.approved)
            for x in db.scalars(select(Device))
        ],
        proposals=[
            asdict(x) for x in db.scalars(select(Event).filter_by(kind="proposal"))
        ],
        review=[
            dict(
                row=x.row,
                placemark=x.raw.get("id"),
                name=x.raw.get("name"),
                path=x.raw.get("folders"),
                description=x.raw.get("description"),
            )
            for x in db.scalars(
                select(Stage).where(
                    Stage.batch == b.id, Stage.sheet == "KML", Stage.entity.is_(None)
                )
            )
        ]
        if b
        else [],
    )


@app.post("/api/records")
def record(b: Record, db=DB, u=ME):
    try:
        return {"site": ingest(db, u, b)}
    except ValueError:
        raise HTTPException(422, "Check revision and geometry")


class Proposal(Form):
    name: Text
    mandal: Text
    gp: Text
    reason: Text


@app.post("/api/propose")
def propose(b: Proposal, db=DB, u=ME):
    require(not u.mandal or b.mandal == u.mandal)
    from .importer import norm

    names = db.scalars(
        select(Site.name).where(
            Site.kind == "habitation", Site.mandal == b.mandal, Site.gp == b.gp
        )
    )
    require(
        not any(norm(n) == norm(b.name) for n in names),
        "Possible duplicate in register",
        409,
    )
    audit(db, u, "proposal", b.export())
    return "Pending coordinator approval"


if Path("dist").is_dir():
    app.mount("/", StaticFiles(directory="dist", html=True))
if __name__ == "__main__":
    Path("tmp").mkdir(exist_ok=True)
    Path("tmp/openapi.json").write_text(json.dumps(app.openapi()), encoding="utf8")
