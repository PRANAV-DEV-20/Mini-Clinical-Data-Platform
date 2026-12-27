"""Turn an RxNorm-style drug description into generic ingredient names."""
import re

BRANDS = {
    "glucophage": ["metformin"], "fortamet": ["metformin"], "glumetza": ["metformin"],
    "riomet": ["metformin"], "janumet": ["metformin", "sitagliptin"],
}
SALTS = {"hydrochloride", "hcl", "sodium", "potassium", "calcium", "sulfate", "succinate",
         "tartrate", "maleate", "besylate", "mesylate", "citrate", "phosphate", "fumarate"}
PREFIX = re.compile(r"^(?:(?:\d+(?:\.\d+)?|hr|ml|mg|actuat|nda\d+|day|pack)\s+)+")
FORMS = re.compile(r"\b(oral|tablet|capsule|solution|injection|injectable|suspension|extended|release)\b.*$")


def ingredients(description: str) -> list[str]:
    text = description.lower()
    brands = re.findall(r"\[([^\]]*)\]", text)
    text = re.sub(r"\[[^\]]*\]|[{}()]", " ", text).strip()
    found = set()
    for part in re.split(r"\s+/\s+", text):
        part = PREFIX.sub("", " ".join(part.split()))
        name = re.split(r"(?<!\S)\d", part)[0]          # Ignore strength/dosage tokens after the ingredient name.
        name = FORMS.sub("", name)
        words = [w for w in name.split() if w not in SALTS]
        name = " ".join(words) or name.strip()
        if name:
            found.update(BRANDS.get(name, [name]))
    for brand in brands:
        found.update(BRANDS.get(brand.strip(), []))
    if re.search(r"\bmetformin\b", description.lower()):
        found.add("metformin")                          # Ensure the study drug is captured even when parsing is ambiguous.
    return sorted(found)
