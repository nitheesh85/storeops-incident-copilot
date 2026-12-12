import os

from storeops import entities
from storeops.knowledge import KnowledgeBase, tokenize
from storeops.taxonomy import MIN_RUNBOOK_SCORE

RB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "runbooks")


def test_store_number_extracted():
    assert entities.extract_store("Problem at store 114 today") == "0114"
    assert entities.extract_store("nothing here") is None


def test_pii_is_masked():
    out = entities.redact_pii("Call Sam on +44 7700 900123 or sam@example.com")
    assert "7700" not in out and "@" not in out and "[phone]" in out and "[email]" in out


def test_assets_found():
    assert {"espresso machine", "freezer"} <= set(entities.extract_assets("Espresso steam wand and the freezer"))


def test_tokenize_drops_stopwords():
    assert "the" not in tokenize("the machine is leaking")


def test_each_runbook_has_required_sections():
    kb = KnowledgeBase(RB)
    names = {s.doc for s in kb.sections}
    assert len(names) == 10
    for name in names:
        heads = {s.heading.lower() for s in kb.sections if s.doc == name}
        assert {"symptoms", "safe checks", "escalate when"} <= heads, name


def test_search_returns_the_right_runbook():
    kb = KnowledgeBase(RB)
    g = kb.guidance_for("espresso machine leaking and steam wand weak")
    assert g and g["doc"].startswith("espresso") and g["steps"] and g["citations"]


def test_unrelated_text_gets_no_guidance():
    kb = KnowledgeBase(RB)
    g = kb.guidance_for("please send the quarterly budget report")
    assert g is None or g["score"] < MIN_RUNBOOK_SCORE
