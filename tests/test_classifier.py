import pytest

from storeops import classifier


@pytest.mark.parametrize("text,category", [
    ("Espresso machine is leaking and the steam wand stopped", "equipment"),
    ("Card reader declines every card at register 2", "it_pos"),
    ("We ran out of oat milk and cups, delivery did not arrive", "supply"),
    ("Barista called in sick and I am alone on the shift", "staffing"),
    ("Toilet is clogged and water is on the floor", "facilities"),
    ("Saw a mouse near the dry storage", "food_safety"),
])
def test_categories(text, category):
    assert classifier.classify(text).category == category


@pytest.mark.parametrize("text", [
    "There is a smell of gas near the oven",
    "Customer slipped and hurt their ankle",
    "Sparks coming from the wall socket",
    "Customer fainted at the counter",
    "Carbon monoxide alarm is going off",
])
def test_safety_is_flagged_and_p1(text):
    t = classifier.classify(text)
    assert t.safety_critical and t.priority == 1


def test_temperature_excursion_is_food_safety_and_flagged():
    t = classifier.classify("Walk-in fridge reads 12 C and the dairy is warm")
    assert t.category == "food_safety" and t.safety_critical and t.temperature_c == 12.0


def test_fahrenheit_is_converted():
    t = classifier.classify("Freezer reads 20 F")
    assert t.temperature_c == pytest.approx(-6.7, abs=0.1) and t.safety_critical


def test_normal_fridge_temperature_is_not_an_alarm():
    assert not classifier.classify("Fridge reads 4 C, the display light is flickering").safety_critical


def test_negation_does_not_raise_false_alarm():
    assert not classifier.classify("No fire and no injuries, false alarm, just testing the system").safety_critical


def test_unknown_has_zero_confidence():
    t = classifier.classify("hello, are you there")
    assert t.category == "unknown" and t.confidence == 0


def test_minor_wording_lowers_priority():
    major = classifier.classify("Espresso machine is leaking").priority
    minor = classifier.classify("Espresso machine has a minor leak, no rush").priority
    assert minor > major


def test_priority_never_outside_range():
    for text in ["urgent emergency all registers down multiple stores closed", "minor cosmetic whenever no rush paint"]:
        assert 1 <= classifier.classify(text).priority <= 4


def test_non_safety_p1_needs_a_whole_service_signal():
    assert classifier.classify("Espresso machine is broken").priority > 1
    assert classifier.classify("All registers are down, cash only, cannot take card payments").priority == 1
