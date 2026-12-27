"""Second, independent answer to the research question: standard library only, reads the raw CSVs.
Shares no code with cdp/. Usage: python crosscheck.py --data <folder>"""
import argparse
import csv
import datetime as dt
from pathlib import Path


def rows(folder, name):
    with open(folder / f"{name}.csv", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            yield {k.strip().upper(): (v or "").strip() for k, v in row.items() if k}


def day(text):
    try:
        return dt.date.fromisoformat(text[:10])
    except ValueError:
        return None


def answer(folder: Path) -> int:
    born = {r["ID"]: day(r["BIRTHDATE"]) for r in rows(folder, "patients")}
    diabetic = {r["PATIENT"] for r in rows(folder, "conditions")
                if r["CODE"] == "44054006" and day(r["START"])}
    first = {}
    for r in rows(folder, "medications"):
        start = day(r["START"])
        if start and "metformin" in r["DESCRIPTION"].lower():
            first[r["PATIENT"]] = min(start, first.get(r["PATIENT"], start))
    high = set()
    for r in rows(folder, "observations"):
        pid = r["PATIENT"]
        if r["CODE"] != "4548-4" or r["UNITS"] != "%" or pid not in first:
            continue
        taken = day(r["DATE"])
        try:
            value = float(r["VALUE"])
        except ValueError:
            continue
        if taken and taken > first[pid] and value > 5.7:
            high.add(pid)

    def adult(pid):
        b, s = born.get(pid), first[pid]
        return b is not None and s.year - b.year - ((s.month, s.day) < (b.month, b.day)) >= 18

    return sum(1 for pid in high if pid in diabetic and pid in born and adult(pid))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, type=Path)
    n = answer(parser.parse_args().data)
    print(n if n >= 10 else "suppressed (fewer than 10)")
