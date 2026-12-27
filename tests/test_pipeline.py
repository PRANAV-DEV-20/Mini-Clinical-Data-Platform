import json

import duckdb
import pytest
from fastapi.testclient import TestClient

import crosscheck
from cdp.api import create_app
from cdp.drugs import ingredients
from cdp.ingest import InputError
from cdp.pipeline import run
from cdp.query import research_question
from tests import fixtures as fx


@pytest.fixture
def build(tmp_path):
    def _build(data, **kwargs):
        folder = fx.write(tmp_path / "data", data)
        report = run(folder, tmp_path / "out", tmp_path / "key", as_of="2026-12-31", **kwargs)
        return report, tmp_path / "out", folder
    return _build


def add_patient(data, n=500, birth="1970-05-20", value="7.1", **med):
    p = fx.patient(n, birth)
    data["patients"].append(p)
    data["conditions"].append(fx.diagnosis(p["Id"]))
    data["medications"].append(fx.metformin(p["Id"], **med))
    data["observations"].append(fx.hba1c(p["Id"], value=value))
    return p["Id"]


def reasons(report, table, action="rejected"):
    return report["files"][table].get(action, {})


def test_answer_matches_independent_count(build):
    report, _, folder = build(fx.base())
    assert report["research_question"]["count"] == 20 == crosscheck.answer(folder)


def test_boundaries(build):
    data = fx.base()
    add_patient(data, 500, value="5.7")                       # not strictly above
    same_day = add_patient(data, 501, value="5.0")
    data["observations"].append(fx.hba1c(same_day, "2015-03-10T23:59:00Z", "9"))   # same day
    add_patient(data, 502, birth="1997-03-11")                # 17 on the start date
    add_patient(data, 503, birth="1997-03-10")                # 18 exactly: counts
    twice = add_patient(data, 504)
    data["observations"].append(fx.hba1c(twice, "2017-01-01T09:00:00Z", "8"))      # counted once
    report, _, folder = build(data)
    assert report["research_question"]["count"] == 22 == crosscheck.answer(folder)


def test_date_shift_never_changes_answer_even_on_leap_birthdays(build):
    data = fx.base()
    for n in range(500, 560):   # 18th birthday falls right on the first metformin date
        add_patient(data, n, birth="2000-02-29", start="2018-03-01T00:00:00Z")
        data["observations"][-1]["DATE"] = "2019-01-01T00:00:00Z"
    shifted = build(data)[0]["research_question"]["count"]
    plain = build(data, shift=False)[0]["research_question"]["count"]
    assert shifted == plain == 80


def test_wrong_unit_impossible_date_unknown_patient(build):
    data = fx.base()
    pid = data["patients"][25]["Id"]                           # a non-member
    data["observations"] += [fx.hba1c(pid, value="9", units="mg/dL"),
                             fx.hba1c(pid, "2019-02-30T00:00:00Z", "9"),
                             fx.hba1c("00000000-dead-beef-0000-000000000000", value="9"),
                             fx.hba1c(pid, value="58", units="%")]
    report = build(data)[0]
    assert reasons(report, "observations") == {
        "unit_mismatch": 1, "invalid_date": 1, "unknown_patient": 1, "implausible_hba1c": 1}
    assert report["research_question"]["count"] == 20
    assert report["research_question"]["integrity"]["status"] == "rejected_records_could_change_this_count"
    assert "highest" not in report["research_question"]["integrity"]   # a gap of 1 stays hidden


def test_ifcc_units_are_converted(build):
    data = fx.base()
    pid = data["patients"][25]["Id"]
    data["observations"].append(fx.hba1c(pid, "2017-01-01T00:00:00Z", "53", "mmol/mol"))  # 7.0 %
    report = build(data)[0]
    assert reasons(report, "observations", "converted") == {"unit_converted": 1}
    assert report["research_question"]["count"] == 21


def test_duplicates_blanks_repairs_and_reconciliation(build):
    data = fx.base()
    data["medications"].append(dict(data["medications"][0]))
    data["observations"].append(fx.hba1c(data["patients"][0]["Id"], value=""))
    data["medications"][1]["STOP"] = "2001-01-01T00:00:00Z"
    report = build(data)[0]
    assert reasons(report, "medications", "removed") == {"exact_duplicate": 1}
    assert reasons(report, "medications", "repaired") == {"stop_before_start_nulled": 1}
    assert reasons(report, "observations") == {"blank_value": 1}
    assert report["research_question"]["count"] == 20          # repaired row still counts


def test_malformed_row_is_logged(build, tmp_path):
    folder = fx.write(tmp_path / "data", fx.base())
    with open(folder / "conditions.csv", "a") as handle:
        handle.write("only,three,fields\n")
    report = run(folder, tmp_path / "out", tmp_path / "key")
    assert reasons(report, "conditions") == {"malformed_row": 1}


def test_unbalanced_quote_and_missing_column_stop_the_run(tmp_path):
    folder = fx.write(tmp_path / "data", fx.base())
    text = (folder / "conditions.csv").read_text().replace(",Diabetes", ',"Diabetes', 1)
    (folder / "conditions.csv").write_text(text)
    with pytest.raises(InputError):
        run(folder, tmp_path / "out", tmp_path / "key")
    (folder / "conditions.csv").write_text("START,PATIENT\n")
    with pytest.raises(InputError, match="missing columns"):
        run(folder, tmp_path / "out", tmp_path / "key")
    assert not (tmp_path / "out").exists()


def test_no_identifier_in_any_output(build):
    data = fx.base()
    pid = data["patients"][0]["Id"]
    data["medications"].append(fx.metformin(pid, name="Metformin for Fakefirst3 Fakelast3 500 MG"))
    data["medications"].append(fx.metformin(pid, "2018-01-01T00:00:00Z", "999-00-0004"))
    for n in range(12):                  # a shared text value that happens to hold a name
        data["observations"].append({"DATE": "2018-01-01", "PATIENT": data["patients"][n]["Id"],
                                     "CODE": "1-1", "VALUE": "seen by Fakelast7", "TYPE": "text"})
    report, out, _ = build(data)
    assert report["redacted_strings"] == 2   # the SSN is never emitted at all
    con = duckdb.connect(str(out / "research.duckdb"), read_only=True)
    dump = (out / "report.json").read_text() + (out / "rejections.csv").read_text()
    for (table,) in con.execute("SHOW TABLES").fetchall():
        dump += json.dumps(con.execute(f"SELECT * FROM {table}").fetchall(), default=str)
    for p in data["patients"]:
        for column in ("Id", "SSN", "DRIVERS", "PASSPORT", "FIRST", "LAST", "ADDRESS"):
            assert f'"{p[column].lower()}"' not in dump.lower()
    for needle in ("fakefirst", "fakelast", "999-00-", "nowhere lane", "testville", "1970-05-20"):
        assert needle not in dump.lower()


def test_pseudonyms_are_stable_and_key_dependent(build, tmp_path):
    def pids(out):
        with duckdb.connect(str(out / "research.duckdb"), read_only=True) as con:
            return {r[0] for r in con.execute("SELECT pid FROM patients").fetchall()}
    _, out, folder = build(fx.base())
    first = pids(out)
    run(folder, out, tmp_path / "key")
    assert pids(out) == first
    run(folder, out, tmp_path / "other-key")
    assert pids(out).isdisjoint(first)


def test_api_refuses_singling_out(build):
    data = fx.base()
    add_patient(data, 900, value="14.9")
    _, out, _ = build(data)
    client = TestClient(create_app(out))
    one = client.post("/count", json={"lab": {"code": "4548-4", "op": ">", "value": 14.0}}).json()
    assert one == {"suppressed": True, "count": None, "reason": one["reason"]}
    all_but_one = client.post("/count", json={"lab": {"code": "4548-4", "op": "<", "value": 14.0}})
    assert all_but_one.json()["suppressed"]                    # complement would expose one person
    for bad in ({"patient": "x"}, {}, {"drug": "x'; drop table patients;--"},
                {"lab": {"code": "4548-4", "op": ">", "value": 5.71}}):
        assert client.post("/count", json=bad).status_code == 422
    assert client.get("/research-question").json()["count"] == 21


def test_drug_names():
    assert ingredients(fx.METFORMIN) == ["metformin"]
    assert ingredients("Metformin hydrochloride 500 MG / sitagliptin 50 MG Oral Tablet") == [
        "metformin", "sitagliptin"]
    assert ingredients("Glucophage 500 MG Oral Tablet") == ["metformin"]
    assert ingredients("NDA020503 200 ACTUAT Albuterol 0.09 MG/ACTUAT Metered Dose Inhaler") == ["albuterol"]


def test_refuses_to_overwrite_a_foreign_folder(tmp_path):
    folder = fx.write(tmp_path / "data", fx.base())
    other = tmp_path / "my-documents"
    other.mkdir()
    (other / "thesis.txt").write_text("keep me")
    for target in (other, folder, tmp_path):
        with pytest.raises(InputError):
            run(folder, target, tmp_path / "key")
    assert (other / "thesis.txt").exists() and (folder / "patients.csv").exists()


def test_patient_named_like_the_drug_does_not_erase_it(build):
    data = fx.base()
    data["patients"][0]["LAST"] = "Metformin"
    assert build(data)[0]["research_question"]["count"] == 20


def test_blank_birthdate_is_unresolved_not_guessed(build):
    data = fx.base()
    add_patient(data, birth="")
    result = build(data)[0]["research_question"]
    assert result["count"] == 20
    assert result["integrity"]["status"] == "rejected_records_could_change_this_count"


def test_header_only_file_and_small_answer(build):
    data = fx.base(members=3, others=0)
    data["conditions"] = []
    assert build(data)[0]["research_question"]["suppressed"]


def test_same_scale_labels_are_corrected_without_changing_numbers(build):
    data = fx.base()
    def lab(n, code, value, unit):
        data["observations"].append({"DATE": "2018-01-01", "PATIENT": data["patients"][n]["Id"],
                                     "CODE": code, "VALUE": value, "UNITS": unit, "TYPE": "numeric"})
    for n in range(12):
        lab(n, "10834-0", "3.0", "g/L")                  # really g/dL
        lab(n, "33914-3", "90", "mL/min/{1.73_m2}")
    lab(12, "10834-0", "2.5", "g/dL")                    # must stay 2.5, not become 25
    lab(13, "10834-0", "31", "g/L")                      # a true g/L value: converted to 3.1
    lab(14, "33914-3", "80", "mL/min")
    lab(15, "1742-6", "30", "U/L")
    lab(16, "1742-6", "150", "[iU]/L")
    report, out, _ = build(data)
    assert reasons(report, "observations") == {}
    assert reasons(report, "observations", "converted") == {"unit_converted": 1}
    assert reasons(report, "observations", "repaired") == {"unit_relabelled": 14}
    with duckdb.connect(str(out / "research.duckdb"), read_only=True) as con:
        rows = con.execute("""SELECT code, unit, min(value_num), max(value_num) FROM observations
            WHERE code <> '4548-4' GROUP BY code, unit ORDER BY code""").fetchall()
    assert rows == [("10834-0", "g/dL", 2.5, 3.1), ("1742-6", "U/L", 30.0, 150.0),
                    ("33914-3", "mL/min/{1.73_m2}", 80.0, 90.0)]


def test_integrity_bounds_are_never_small_counts(build):
    data = fx.base()
    for p in list(data["patients"]):          # every member now has an unusable prescription too
        data["medications"].append(fx.metformin(p["Id"], "2001-02-30T00:00:00Z"))
    result = build(data)[0]["research_question"]
    assert result["count"] == 20
    assert result["integrity"] == {"status": "rejected_records_could_change_this_count"}


def test_withheld_text_is_recorded(build):
    data = fx.base()
    for n in range(12):
        data["observations"].append({"DATE": "2018-01-01", "PATIENT": data["patients"][n]["Id"],
                                     "CODE": "1-1", "VALUE": "Never smoker", "TYPE": "text"})
    data["observations"].append({"DATE": "2018-01-01", "PATIENT": data["patients"][0]["Id"],
                                 "CODE": "1-1", "VALUE": "a one-off note", "TYPE": "text"})
    report = build(data)[0]
    assert reasons(report, "observations", "repaired") == {"rare_text_withheld": 1}


def test_overlapping_queries_cannot_isolate_a_few_patients(build):
    data = fx.base()
    add_patient(data, 600, value="5.75")
    add_patient(data, 601, value="5.75")            # only these two separate > 5.7 from > 5.8
    _, out, _ = build(data)

    def ask(client, value):
        return client.post("/count", json={"lab": {"code": "4548-4", "op": ">", "value": value}}).json()

    client = TestClient(create_app(out))
    assert ask(client, 5.7)["count"] == 22
    assert ask(client, 5.8) == {"suppressed": True, "count": None, "reason": ask(client, 5.8)["reason"]}
    assert ask(TestClient(create_app(out)), 5.8)["suppressed"]     # survives a restart
    assert client.get("/research-question").json()["count"] == 22  # approved question stays open


def test_evidence_ledger_accounts_for_every_patient(build):
    data = fx.base()
    for n in range(500, 512):                       # 12 patients whose eligibility is unknowable
        add_patient(data, n, birth="")
    report, _, _ = build(data)
    assert report["research_question"]["evidence"] == {"eligible": 20, "excluded": 15, "unresolved": 12}


def test_evidence_ledger_is_hidden_when_a_part_is_small(build):
    data = fx.base()
    add_patient(data, 500, birth="")
    assert "evidence" not in build(data)[0]["research_question"]


def test_same_inputs_give_same_fingerprints_and_answer(build, tmp_path):
    first, _, folder = build(fx.base())
    second = run(folder, tmp_path / "again", tmp_path / "key", as_of="2026-12-31")
    for key in ("inputs_sha256", "research_question", "files", "as_of"):
        assert first[key] == second[key]
