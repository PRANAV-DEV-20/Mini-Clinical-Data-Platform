"""Cleaning rules, in SQL. Every row that leaves or changes is written to `ledger`.

Each event row gets the FIRST reason that applies, so counts never double up:
read = kept + rejected + removed.
"""
from .config import (AGE_CAP, HBA1C_LOINC, HBA1C_RANGE, IFCC_INTERCEPT, IFCC_SLOPE, UNIT_FACTORS,
                     UNIT_RELABELS)
from .drugs import ingredients

DATE_PATTERN = (r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$")

MACROS = f"""
-- Extract the calendar date as written (YYYY-MM-DD) without time-zone conversion.
CREATE MACRO day_of(s) AS CASE WHEN regexp_full_match(s, '{DATE_PATTERN[1:-1]}')
    THEN try_cast(left(s, 10) AS DATE) END;
-- Age in whole years on a calendar date, top-coded at {AGE_CAP}. Unknown birth dates remain NULL.
CREATE MACRO age_on(birth, d) AS CASE WHEN birth IS NOT NULL THEN least({AGE_CAP}, year(d) - year(birth)
    - CASE WHEN (month(d), day(d)) < (month(birth), day(birth)) THEN 1 ELSE 0 END) END;
"""


def clean_patients(con, as_of):
    con.execute("""
    CREATE TABLE p1 AS SELECT *, CASE
        WHEN row_number() OVER (PARTITION BY row_hash ORDER BY line) > 1 THEN 'exact_duplicate'
        WHEN id = '' THEN 'missing_patient_id' END AS reason
    FROM raw_patients""")
    con.execute("""
    CREATE TABLE p2 AS SELECT *, CASE
        WHEN reason IS NOT NULL THEN reason
        WHEN count(DISTINCT birthdate) FILTER (reason IS NULL) OVER (PARTITION BY id) > 1
             THEN 'conflicting_patient_record'
        WHEN row_number() OVER (PARTITION BY id, reason IS NULL ORDER BY line) > 1
             THEN 'repeated_patient_id' END AS final_reason
    FROM p1""")
    _log_dropped(con, "patients", "p2", "final_reason")
    con.execute("""
    CREATE TABLE patient AS SELECT id, gender, line, birthdate AS birth_text,
        CASE WHEN day_of(birthdate) <= ? THEN day_of(birthdate) END AS birth
    FROM p2 WHERE final_reason IS NULL""", [as_of])
    con.execute("""INSERT INTO ledger SELECT 'patients', line, 'repaired',
        CASE WHEN birth_text = '' THEN 'blank_birthdate' ELSE 'invalid_birthdate_nulled' END
        FROM patient WHERE birth IS NULL""")


def _log_dropped(con, table, source, column):
    con.execute(f"""INSERT INTO ledger SELECT '{table}', line,
        CASE WHEN {column} IN ('exact_duplicate', 'repeated_patient_id') THEN 'removed'
             ELSE 'rejected' END, {column}
        FROM {source} WHERE {column} IS NOT NULL""")


def clean_events(con, table, date_col, code_pattern, as_of):
    """Shared checks for conditions, medications and observations."""
    con.execute(f"""
    CREATE TABLE {table}_checked AS
    SELECT r.*, day_of(r.{date_col}) AS event_day, p.birth, CASE
        WHEN row_number() OVER (PARTITION BY r.row_hash ORDER BY r.line) > 1 THEN 'exact_duplicate'
        WHEN r.patient = '' THEN 'blank_patient'
        WHEN r.{date_col} = '' THEN 'blank_date'
        WHEN r.code = '' THEN 'blank_code'
        WHEN NOT regexp_full_match(r.code, '{code_pattern}') THEN 'invalid_code'
        WHEN p.id IS NULL THEN 'unknown_patient'
        WHEN day_of(r.{date_col}) IS NULL THEN 'invalid_date'
        WHEN day_of(r.{date_col}) > ?::DATE THEN 'future_date'
        WHEN p.birth IS NOT NULL AND day_of(r.{date_col}) < p.birth THEN 'before_birth'
        END AS reason
    FROM raw_{table} r LEFT JOIN patient p ON p.id = r.patient""", [as_of])


def clean_conditions(con, as_of):
    clean_events(con, "conditions", "start", r"\d{1,18}", as_of)
    _finish_interval(con, "conditions")


def clean_medications(con, as_of):
    clean_events(con, "medications", "start", r"\d{1,18}", as_of)
    con.execute("UPDATE medications_checked SET reason = 'blank_drug_name' "
                "WHERE reason IS NULL AND description = ''")
    names = [r[0] for r in con.execute("SELECT DISTINCT description FROM raw_medications").fetchall()]
    con.execute("CREATE TABLE drug_names (description VARCHAR, ingredients VARCHAR[])")
    if names:
        con.executemany("INSERT INTO drug_names VALUES (?, ?)",
                        [[n, ingredients(n)] for n in names])
    _finish_interval(con, "medications")


def _finish_interval(con, table):
    """Keep a valid START event when STOP is invalid or inconsistent; clear STOP and record the repair."""
    _log_dropped(con, table, f"{table}_checked", "reason")
    con.execute(f"""INSERT INTO ledger SELECT '{table}', line, 'repaired',
        CASE WHEN day_of(stop) IS NULL THEN 'invalid_stop_nulled' ELSE 'stop_before_start_nulled' END
        FROM {table}_checked WHERE reason IS NULL AND stop <> ''
          AND (day_of(stop) IS NULL OR day_of(stop) < event_day)""")


def clean_observations(con, as_of):
    clean_events(con, "observations", "date", r"[A-Za-z0-9.\-]{1,20}", as_of)
    con.execute(f"""
    CREATE TABLE obs1 AS SELECT *, units AS written_unit,
        CASE WHEN isfinite(try_cast(value AS DOUBLE)) THEN try_cast(value AS DOUBLE) END AS num,
        (code = '{HBA1C_LOINC}' OR lower(type) = 'numeric'
         OR (type = '' AND try_cast(value AS DOUBLE) IS NOT NULL)) AS is_numeric
    FROM observations_checked""")
    con.execute("""UPDATE obs1 SET reason = CASE WHEN value = '' THEN 'blank_value'
        ELSE 'non_numeric_value' END
        WHERE reason IS NULL AND (value = '' OR (is_numeric AND num IS NULL))""")

    for code, written, correct, below in UNIT_RELABELS:
        con.execute("""UPDATE obs1 SET units = ? WHERE is_numeric AND units = ?
            AND (? = '*' OR code = ?) AND (?::DOUBLE IS NULL OR num < ?::DOUBLE)""",
                    [correct, written, code, code, below, below])

    # Normalize to one unit per observation code. HbA1c is fixed to percent; other codes use their most common valid unit.
    con.execute(f"""CREATE TABLE canonical AS
        SELECT code, units AS unit FROM obs1 WHERE reason IS NULL AND is_numeric
        AND code <> '{HBA1C_LOINC}' GROUP BY code, units
        QUALIFY row_number() OVER (PARTITION BY code ORDER BY count(*) DESC, units) = 1""")
    con.execute(f"INSERT INTO canonical VALUES ('{HBA1C_LOINC}', '%')")
    con.execute("CREATE TABLE factor (src VARCHAR, dst VARCHAR, mult DOUBLE)")
    con.executemany("INSERT INTO factor VALUES (?, ?, ?)",
                    [[a, b, m] for (a, b), m in UNIT_FACTORS.items()])
    con.execute(f"""
    CREATE TABLE obs2 AS SELECT o.line, o.patient, o.code, o.event_day, o.birth, o.value,
        o.is_numeric, o.reason, o.units AS src_unit, o.written_unit,
        c.unit AS unit,
        CASE WHEN NOT o.is_numeric THEN NULL
             WHEN o.units = c.unit THEN o.num
             WHEN o.code = '{HBA1C_LOINC}' AND o.units = 'mmol/mol'
                  THEN round({IFCC_SLOPE} * o.num + {IFCC_INTERCEPT}, 2)
             ELSE o.num * f.mult END AS num
    FROM obs1 o LEFT JOIN canonical c ON c.code = o.code
    LEFT JOIN factor f ON f.src = o.units AND f.dst = c.unit""")
    low, high = HBA1C_RANGE
    con.execute("UPDATE obs2 SET reason = 'unit_mismatch' "
                "WHERE reason IS NULL AND is_numeric AND num IS NULL")
    con.execute(f"""UPDATE obs2 SET reason = 'implausible_hba1c' WHERE reason IS NULL
        AND code = '{HBA1C_LOINC}' AND num NOT BETWEEN {low} AND {high}""")
    _log_dropped(con, "observations", "obs2", "reason")
    con.execute("""INSERT INTO ledger SELECT 'observations', line, 'converted', 'unit_converted'
        FROM obs2 WHERE reason IS NULL AND is_numeric AND src_unit <> unit""")
    con.execute("""INSERT INTO ledger SELECT 'observations', line, 'repaired', 'unit_relabelled'
        FROM obs2 WHERE reason IS NULL AND is_numeric AND written_unit <> src_unit""")
