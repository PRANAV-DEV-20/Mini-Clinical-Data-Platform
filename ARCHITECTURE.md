# Architecture

**In one line:** four raw CSV files go in, one de-identified store is built, and only patient counts come out.

## 1. System architecture

```mermaid
flowchart LR
    CSV[("4 raw CSV files")] --> ING
    KEY["Secret key<br/>(kept outside output)"] --> DEID

    subgraph MEM["In memory only: raw identifiers"]
        ING["Ingest"] --> CLEAN["Clean and validate"] --> DEID["De-identify<br/>and leak check"]
    end

    DEID --> DB[("research.duckdb")]
    DEID --> REP["report.json<br/>rejections.csv"]

    DB --> QUERY["Query layer<br/>small-count suppression"]
    QUERY --> GUARD["Overlap guard"] --> API["HTTP API<br/>for researchers"]
    QUERY --> CLI["Command line<br/>for the data steward"]
```

| Part | What it does | Code |
|---|---|---|
| Ingest | Reads the files row by row and logs broken rows | `cdp/ingest.py` |
| Clean and validate | Applies the data rules and records each affected row | `cdp/rules.py`, `cdp/drugs.py` |
| De-identify | Pseudonyms, date shift, identifier check | `cdp/privacy.py` |
| Publish | Writes the store only if every check passes | `cdp/pipeline.py` |
| Query layer | Counts patients and hides small groups | `cdp/query.py` |
| Overlap guard | Refuses answers that differ by only a few patients | `cdp/guard.py` |
| API | Returns counts and keeps an audit log | `cdp/api.py` |

## 2. Data pipeline

```mermaid
flowchart TD
    A["Read a row"] --> B{"Readable and<br/>not an exact copy?"}
    B -- No --> LOG["Record file, line<br/>and reason"]
    B -- Yes --> C{"Required fields present and<br/>patient known?"}
    C -- No --> LOG
    C -- Yes --> D{"Date, value and<br/>unit valid?"}
    D -- No --> LOG
    D -- Yes --> E["Standardise dates,<br/>drug names and units"]
    E --> F["Calculate age from<br/>the true dates"]
    F --> G["Shift dates and replace<br/>patient ID"]
    G --> H{"Any identifier left<br/>after redaction?"}
    H -- Yes --> STOP["Stop: publish nothing"]
    H -- No --> I[("Publish the store")]
```

The diagram shows the usual path. Some problems are repaired instead of rejected: for example, a stop
date before the start date is blanked and the row is kept. Every repair is recorded too.

**Row accounting:** for each file, `read = kept + rejected + removed`. The run fails if this does not hold.

## 3. How a research question is answered

```mermaid
flowchart TD
    A["All patients"] --> B["Diabetes<br/>SNOMED 44054006"]
    B --> C["First metformin<br/>start date"]
    C --> D["Aged 18 or over<br/>on that date"]
    D --> E["HbA1c above 5.7%<br/>on a later day"]
    E --> F{"Count or remainder<br/>under 10?"}
    F -- Yes --> G["Refuse"]
    F -- No --> H["Return the count, evidence split<br/>and integrity status"]
```

Over the API, the overlap guard also refuses a count that is too close to an earlier one.

**Evidence split:** each patient is *eligible*, *excluded* or *unresolved* (a rejected or missing
record means we cannot tell). The split is hidden if any part is between 1 and 9.

## 4. Key design choices

| Choice | Reason |
|---|---|
| Raw data is staged in memory | Identifiers are not written to the output |
| Keyed pseudonyms (HMAC) | Stable across runs, with no mapping table to protect |
| Age calculated before date shifting | Shifting cannot move someone across the age of 18 |
| Fixed rules, no AI inside the pipeline | The same input gives the same result, and each rule can be tested |
| One DuckDB file | Simple to run on one machine |

## 5. Result on the challenge data

66 of 3,539 patients. `crosscheck.py`, which shares no code with the pipeline, also returns 66.

## 6. Boundaries

The store is pseudonymised, not anonymous. The API has no login and is meant to run locally. The overlap
guard compares two answers at a time.
