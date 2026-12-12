"""Synthetic demo data for a fictional café chain. Not real incidents."""
import random
from datetime import timedelta

from . import workflow
from .storage import parse, utcnow

TEMPLATES = {
    "equipment": [
        "Espresso machine at store {s} is leaking water underneath, steam wand also weak",
        "Grinder making a loud grinding noise and the shots are coming out slow, store {s}",
        "Freezer is not cooling properly, ice cream is soft, store {s}",
        "Ice machine stopped making ice, store {s}",
        "Dishwasher won't start, error code E4 on the display",
        "Blender jammed and smells hot, store {s}",
        "Oven not heating, pastries are not warming up, queue is building at store {s}",
        "Brewer is dripping and the batch coffee is weak, store {s}, minor",
    ],
    "facilities": [
        "Toilet is clogged and water is on the floor in the restroom at store {s}",
        "Air conditioning is not cooling, store is very hot inside, store {s}",
        "Light bulb flickering over the seating area, store {s}, no rush",
        "Front door lock is sticking and the door will not close properly, store {s}",
        "Water leaking from the ceiling near the pickup counter at store {s}",
        "Power cut in the back of house, some lights are out at store {s}",
        "Sink drain is slow and clogged, store {s}",
        "Floor tile cracked near the entrance, store {s}, cosmetic",
    ],
    "it_pos": [
        "Card reader declined every card at register 2, store {s}",
        "POS terminal frozen on the payment screen, store {s}",
        "Mobile order tablet is offline and orders are not arriving, store {s}",
        "Receipt printer jammed and not printing, store {s}",
        "Wifi keeps dropping and the registers show offline, store {s}",
        "Cannot log in to the system on the back office computer at store {s}",
    ],
    "supply": [
        "We ran out of oat milk and cups at store {s}, delivery did not arrive",
        "Short on beans for tomorrow, count says two bags left, store {s}",
        "Delivery had missing boxes, no syrup at all, store {s}",
        "Wrong items delivered today, got napkins instead of lids, store {s}",
        "Low on sleeves and straws, store {s}, whenever you can",
        "Damaged boxes of pastries arrived at store {s}",
    ],
    "staffing": [
        "Barista called in sick and I'm alone on the morning shift at store {s}",
        "Two team members are no-shows today, store {s} is short staffed for the lunch rush",
        "Need cover for the evening shift tomorrow at store {s}",
        "Shift lead is out and nobody here can close the store {s}",
    ],
    "food_safety": [
        "Milk in the fridge tastes sour and smells off at store {s}",
        "Found expired sandwiches past the use by date in the display, store {s}",
        "Saw a mouse near the dry storage at store {s}",
        "Fridge temperature reads 11 C, dairy is warm, store {s}",
        "Customer says she felt sick after a sandwich, store {s}",
    ],
    "safety": [
        "A customer slipped on the wet floor and hurt their ankle, store {s}",
        "Smell of gas near the oven at store {s}",
        "Sparks coming from a wall socket behind the counter, store {s}",
        "Team member burned their hand on the steam wand, store {s}",
    ],
}
WEIGHTS = {"equipment": 24, "facilities": 16, "it_pos": 18, "supply": 20, "staffing": 8, "food_safety": 8, "safety": 4}


def seed(copilot, n=220, days=14, now=None, rng_seed=7, stores=60):
    """Fill the repository with n triaged incidents over the last `days` days."""
    rng = random.Random(rng_seed)
    now = now or utcnow()
    cats = list(WEIGHTS)
    events = []
    for _ in range(n):
        cat = rng.choices(cats, weights=[WEIGHTS[c] for c in cats])[0]
        store = 100 + rng.randrange(stores)
        text = rng.choice(TEMPLATES[cat]).format(s=store)
        offset = timedelta(days=rng.uniform(0.3, days), hours=0)
        events.append((now - offset, text, store))
    events.sort()
    created = []
    for when, text, store in events:
        created.append(copilot.triage(text, store_id=store, now=when))
    # A POS outage across stores in the last half hour: the dashboard shows it as one pattern.
    for k, store in enumerate((141, 142, 143, 144)):
        copilot.triage(f"Card payments failing at every register, store {store}, customers waiting",
                       store_id=store, now=now - timedelta(minutes=26 - 5 * k))
    # Simulate what people did with the older incidents so the numbers are realistic.
    for inc in copilot.repo.all():
        age_h = (now - parse(inc["created_at"])).total_seconds() / 3600
        if age_h < 8 or inc["status"] == "linked" or inc["systemic"]:
            continue
        when = parse(inc["created_at"]) + timedelta(minutes=rng.randint(15, 300))
        for a in list(inc["actions"]):
            if a["status"] == "pending_approval":
                workflow.decide(copilot, inc["id"], a["id"], rng.random() < 0.9, "demo lead", now=when)
        inc = copilot.repo.get(inc["id"])
        if inc["status"] == "guided":
            workflow.feedback(copilot, inc["id"], rng.random() < 0.55, now=when)
        elif inc["status"] == "escalated":
            workflow.acknowledge(copilot, inc["id"], "demo lead", now=when)
            workflow.resolve(copilot, inc["id"], "demo lead", now=when + timedelta(minutes=90))
        elif inc["status"] in ("needs_review",):
            workflow.correct(copilot, inc["id"], "supply", "demo lead", now=when)
        if copilot.repo.get(inc["id"])["status"] != "resolved":
            workflow.resolve(copilot, inc["id"], "demo lead", now=when + timedelta(minutes=rng.randint(30, 900)))
    return copilot.repo.count()
