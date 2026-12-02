"""Trusted local research pipeline; explicit inputs, no network or match data discovery."""
import numpy as np
from .models import m01, m03, m04
from ..ball_simulator import BallByBallGenerativeSimulator

def research_match(team_a, team_b, *, delivery_model, bowling_attack_a,
                   bowling_attack_b, n_sims=100, seed=42, pitch_class="BALANCED"):
    if not callable(delivery_model):
        raise ValueError("A caller-supplied conditional delivery model is required")
    if n_sims < 2:
        raise ValueError("At least two scenarios required for covariance")
    result = BallByBallGenerativeSimulator(seed=seed, delivery_model=delivery_model).simulate_match_samples(
        team_a, team_b, n_sims=n_sims, pitch_class=pitch_class,
        bowling_attack_a=bowling_attack_a, bowling_attack_b=bowling_attack_b)
    samples = result["samples"]
    result["covariance"] = m03(samples)
    result["players"] = {
        pid: {**m01(x, np.ones(n_sims)),
              "quantiles": m04(x, [.1, .5, .9], 0)["quantiles"]}
        for pid,x in zip(result["player_ids"], samples.T)}
    return result


# Shared direct execution path for CLI and authenticated API.
import os
import re
from datetime import date
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .delivery import load_model, save_json

REPORT_VERSION = "strike-match-report-v1"
MODEL_FIELDS = ("version", "status", "gender", "as_of", "train_end", "calibration_end",
                "archive_sha256", "counts", "match_counts", "excluded_deliveries", "excluded_boundary_matches",
                "temperature", "metrics", "scope")


class Identity(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)


class Fixture(BaseModel):
    """Explicit caller-supplied fixture. team_a is the batting-first XI."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    match_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")
    match_date: date
    gender: Literal["male", "female"]
    format: Literal["T20", "IT20"]
    source: str = Field(min_length=1, max_length=1000)
    xi_confirmed: Literal[True]
    batting_first_confirmed: Literal[True]
    team_a: list[Identity] = Field(min_length=11, max_length=11)
    team_b: list[Identity] = Field(min_length=11, max_length=11)
    bowling_attack_a: list[str] = Field(min_length=5, max_length=11)
    bowling_attack_b: list[str] = Field(min_length=5, max_length=11)

    @model_validator(mode="after")
    def check_xi(self):
        a, b = {p.id for p in self.team_a}, {p.id for p in self.team_b}
        if len(a | b) != 22:
            raise ValueError("Two disjoint, unique playing XIs required")
        for attack, ids in ((self.bowling_attack_a, a), (self.bowling_attack_b, b)):
            if len(set(attack)) != len(attack) or not set(attack) <= ids:
                raise ValueError("Bowling attack must contain unique members of its XI")
        return self


def storage(directory=None):
    return Path(directory if directory is not None else os.getenv("CRICKET_INTELLIGENCE_DIR", "var/intelligence"))


def model_metadata(model):
    return {k: model.artifact[k] for k in MODEL_FIELDS}


def model_status(directory=None):
    result = {}
    for gender in ("male", "female"):
        try:
            model = load_model(storage(directory) / f"{gender}.json")
            if model.artifact["gender"] != gender:
                raise ValueError("Model gender mismatch")
            result[gender] = {"available": True, **model_metadata(model)}
        except FileNotFoundError:
            result[gender] = {"available": False, "status": "MODEL_NOT_TRAINED_OR_INSTALLED"}
        except (ValueError, KeyError, OSError):
            result[gender] = {"available": False, "status": "INVALID_MODEL_ARTIFACT"}
    return result


def report_path(match_id, directory=None):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", match_id):
        raise ValueError("Invalid match ID")
    return storage(directory) / "reports" / f"{match_id}.json"


def analyze_fixture(fixture: Fixture, *, directory=None, n_sims=100, seed=42):
    if not isinstance(n_sims, int) or not 2 <= n_sims <= 1000:
        raise ValueError("Scenario count must be 2-1000")
    if not isinstance(seed, int) or not 0 <= seed < 2**32:
        raise ValueError("Seed must be a nonnegative 32-bit integer")
    model = load_model(storage(directory) / f"{fixture.gender}.json")
    if model.artifact["gender"] != fixture.gender:
        raise ValueError("Model gender mismatch")
    if fixture.match_date <= date.fromisoformat(model.artifact["as_of"]):
        raise ValueError("Fixture date must follow the last historical evaluation date")
    a, b = [p.model_dump() for p in fixture.team_a], [p.model_dump() for p in fixture.team_b]
    by_id = {p["id"]:p for p in a+b}
    model.require_coverage(list(by_id), fixture.bowling_attack_a + fixture.bowling_attack_b)
    result = research_match(a,b,delivery_model=model,
                            bowling_attack_a=[by_id[p] for p in fixture.bowling_attack_a],
                            bowling_attack_b=[by_id[p] for p in fixture.bowling_attack_b],
                            n_sims=n_sims,seed=seed)
    players=[]
    for side, xi in (("A",a),("B",b)):
        for p in xi:
            stats=result["players"][p["id"]]
            players.append({"id":p["id"],"name":p["name"],"side":side,
                            "mean":stats["mean"],"variance":stats["variance"],
                            "quantiles":stats["quantiles"].tolist()})
    report={"schema_version":REPORT_VERSION,"status":result["status"],
            "match_id":fixture.match_id,"match_date":fixture.match_date.isoformat(),
            "gender":fixture.gender,"format":fixture.format,"source":fixture.source,
            "xi_evidence":"CALLER_SUPPLIED_NOT_INDEPENDENTLY_VERIFIED",
            "n_sims":n_sims,"seed":seed,"rule_version":result["rule_version"],
            "coverage":result["coverage"],"model":model_metadata(model),"players":players,
            "player_ids":result["player_ids"],"covariance":result["covariance"].tolist(),
            "covariance_method":"0.1_diagonal_shrinkage",
            "predictive_validation":False,
            "notes":"Historical delivery evaluation is not full match or fantasy-score calibration."}
    save_json(report_path(fixture.match_id,directory),report)
    return report
