import argparse
import getpass
import hashlib
import hmac
import secrets

from fastapi import Depends, Header, HTTPException
from sqlalchemy import and_, or_, select

from .db import (
    Assignment,
    Batch,
    Session,
    Site,
    Token,
    User,
    digest,
    migrate,
    stamp,
    today,
)

ROLES = ["District", "EA", "AE", "AEE", "DEE", "EE", "EE Tribal Welfare", "Data"]
SUPERVISORS = ["District", "DEE", "EE", "EE Tribal Welfare"]


def require(ok, reason="Access denied", status=403):
    if not ok:
        raise HTTPException(status, reason)


def password(p, salt=None):
    salt = salt or secrets.token_hex(16)
    return (
        salt
        + ":"
        + hashlib.scrypt(
            p.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=2, maxmem=67108864
        ).hex()
    )


def check(p, hashed):
    return hmac.compare_digest(password(p, hashed.split(":")[0]), hashed)


def transaction():
    with Session.begin() as db:
        yield db


DB = Depends(transaction)


def identity(authorization: str = Header(""), db=DB):
    t = db.get(Token, digest(authorization.removeprefix("Bearer ").encode()))
    require(t and t.expires > stamp(), "Sign in again", 401)
    u = db.get(User, t.user)
    require(u.active, "Account disabled", 401)
    return u


ME = Depends(identity)


def valid(day=None):
    d = str(day or today())
    return and_(
        Assignment.start <= d, or_(Assignment.end.is_(None), Assignment.end >= d)
    )


def visible(u):
    rules = [
        or_(
            Site.batch.is_(None),
            Site.batch.in_(select(Batch.id).where(Batch.active == 1)),
        )
    ]
    if u.mandal:
        rules.append(Site.mandal == u.mandal)
    if u.department:
        rules.append(or_(Site.department == u.department, Site.kind == "habitation"))
    if u.role == "EA":
        rules.append(
            Site.id.in_(
                select(Assignment.site).where(
                    Assignment.user == u.id, Assignment.role == "EA", valid()
                )
            )
        )
    return and_(*rules)


def site_for(db, u, id, lock=False):
    q = select(Site).where(visible(u), Site.id == id)
    s = db.scalar(q.with_for_update() if lock else q)
    require(s, "Record unavailable", 404)
    return s


def reviewer(u, report):
    require(u.role in ["AE", "AEE"] and u.id != report.user)


def can_own(u, s):
    return (
        u.active
        and (not u.mandal or u.mandal == s.mandal)
        and (not u.department or s.kind == "habitation" or s.department == u.department)
    )


def district_data(u):
    require(u.role == "Data" and not u.department and not u.mandal)


def account(login, name, role, p, mandal=None, department=None):
    if len(p) < 14 or not name.strip() or not login.strip() or role not in ROLES:
        raise ValueError("Named account and 14+ character password required")
    if role not in ("District", "Data") and not (mandal or department):
        raise ValueError("Jurisdiction required")
    return User(
        login=login.strip(),
        name=name.strip(),
        role=role,
        password=password(p),
        mandal=mandal,
        department=department,
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("login")
    a.add_argument("name")
    a.add_argument("role", choices=ROLES)
    a.add_argument("--mandal")
    a.add_argument("--department")
    args = a.parse_args()
    migrate()
    with Session.begin() as db:
        db.add(account(p=getpass.getpass("Set private password: "), **vars(args)))
