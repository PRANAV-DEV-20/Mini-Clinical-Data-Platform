"""Every rule constant lives here, so a rule change is a one-line change."""

FILES = ("patients", "conditions", "medications", "observations")

# Per-table schema: (required columns, optional columns). Other columns are ignored.
COLUMNS = {
    "patients": (["id", "birthdate"],
                 ["gender", "ssn", "drivers", "passport", "first", "middle", "last", "maiden", "address"]),
    "conditions": (["start", "patient", "code"], ["stop"]),
    "medications": (["start", "patient", "code", "description"], ["stop"]),
    "observations": (["date", "patient", "code", "value", "units"], ["type"]),
}
# Direct patient identifiers that must never appear in published outputs.
IDENTIFIER_COLUMNS = ["id", "ssn", "drivers", "passport", "first", "middle", "last", "maiden", "address"]

DIABETES_SNOMED = "44054006"
HBA1C_LOINC = "4548-4"
HBA1C_RANGE = (2.0, 25.0)          # Percent HbA1c outside this range is treated as implausible or mislabelled.
IFCC_SLOPE, IFCC_INTERCEPT = 0.09148, 2.152   # IFCC mmol/mol to NGSP percent: % = 0.09148 * mmol/mol + 2.152.

# Unit label fixes for the same measurement scale: (LOINC or "*", written unit, corrected unit, optional upper bound).
# The numeric value is unchanged. For example, globulin labelled g/L below 10 is typically g/dL; true g/L values are left for normal conversion.
UNIT_RELABELS = [
    ("*", "[iU]/L", "U/L", None),
    ("33914-3", "mL/min", "mL/min/{1.73_m2}", None),
    ("10834-0", "g/L", "g/dL", 10),
]

# Analyte-independent unit conversions only. Molecule-specific conversions (for example mmol/L <-> mg/dL) are intentionally excluded.
UNIT_FACTORS = {
    ("g/dL", "g/L"): 10, ("g/L", "g/dL"): 0.1,
    ("mg/dL", "g/L"): 0.01, ("g/L", "mg/dL"): 100,
    ("g/dL", "mg/dL"): 1000, ("mg/dL", "g/dL"): 0.001,
    ("[lb_av]", "kg"): 0.45359237, ("kg", "[lb_av]"): 2.2046226218,
    ("[in_i]", "cm"): 2.54, ("cm", "[in_i]"): 0.3937007874,
}

MIN_COUNT = 10        # Minimum cell count; smaller groups and complements are suppressed.
AGE_CAP = 90          # Ages are top-coded to limit re-identification risk.
MAX_SHIFT_DAYS = 365
CHUNK_ROWS = 100_000
MAX_RECORD_LINES = 5  # Records spanning more lines indicate an unbalanced quote; fail instead of silently dropping rows.
