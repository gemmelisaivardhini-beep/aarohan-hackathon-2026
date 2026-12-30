import base64
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select

from server import evidence
from server.db import (
    IST,
    Assignment,
    Device,
    Job,
    Permit,
    Photo,
    Report,
    Session,
    Site,
    Token,
    User,
    canonical,
    digest,
    migrate,
    now,
    stamp,
    today,
    uid,
    week,
)
from server.evidence import Capture, Proof, fingerprint, gps, signature
from server.main import app
from server.records import Work, ingest, ledger, progress
from server.security import account, reviewer
from server.vision import Finding, enqueue, infer, same_front


def test_bill():
    b = dict(
        status="certified", net="100.70", effective=str(today()), certified=str(today())
    )
    payments = [dict(posted=True, amount="25.30"), dict(posted=False, amount="40")]
    assert ledger(b, payments)["outstanding"] == "75.40"
    assert ledger(b, [dict(posted=True, amount="101")])["overpayment"]
    assert (
        ledger(dict(status="claimed", effective=str(today())), [])["outstanding"]
        is None
    )


def test_ratio_and_target():
    x = dict(
        cost="1",
        financial_basis=True,
        target=str(today() - timedelta(days=2)),
        extension=str(today() + timedelta(days=2)),
    )
    assert progress(x, None)["financial"] is None
    x["expenditure"] = "0"
    assert progress(x, "5")["financial"] == "0" and progress(x, 5)["delayed"]
    x["revised_cost"] = "0"
    assert (
        progress(x, "100")["financial"] is None
        and progress(x, "100")["handover_pending"]
    )
    x.update(handover=str(today()))
    assert not progress(x, "100")["handover_pending"]


def test_ist():
    stamp = datetime.fromisoformat("2027-01-03T18:30:00+00:00")
    assert week(stamp.astimezone(IST).date()) == date(2027, 1, 4)
    assert week((stamp - timedelta(seconds=1)).astimezone(IST).date()) == date(
        2026, 12, 28
    )


def test_missing_gps_gallery_and_model():
    with pytest.raises(ValueError):
        Capture.model_validate({})
    with pytest.raises(HTTPException):
        fingerprint(b"not a JPEG")
    with pytest.raises(ConnectionError):
        infer(None, None)
    with pytest.raises(ValueError):
        Finding.model_validate_json("{}")
    for p in ("work", "viewpoint", "component", "chainage_m"):
        assert not same_front({p: uid()}, {})
    with pytest.raises(HTTPException):
        reviewer(NS(role="AE", id="x"), NS(user="x"))


def test_signature():
    sk = ec.generate_private_key(ec.SECP256R1())
    pk = base64.b64encode(
        sk.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    ).decode()
    payload = uid()
    proof = Proof(
        payload=payload + "x",
        signature=base64.b64encode(
            sk.sign(payload.encode(), ec.ECDSA(hashes.SHA256()))
        ).decode(),
    )
    with pytest.raises(HTTPException):
        signature(pk, proof)
    assert gps(NS(accuracy=100), NS(geom=None), {})["flags"] == [
        "Weak GPS",
        "Missing geometry",
    ]


def test_api_denial():
    migrate()
    with TestClient(app) as c:
        for path in ("atlas", "site/x", "photos/x", "export", "geometry", "imports"):
            assert c.get("/api/" + path).status_code == 401
        assert c.post("/api/reports", json={}).status_code in (401, 422)


def test_protocol_only(monkeypatch):
    # Disposable transaction identifiers and opaque bytes. No test camera image or model output.
    migrate()
    store = {}
    monkeypatch.setattr(evidence, "put", store.__setitem__)
    monkeypatch.setattr(evidence, "read", store.__getitem__)
    sk = ec.generate_private_key(ec.SECP256R1())
    pk = base64.b64encode(
        sk.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    ).decode()
    with Session.begin() as db:
        area = uid()

        def principal(role, scope=area):
            x = User(
                id=uid(),
                login=uid(),
                name=role,
                password="disabled",
                role=role,
                mandal=scope,
            )
            db.add(x)
            db.flush()
            key = uid()
            db.add(
                Token(
                    id=digest(key.encode()),
                    user=x.id,
                    expires=(now() + timedelta(days=1)).isoformat(),
                )
            )
            return x.id, {"Authorization": "Bearer " + key}

        user, h = principal("EA")
        _, h2 = principal("AE")
        _, other = principal("AE", uid())
        work = uid()
        view = dict(viewpoint=uid(), component=uid(), overview=True)
        db.add(
            Site(
                id=work,
                kind="work",
                name=work,
                mandal=area,
                info=dict(status="ongoing", views=[view], effective=str(today())),
            )
        )
        db.flush()
        db.add(
            Assignment(
                site=work,
                user=user,
                name="EA",
                role="EA",
                source=uid(),
                start=str(today()),
            )
        )
        dev = Device(user=user, key=pk, approved=1)
        db.add(dev)
        db.flush()
    with TestClient(app) as c:

        def post(path, b, h=h):
            return c.post("/api/" + path, json=b, headers=h)

        pid = post("permits/" + work + "/" + dev.id, {}).json()["ids"][0]
        raw = os.urandom(64)
        rid = uid()

        def piece(n, b):
            return c.put(
                f"/api/parts/{pid}/{n}",
                content=b,
                headers={**h, "Content-Type": "application/octet-stream"},
            )

        assert piece(1, raw[32:]).status_code == 200
        assert piece(1, raw[32:]).status_code == 200
        assert piece(1, raw[:32]).status_code == 409
        ms = int(now().timestamp() * 1000) + 1
        # Unit-test position is read from an actual workbook point.
        import openpyxl

        path = (
            Path(os.environ.get("INPUT_DIR", Path.home() / "Downloads"))
            / "ASR_Mandal_GP_Habitation_Assets_Roads.xlsx"
        )
        if not path.exists():
            pytest.skip("Workbook required for geometry control")
        w = openpyxl.load_workbook(path, read_only=True)
        lat, lon = list(next(w.worksheets[0].iter_rows(min_row=4, values_only=True)))[
            -2:
        ]
        w.close()
        m = dict(
            user=user,
            work=work,
            report=rid,
            permit=pid,
            viewpoint=view["viewpoint"],
            component=view["component"],
            id=uid(),
            captured=ms,
            fix=ms,
            accuracy=1,
            lat=lat,
            lon=lon,
            sha=digest(raw),
        )
        b = dict(
            id=rid,
            work=work,
            kind="weekly",
            measurements=[dict(item="test", unit="test", weekly=0, cumulative=0)],
            physical=0,
            stage="test",
            work_done="test",
            stoppage="test",
            next_action="test",
        )

        def send():
            payload = canonical(m)
            b["photos"] = [
                dict(
                    payload=payload.decode(),
                    signature=base64.b64encode(
                        sk.sign(payload, ec.ECDSA(hashes.SHA256()))
                    ).decode(),
                )
            ]
            return post("reports", b)

        assert send().status_code == 409
        assert piece(0, raw[:32]).status_code == 200
        assert send().status_code == 422  # opaque bytes are rejected as evidence
        monkeypatch.setattr(
            evidence, "fingerprint", lambda b: "0x0"
        )  # isolate transaction semantics only
        r = send()
        assert r.status_code == 200, r.text
        assert r.json() == post("reports", b).json()
        assert piece(0, raw[:32]).status_code == 409
        assert c.get("/api/photos/" + m["id"], headers=other).status_code == 404
        assert c.get("/api/site/" + work, headers=other).status_code == 404
        assert c.get("/api/export", headers=h).status_code == 403
        assert (
            c.get("/api/site/" + work, headers=h2).json()["jobs"][0]["status"]
            == "Baseline"
        )
        assert (
            c.get("/api/atlas", headers=h2).json()["rows"][0]["report"] == "submitted"
        )
        decision = dict(decision="returned", reason="test")
        assert post("review/" + rid, decision, h2).status_code == 422
        decision["deadline"] = str(today())
        assert post("review/" + rid, decision).status_code == 403
        assert post("review/" + rid, decision, h2).status_code == 200
        assert post("review/" + rid, decision, h2).status_code == 409
        assert c.get("/api/atlas", headers=h2).json()["rows"][0]["report"] == "returned"
        pid = post("permits/" + work + "/" + dev.id, {}).json()["ids"][0]
        ms = int(now().timestamp() * 1000) + 1
        b.update(prior=rid, id=uid())
        raw = os.urandom(64)
        m.update(
            id=uid(), permit=pid, report=b["id"], captured=ms, fix=ms, sha=digest(raw)
        )
        assert piece(0, raw).status_code == 200
        assert send().status_code == 200
        assert (
            post(
                "review/" + b["id"], dict(decision="accepted", reason="test"), h2
            ).status_code
            == 200
        )
        detail = c.get("/api/site/" + work, headers=h).json()
        assert detail["last"] == b["id"] and len(detail["reports"]) == 2
        assert detail["reports"][0]["prior"] == rid
        assert detail["progress"]["physical"] == "0"
        assert c.get("/api/photos/" + m["id"], headers=h2).content == raw


def test_shared_and_actions():
    from server.atlas import Closure, Filters, Task, action, close, detail, inspection

    migrate()
    with Session.begin() as db:
        mandal = uid()

        def actor(role):
            p = account(uid(), role, role, uid(), mandal)
            db.add(p)
            db.flush()
            return p

        admin = account(uid(), "Data", "Data", uid())
        db.add(admin)
        db.flush()
        district = actor("District")
        manager = actor("EE")
        responsible = actor("DEE")
        hs = [
            Site(id=uid(), kind="habitation", name=uid(), mandal=mandal)
            for i in range(2)
        ]
        db.add_all(hs)
        db.flush()
        common = dict(effective=today(), source=uid(), approved_reference=uid())
        data = Work(
            kind="work",
            id=uid(),
            name=uid(),
            category=uid(),
            mandal=mandal,
            road=True,
            agency=uid(),
            department=uid(),
            status="planned",
            cost="1.75",
            views=[],
            links=[x.id for x in hs],
            **common,
        )
        sid = ingest(db, admin, data)
        report = inspection(db, district, Filters(mandal=mandal))
        assert report["approved"] == "1.75" and report["counts"]["work"] == 1
        assert len(detail(sid, None, db, district)["related"]) == 2
        assert not any(h.info.get("verified") for h in hs)
        issue = action(
            hs[0].id,
            Task(
                kind="damage",
                cause=uid(),
                due=today(),
                action=uid(),
                owner=responsible.id,
                affected=uid(),
                passability=uid(),
                damage_date=today(),
            ),
            None,
            db,
            district,
        )
        db.flush()
        with pytest.raises(HTTPException):
            close(issue, Closure(evidence=uid(), inspection=uid()), db, manager)
        assert (
            close(
                issue,
                Closure(evidence=uid(), inspection=uid(), repair=uid(), restored=True),
                db,
                manager,
            )
            == issue
        )


def test_pair_selection():
    migrate()
    with Session.begin() as db:
        owner = account(uid(), "Data", "Data", uid())
        site = Site(kind="work", name=uid())
        db.add_all([owner, site])
        db.flush()
        a = Assignment(
            site=site.id,
            user=owner.id,
            role="EA",
            source=uid(),
            name=uid(),
            start=str(today()),
        )
        d = Device(key=uid(), user=owner.id)
        db.add_all([a, d])
        db.flush()

        def point(n, status, view):
            r = Report(
                work=site.id,
                user=owner.id,
                week=str(week() - timedelta(weeks=n)),
                kind="weekly",
                version=1,
                status=status,
                checksum=uid(),
            )
            permit = Permit(device=d.id, assignment=a.id, end=stamp(), used=uid())
            db.add_all([r, permit])
            db.flush()
            p = Photo(
                report=r.id,
                permit=permit.id,
                sha=uid(),
                signature=uid(),
                fingerprint="0x0",
                meta=dict(
                    work=site.id,
                    component="x",
                    viewpoint=view,
                    captured=int((now() - timedelta(weeks=n)).timestamp() * 1000),
                ),
            )
            db.add(p)
            db.flush()
            return p, r

        point(3, "accepted", "different")
        latest, report = point(0, "submitted", "a")
        earlier, prior = point(1, "submitted", "a")
        enqueue(db, latest, report)
        db.flush()
        assert db.scalar(select(Job).filter_by(photo=latest.id)).status == "Baseline"
        old, _ = point(2, "accepted", "a")
        enqueue(db, latest, report)
        db.flush()
        j = db.scalar(select(Job).filter_by(photo=latest.id, earlier=old.id))
        assert j.result["missing_previous_week"] and j.result["elapsed_days"] == 14
        prior.status = "accepted"
        db.flush()
        enqueue(db, latest, report)
        enqueue(db, latest, report)
        db.flush()
        assert db.query(Job).filter_by(photo=latest.id, earlier=earlier.id).count() == 1
