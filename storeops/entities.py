"""Pull structured facts out of a free-text report: store, asset, temperature."""
import re

ASSETS = [
    ("espresso machine", r"espresso (machine|maker)|steam wand|portafilter"),
    ("grinder", r"\bgrinder\b"),
    ("blender", r"\bblender\b"),
    ("oven", r"\b(oven|toaster oven|warmer)\b"),
    ("freezer", r"\bfreezer\b"),
    ("refrigerator", r"\b(fridge|refrigerator|cooler|walk[- ]in)\b"),
    ("ice machine", r"\bice (machine|maker)\b"),
    ("dishwasher", r"\bdish ?washer\b"),
    ("brewer", r"\b(brewer|drip coffee|batch brew)\b"),
    ("POS terminal", r"\b(pos|register|till|terminal|card reader|card machine)s?\b"),
    ("network", r"\b(wi-?fi|internet|network|router)\b"),
    ("printer", r"\b(printer|receipt printer)\b"),
    ("mobile order tablet", r"\b(tablet|mobile order|app order)s?\b"),
    ("HVAC", r"\b(a/?c|air con(ditioning)?|hvac|heating|heater)\b"),
    ("plumbing", r"\b(sink|toilet|drain|pipe|plumbing|faucet|tap water)\b"),
    ("lighting", r"\b(light|lights|lighting|lamp|bulb)s?\b"),
    ("door", r"\b(door|lock|shutter|gate)\b"),
]

_STORE_RE = re.compile(r"(?:\bstore|\bshop|\blocation|\bloc|#|\bS-)\s*#?\s*(\d{2,4})\b", re.I)
_TEMP_RE = re.compile(r"(-?\d{1,2}(?:\.\d)?)\s?(?:°|degrees?|deg)?\s?(c|celsius|f|fahrenheit)\b", re.I)


def extract_store(text):
    m = _STORE_RE.search(text)
    return m.group(1).zfill(4) if m else None


def extract_assets(text):
    low = text.lower()
    found = []
    for name, pattern in ASSETS:
        if re.search(pattern, low):
            found.append(name)
    return found


def extract_temperature_c(text):
    """Return the first temperature mentioned, converted to Celsius, or None."""
    m = _TEMP_RE.search(text)
    if not m:
        return None
    value = float(m.group(1))
    if m.group(2).lower().startswith("f"):
        value = (value - 32) * 5 / 9
    return round(value, 1)


_PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\s-]?){9,13}(?!\d)")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def redact_pii(text):
    """Mask phone numbers and emails before anything is stored or shared."""
    text = _EMAIL_RE.sub("[email]", text)
    return _PHONE_RE.sub("[phone]", text)
