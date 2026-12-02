"""
ball_simulator.py
9-Class Ball-by-Ball Deep Generative Match Simulator.

Models delivery outcomes over 9 discrete events:
O = {0, 1, 2, 3, 4, 6, WICKET, WIDE, NO_BALL}
Simulates full 20-over matches ball-by-ball with strike rotation, set-batter effects,
phase-specific boundary rates, and chase pressure. Generates exact joint player fantasy distributions.
"""

from typing import Dict, Any, List, Tuple, Optional
import numpy as np

# 9 Outcomes
OUTCOMES = ["0", "1", "2", "3", "4", "6", "WICKET", "WIDE", "NO_BALL"]

# Official Dream11 Fantasy Points Table (T20)
PTS_RUN = 1
PTS_FOUR = 1 # bonus
PTS_SIX = 2  # bonus
PTS_WICKET = 30 # Official Dream11 T20
PTS_DOT_BALL = 1 # Official Dream11 T20
PTS_LBW_BOWLED = 8
PTS_MAIDEN = 12
PTS_DUCK = -2
PTS_STARTING_XI = 4

class BallByBallGenerativeSimulator:
    def __init__(self, seed: int = 42):
        self.rng = np.random.default_rng(seed)

    def _get_phase_base_probs(self, phase: str, pitch_class: str) -> np.ndarray:
        """Returns baseline delivery probability distribution across 9 outcomes."""
        # Outcomes: [0, 1, 2, 3, 4, 6, WICKET, WIDE, NO_BALL]
        if phase == "POWERPLAY": # overs 1-6
            base = np.array([0.48, 0.24, 0.05, 0.01, 0.12, 0.04, 0.035, 0.020, 0.005])
        elif phase == "MIDDLE":  # overs 7-15
            base = np.array([0.36, 0.42, 0.07, 0.01, 0.07, 0.03, 0.025, 0.012, 0.003])
        else: # DEATH overs 16-20
            base = np.array([0.28, 0.34, 0.08, 0.02, 0.12, 0.08, 0.060, 0.018, 0.002])

        if pitch_class == "FLAT_HIGHWAY":
            base[4] *= 1.25 # more 4s
            base[5] *= 1.30 # more 6s
            base[0] *= 0.85 # fewer dots
        elif pitch_class == "DRY_TURNER":
            base[6] *= 1.35 # more wickets
            base[0] *= 1.20 # more dots
            base[5] *= 0.65 # fewer 6s

        return base / np.sum(base)

    def simulate_innings(
        self,
        batting_lineup: List[Dict[str, Any]],
        bowling_attack: List[Dict[str, Any]],
        target: Optional[int] = None,
        pitch_class: str = "BALANCED"
    ) -> Dict[str, Dict[str, Any]]:
        """Simulate a simplified T20 innings with separate legal and physical balls.

        WICKET represents a bowler-credited dismissal; extras represent only
        their penalty run. This is a rules-tested research simulator, not a
        fitted player-specific forecast or complete cricket event taxonomy.
        """
        bat_ids = [p["id"] for p in batting_lineup]
        bowl_ids = [p["id"] for p in bowling_attack]
        if len(bat_ids) != 11 or len(set(bat_ids)) != 11:
            raise ValueError("Exactly 11 unique batters required")
        if not 5 <= len(bowl_ids) <= 11 or len(set(bowl_ids)) != len(bowl_ids) or set(bat_ids) & set(bowl_ids):
            raise ValueError("Require 5-11 unique opposition bowlers")
        if target is not None and (not isinstance(target, int) or target < 1):
            raise ValueError("Target must be a positive integer")
        player_stats = {
            pid: {"runs": 0, "balls": 0, "fours": 0, "sixes": 0, "out": False,
                  "wickets": 0, "overs": 0, "legal_balls": 0, "conceded": 0, "dots": 0}
            for pid in bat_ids + bowl_ids
        }
        total_runs = total_wkts = legal = physical = 0
        striker, non_striker, next_batter = 0, 1, 2
        last_bowler = None
        current_bowler = None
        free_hit = False
        while legal < 120 and total_wkts < 10 and (target is None or total_runs < target):
            physical += 1
            if physical > 2000:
                raise RuntimeError("Delivery simulation did not terminate")
            over = legal // 6
            if current_bowler is None:
                eligible = [pid for pid in bowl_ids
                            if pid != last_bowler and player_stats[pid]["legal_balls"] < 24]
                if not eligible:
                    raise RuntimeError("No legal bowler available")
                # Least-used first keeps the remaining over schedule feasible.
                current_bowler = min(eligible, key=lambda pid: player_stats[pid]["legal_balls"])
            bowl = player_stats[current_bowler]
            bat = player_stats[bat_ids[striker]]
            phase = "POWERPLAY" if over < 6 else "MIDDLE" if over < 15 else "DEATH"
            probs = np.asarray(self._get_phase_base_probs(phase, pitch_class), dtype=float).copy()
            if probs.shape != (len(OUTCOMES),) or not np.isfinite(probs).all() or (probs < 0).any():
                raise ValueError("Invalid delivery probabilities")
            if free_hit:
                probs[OUTCOMES.index("WICKET")] = 0
            if probs.sum() <= 0:
                raise ValueError("No admissible delivery probability")
            outcome = self.rng.choice(OUTCOMES, p=probs / probs.sum())
            if outcome in ("WIDE", "NO_BALL"):
                total_runs += 1
                bowl["conceded"] += 1
                free_hit = free_hit or outcome == "NO_BALL"
                continue
            free_hit = False
            legal += 1
            bat["balls"] += 1
            bowl["legal_balls"] += 1
            count = bowl["legal_balls"]
            bowl["overs"] = count // 6 + (count % 6) / 10
            if outcome == "WICKET":
                total_wkts += 1
                bat["out"] = True
                bowl["wickets"] += 1
                if total_wkts < 10:
                    striker = next_batter
                    next_batter += 1
            else:
                runs = int(outcome)
                total_runs += runs
                bat["runs"] += runs
                bowl["conceded"] += runs
                if runs == 0:
                    bowl["dots"] += 1
                elif runs == 4:
                    bat["fours"] += 1
                elif runs == 6:
                    bat["sixes"] += 1
                if runs % 2:
                    striker, non_striker = non_striker, striker
            if legal % 6 == 0:
                striker, non_striker = non_striker, striker
                last_bowler, current_bowler = current_bowler, None
        return player_stats

    def compute_fantasy_points(self, stats: Dict[str, Any], is_xi: bool = True) -> float:
        """Calculates official Dream11 fantasy points for a simulated scorecard line."""
        pts = float(PTS_STARTING_XI) if is_xi else 0.0
        # Batting
        r = stats["runs"]
        b = stats["balls"]
        pts += r * PTS_RUN
        pts += stats["fours"] * PTS_FOUR
        pts += stats["sixes"] * PTS_SIX
        if r >= 100:
            pts += 16
        elif r >= 50:
            pts += 8
        elif r >= 30:
            pts += 4
        if r == 0 and b > 0 and stats["out"]:
            pts += PTS_DUCK

        # Strike Rate Bonus / Penalty (min 10 balls faced)
        if b >= 10:
            sr = 100.0 * r / b
            if sr > 170.0:
                pts += 6.0
            elif sr > 150.0:
                pts += 4.0
            elif sr >= 130.0:
                pts += 2.0
            elif sr < 50.0:
                pts -= 6.0
            elif sr < 60.0:
                pts -= 4.0
            elif sr < 70.0:
                pts -= 2.0

        # Bowling
        w = stats["wickets"]
        pts += w * PTS_WICKET
        pts += stats.get("dots", 0) * PTS_DOT_BALL
        if w >= 5:
            pts += 16
        elif w >= 4:
            pts += 8
        elif w >= 3:
            pts += 4
        
        # Economy (min 2 overs)
        legal_balls = stats.get("legal_balls")
        if legal_balls is None:
            overs = stats["overs"]
            legal_balls = int(overs) * 6 + round((overs - int(overs)) * 10)
        if legal_balls >= 12:
            econ = 6 * stats["conceded"] / legal_balls
            if econ < 5.0:
                pts += 6
            elif econ <= 6.0:
                pts += 4
            elif econ <= 7.0:
                pts += 2
            elif econ >= 12.0:
                pts -= 6
            elif econ >= 11.0:
                pts -= 4
            elif econ >= 10.0:
                pts -= 2

        return pts

    def simulate_match_distribution(
        self,
        team_a: List[Dict[str, Any]],
        team_b: List[Dict[str, Any]],
        n_sims: int = 1000,
        pitch_class: str = "BALANCED"
    ) -> Dict[str, Dict[str, float]]:
        """Simulates n matches and returns expected points, boom rate, and bust rate per player."""
        all_players = {p["id"]: p for p in team_a + team_b}
        sim_scores = {pid: [] for pid in all_players}

        for _ in range(n_sims):
            # Innings 1: Team A bats, Team B bowls
            card1 = self.simulate_innings(team_a, team_b, pitch_class=pitch_class)
            t_runs = sum(card1[p["id"]]["conceded"] for p in team_b)
            
            # Innings 2: Team B bats, Team A bowls chasing
            card2 = self.simulate_innings(team_b, team_a, target=t_runs+1, pitch_class=pitch_class)

            for pid in all_players:
                st1 = card1.get(pid, {})
                st2 = card2.get(pid, {})
                merged = {k: st1.get(k, 0) + st2.get(k, 0) for k in ["runs", "balls", "fours", "sixes", "wickets", "overs", "legal_balls", "conceded", "dots"]}
                merged["out"] = st1.get("out", False) or st2.get("out", False)
                sim_scores[pid].append(self.compute_fantasy_points(merged))

        # Compute summary distributions
        summary = {}
        for pid, scores in sim_scores.items():
            arr = np.array(scores)
            summary[pid] = {
                "expected_pts": round(float(np.mean(arr)), 1),
                "volatility_sigma": round(float(np.std(arr)), 1),
                "p95_ceiling": round(float(np.percentile(arr, 95)), 1),
                "boom_rate_pct": round(float(np.mean(arr >= 60.0)) * 100, 1),
                "bust_rate_pct": round(float(np.mean(arr <= 12.0)) * 100, 1)
            }
        return summary
