"""Offline policy checks for the T205 research run."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"research"))
import apollo8_hgx_auto as auto


def vote(new, old="DSC"):
    return {"answer": {"old": old, "new": new}}


def test_two_matching_pairs_apply_without_review():
    pair = {"base": vote("DSE"), "paired": vote("dse")}
    original = "Take a DSC dump."
    responses = {"low": pair, "medium": pair, "high": {"base": vote("GNC")}}
    assert auto.decide(original, responses)[0] == "Take a DSE dump."
    responses["medium"] = {"base": vote("DSE"), "paired": vote("PTC")}
    assert auto.decide(original, responses)[0] == original
    assert auto.decide(original, {}) == (original, {})


@pytest.mark.parametrize("text,old,new", [
    ("DSC DSC", "DSC", "DSE"), ("DSC-2", "DSC", "DSE"), ("DSC", "SC", "DSE"),
    ("P52", "P52", "PTC"), ("one", "one", "LOS"), ("two", "two", "PTC"),
    ("DSC.", "DSC.", "DSE"), ("DSC", "DSC", "DSE dump"), ("TEI", "TEI", "tei"),
    ("DSC", "DSC", "garbage"), ("copy", "", "LOS"), ("DSC", "DSC", ""),
])
def test_unsafe_edit_abstains(text, old, new):
    assert auto.proposed(text, vote(new, old)["answer"]) is None


@pytest.mark.parametrize("old,new", [("EI", "TEI"), ("LOST", "LOS"), ("DSC", "DSE"), ("GCC", "G&C")])
def test_letter_count_does_not_change_the_decision(old, new):
    pair = {"base": vote(new, old), "paired": vote(new, old)}
    assert auto.decide(old, {"low": pair, "high": pair})[0] == new


def test_cache_distinguishes_prompts():
    c = dict(before="", target="DSC", after="", hansen="d s e")
    assert len({auto.cache_key(c, e, p)[0] for e in auto.EFFORTS for p in [False, True]}) == 6


def test_worker_limit():
    with pytest.raises(ValueError):
        auto.run([], workers=17)


@pytest.mark.parametrize("low", [None, "DSE", "GNC"])
@pytest.mark.parametrize("medium", [None, "DSE", "GNC"])
@pytest.mark.parametrize("high", [None, "DSE", "GNC"])
def test_conditional_high_matches_all_three(low, medium, high):
    c = {"target": "Take a DSC dump."}
    results = {e: {"base": vote(x), "paired": vote(x)} if x else {}
               for e, x in zip(auto.EFFORTS, (low, medium, high))}
    assert auto.needs_high(c, results) == (low != medium)
    assert auto.decide(c["target"], results)[0] == auto.decide(c["target"], auto.adaptive(c, results))[0]
