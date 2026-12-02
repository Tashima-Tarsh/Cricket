import json
from datetime import date
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from gl_engine.intelligence.api import router
from gl_engine.intelligence.pipeline import Fixture, analyze_fixture, model_status
from gl_engine.intelligence.delivery import OUTCOMES, train, save_json


def fixture():
    ids=[f"{i:08x}" for i in range(22)]
    return {"match_id":"unit-fixture","match_date":"2024-04-01","gender":"male",
            "format":"T20","source":"unit-test record","xi_confirmed":True,
            "batting_first_confirmed":True,
            "team_a":[{"id":i,"name":f"P {i}"} for i in ids[:11]],
            "team_b":[{"id":i,"name":f"P {i}"} for i in ids[11:]],
            "bowling_attack_a":ids[:5],"bowling_attack_b":ids[11:16]}


def archive(tmp_path):
    ids=[p["id"] for p in fixture()["team_a"]+fixture()["team_b"]]
    source=tmp_path/"archive";source.mkdir()
    people={i:i for i in ids}
    for j,d in enumerate(("2024-01-01","2024-02-01","2024-03-01")):
        overs=[]
        for o in (0,6,15):
            deliveries=[]
            for i,bat in enumerate(ids):
                for outcome in OUTCOMES:
                    row={"batter":bat,"bowler":ids[(i+11)%22],"runs":{"batter":0,"extras":0,"total":0}}
                    if outcome in ("WIDE","NO_BALL"):
                        row["runs"].update(extras=1,total=1)
                        row["extras"]={"wides" if outcome=="WIDE" else "noballs":1}
                    elif outcome=="WICKET":
                        row["wickets"]=[{"kind":"bowled","player_out":bat}]
                    else: row["runs"].update(batter=int(outcome),total=int(outcome))
                    deliveries.append(row)
            overs.append({"over":o,"deliveries":deliveries})
        doc={"info":{"match_type":"T20","gender":"male","overs":20,"balls_per_over":6,"dates":[d],
                     "registry":{"people":people}},"innings":[{"overs":overs}]}
        (source/f"{j}.json").write_text(json.dumps(doc))
    return source


def test_direct_training_to_match_report(tmp_path):
    result=train(archive(tmp_path),gender="male")
    save_json(tmp_path/"male.json",result)
    f=Fixture.model_validate(fixture())
    report=analyze_fixture(f,directory=tmp_path,n_sims=3)
    assert len(report["players"])==22
    assert len(report["covariance"])==22
    assert report["predictive_validation"] is False
    assert report["model"]["archive_sha256"]==result["archive_sha256"]
    assert (tmp_path/"reports"/"unit-fixture.json").exists()
    f.match_date=date(2024,3,1)
    with pytest.raises(ValueError,match="historical evaluation date"):
        analyze_fixture(f,directory=tmp_path,n_sims=2)


def test_fixture_fails_closed(tmp_path):
    assert model_status(tmp_path)["male"]["available"] is False
    f=fixture()
    f["xi_confirmed"]=False
    with pytest.raises(ValueError): Fixture.model_validate(f)
    f=fixture();f["bowling_attack_a"][0]=f["team_b"][0]["id"]
    with pytest.raises(ValueError): Fixture.model_validate(f)
    f=Fixture.model_validate(fixture())
    with pytest.raises(FileNotFoundError): analyze_fixture(f,directory=tmp_path,n_sims=2)


def test_authenticated_api_and_absent_report(tmp_path,monkeypatch):
    monkeypatch.setenv("CRICKET_INTELLIGENCE_DIR",str(tmp_path))
    monkeypatch.setenv("CRICKET_ADMIN_TOKEN","unit-secret")
    app=FastAPI();app.include_router(router);client=TestClient(app)
    assert client.get("/api/intelligence/status").json()["models"]["male"]["available"] is False
    assert client.get("/api/intelligence/report/unit-fixture").status_code==404
    assert client.post("/api/intelligence/analyze",json=fixture()).status_code==401
    assert client.post("/api/intelligence/analyze",json=fixture(),headers={"Authorization":"Bearer unit-secret"}).status_code==409
