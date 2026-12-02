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
