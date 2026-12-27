"""Break the pipeline on purpose, using a copy of a real data folder.

python -m demo.bad_inputs --data <folder>
The copy holds raw identifiers, so it lives in a temporary folder that is deleted on exit."""
import argparse
import csv
import json
import shutil
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from cdp.api import create_app
from cdp.config import FILES
from cdp.pipeline import run


def append(path, values):
    """Append one row, filling only the named columns, in the file's own column order."""
    with open(path, encoding="utf-8-sig", newline="") as handle:
        header = next(csv.reader(handle))
    with open(path, "rb+") as handle:
        handle.seek(-1, 2)
        if handle.read(1) != b"\n":
            handle.write(b"\n")
    with open(path, "a", newline="") as handle:
        csv.writer(handle).writerow([values.get(h.upper(), "") for h in header])


def break_every_prescription(source, target):
    """Copy medications.csv and give every patient one extra metformin row with an impossible date."""
    shutil.copy(source / "medications.csv", target / "medications.csv")
    with open(source / "patients.csv", encoding="utf-8-sig", newline="") as handle:
        ids = [{k.upper(): v for k, v in row.items()}["ID"] for row in csv.DictReader(handle)]
    path = target / "medications.csv"
    with open(path, encoding="utf-8-sig", newline="") as handle:
        header = next(csv.reader(handle))
    with open(path, "rb+") as handle:
        handle.seek(-1, 2)
        if handle.read(1) != b"\n":
            handle.write(b"\n")
    with open(path, "a", newline="") as handle:
        writer = csv.writer(handle)
        for patient_id in ids:
            row = {"PATIENT": patient_id, "CODE": "860975", "START": "2001-02-30T00:00:00Z",
                   "DESCRIPTION": "Metformin hydrochloride 500 MG Oral Tablet"}
            writer.writerow([row.get(h.upper(), "") for h in header])


def first_row(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return {k.upper(): v for k, v in next(csv.DictReader(handle)).items()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, type=Path)
    source = parser.parse_args().data
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        clean = run(source, tmp / "clean", tmp / "key")
        shutil.copytree(source, tmp / "dirty", ignore=lambda d, names: [
            n for n in names if n not in {f"{f}.csv" for f in FILES}])
        person = first_row(tmp / "dirty" / "patients.csv")
        obs = tmp / "dirty" / "observations.csv"
        lab = {"PATIENT": person["ID"], "CODE": "4548-4", "DESCRIPTION": "injected",
               "TYPE": "numeric", "VALUE": "9.9", "UNITS": "%", "DATE": "2019-01-01T00:00:00Z"}
        append(obs, lab | {"UNITS": "mg/dL"})
        append(obs, lab | {"DATE": "2019-02-30T00:00:00Z"})
        append(obs, lab | {"PATIENT": "not-a-real-patient"})
        append(tmp / "dirty" / "medications.csv",
               {"PATIENT": person["ID"], "CODE": "1", "START": "2019-01-01T00:00:00Z",
                "DESCRIPTION": f"Drug for {person.get('FIRST', '')} {person.get('SSN', '')} 5 MG"})
        dirty = run(tmp / "dirty", tmp / "out", tmp / "key")

        print("\n=== bad rows 1-3: wrong unit, impossible date, unknown patient ===")
        before = clean["files"]["observations"].get("rejected", {})
        after = dirty["files"]["observations"].get("rejected", {})
        for reason in sorted(set(before) | set(after)):
            added = after.get(reason, 0) - before.get(reason, 0)
            if added:
                print(f"  rejected +{added}: {reason}")
        print("\n=== bad row 4: name and SSN typed into a drug field ===")
        print(f"  strings redacted: {dirty['redacted_strings']}, leak check: {dirty['leak_check']}")

        client = TestClient(create_app(tmp / "out"))
        print("\n=== query 5: built to single out one patient ===")
        probe = {"lab": {"code": "4548-4", "op": ">", "value": 24.9}}
        print(f"  {json.dumps(probe)}\n  -> {client.post('/count', json=probe).json()}")
        print("\n=== query 6: asking for a patient id ===")
        print(f"  -> HTTP {client.post('/count', json={'patient': person['ID']}).status_code} (no such filter)")
        print("\n=== overlapping queries: nudge the threshold to isolate a few patients ===")
        shown = client.get("/research-question").json().get("count")
        print(f"  HbA1c > 5.7  -> {shown}")
        for tenths in range(58, 251):
            query = {"diagnosis": "44054006", "drug": "metformin", "min_age_at_first_drug": 18,
                     "lab": {"code": "4548-4", "op": ">", "value": tenths / 10},
                     "lab_after_first_drug": True}
            answer = client.post("/count", json=query).json()
            if answer["suppressed"]:
                print(f"  HbA1c > {tenths / 10}  -> REFUSED: {answer['reason']}")
                break
            if answer["count"] != shown:          # print only when the answer moves
                shown = answer["count"]
                print(f"  HbA1c > {tenths / 10}  -> {shown}")

        break_every_prescription(source, tmp / "dirty")
        broken = run(tmp / "dirty", tmp / "broken", tmp / "key")
        print("\n=== cohort integrity: a prescription feed sends impossible dates ===")
        print(f"  extra rows rejected: {broken['files']['medications']['rejected']}")
        print(f"  before: {clean['research_question']}")
        print(f"  after:  {broken['research_question']}")
        print("  The count is unchanged, but the answer now warns that it may be incomplete.")

        unshifted = run(source, tmp / "noshift", tmp / "key", shift=False)
        print("\n=== date shifting ===")
        print(f"  shifted:   {clean['research_question'].get('count')}")
        print(f"  unshifted: {unshifted['research_question'].get('count')}")
        print("\n=== research question ===")
        print(f"  clean data: {clean['research_question']}")
        print(f"  with bad rows: {dirty['research_question']}")


if __name__ == "__main__":
    main()
