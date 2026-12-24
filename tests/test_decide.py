import pytest

from shamrun.decide import DecisionError, Rule, find_json, lookup


@pytest.mark.parametrize("text,obj,want", [
    ("p < 0.05", {"p": 0.01}, True),
    ("p < 0.05", {"p": 0.05}, False),
    ("auc >= 0.7", {"auc": 0.7}, True),
    ("model.best == ridge", {"model": {"best": "ridge"}}, True),
    ('verdict == "yes it does"', {"verdict": "yes it does"}, True),
    ("hits.0.p <= 1e-3", {"hits": [{"p": 0.001}]}, True),
    ("significant", {"significant": True}, True),
    ("significant", {"significant": False}, False),
    ("p < 0.05 and effect > 0", {"p": 0.01, "effect": -1}, False),
    ("p < 0.05 or effect > 0", {"p": 0.5, "effect": 1}, True),
    ("answer contains supported", {"answer": "This is Supported."}, True),
    ("n != 3", {"n": 4}, True),
    ("strange key >= 1", {"strange key": 2}, True),
])
def test_rules(text, obj, want):
    assert Rule(text)(obj) is want


@pytest.mark.parametrize("text", ["", "p <", "< 3", "a < 1 and b < 2 or c < 3", "p < 0.05 and"])
def test_bad_rules_are_refused_before_anything_runs(text):
    with pytest.raises(DecisionError):
        Rule(text)


@pytest.mark.parametrize("obj", [{}, {"p": None}, {"p": "low"}, {"p": float("nan")}, {"p": True}])
def test_an_unreadable_answer_is_never_a_no(obj):
    with pytest.raises(DecisionError):
        Rule("p < 0.05")(obj)


def test_a_bare_name_must_be_a_boolean():
    with pytest.raises(DecisionError):
        Rule("p")({"p": 0.01})


def test_json_is_found_after_log_lines():
    assert find_json('epoch 1\nepoch 2\n{"a": 1}\n') == {"a": 1}
    assert find_json('{\n "a": 2\n}') == {"a": 2}
    assert find_json('{"a": 1}\n{"a": 3}\ndone') == {"a": 3}
    with pytest.raises(DecisionError):
        find_json("all good")


def test_a_literal_key_wins_over_a_path():
    assert lookup({"a.b": 1, "a": {"b": 2}}, "a.b") == 1
