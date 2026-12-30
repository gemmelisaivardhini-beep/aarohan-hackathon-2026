import os
from pathlib import Path

import pytest

from server.atlas import Filters, inspection
from server.db import Batch, Session, Site, migrate, uid
from server.importer import compatible, load, profile
from server.security import account


def paths():
    base = Path(os.environ.get("INPUT_DIR", Path.home() / "Downloads"))
    return (
        base / "ASR_Mandal_GP_Habitation_Assets_Roads.xlsx",
        base / "ITDA Paderu Atlas.kml",
    )


def test_controls():
    files = paths()
    if not all(p.exists() for p in files):
        pytest.skip("Original snapshot unavailable")
    sites, stage, a = profile(*files)
    assert a["mandals"] == 11 and a["mandalGP"] == 244
    assert a["counts"] == dict(
        road=2435, building=5594, habitation=3905, buildingSheets=28, roadSheets=7
    )
    assert a["geometry"] == dict(Point=9683, LineString=2442, Polygon=1, missing=1)
    assert a["unformed"] == 222 and a["blankRoadIDs"] == 33 and a["screenLinked"] == 457
    assert sorted(a["screen"].values()) == [89, 103, 265]
    assert not a["rowErrors"] and not a["controlErrors"]
    road, school = [
        next(x for x in sites if x["info"]["sheet"] == sheet and x["info"]["row"] == 4)
        for sheet in ["BT_Roads", "Schools"]
    ]
    assert road["code"] == "401007EGA" and len(road["geom"]["coordinates"]) == 48
    k = {r["raw"]["id"]: r["raw"] for r in stage if r["sheet"] == "KML"}
    assert all(compatible(s, k[s["info"]["placemark"]]) for s in [road, school])
    assert school["code"] == "401SC065-F" and school["info"]["rawName"].startswith(" ")
    assert school["info"]["rawName"].strip() == school["code"]
    assert len({x["id"] for x in sites}) == len(sites)
    assert len({x["code"] for x in sites if x["kind"] == "road"}) < 2435
    assert all(x["kind"] != "work" for x in sites)


def test_reimport():
    files = paths()
    if not all(p.exists() for p in files):
        pytest.skip("Original snapshot unavailable")
    migrate()
    with Session.begin() as db:
        u = account(uid(), "Data", "Data", uid())
        db.add(u)
    ids = [load(*files, {}, True, u.login)["id"] for i in range(2)]
    assert ids[0] == ids[1]
    with Session.begin() as db:
        b = db.get(Batch, ids[0])
        assert b.active
        assert db.query(Site).filter_by(batch=b.id).count() == 11934
        assert len(inspection(db, u, Filters(screen=True))["rows"]) == 457
        assert db.query(Site).filter_by(batch=b.id, kind="work").count() == 0
