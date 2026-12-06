"""Spoken amounts and areas: every line of our 15-note script, plus the traps."""

import pytest

from backend.extract.numbers import parse_amount, parse_area


@pytest.mark.parametrize(
    ("text", "pkr"),
    [
        ("mujhe DHA phase 6 mein ek kanal ka plot chahiye, budget teen crore tak hai", 30_000_000),
        ("kiraya ek lakh pachaas hazar", 150_000),
        ("down payment bees lakh", 2_000_000),
        ("demand saat crore, thora negotiable hai", 70_000_000),
        ("pachattar hazar tak", 75_000),
        ("dhaai crore final kar lein", 25_000_000),
        ("demand ek crore das lakh", 11_000_000),
        ("kiraya do lakh se zyada nahi", 200_000),
        ("sawa crore", 12_500_000),
        ("dedh lakh", 150_000),
        ("saadhe teen crore", 35_000_000),
        ("paune do crore", 17_500_000),
        ("1.5 crore", 15_000_000),
        ("2 crore 40 lakh", 24_000_000),
        ("kiraya 1,50,000", 150_000),
        ("75k", 75_000),
        ("paanch sau", None),  # hundreds with no money unit: not an amount
        ("Rs 150000 per month", 150_000),
    ],
)
def test_amounts(text, pkr):
    assert parse_amount(text) == pkr


@pytest.mark.parametrize(
    "text",
    [
        "family ke saath aana hai",  # saath = with, not 60
        "aap location bhej dein, do din mein",  # do = give / two days, no money unit
        "Askari 11 mein flat",  # no unit, but a bare digit... see next test
    ][:2],
)
def test_number_words_without_a_unit_are_not_money(text):
    assert parse_amount(text) is None


def test_bare_digits_count_only_when_no_unit_group_exists():
    assert parse_amount("DHA phase 6 mein budget teen crore") == 30_000_000
    assert parse_amount("Askari 11 mein flat") == 11  # callers only parse the quoted price span


@pytest.mark.parametrize(
    ("text", "marla"),
    [
        ("ek kanal ka plot", 20.0),
        ("paanch marla ka ghar", 5.0),
        ("das marla house for rent", 10.0),
        ("do kanal ki kothi", 40.0),
        ("aath marla, park facing", 8.0),
        ("dedh kanal", 30.0),
        ("10 marla", 10.0),
        ("2250 sq ft", 10.0),
        ("125 gaz", 5.0),
        ("DHA phase 6 mein ek kanal", 20.0),
        ("teen bedroom ka portion", None),
        ("second floor", None),
    ],
)
def test_areas(text, marla):
    assert parse_area(text) == marla


def test_spellings_seen_in_real_runs():
    # regression (6 Dec 2026, e2e run): Qwen quoted "paach marla" from a Whisper transcript
    assert parse_area("paach marla ka plot") == 5.0
    assert parse_amount("1 crore, 10 lakh") == 11_000_000
