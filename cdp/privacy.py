"""Keyed pseudonyms, date shifting and the output leak gate."""
import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path

from .config import IDENTIFIER_COLUMNS, MAX_SHIFT_DAYS

WORD = re.compile(r"[a-z0-9\-]+")


def load_key(key_file: Path) -> bytes:
    """CDP_KEY env var wins; otherwise a random key is created once, outside the output folder."""
    if os.environ.get("CDP_KEY"):
        key = os.environ["CDP_KEY"].encode()
    else:
        if not key_file.exists():
            key_file.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(secrets.token_hex(32).encode())
        key = key_file.read_bytes().strip()
    if len(key) < 32:
        raise ValueError("pseudonym key must be at least 32 characters")
    return key


def pseudonym(key: bytes, patient_id: str) -> str:
    return "P" + hmac.new(key, b"id:" + patient_id.encode(), hashlib.sha256).hexdigest()[:20]


def shift_days(key: bytes, patient_id: str) -> int:
    """Per-patient offset in [-365, 365] excluding 0, the same across all files."""
    digest = hmac.new(key, b"shift:" + patient_id.encode(), hashlib.sha256).digest()
    n = int.from_bytes(digest[:8], "big") % (2 * MAX_SHIFT_DAYS)
    return n - MAX_SHIFT_DAYS if n < MAX_SHIFT_DAYS else n - MAX_SHIFT_DAYS + 1


class LeakGate:
    """Knows every raw identifier (in memory only) and says whether a string contains one."""

    def __init__(self, con):
        self.words, self.phrases = set(), set()
        self.allowed = set()    # Drug names shared by many patients are allowed to pass the leak gate.
        cols = ", ".join(f'"{c}"' for c in IDENTIFIER_COLUMNS)
        for row in con.execute(f"SELECT {cols} FROM raw_patients").fetchall():
            for value in row:
                value = (value or "").lower().strip()
                if len(value) < 4:
                    continue
                (self.words if WORD.fullmatch(value) else self.phrases).add(value)

    def leaks(self, text: str) -> bool:
        text = text.lower()
        return (not self.words.isdisjoint(set(WORD.findall(text)) - self.allowed)
                or any(p in text for p in self.phrases))
