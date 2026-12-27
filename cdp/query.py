"""The only way to read the research store: aggregate counts with suppression."""
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .config import DIABETES_SNOMED, HBA1C_LOINC, MIN_COUNT


class Lab(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^[A-Za-z0-9.\-]{1,20}$")
    op: Literal[">", ">=", "<", "<="]
    value: float = Field(allow_inf_nan=False)

    @field_validator("value")
    @classmethod
    def coarse(cls, v):
        if round(v, 1) != v:
            raise ValueError("thresholds are limited to one decimal place")
        return v


class Cohort(BaseModel):
    """Count distinct patients matching ALL given criteria. No patient, date or ID filters exist."""
    model_config = ConfigDict(extra="forbid")
    diagnosis: str | None = Field(default=None, pattern=r"^\d{1,18}$")
    drug: str | None = None
    lab: Lab | None = None
    min_age_at_first_drug: int | None = Field(default=None, ge=0, le=90)
    lab_after_first_drug: bool = False

    @field_validator("drug")
    @classmethod
    def generic(cls, v):
        if v is not None:
            v = v.strip().lower()
            if not re.fullmatch(r"[a-z][a-z0-9 \-]{1,59}", v):
                raise ValueError("drug must be a generic name")
        return v

    @model_validator(mode="after")
    def consistent(self):
        if not (self.diagnosis or self.drug or self.lab):
            raise ValueError("give at least one of diagnosis, drug or lab")
        if self.min_age_at_first_drug is not None and not self.drug:
            raise ValueError("min_age_at_first_drug needs a drug")
        if self.lab_after_first_drug and not (self.drug and self.lab):
            raise ValueError("lab_after_first_drug needs a drug and a lab")
        return self


RESEARCH_QUESTION = Cohort(
    diagnosis=DIABETES_SNOMED, drug="metformin", min_age_at_first_drug=18,
    lab=Lab(code=HBA1C_LOINC, op=">", value=5.7), lab_after_first_drug=True)


def _sql(c: Cohort, mode: str):
    """mode: 'exact' = the answer; 'upper' = also allow for rejected rows that could matter;
    'lower' = drop members whom a rejected row could remove."""
    upper = mode == "upper"
    where, args, ctes = [], [], []
    if c.diagnosis:
        test = "p.pid IN (SELECT pid FROM conditions WHERE code = ?)"
        args.append(c.diagnosis)
        if upper:
            test = f"({test} OR p.pid IN (SELECT pid FROM quarantine WHERE domain='condition' AND code = ?))"
            args.append(c.diagnosis)
        where.append(test)

    cte_args, doubt = [], "false"
    if c.drug:
        ctes.append("idx AS (SELECT pid, min(start_date) AS first_date, min(age_at_start) AS age "
                    "FROM medications WHERE list_contains(ingredients, ?) GROUP BY pid)")
        ctes.append("doubt AS (SELECT DISTINCT pid FROM quarantine WHERE domain='medication' "
                    "AND list_contains(ingredients, ?))")
        cte_args += [c.drug, c.drug]
        if upper:
            doubt = "p.pid IN (SELECT pid FROM doubt)"
            where.append(f"(i.pid IS NOT NULL OR {doubt})")
        else:
            where.append("i.pid IS NOT NULL")
        if c.min_age_at_first_drug is not None:
            if upper:   # an unknown birth date or unusable drug row leaves eligibility open
                where.append(f"(i.age >= ? OR (i.pid IS NOT NULL AND i.age IS NULL) "
                             f"OR (i.pid IS NULL AND {doubt}))")
            else:
                where.append("i.age >= ?")
            args.append(c.min_age_at_first_drug)
        if mode == "lower" and (c.min_age_at_first_drug is not None):
            where.append("p.pid NOT IN (SELECT pid FROM doubt)")

    if c.lab:
        after = f"AND (o.obs_date > i.first_date OR {doubt})" if c.lab_after_first_drug else ""
        test = (f"EXISTS (SELECT 1 FROM observations o WHERE o.pid = p.pid AND o.code = ? "
                f"AND o.value_num {c.lab.op} ? {after})")
        args += [c.lab.code, c.lab.value]
        if upper:
            test = f"({test} OR p.pid IN (SELECT pid FROM quarantine WHERE domain='observation' AND code = ?))"
            args.append(c.lab.code)
        where.append(test)

    with_clause = f"WITH {', '.join(ctes)} " if ctes else ""
    join = "LEFT JOIN idx i USING (pid)" if c.drug else ""
    return (f"{with_clause}SELECT count(*) FROM patients p {join} WHERE {' AND '.join(where)}",
            cte_args + args)


def count(con, cohort: Cohort) -> dict:
    values = {m: con.execute(*_sql(cohort, m)).fetchone()[0] for m in ("exact", "lower", "upper")}
    total = con.execute("SELECT count(*) FROM patients").fetchone()[0]
    n = values["exact"]
    # Refuse small groups, and also groups that leave a small remainder (same leak, inverted).
    if n < MIN_COUNT or total - n < MIN_COUNT:
        return {"suppressed": True, "count": None,
                "reason": f"the group or its complement has fewer than {MIN_COUNT} patients"}
    result = {"suppressed": False, "count": n}
    # Evidence ledger: every patient is exactly one of these. Shown only if no part is 1 to 9,
    # because a hidden part could otherwise be recovered by subtraction.
    evidence = {"eligible": values["lower"], "excluded": total - values["upper"],
                "unresolved": values["upper"] - values["lower"]}
    if all(part == 0 or part >= MIN_COUNT for part in evidence.values()):
        result["evidence"] = evidence
    gaps = (n - values["lower"], values["upper"] - n)
    if gaps == (0, 0):
        result["integrity"] = {"status": "no_rejected_record_can_change_this_count"}
    else:
        integrity = {"status": "rejected_records_could_change_this_count"}
        bounds = (values["lower"], values["upper"])
        # Bounds are counts too: each must pass suppression, and a small gap would identify people.
        if (all(g == 0 or g >= MIN_COUNT for g in gaps)
                and all(MIN_COUNT <= b <= total - MIN_COUNT for b in bounds)):
            integrity |= {"lowest": values["lower"], "highest": values["upper"]}
        result["integrity"] = integrity
    return result


def research_question(con) -> dict:
    return count(con, RESEARCH_QUESTION)
