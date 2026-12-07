"""The generalized delay formulation of the paper (§IV-C, Eqs. (1)-(6)).

Two implementations of the same mathematics live here:

- the *literal* scalar functions (``j_star``, ``g``, ``S_r_scalar``, ``S_eff_scalar``,
  ``delta_cd_scalar``, ``DM_c_scalar``), written line for line from the paper's equations;
- the *vectorized* ``RestrictionSchedule.S_r`` / ``S_eff`` and ``delta_cd``. Notebook 04 calls
  ``RestrictionSchedule.S_eff`` on all of its county-days (about 11 million) and writes Eqs. (5)
  and (6) out inline from that result (cells 5, 6b, 6h and 6j); ``delta_cd`` is the same Eq. (5)
  as a function, for use outside the notebooks.

Notebook 04 cell 5b checks, county by county, that the scalar functions give the same DM_c as
cell 5.

Units throughout: temperatures in °F, speeds in mph, route-miles in miles, delay in minutes.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

KINDS = ("cap", "red")


def j_star(T, t_list):
    """Eq. (2): index of the highest tier whose threshold the day's maximum meets.

    Args:
        T: daily maximum temperature T_c,d, °F (scalar).
        t_list: tier thresholds t_1 < ... < t_m, °F.

    Returns:
        j* = max{ j : T >= t_j } (1-indexed), or 0 if T < t_1 (no order in force).
        "Meets" is ``>=``: a day exactly at a threshold is in force.
    """
    if T < t_list[0]:
        return 0
    return max(j for j in range(1, len(t_list) + 1) if T >= t_list[j - 1])


def g(k, v, S_o):
    """Eq. (3): the prescribed speed of one tier before the floor.

    Args:
        k: schedule kind, ``"cap"`` (v is a speed limit) or ``"red"`` (v is a reduction).
        v: the tier's response value v_j, mph.
        S_o: county base speed, mph.

    Returns:
        v if k is "cap", S_o - v if k is "red" (mph). May be <= 0 for a reduction; Eq. (4)
        applies the floor.
    """
    return v if k == "cap" else S_o - v


@dataclass(frozen=True)
class RestrictionSchedule:
    """One slow-order rule R = ((t_1, v_1), ..., (t_m, v_m), k), Eq. (1), with its floor F.

    Attributes:
        name: label for printouts.
        k: schedule kind, "cap" or "red"; held at schedule level (no published rule mixes them).
        tiers: ((t_1, v_1), ...) with t in °F strictly ascending and v > 0 in mph.
        F: speed floor, mph (Eq. (4)). Applied whenever an order is in force. For a cap rule
            with every v_j >= F (all published rules) it never changes a result.
        service: "freight" for every rule the paper prices.
        source: citation for printouts.
    """
    name: str
    k: str
    tiers: tuple
    F: float
    service: str = "freight"
    source: str = ""

    def __post_init__(self):
        assert self.k in KINDS, f"{self.name}: kind must be one of {KINDS}, got {self.k!r}"
        ts = [t for t, _ in self.tiers]
        assert ts == sorted(ts) and len(set(ts)) == len(ts) and len(ts) >= 1, \
            f"{self.name}: thresholds t_j must strictly ascend"
        assert all(v > 0 for _, v in self.tiers), f"{self.name}: every v_j must be > 0 mph"
        assert self.F > 0, f"{self.name}: the floor F must be > 0 mph"

    def S_r(self, T, S_o):
        """Eq. (4), vectorized: the prescribed speed S_r for arrays of days.

        Args:
            T: daily maximum temperatures, °F (array).
            S_o: base speed of each day's county, mph (array, same shape; > 0).

        Returns:
            S_r per day, mph: S_o where no tier is in force (j* = 0), else max(g(k, v_j*, S_o), F).
            NaN where T or S_o is NaN. Overwriting in ascending tier order selects tier j*(T).
        """
        T, S_o = np.asarray(T, float), np.asarray(S_o, float)

        out = S_o.copy()                                        # j* = 0 -> S_o
        for t_j, v_j in self.tiers:                             # highest met tier wins = j*
            m = T >= t_j
            out[m] = v_j if self.k == "cap" else S_o[m] - v_j   # g(k, v_j*, S_o), Eq. (3)

        in_force = T >= self.tiers[0][0]
        out[in_force] = np.maximum(out[in_force], self.F)       # max(g, F), only when in force
        out[np.isnan(T) | np.isnan(S_o)] = np.nan               # a missing input never looks binding
        return out

    def S_eff(self, T, S_o):
        """Eq. (4): S_eff = min(S_r, S_o), mph. An order can only slow a train."""
        return np.minimum(self.S_r(T, S_o), np.asarray(S_o, float))


def delta_cd(schedule, L_c, T, S_o):
    """Eq. (5), vectorized: per-train delay on each county-day, minutes.

    Args:
        schedule: a RestrictionSchedule.
        L_c: main-network route-miles of each day's county, miles (array).
        T: daily maximum temperatures, °F (array).
        S_o: base speed of each day's county, mph (array, > 0).

    Returns:
        60 * L_c * (1/S_eff - 1/S_o) per day, minutes; >= 0 by construction (S_eff <= S_o).
        Written as (L/S_eff - L/S_o) * 60, the same arithmetic as the paper's runs.
    """
    S_o = np.asarray(S_o, float)
    return (L_c / schedule.S_eff(T, S_o) - L_c / S_o) * 60.0


def S_r_scalar(T, S_o, R, F):
    """Eq. (4), literal scalar form. R = (tiers, k) as in Eq. (1); F in mph. Returns mph."""
    tiers, k = R
    j = j_star(T, [t for t, _ in tiers])
    if j == 0:
        return S_o
    return max(g(k, tiers[j - 1][1], S_o), F)


def S_eff_scalar(T, S_o, R, F):
    """Eq. (4), literal scalar form: min(S_r, S_o), mph."""
    return min(S_r_scalar(T, S_o, R, F), S_o)


def delta_cd_scalar(L_c, T, S_o, R, F):
    """Eq. (5), literal scalar form: (L_c/S_eff - L_c/S_o) * 60, minutes. Domain: S_o > 0."""
    se = S_eff_scalar(T, S_o, R, F)
    return (L_c / se - L_c / S_o) * 60.0


def DM_c_scalar(H_d, H_o, N_c, deltas, n_years):
    """Eq. (6): annual county delay DM_c = (H_d/H_o) * N_c * sum_d(delta_c,d) / n_yr.

    Args:
        H_d, H_o: restricted and operating hours per day (hours).
        N_c: freight trains per day in the county.
        deltas: per-train delays delta_c,d over the complete years, minutes.
        n_years: number of complete years summed.

    Returns:
        Delay-minutes per year (train-minutes).
    """
    return (H_d / H_o) * N_c * sum(deltas) / n_years


def schedules_from_config(rules_cfg, F):
    """Build the rules in config.yaml ``rules`` as RestrictionSchedule objects.

    Args:
        rules_cfg: mapping key -> {name, kind, tiers: [[t °F, v mph], ...], source}.
        F: speed floor, mph (config ``delay.F_floor``).

    Returns:
        dict key -> RestrictionSchedule, in config order (the order of every output table).
    """
    out = {}
    for key, r in rules_cfg.items():
        tiers = tuple((float(t), float(v)) for t, v in r["tiers"])
        out[key] = RestrictionSchedule(str(r.get("name", key)), str(r["kind"]), tiers, F=float(F),
                                       source=str(r.get("source", "")))
    return out
