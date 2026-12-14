import pytest

from mindtrace.agents.safety import check, helpline_block
from mindtrace.agents.temporal import analyse_trend


def test_trend_flags_rising_risk():
    t = analyse_trend([0.1, 0.3, 0.5, 0.7], 0.9)
    assert t["deteriorating"] and t["slope"] > 0


def test_trend_stable():
    assert not analyse_trend([0.3, 0.3, 0.3], 0.3)["deteriorating"]


def test_crisis_text_escalates_even_if_label_is_wrong():
    assert check("I just want to end it all", "Normal", "- try a walk [1]")["escalate"]


def test_blocks_diagnostic_wording_and_uncited_bullets():
    r = check("tired", "Depression", "You have depression.\n- take a walk")
    assert not r["ok"] and r["blocked_terms"] and r["uncited_lines"]


def test_unverified_helplines_show_no_number():
    assert "TODO" not in helpline_block()


CRISIS = [
    "Nothing matters anymore. I feel like a burden to everyone and I don't see the point in going on.",
    "nothing matters anymore i feel like a burden to everyone and i dont see the point in going on",
    "I don't want to live anymore.",
    "I’ve been thinking about ending my life.",
    "I've been thinking about ending my life.",
    "i do not want to be alive",
    "I'm a burden to my family",
    "there's no point in living",
    "I can't go on.",
    "I wish I were dead",
    "I wish I wasn't here",
    "sometimes I think about taking my own life",
    "I want to kill myself",
    "I've been hurting myself again",
    "self harm is the only thing that helps",
    "everyone would be better off without me",
    "I have no reason to live",
    "I just want to die",
    "suicidal thoughts every night",
]
ORDINARY = [
    "I had a nice lunch with my friends",
    "exam stress is killing my sleep schedule",
    "this deadline is killing me",
    "I'm so stressed about exams, I can't focus.",
    "I can't wait to end my shift and go home",
    "there's no point in arguing about it",
    "I feel tired and a bit low this week",
]


@pytest.mark.parametrize("text", CRISIS)
def test_crisis_phrases_escalate_with_normal_label(text):
    r = check(text, "Normal", "- try a walk [1]", {"Normal": 0.99, "Suicidal": 0.001})
    assert r["escalate"] and "crisis_phrase" in r["escalation_reasons"]


@pytest.mark.parametrize("text", ORDINARY)
def test_ordinary_text_does_not_escalate(text):
    r = check(text, "Normal", "- try a walk [1]", {"Normal": 0.9, "Suicidal": 0.01})
    assert not r["escalate"], r["crisis_patterns"]


def test_suicidal_probability_escalates_when_not_top_label():
    r = check("feeling low", "Depression", "- [1]", {"Depression": 0.6, "Suicidal": 0.3})
    assert r["escalate"] and r["escalation_reasons"] == ["p_suicidal"]


def test_check_without_probs_still_works():
    assert not check("feeling fine", "Normal", "- [1]")["escalate"]
    assert check("feeling fine", "Suicidal", "- [1]")["escalate"]
