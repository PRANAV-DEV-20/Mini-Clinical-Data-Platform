"""HTTP API. Returns aggregates only and keeps an audit line per query."""
import datetime as dt
import json
from pathlib import Path

import duckdb
from fastapi import FastAPI

from .guard import OverlapGuard
from .query import RESEARCH_QUESTION, Cohort


def create_app(store: Path) -> FastAPI:
    database = Path(store) / "research.duckdb"
    if not database.is_file():
        raise FileNotFoundError("no research store: run the pipeline first")
    app = FastAPI(title="Mini Clinical Data Platform")
    guard = OverlapGuard(store)

    def answer(cohort: Cohort) -> dict:
        with duckdb.connect(str(database), read_only=True) as con:
            result = guard.answer(con, cohort)
        with open(Path(store) / "audit.log", "a") as log:
            log.write(json.dumps({"at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                                  "query": cohort.model_dump(exclude_none=True),
                                  "suppressed": result["suppressed"]}) + "\n")
        return result

    @app.post("/count")
    def post_count(cohort: Cohort):
        return answer(cohort)

    @app.get("/research-question")
    def get_research_question():
        return answer(RESEARCH_QUESTION)

    return app
