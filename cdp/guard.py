"""Overlap guard: refuse an answer that differs from an earlier one by a few patients.

Two large counts can reveal a small group when subtracted (HbA1c > 5.7 minus HbA1c > 5.8).
The guard remembers which pseudonyms each released count covered and compares new cohorts with them.
It compares pairs only: combining three or more answers is not covered."""
import json
import threading
from pathlib import Path

from .config import MIN_COUNT
from .query import RESEARCH_QUESTION, Cohort, _sql, count


def members(con, cohort: Cohort) -> frozenset:
    sql, args = _sql(cohort, "exact")
    sql = sql.replace("SELECT count(*) FROM patients", "SELECT p.pid FROM patients")
    return frozenset(row[0] for row in con.execute(sql, args).fetchall())


class OverlapGuard:
    def __init__(self, store: Path):
        self.path = Path(store) / "released.jsonl"   # holds pseudonyms only; never served
        self.lock = threading.Lock()

    def _released(self) -> list:
        if not self.path.is_file():
            return []
        return [frozenset(json.loads(line)) for line in self.path.read_text().splitlines() if line]

    def _remember(self, cohort_members: frozenset):
        with open(self.path, "a") as handle:
            handle.write(json.dumps(sorted(cohort_members)) + "\n")

    def answer(self, con, cohort: Cohort) -> dict:
        with self.lock:
            released = self._released()
            # The approved research question is registered first, so nobody can block it.
            if not released and not count(con, RESEARCH_QUESTION)["suppressed"]:
                released.append(members(con, RESEARCH_QUESTION))
                self._remember(released[0])
            result = count(con, cohort)
            if result["suppressed"]:
                return result
            wanted = members(con, cohort)
            if any(0 < len(wanted ^ earlier) < MIN_COUNT for earlier in released):
                return {"suppressed": True, "count": None,
                        "reason": "too close to an earlier answer: the difference would expose "
                                  f"fewer than {MIN_COUNT} patients"}
            if wanted not in released:
                self._remember(wanted)
            return result
