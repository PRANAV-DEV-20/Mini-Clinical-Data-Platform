"""Small, obviously fake data in the same layout as the real files. Used by tests only."""
import csv
import datetime as dt
import random
import uuid

P = ["Id", "BIRTHDATE", "DEATHDATE", "SSN", "DRIVERS", "PASSPORT", "PREFIX", "FIRST", "LAST",
     "MAIDEN", "GENDER", "ADDRESS", "CITY", "ZIP"]
C = ["START", "STOP", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION"]
M = ["START", "STOP", "PATIENT", "PAYER", "ENCOUNTER", "CODE", "DESCRIPTION", "BASE_COST"]
O = ["DATE", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"]
METFORMIN = "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet"


def patient(n, birth="1970-05-20"):
    return {"Id": str(uuid.UUID(int=n + 1)), "BIRTHDATE": birth, "SSN": f"999-00-{n:04d}",
            "DRIVERS": f"S9999{n:05d}", "PASSPORT": f"X{n:08d}X", "FIRST": f"Fakefirst{n}",
            "LAST": f"Fakelast{n}", "GENDER": "F" if n % 2 else "M", "ADDRESS": f"{n + 100} Nowhere Lane",
            "CITY": "Testville", "ZIP": "00000"}


def diagnosis(pid, start="2001-01-01"):
    return {"START": start, "PATIENT": pid, "CODE": "44054006", "DESCRIPTION": "Diabetes"}


def metformin(pid, start="2015-03-10T08:00:00Z", name=METFORMIN):
    return {"START": start, "PATIENT": pid, "CODE": "860975", "DESCRIPTION": name}


def hba1c(pid, date="2016-01-01T09:00:00Z", value="7.1", units="%"):
    return {"DATE": date, "PATIENT": pid, "CODE": "4548-4", "DESCRIPTION": "Hemoglobin A1c",
            "VALUE": value, "UNITS": units, "TYPE": "numeric"}


def base(members=20, others=15):
    """`members` patients satisfy the research question, `others` do not."""
    data = {"patients": [], "conditions": [], "medications": [], "observations": []}
    for n in range(members + others):
        p = patient(n)
        data["patients"].append(p)
        data["conditions"].append(diagnosis(p["Id"]))
        data["medications"].append(metformin(p["Id"]))
        data["observations"].append(hba1c(p["Id"], value="7.1" if n < members else "5.2"))
    return data


def write(folder, data):
    folder.mkdir(parents=True, exist_ok=True)
    for name, header in zip(("patients", "conditions", "medications", "observations"), (P, C, M, O)):
        with open(folder / f"{name}.csv", "w", newline="") as handle:
            writer = csv.DictWriter(handle, header, restval="")
            writer.writeheader()
            writer.writerows(data[name])
    return folder


def big(folder, patients=3539, conditions=35874, medications=371210, observations=1480409):
    """Random data at the brief's row counts, for timing only."""
    rnd = random.Random(7)
    people = [patient(n, f"{rnd.randint(1930, 2005)}-0{rnd.randint(1, 9)}-1{rnd.randint(0, 9)}")
              for n in range(patients)]
    ids = [p["Id"] for p in people]

    def when():
        return (dt.date(2006, 1, 1) + dt.timedelta(rnd.randrange(6000))).isoformat()

    drugs = [METFORMIN, "Lisinopril 10 MG Oral Tablet", "Simvastatin 20 MG Oral Tablet"]
    data = {
        "patients": people,
        "conditions": (diagnosis(rnd.choice(ids), when()) for _ in range(conditions)),
        "medications": (metformin(rnd.choice(ids), when() + "T08:00:00Z", rnd.choice(drugs))
                        for _ in range(medications)),
        "observations": (hba1c(rnd.choice(ids), when() + "T09:00:00Z", f"{rnd.uniform(4, 9):.2f}")
                         for _ in range(observations)),
    }
    return write(folder, data)
