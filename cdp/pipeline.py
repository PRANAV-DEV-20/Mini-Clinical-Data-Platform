"""ingest -> clean -> de-identify -> verify -> publish (atomically)."""
import csv
import datetime as dt
import hashlib
import json
import shutil
import time
from pathlib import Path

import duckdb

from . import privacy, rules
from .config import FILES, MIN_COUNT
from .ingest import InputError, load_table
from .query import research_question

TEXT_COLUMNS = {
    "patients": ["pid", "gender"], "conditions": ["pid", "code"],
    "medications": ["pid", "code"], "observations": ["pid", "code", "unit", "value_text"],
    "quarantine": ["pid", "code", "reason"],
}


def run(data: Path, out: Path, key_file: Path, shift=True, as_of=None) -> dict:
    started = time.perf_counter()
    data, out = Path(data).resolve(), Path(out).resolve()
    as_of = as_of or dt.date.today().isoformat()
    if data == out or data.is_relative_to(out) or out.is_relative_to(data):
        raise InputError("the output folder and the data folder must not contain each other")
    if out.exists() and not (out / "research.duckdb").is_file() and (not out.is_dir() or any(out.iterdir())):
        raise InputError("--out exists and was not created by this pipeline; it will not be overwritten")
    key = privacy.load_key(Path(key_file))
    if Path(key_file).resolve().is_relative_to(out):
        raise InputError("the key file must not live inside the output folder")

    con = duckdb.connect(":memory:")
    con.execute("SET max_temp_directory_size='0KB'")  # raw data is never spilled to disk
    con.execute("CREATE TABLE ledger (file VARCHAR, line BIGINT, action VARCHAR, reason VARCHAR)")
    con.execute(rules.MACROS)
    read = {t: load_table(con, data, t) for t in FILES}

    rules.clean_patients(con, as_of)
    rules.clean_conditions(con, as_of)
    rules.clean_medications(con, as_of)
    rules.clean_observations(con, as_of)

    staging = out.with_name(out.name + ".building")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    try:
        report = _publish(con, staging, key, shift, read)
        report["as_of"] = as_of
        report["inputs_sha256"] = {f"{t}.csv": _sha256(data / f"{t}.csv") for t in FILES}
        report["seconds"] = round(time.perf_counter() - started, 1)
        (staging / "report.json").write_text(json.dumps(report, indent=2))
        shutil.rmtree(out, ignore_errors=True)
        staging.rename(out)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return report


def _sha256(path: Path) -> str:
    """Fingerprint of an input file, so a result can be traced to the exact bytes it came from."""
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _publish(con, staging, key, shift, read) -> dict:
    ids = [r[0] for r in con.execute("SELECT id FROM patient").fetchall()]
    con.execute("CREATE TABLE idmap (id VARCHAR, pid VARCHAR, off INTEGER)")
    if ids:
        con.executemany("INSERT INTO idmap VALUES (?, ?, ?)",
                        [[i, privacy.pseudonym(key, i), privacy.shift_days(key, i) if shift else 0]
                         for i in ids])
    if con.execute("SELECT count(*) - count(DISTINCT pid) FROM idmap").fetchone()[0]:
        raise InputError("pseudonym collision")

    path = str(staging / "research.duckdb").replace("'", "''")
    con.execute(f"ATTACH '{path}' AS out")
    # Ages are computed from TRUE dates before shifting, so shifting cannot move anyone across 18.
    con.execute("""CREATE TABLE out.patients AS SELECT m.pid,
        CASE WHEN upper(p.gender) IN ('M', 'F') THEN upper(p.gender) ELSE 'U' END AS gender
        FROM patient p JOIN idmap m USING (id) ORDER BY m.pid""")
    for table, extra, join in (
            ("conditions", "c.code", ""),
            ("medications", "c.code, d.ingredients", "JOIN drug_names d USING (description)")):
        con.execute(f"""CREATE TABLE out.{table} AS SELECT m.pid, {extra},
            c.event_day + m.off AS start_date,
            CASE WHEN day_of(c.stop) >= c.event_day THEN day_of(c.stop) + m.off END AS stop_date,
            age_on(c.birth, c.event_day) AS age_at_start
            FROM {table}_checked c JOIN idmap m ON m.id = c.patient {join}
            WHERE c.reason IS NULL ORDER BY m.pid, start_date, c.code""")
    # Free-text results survive only if at least MIN_COUNT patients share the exact same text.
    con.execute(f"""CREATE TABLE common_text AS SELECT value FROM obs2
        WHERE reason IS NULL AND NOT is_numeric GROUP BY value
        HAVING count(DISTINCT patient) >= {MIN_COUNT}""")
    # The row is kept, but blanking its text is a removal, so it goes in the ledger.
    con.execute("""INSERT INTO ledger SELECT 'observations', line, 'repaired', 'rare_text_withheld'
        FROM obs2 WHERE reason IS NULL AND NOT is_numeric
        AND value NOT IN (SELECT value FROM common_text)""")
    con.execute("""CREATE TABLE out.observations AS SELECT m.pid, o.code,
        o.event_day + m.off AS obs_date, o.num AS value_num,
        CASE WHEN o.is_numeric THEN o.unit END AS unit, t.value AS value_text,
        age_on(o.birth, o.event_day) AS age_at_obs
        FROM obs2 o JOIN idmap m ON m.id = o.patient
        LEFT JOIN common_text t ON t.value = o.value AND NOT o.is_numeric
        WHERE o.reason IS NULL ORDER BY o.code, m.pid, obs_date""")
    # Rejected rows that can be tied to a patient: concept only, no raw values or dates.
    con.execute("""CREATE TABLE out.quarantine AS
        SELECT m.pid, 'condition' AS domain, c.code, NULL::VARCHAR[] AS ingredients, c.reason
          FROM conditions_checked c JOIN idmap m ON m.id = c.patient
          WHERE c.reason IS NOT NULL AND c.reason <> 'exact_duplicate'
        UNION ALL SELECT m.pid, 'medication', c.code, d.ingredients, c.reason
          FROM medications_checked c JOIN idmap m ON m.id = c.patient
          LEFT JOIN drug_names d USING (description)
          WHERE c.reason IS NOT NULL AND c.reason <> 'exact_duplicate'
        UNION ALL SELECT m.pid, 'observation', o.code, NULL, o.reason
          FROM obs2 o JOIN idmap m ON m.id = o.patient
          WHERE o.reason IS NOT NULL AND o.reason <> 'exact_duplicate'""")

    gate = privacy.LeakGate(con)
    gate.allowed = {r[0] for r in con.execute(f"""SELECT name FROM
        (SELECT pid, unnest(ingredients) AS name FROM out.medications)
        GROUP BY name HAVING count(DISTINCT pid) >= {MIN_COUNT}""").fetchall()}
    redacted = _scrub(con, gate)

    ledger_path = staging / "rejections.csv"
    with open(ledger_path, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["file", "line", "action", "reason"])
        for row in con.execute("SELECT * FROM ledger ORDER BY file, line, reason").fetchall():
            writer.writerow([f"{row[0]}.csv", *row[1:]])

    report = {"files": {}, "redacted_strings": redacted, "date_shift": shift,
              "leak_check": "passed"}
    for table in FILES:
        counts = {"read": read[table]}
        for action, reason, n in con.execute(
                "SELECT action, reason, count(*) FROM ledger WHERE file = ? "
                "GROUP BY action, reason ORDER BY action, reason", [table]).fetchall():
            counts.setdefault(action, {})[reason] = n
        counts["kept"] = con.execute(f"SELECT count(*) FROM out.{table}").fetchone()[0]
        lost = sum(sum(counts.get(a, {}).values()) for a in ("rejected", "removed"))
        if counts["read"] != counts["kept"] + lost:
            raise InputError(f"{table}: row accounting does not reconcile")
        report["files"][table] = counts

    con.execute("USE out")
    report["research_question"] = research_question(con)
    _assert_clean(con, gate)
    con.execute("USE memory")
    con.execute("DETACH out")
    return report


def _scrub(con, gate) -> int:
    """Blank any output string that contains a raw identifier (e.g. a name typed into a drug field)."""
    redacted = 0
    for table, columns in TEXT_COLUMNS.items():
        for column in columns:
            if column == "pid":
                continue
            values = [r[0] for r in con.execute(
                f"SELECT DISTINCT {column} FROM out.{table} WHERE {column} IS NOT NULL").fetchall()]
            for value in filter(gate.leaks, values):
                con.execute(f"UPDATE out.{table} SET {column} = '[redacted]' WHERE {column} = ?", [value])
                redacted += 1
    for table in ("medications", "quarantine"):
        names = [r[0] for r in con.execute(
            f"SELECT DISTINCT unnest(ingredients) FROM out.{table}").fetchall()]
        for name in filter(gate.leaks, names):
            con.execute(f"""UPDATE out.{table} SET ingredients = list_transform(ingredients,
                lambda x: CASE WHEN x = ? THEN '[redacted]' ELSE x END)
                WHERE list_contains(ingredients, ?)""", [name, name])
            redacted += 1
    return redacted


def _assert_clean(con, gate):
    """Independent final pass over every string column actually written."""
    tables = [r[0] for r in con.execute(
        "SELECT table_name FROM duckdb_tables() WHERE database_name = 'out'").fetchall()]
    for table in tables:
        for column, kind in con.execute(
                "SELECT column_name, data_type FROM duckdb_columns() "
                "WHERE database_name = 'out' AND table_name = ?", [table]).fetchall():
            if not kind.startswith("VARCHAR"):
                continue
            source = f"unnest({column})" if kind.endswith("[]") else column
            for (value,) in con.execute(f"SELECT DISTINCT {source} FROM {table}").fetchall():
                if value and gate.leaks(value):
                    raise InputError(f"leak check failed in {table}.{column}; nothing was published")
