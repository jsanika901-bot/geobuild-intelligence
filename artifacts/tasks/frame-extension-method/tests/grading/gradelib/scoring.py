"""The field_eng scoring rule.

One implementation of the tiered-constraint / gated-objective score, shared by
the field_eng graders so a task grader only has to supply its constraint
families, its objective and its bound.

Per graded item (a row, a scenario, a schedule line):

    P = 1 if the item is present and parseable, else 0
    p = families passed / N                      (an item with P = 0 passes none)
    G = P AND every HARD family passes           -- the objective gate
    A = P AND every family passes                -- full-compliance flag
    O = objective credit in [0, 1] against the certified bound, evaluated only
        when G = 1

    score = 0.25 * p**2  +  0.50 * G * O  +  0.25 * A * O

The task score is the mean over the held-out items.

Two couplings to the constraint register (B8) are enforced here rather than left
to each task: a HARD requirement missing from the solver's register forfeits the
objective credit of the items it binds -- exactly as a violated one would -- and
the register's own recall/precision are reported as metrics.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean
from typing import Iterable

HARD = "hard"
SOFT = "soft"


@dataclass(frozen=True)
class Family:
    """One constraint family: a distinct source row or physical/regulatory concern.

    ``key``      stable identifier
    ``tier``     HARD (unsafe/unbuildable if violated) or SOFT (documentation)
    ``source``   the document + clause the requirement is traced to

    A family is a DECLARATION -- a key, its tier and its provenance -- and not a
    callable. Every grader computes its verdicts inline and
    records them in ``ItemResult.families``.

    The guarantee that a degenerate submission scores rather than crashing
    lives in ``artifacts.py``, whose parsers answer with a value and a
    reason instead of raising, and in ``runner.main``, whose catch-all writes a
    numeric score and exits 0 on every path. There is no per-FAMILY containment
    -- one family failing instead of the whole item set. A grader that wants it must catch
    around its own family computation.

    The B8 forfeit rule reads
    :attr:`MapEntry.binds` on the register map, which is where the coupling
    between a requirement and the items it binds is actually written down.
    """

    key: str
    tier: str
    source: str

    def __post_init__(self) -> None:
        if self.tier not in (HARD, SOFT):
            raise ValueError(f"family {self.key}: tier must be {HARD!r} or {SOFT!r}")


@dataclass
class ItemResult:
    item_id: str
    present: bool
    families: dict[str, bool] = field(default_factory=dict)
    details: dict[str, str] = field(default_factory=dict)
    objective_raw: float | None = None   # the item's own cost/energy/duration
    O: float = 0.0                       # credit in [0, 1] against the bound
    forfeited_by: list[str] = field(default_factory=list)  # B8: unregistered hard reqs

    # ---- derived -----------------------------------------------------------
    @property
    def P(self) -> int:
        return 1 if self.present else 0

    def p(self, families: dict[str, Family]) -> float:
        """Fraction of the REGISTRY's families this item passed.

        Counted over the registry's keys, never over the verdicts recorded.
        Summing ``self.families.values()`` and dividing by ``len(families)``
        lets a verdict filed under a key the registry does not carry push p --
        and with it the item score, which ``aggregate`` averages unclamped --
        above 1. A stray key is not counted.
        """
        n = len(families)
        if not self.present or n == 0:
            return 0.0
        return sum(1 for k in families if self.families.get(k, False)) / n

    def G(self, families: dict[str, Family]) -> int:
        if not self.present or self.forfeited_by:
            return 0
        return int(all(self.families.get(k, False) for k, f in families.items() if f.tier == HARD))

    def A(self, families: dict[str, Family]) -> int:
        if not self.present or self.forfeited_by:
            return 0
        return int(all(self.families.get(k, False) for k in families))

    def score(self, families: dict[str, Family]) -> float:
        p = self.p(families)
        g = self.G(families)
        a = self.A(families)
        o = self.O if g else 0.0
        return 0.25 * p * p + 0.50 * g * o + 0.25 * a * o


def calibrate(O: float, O_base: float, O_max: float, gamma: float = 2.0) -> float:
    """Baseline-relative credit O'.

    O_base is the credit of the strongest NAMED naive baseline and O_max the best
    credit demonstrated feasible. Reporting calibration only -- raw O stays in the
    metrics and the score is computed from raw O.
    """
    if O_max <= O_base:
        return 0.0
    x = (O - O_base) / (O_max - O_base)
    x = min(1.0, max(0.0, x))
    return x ** gamma


def aggregate(items: Iterable[ItemResult], families: dict[str, Family]) -> dict:
    """Task score plus the per-family diagnostics."""
    items = list(items)
    if not items:
        # Every key the graders read on the next line has to be here.
        
        # A missing key raises KeyError inside the grader on a zero-item run, recorded as
        # ERR_EXEC instead of as a legitimate 0.0.
        return {
            "score": 0.0,
            "n_items": 0,
            "mean_p": 0.0,
            "frac_gated": 0.0,
            "frac_full_compliance": 0.0,
            "mean_O": 0.0,
            "per_family_pass_rate": {k: 0.0 for k in families},
            "hard_families": sorted(k for k, f in families.items() if f.tier == HARD),
            "soft_families": sorted(k for k, f in families.items() if f.tier == SOFT),
            "items": [],
        }

    per_family: dict[str, list[bool]] = {k: [] for k in families}
    for it in items:
        for k in families:
            per_family[k].append(bool(it.families.get(k, False)) and it.present)

    rows = []
    for it in items:
        rows.append({
            "item_id": it.item_id,
            "P": it.P,
            "p": round(it.p(families), 4),
            "G": it.G(families),
            "A": it.A(families),
            "O": round(it.O, 4),
            "objective_raw": it.objective_raw,
            "score": round(it.score(families), 4),
            "failed_families": sorted(k for k in families if not it.families.get(k, False)),
            "forfeited_by": it.forfeited_by,
            "details": it.details,
        })

    return {
        "score": round(mean(r["score"] for r in rows), 4),
        "n_items": len(rows),
        "mean_p": round(mean(r["p"] for r in rows), 4),
        "frac_gated": round(mean(r["G"] for r in rows), 4),
        "frac_full_compliance": round(mean(r["A"] for r in rows), 4),
        "mean_O": round(mean(r["O"] for r in rows), 4),
        "per_family_pass_rate": {k: round(sum(v) / len(v), 4) for k, v in per_family.items()},
        "hard_families": sorted(k for k, f in families.items() if f.tier == HARD),
        "soft_families": sorted(k for k, f in families.items() if f.tier == SOFT),
        "items": rows,
    }
