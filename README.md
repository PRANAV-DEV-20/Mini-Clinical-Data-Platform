# Mini Clinical Data Platform

Four raw CSVs in, one de-identified DuckDB store out, queried only through counts.

See [ARCHITECTURE.md](ARCHITECTURE.md) for diagrams of the system and data pipeline.

## Setup (Python 3.11+, about 4 GB free RAM)

    python -m venv .venv
    source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
    pip install -r requirements-dev.txt

## Run: one command

    python -m cdp run --data path/to/coherent-clinical-data-csv

Writes `out/`: `research.duckdb` (de-identified), `report.json` (rows read, kept, rejected, repaired
per rule, plus the research answer) and `rejections.csv` (file, line number, action, reason; no values).
The pseudonym key is created once at `.secrets/pseudonym.key` (or set `CDP_KEY`). Never submit it.

## Verify, query, demo

    python crosscheck.py --data <folder>      # independent stdlib answer; should equal the pipeline's
    python -m cdp ask                         # the research question
    python -m cdp count '{"diagnosis": "44054006"}'
    python -m cdp serve                       # http://127.0.0.1:8000/docs
    python -m demo.bad_inputs --data <folder> # bad rows, singling-out query, date-shift check
    python -m pytest -q

On Windows PowerShell, use `python -m cdp serve` and the /docs page for custom queries (quoting differs).

Each answer also splits all patients into `eligible` (qualifies whatever the rejected rows say),
`excluded` and `unresolved`. `report.json` records a SHA-256 of each input file and the `as_of` date:
same files, key and `--as-of` give the same result.

## Rules

| Case | Action |
|---|---|
| Wrong field count or undecodable bytes | reject `malformed_row` |
| Unbalanced quote, missing file or required column | stop; nothing is published |
| Identical row | remove all but first, `exact_duplicate` |
| Same patient Id, different birth date | reject all, `conflicting_patient_record`; same birth date keeps one |
| Blank patient / date / code / value / drug name | reject `blank_*` |
| Patient not in patients.csv (or itself rejected) | reject `unknown_patient` |
| Impossible, future or pre-birth date | reject |
| Date vs timestamp | keep the calendar date as written; no time-zone conversion |
| Bad STOP, or STOP before START | keep row, blank the STOP |
| Blank or invalid birth date | keep patient, age unknown (never counted as adult) |
| HbA1c unit | `%` kept; `mmol/mol` converted (0.09148x + 2.152); anything else rejected |
| HbA1c outside 2 to 25 % | reject `implausible_hba1c` |
| `[iU]/L`; eGFR `mL/min`; globulin `g/L` under 10 | same scale, label corrected, number unchanged (`unit_relabelled`) |
| Other lab units | one unit per code (most common); safe conversions, else `unit_mismatch` |
| Drug names | generic ingredients parsed from the description; a few brand aliases |
| Text results | kept only if at least 10 patients share the exact text; otherwise row kept, text blanked (`rare_text_withheld`) |
| Blank STOP | means ongoing; row kept |
| Names, addresses, ID numbers | never copied to the store; patient ID replaced by a stable pseudonym |

Each dropped row gets the first reason that applies, and the run fails unless
read = kept + rejected + removed.

## Query API

`POST /count` accepts only: `diagnosis` (SNOMED), `drug` (generic), `lab` {code, op, value to 1 decimal},
`min_age_at_first_drug`, `lab_after_first_drug`. A count is refused when the group **or the rest of
the patients** is under 10. The HTTP API also refuses a cohort that differs from an earlier released
one by 1 to 9 patients (`cdp/guard.py`). The local CLI is the data steward's tool and does not.

Data: Coherent Data Set, MITRE, CC BY 4.0. Data files are not included.

## Engineering areas covered

| Area | What is done | Where to look |
|---|---|---|
| Data quality | Reason code for every rejected or changed row; rows must reconcile | `cdp/rules.py`, `rejections.csv` |
| Privacy controls | Keyed pseudonyms, leak check, small-count and overlap refusal (not a compliance certification) | `cdp/privacy.py`, `cdp/guard.py` |
| Backend design | Staging, rules, store and count-only API kept in separate modules | `cdp/pipeline.py`, `cdp/api.py` |
| Reliability | Atomic publish, input fingerprints, tests, second independent count | `tests/`, `crosscheck.py` |

## Bugs found and fixed

| Bug | How it was found | Fix |
|---|---|---|
| Valid lab rows rejected (14,670) and 10 globulin values multiplied by 10 | Rejection counts on the real data, then a per-unit table | Written relabel rules that leave the number unchanged |
| Missing birth date treated as age 90 | A failing test: DuckDB `least()` ignores NULL | Handle unknown birth date first |
| A range could show a count under 10 | Code review while building the demo | Each shown number must pass suppression |
| Blanked text was not recorded | Comparing the work with the brief | Logged as `rare_text_withheld` |
| `--out` could delete an unrelated folder | Code review | Only folders created by the pipeline are replaced |
| A patient named like a drug would erase the drug | Code review | Names shared by 10 or more patients are kept |
