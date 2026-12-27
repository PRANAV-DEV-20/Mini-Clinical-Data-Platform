# Mini Clinical Data Platform: design note
YOUR NAME  ·  YOUR REPO LINK  ·  Dumroo Hackathon 2026, Problem 3

**Answer: 66 of 3,539 patients. Eligible 66, excluded 3,473, unresolved 0. A second script that shares no code with the pipeline also gets 66.**

## How it works
Four CSVs → checked and cleaned in memory → patient IDs replaced → dates shifted → leak check → one DuckDB store → counts only. One command runs it on any folder with the same layout. The same files, key and --as-of date give the same result; input fingerprints are saved in report.json.

| Case | Rule | On the real data |
|---|---|---|
| Repeated rows | Remove only exact copies; similar events may be real | 1,249 removed |
| Unit labels | Fix a wrong label only by a written rule; never change these numbers | 27,443 fixed |
| Stop before start | Keep the row, blank the stop date | 70 fixed |
| Unknown patient, bad date or unit | Reject, with file, line and reason | 0 rejected |
| Dates | Use the calendar date as written; HbA1c must be on a later day | Applied |

## Privacy
Names, addresses and ID numbers are never stored; patient IDs become keyed (HMAC) pseudonyms. Raw data stays in memory. The run publishes nothing if a known identifier is found in the output.

Counts under 10, or leaving fewer than 10 others, are refused. The API also refuses an answer that differs from an earlier one by 1 to 9 patients. It compares two answers at a time, so three or more could still leak; real use would also need approved queries, added noise and login.


## What we added
Evidence counts: every patient is eligible, excluded or unresolved, so “no” is not confused with “cannot tell”. Small parts are hidden. Idea: an AI-assisted planning note.

Ages are worked out before dates are shifted, because a shift across 29 February can move someone across 18.

New questions are a short JSON query (diagnosis, drug, lab, age); no code change.


## Limits and what we left out
Pseudonymous is not anonymous. Shifted dates are still exact days. No login or TLS; runs on localhost. Drug names come from text rules, not an RxNorm lookup. Unit fixes were written from this dataset.

Left out: web front end, PostgreSQL, FHIR, federation, chat or voice features. The brief needs none, and each is more to secure and prove.


## AI log
Used for: reading the brief, design, code, tests and this note (Claude; an earlier AI planning note too).

It got wrong: a missing birth date became age 90; the “most common unit” rule rejected 14,670 good rows and multiplied 10 globulin values by 10; a bound could show a count under 10; removed text was not recorded. All fixed and tested.

Changed or rejected: dropped voice consultation, AI agents and LLM-written SQL from early ideas. [ADD YOUR OWN LINE]
