"""Business rules in one place: categories, teams, SLAs, priorities, costs.

Everything a store-operations lead might want to change lives here, so the
triage logic stays readable and every decision can be explained.
"""

CATEGORIES = ["safety", "food_safety", "equipment", "facilities", "it_pos", "supply", "staffing"]

CATEGORY_LABELS = {
    "safety": "Safety",
    "food_safety": "Food safety",
    "equipment": "Equipment",
    "facilities": "Facilities",
    "it_pos": "IT / POS",
    "supply": "Supply",
    "staffing": "Staffing",
}

# Who owns each category. "internal" teams get work orders automatically;
# "vendor" work (a paid callout) always waits for a human approval.
TEAMS = {
    "safety": {"name": "Regional Manager (on-call)", "kind": "internal"},
    "food_safety": {"name": "Quality Assurance", "kind": "internal"},
    "equipment": {"name": "Equipment Service Vendor", "kind": "vendor"},
    "facilities": {"name": "Facilities Management", "kind": "vendor"},
    "it_pos": {"name": "IT Service Desk", "kind": "internal"},
    "supply": {"name": "Supply Chain", "kind": "internal"},
    "staffing": {"name": "District Manager", "kind": "internal"},
}

# Minutes allowed to first response, by priority (P1 is the most urgent).
SLA_MINUTES = {1: 30, 2: 120, 3: 480, 4: 1440}

PRIORITY_LABELS = {1: "P1 Critical", 2: "P2 High", 3: "P3 Medium", 4: "P4 Low"}

# Starting priority for each category before the report's wording adjusts it.
BASE_PRIORITY = {
    "safety": 1,
    "food_safety": 2,
    "equipment": 3,
    "facilities": 3,
    "it_pos": 2,
    "supply": 3,
    "staffing": 3,
}

# Estimated cost of a paid vendor callout (illustrative figures, USD).
VENDOR_COST_ESTIMATE = {"equipment": 180, "facilities": 220}

# Below this confidence a person decides the category.
MIN_CONFIDENCE = 0.5
# Minimum runbook relevance score to send automatic guidance.
MIN_RUNBOOK_SCORE = 4.0
# Same category reported by this many different stores in the window is a pattern.
STORM_MIN_STORES = 3
STORM_WINDOW_MINUTES = 45
# Same store + category + asset inside this window is a duplicate.
DUPLICATE_WINDOW_MINUTES = 240
