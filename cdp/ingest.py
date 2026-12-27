"""Stream CSVs into an in-memory staging database. Raw identifiers never touch disk."""
import csv
import hashlib
from pathlib import Path

import pandas as pd

from .config import CHUNK_ROWS, COLUMNS, MAX_RECORD_LINES


class InputError(Exception):
    """The folder cannot be processed safely. Messages never contain cell values."""


def load_table(con, folder: Path, table: str) -> int:
    """Create staging table raw_<table>. Returns the number of data records read."""
    path = folder / f"{table}.csv"
    if not path.is_file():
        raise InputError(f"missing file: {table}.csv")
    required, optional = COLUMNS[table]
    wanted = required + optional
    cols = ", ".join(f'"{c}" VARCHAR' for c in wanted)
    con.execute(f"CREATE TABLE raw_{table} (line BIGINT, row_hash VARCHAR, {cols})")

    with open(path, encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.reader(handle)
        header = [h.strip().lower() for h in next(reader, [])]
        missing = [c for c in required if c not in header]
        if missing:
            raise InputError(f"{table}.csv is missing columns: {', '.join(missing)}")
        index = [header.index(c) if c in header else None for c in wanted]
        batch, total, last_line = [], 0, reader.line_num
        try:
            for record in reader:
                line, span = last_line + 1, reader.line_num - last_line
                last_line = reader.line_num
                if span > MAX_RECORD_LINES:
                    raise InputError(f"{table}.csv line {line}: unbalanced quote")
                if not record:
                    continue  # completely empty line, not a record
                total += 1
                if len(record) != len(header) or any("\ufffd" in v for v in record):
                    con.execute("INSERT INTO ledger VALUES (?, ?, 'rejected', 'malformed_row')",
                                [table, line])
                    continue
                digest = hashlib.blake2b("\x1f".join(record).encode(), digest_size=16).hexdigest()
                batch.append([line, digest] + ["" if i is None else record[i].strip() for i in index])
                if len(batch) >= CHUNK_ROWS:
                    _flush(con, table, wanted, batch)
        except csv.Error:
            raise InputError(f"{table}.csv line {last_line + 1}: unreadable CSV") from None
        _flush(con, table, wanted, batch)
    return total


def _flush(con, table, wanted, batch):
    if not batch:
        return
    frame = pd.DataFrame(batch, columns=["line", "row_hash"] + wanted)
    con.register("chunk", frame)
    con.execute(f"INSERT INTO raw_{table} SELECT * FROM chunk")
    con.unregister("chunk")
    batch.clear()
