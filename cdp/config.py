"""Every rule constant lives here, so a rule change is a one-line change."""

FILES = ("patients", "conditions", "medications", "observations")

# table -> (required columns, optional columns). Anything else in a file is never loaded.
COLUMNS = {
    "patients": (["id", "birthdate"],
                 ["gender", "ssn", "drivers", "passport", "first", "middle", "last", "maiden", "address"]),
    "conditions": (["start", "patient", "code"], ["stop"]),
    "medications": (["start", "patient", "code", "description"], ["stop"]),
    "observations": (["date", "patient", "code", "value", "units"], ["type"]),
}
# Patient columns whose values must never appear in any output.
IDENTIFIER_COLUMNS = ["id", "ssn", "drivers", "passport", "first", "middle", "last", "maiden", "address"]

DIABETES_SNOMED = "44054006"
HBA1C_LOINC = "4548-4"
HBA1C_RANGE = (2.0, 25.0)          # outside this a "%" value is treated as mislabelled
IFCC_SLOPE, IFCC_INTERCEPT = 0.09148, 2.152   # NGSP % = 0.09148 * mmol/mol + 2.152

# Same scale, different label: (LOINC or "*", written unit, correct unit, only if value is below).
# The number is not changed. Globulin labelled g/L with values under 10 is really g/dL
# (2 to 4 g/dL is 20 to 40 g/L); a true g/L value is left alone and converted normally.
UNIT_RELABELS = [
    ("*", "[iU]/L", "U/L", None),
    ("33914-3", "mL/min", "mL/min/{1.73_m2}", None),
    ("10834-0", "g/L", "g/dL", 10),
]

# Analyte-independent conversions only (mmol/L <-> mg/dL depends on the molecule, so it is not here).
UNIT_FACTORS = {
    ("g/dL", "g/L"): 10, ("g/L", "g/dL"): 0.1,
    ("mg/dL", "g/L"): 0.01, ("g/L", "mg/dL"): 100,
    ("g/dL", "mg/dL"): 1000, ("mg/dL", "g/dL"): 0.001,
    ("[lb_av]", "kg"): 0.45359237, ("kg", "[lb_av]"): 2.2046226218,
    ("[in_i]", "cm"): 2.54, ("cm", "[in_i]"): 0.3937007874,
}

MIN_COUNT = 10        # counts below this are refused
AGE_CAP = 90          # ages are top-coded
MAX_SHIFT_DAYS = 365
CHUNK_ROWS = 100_000
MAX_RECORD_LINES = 5  # a record longer than this means an unbalanced quote: stop, do not swallow rows
