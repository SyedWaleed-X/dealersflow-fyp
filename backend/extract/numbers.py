"""Spoken Roman-Urdu amounts and areas -> numbers (converter v1; PLAN W6/W7 pulled into week 4).

    parse_amount("budget teen crore tak")        -> 30_000_000
    parse_amount("ek crore das lakh")            -> 11_000_000
    parse_amount("dhaai crore final")            -> 25_000_000
    parse_amount("kiraya 1,50,000")              -> 150_000
    parse_area("ek kanal ka plot")               -> 20.0   (marla)
    parse_area("dedh kanal")                     -> 30.0

Why a hand-written parser when the LLM already returns numbers: the LLM's number is checked
against this parse of the exact words it quoted as evidence. If they disagree, the field's
confidence drops and the dealer is asked. A deterministic check catches the LLM's slips
("bees lakh" read as 2 lakh); the LLM covers phrasing this parser has never seen.

Rules: a number word only counts when a money or area unit follows it ("saath" alone means
"with", "do" alone means "give"); digits always count. Marla is the Lahore standard 225 sq ft
here; per-society marla sizes (272.25 in some old schemes) come with the W7 converter.
"""

import re

ONES = {
    "ek": 1,
    "aik": 1,
    "one": 1,
    "do": 2,
    "two": 2,
    "teen": 3,
    "tin": 3,
    "three": 3,
    "chaar": 4,
    "char": 4,
    "chār": 4,
    "four": 4,
    "paanch": 5,
    "panch": 5,
    "panj": 5,
    "paach": 5,  # seen in a real Whisper transcript (6 Dec 2026)
    "five": 5,
    "chhe": 6,
    "chay": 6,
    "che": 6,
    "chhay": 6,
    "six": 6,
    "saat": 7,
    "sat": 7,
    "seven": 7,
    "aath": 8,
    "ath": 8,
    "aat": 8,
    "eight": 8,
    "nau": 9,
    "nine": 9,
    "das": 10,
    "dus": 10,
    "ten": 10,
    "gyarah": 11,
    "barah": 12,
    "terah": 13,
    "chaudah": 14,
    "pandrah": 15,
    "solah": 16,
    "satrah": 17,
    "atharah": 18,
    "unnees": 19,
    "bees": 20,
    "bis": 20,
    "twenty": 20,
    "pachees": 25,
    "pachis": 25,
    "tees": 30,
    "thirty": 30,
    "paintees": 35,
    "chalees": 40,
    "chalis": 40,
    "forty": 40,
    "pachaas": 50,
    "pachas": 50,
    "pachaas.": 50,
    "fifty": 50,
    "saath": 60,
    "sixty": 60,
    "sattar": 70,
    "seventy": 70,
    "pachattar": 75,
    "pachhattar": 75,
    "assi": 80,
    "eighty": 80,
    "nabbe": 90,
    "ninety": 90,
}
HUNDRED = {"sau", "hundred"}
# fractions said before a number or unit: "dhaai crore" = 2.5 crore, "saadhe teen" = 3.5
FRACTIONS = {
    "sawa": 1.25,
    "dedh": 1.5,
    "dhaai": 2.5,
    "dhai": 2.5,
    "dhaayi": 2.5,
    "adhai": 2.5,
    "dhayi": 2.5,
    "derh": 1.5,
}
PLUS_HALF = {"saadhe", "sadhe", "saade"}
MINUS_QUARTER = {"paune", "pone"}
MONEY = {
    "hazar": 1_000,
    "hazaar": 1_000,
    "thousand": 1_000,
    "k": 1_000,
    "lakh": 100_000,
    "lac": 100_000,
    "lakhs": 100_000,
    "lacs": 100_000,
    "laakh": 100_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    "karor": 10_000_000,
    "karod": 10_000_000,
    "cr": 10_000_000,
    "crore.": 10_000_000,
    "arab": 1_000_000_000,
    "million": 1_000_000,
}
MARLA_SQFT = 225.0
AREA = {
    "marla": 1.0,
    "marlay": 1.0,
    "marle": 1.0,
    "merla": 1.0,
    "marlas": 1.0,
    "kanal": 20.0,
    "kanals": 20.0,
    "kenal": 20.0,
    "sqft": 1 / MARLA_SQFT,
    "sq.ft": 1 / MARLA_SQFT,
    "feet": 1 / MARLA_SQFT,
    "gaz": 1 / 25.0,
    "yards": 1 / 25.0,
}
TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?|[a-zA-Zā.]+")


def _tokens(text: str) -> list[str]:
    s = text.lower().replace("square feet", "sqft").replace("sq ft", "sqft")
    s = s.replace("square yards", "yards")
    return [t.rstrip(".") if t not in MONEY else t for t in TOKEN.findall(s)]


def _digit(token: str) -> float | None:
    if token[0].isdigit():
        try:
            return float(token.replace(",", ""))
        except ValueError:
            return None
    return None


def _parse(text: str, units: dict[str, float]) -> float | None:
    """Sum of (number x unit) groups. A bare trailing digit counts; bare number words don't."""
    total, found = 0.0, False
    bare: float | None = None  # last digits with no unit after them ("kiraya 150000")
    value: float | None = None  # number being built, waits for its unit
    from_digits = False
    pending_fraction: float | None = None
    plus_half = minus_quarter = False
    for tok in _tokens(text):
        d = _digit(tok)
        if d is not None:
            value, from_digits = (value or 0) + d, True
        elif tok in ONES:
            value = (value or 0) + ONES[tok]
        elif tok in HUNDRED and value is not None:
            value *= 100
        elif tok in FRACTIONS:
            pending_fraction = FRACTIONS[tok]
        elif tok in PLUS_HALF:
            plus_half = True
        elif tok in MINUS_QUARTER:
            minus_quarter = True
        elif tok in units:
            n = value if value is not None else pending_fraction
            if n is None:
                continue
            if value is not None and pending_fraction is not None:
                n = value * pending_fraction  # rare "dedh sau"
            if plus_half:
                n += 0.5
            if minus_quarter:
                n -= 0.25
            total += n * units[tok]
            found = True
            value, from_digits, pending_fraction = None, False, None
            plus_half = minus_quarter = False
        elif value is not None:
            # no unit followed: digits may still be a bare amount, words never are ("ke saath")
            bare = value if from_digits else bare
            value, from_digits = None, False
    if value is not None and from_digits:
        bare = value
    if found:
        return total
    return bare


def parse_amount(text: str) -> int | None:
    """Rupees said in `text` ("ek lakh pachaas hazar" -> 150000), or None if no amount."""
    v = _parse(text, MONEY)
    return round(v) if v is not None else None


def parse_area(text: str) -> float | None:
    """Area in marla ("ek kanal" -> 20.0, "aath marla" -> 8.0), or None if no area unit."""
    tokens = _tokens(text)
    if not any(t in AREA for t in tokens):
        return None  # a bare "10" is not an area
    v = _parse(text, AREA)
    return round(v, 2) if v is not None else None
