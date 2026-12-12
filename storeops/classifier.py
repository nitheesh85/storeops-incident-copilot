"""Explainable rule-based triage: category, priority, safety flag and reasons.

Each decision comes with the signals that caused it, so a reviewer can check
any result by hand. A language model can help when the rules are unsure
(see llm.py) but it is never allowed to lower a safety flag.
"""
import re
from dataclasses import dataclass, field

from . import entities, taxonomy

# (regex, weight). Weights are small integers so the arithmetic is easy to audit.
KEYWORDS = {
    "safety": [
        (r"\bfire\b|\bflames?\b|\bburning smell\b", 7), (r"\bsmok(e|ing)\b", 6),
        (r"\bgas (smell|leak)|smell(s)? (of )?gas|carbon monoxide", 7),
        (r"\b(electric(al)? )?shock(ed)?\b|electrocut", 7), (r"\bspark(s|ing)\b|exposed wir", 6),
        (r"\binjur(y|ed)\b|\bbleed(ing)?\b|ambulance|hospital|\bfaint(ed)?\b|\bpassed out\b", 7),
        (r"\bslipp(ed|ery)|\bfell\b|\bfall(en)?\b|tripped", 4),
        (r"\bburn(ed|t)?\b|\bscald(ed)?\b", 4), (r"chemical spill|toxic|fumes", 6),
        (r"threat|aggressive|robbery|robbed|weapon|harass", 6), (r"broken glass|shattered", 3),
    ],
    "food_safety": [
        (r"\btemperature\b|\btemp\b|\bwarm\b", 3), (r"spoil|rotten|sour(ed)? milk|smells? (sour|off|bad|funny)|tastes? (sour|off)|gone off", 5),
        (r"expired|out of date|past (its )?date|use[- ]by", 5), (r"\bpest|\brats?\b|\bmice\b|\bmouse\b|cockroach|\broach|insects?|\bflies\b|droppings", 5),
        (r"contaminat|cross[- ]contact|allergen|allergic|allergy", 6),
        (r"food poisoning|got sick|sick after|vomit|nausea", 7), (r"\bmou?ld\b", 5), (r"thaw(ed|ing)", 4),
        (r"raw (meat|chicken|egg)|undercooked", 4),
    ],
    "equipment": [
        (r"espresso (machine|maker)|steam wand|portafilter", 4), (r"\bfrother\b|\bgrinder\b|\bblender\b|\boven\b|\bbrewer\b|\btoaster\b", 3),
        (r"\bfreezer\b|\bfridge\b|refrigerator|\bcooler\b|walk[- ]in", 3), (r"ice (machine|maker)|dish ?washer", 3),
        (r"\bmachine\b", 1), (r"error code|jammed|won'?t start|wont start|not heating|not cooling|making (a )?(loud )?noise|grinding noise", 3),
        (r"\bleaking\b|\bleaks\b", 1),
    ],
    "facilities": [
        (r"\ba/?c\b|air con|hvac|heating|\bheater\b|too (hot|cold) (inside|in the store)", 4),
        (r"\broof\b|\bceiling\b|\bfloor(s|ing)?\b|\btiles?\b|\bpaint\b|\bsignage\b|\bsign\b", 3),
        (r"\bsink\b|\btoilet\b|restroom|bathroom|\bdrain\b|\bpipe\b|plumbing|faucet|flood|clogged|no water|water pressure|burst", 4),
        (r"\blights?\b|\blighting\b|\bbulb\b|flicker", 3), (r"\bdoor\b|\block\b|shutter|window|\bgate\b|hinge", 3),
        (r"power (cut|outage|loss)|power is out|power out|no power|\bblackout\b|electricity", 4), (r"\btables?\b|\bchairs?\b|wobbl|patio|furniture", 3), (r"parking|garbage|trash|dumpster|bin overflow", 3),
        (r"\bleak(ing|s)?\b.*\b(roof|ceiling|pipe|sink|toilet)", 2),
    ],
    "it_pos": [
        (r"\bpos\b|\bregisters?\b|\btills?\b|card reader|card machine|terminal", 4),
        (r"\bpayments?\b|card (declin|fail|not)|contactless|\btap to pay|cash only", 4),
        (r"wi-?fi|internet|network|router|\bonline\b|connectivity", 4), (r"\bprinter\b|receipt", 3),
        (r"\btablet\b|mobile order|app order|\bkiosk\b|order screen", 4),
        (r"menu board|\bscreen\b|computer|laptop|(can'?t|cannot|unable to) log ?in|can'?t log ?in|login|password|frozen screen|screen (is )?frozen|software|\bapp\b|scanner|\bsystem (is )?down", 3),
    ],
    "supply": [
        (r"out of|ran out|run(ning)? out|run(ning)? low|low on|shortage|\bstock\b|backorder", 4),
        (r"deliver(y|ed)|\btruck\b|didn'?t arrive|not arrive|missing (order|boxes)|short(ed)? (on|by)", 4),
        (r"\bmilk\b|oat|\bcups?\b|\blids?\b|sleeves?|\bbeans?\b|syrup|pastr(y|ies)|napkins?|\bstraws?\b|sandwich(es)?", 2),
        (r"wrong (item|order)|damaged (box|goods|stock)|inventory", 3),
    ],
    "staffing": [
        (r"call(ed)? in sick|no[- ]?show|didn'?t show|short[- ]?staffed|under ?staffed|\bshifts?\b|\bschedule\b|\bcover(age)?\b", 5),
        (r"\balone\b|only (one|1) (person|barista|staff)|no one (here|to)|nobody (here|to)|manager (is )?(out|absent)|can'?t open (the store|on time)", 4),
        (r"\bbarista\b|\bstaff\b|\bteam member\b|\bemployee\b|\bsupervisor\b", 1),
    ],
}

# Words that mean "this could hurt someone": always a human decision.
SAFETY_CRITICAL = [
    r"\bfire\b|\bflames?\b", r"\bsmok(e|ing)\b", r"gas (smell|leak)|smell(s)? (of )?gas|carbon monoxide",
    r"\bshock(ed)?\b|electrocut", r"\bspark(s|ing)\b|exposed wir", r"\binjur(y|ed)\b|\bbleed(ing)?\b|ambulance|hospital|\bfaint(ed)?\b|\bpassed out\b|\bhurt\b|\bcut (his|her|their|my|a|the) |tripped|slipped and|\bfell\b",
    r"chemical spill|toxic|fumes", r"weapon|robbery|robbed|threat", r"food poisoning|got sick|sick after|vomit|allergic reaction",
]

# Wording that makes an incident more or less urgent.
ESCALATORS = [
    (r"customers? (are )?(waiting|queuing|queueing|complaining|leaving)|\bqueue\b|\bline (is )?(out|long|building)|long line|\brush\b|peak", "customers are affected"),
    (r"\bclosed\b|had to close|closing the store|can'?t open|cannot open|shut (down|the store)", "store cannot trade"),
    (r"\ball (the )?(registers|tills|machines|terminals|payments|stores)|every (register|till|machine|terminal)|completely|\bentire\b|nothing (works|is working)|total (outage|failure)", "whole service is down"),
    (r"\bmultiple\b|\bseveral\b|\bboth\b", "more than one item affected"),
    (r"\burgent\b|\basap\b|\bemergency\b|immediately", "reporter marked it urgent"),
    (r"no power|power (cut|outage|loss)|\bflood(ed|ing)?\b|burst|\bblackout\b", "power or water loss"),
]
REDUCERS = [
    (r"\bminor\b|\bsmall\b|slight(ly)?|cosmetic|\bscratch(ed)?\b|\bchipped\b", "reporter says it is minor"),
    (r"when (you|someone|anyone) (get|has|have|can)|low priority|no rush|whenever|not urgent|at some point", "reporter says it can wait"),
]
CORE_ASSETS = {"espresso machine", "grinder", "freezer", "refrigerator", "ice machine"}
DOWN_WORDS = r"not working|broken|down|dead|stopped|won'?t start|wont start|out of order|failed|failure|leaking|no power|not heating|not cooling|not turning on"

NEGATION = re.compile(r"\b(no|not|isn'?t|aren'?t|without)\s+(a\s+)?(fire|smoke|injur\w*|gas|leak\w*)\b|false alarm|just testing", re.I)


@dataclass
class Triage:
    category: str
    confidence: float
    priority: int
    safety_critical: bool
    scores: dict
    related: list = field(default_factory=list)
    reasons: list = field(default_factory=list)
    assets: list = field(default_factory=list)
    temperature_c: float = None
    revenue_impact: bool = False


def _score(text):
    low = text.lower()
    scores = {}
    for cat, rules in KEYWORDS.items():
        total = 0
        for pattern, weight in rules:
            if re.search(pattern, low):
                total += weight
        scores[cat] = total
    return scores


def classify(text):
    """Return a Triage result for one cleaned report."""
    low = text.lower()
    reasons = []
    scores = _score(text)
    assets = entities.extract_assets(text)
    temp = entities.extract_temperature_c(text)
    negated = bool(NEGATION.search(low))

    # A temperature reading above safe limits is a food-safety event.
    cold_context = bool(re.search(r"fridge|refrigerator|cooler|walk[- ]in|milk|dairy|chilled|display case|chiller|refrigerated|cold room", low))
    freezer_context = "freezer" in low
    temp_excursion = False
    if temp is not None:
        if freezer_context and temp > -10:
            temp_excursion = True
        elif cold_context and temp > 8:
            temp_excursion = True
        if temp_excursion:
            scores["food_safety"] += 6
            reasons.append(f"temperature {temp}C is above the safe limit")

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    (top_cat, top), (_, second) = ranked[0], ranked[1]
    if top == 0:
        return Triage("unknown", 0.0, 3, False, scores, reasons=["no known words matched"], assets=assets, temperature_c=temp)

    margin = (top - second) / top
    strength = min(1.0, top / 5)
    confidence = round(0.5 * strength + 0.5 * margin, 2)
    related = [c for c, s in ranked[1:] if s >= max(3, 0.3 * top)]

    reasons.append(f"matched {taxonomy.CATEGORY_LABELS[top_cat].lower()} wording (score {top})")
    if related:
        reasons.append("also touches " + ", ".join(taxonomy.CATEGORY_LABELS[c].lower() for c in related))

    safety = any(re.search(p, low) for p in SAFETY_CRITICAL) and not negated
    if temp_excursion:
        safety = True
    if safety:
        reasons.append("safety-critical wording: a person must decide")
        if top_cat not in ("safety", "food_safety"):
            top_cat = "food_safety" if temp_excursion else "safety"
            confidence = max(confidence, 0.7)

    # Priority = category baseline, nudged by how the reporter describes impact.
    priority = taxonomy.BASE_PRIORITY[top_cat]
    adjust = 0
    for pattern, why in ESCALATORS:
        if re.search(pattern, low):
            adjust -= 1
            reasons.append(f"{why} (more urgent)")
    adjust = max(adjust, -2)
    if top_cat == "equipment" and CORE_ASSETS & set(assets) and re.search(DOWN_WORDS, low):
        adjust -= 1
        reasons.append("core equipment is down (more urgent)")
    for pattern, why in REDUCERS:
        if re.search(pattern, low):
            adjust += 1
            reasons.append(f"{why} (less urgent)")
            break
    priority = priority + adjust

    revenue = bool(re.search(r"cannot trade|can'?t open|cannot open|\bclosed\b|all (the )?(registers|tills|terminals|payments)|cash only|no power|payments? (are )?(down|failing)|card (readers? )?(down|not working)", low))
    if revenue:
        reasons.append("revenue is affected right now")
    whole_service = any("whole service" in r or "cannot trade" in r for r in reasons)
    # P1 is reserved for safety, or a store that cannot trade / a service that is wholly down.
    priority = min(4, max(1, priority))
    if safety:
        priority = 1
    elif priority == 1 and not (revenue or whole_service):
        priority = 2
    elif top_cat == "safety":
        priority = max(priority, 2)
    return Triage(top_cat, confidence, priority, safety, scores, related, reasons, assets, temp, revenue)
