"""Transcript -> structured property lead, with a confidence per field that we compute ourselves.

    result = extract(settings, "DHA phase 6 mein ek kanal ka plot chahiye, budget teen crore")
    result.lead            # ExtractedPropertyLead (intent, society, area_marla, price_pkr, ...)
    result.confidence      # {"society": 0.95, "price_pkr": 0.95, ...}
    result.meta            # which provider/model answered and how long it took

The model returns each field plus the exact words it read it from (`evidence`). We never trust
its own confidence numbers (LLMs are badly calibrated); confidence comes from checks we can
explain to a dealer:
  * the quoted words really are in the transcript (fuzzy, so "Wapta" still finds "Wapda");
  * a price or area agrees with numbers.parse_amount / parse_area of those same words. If it
    does not, the parse of the quoted words wins and the trail says so (a live run read
    "teen crore" as 300,000,000; the parser reads 30,000,000);
  * an inferred field (city from a known Lahore society) gets a fixed, lower score.
A field below 0.75 goes to the dealer for review (workflow `review` node).

Providers are tried in order (settings.llm_order: Gemini first when a key exists, then the
local Qwen). Each one gets the same prompt and the same JSON schema.
"""

import re
from dataclasses import dataclass, field
from enum import StrEnum

from pydantic import BaseModel, Field, ValidationError
from rapidfuzz import fuzz

from backend.ai import gemini, ollama
from backend.ai.gemini import CallMeta, ModelError
from backend.audio.vocab import SOCIETIES
from backend.extract.numbers import parse_amount, parse_area

LAHORE_SOCIETIES = {s.lower() for s in SOCIETIES} | {"dha", "prism", "sui gas", "bahria"}
QUOTE_MATCH = 80  # rapidfuzz partial_ratio: the quote is (nearly) in the transcript
FIELDS = (
    "message_type",
    "intent",
    "property_type",
    "city",
    "society",
    "phase",
    "area_marla",
    "price_pkr",
    "down_payment_pkr",
)


class MessageType(StrEnum):
    """What kind of message a note is."""

    LEAD = "lead"  # someone wants or offers a property
    PRICE_QUERY = "price_query"  # "rate kya chal raha hai"
    NEGOTIATION = "negotiation"  # haggling on a deal already in progress
    VISIT = "visit"  # arranging a site visit or meeting
    OTHER = "other"


class LeadIntent(StrEnum):
    """Who the client is: buyer, seller, tenant or landlord."""

    BUY = "buy"
    SELL = "sell"
    RENT = "rent"  # wants to rent a place
    RENT_OUT = "rent_out"  # has a place to give on rent


class Kind(StrEnum):
    """Property type, in the database's four kinds."""

    HOUSE = "house"  # also kothi, portion, ghar
    PLOT = "plot"  # also a plot file
    FLAT = "flat"
    COMMERCIAL = "commercial"  # shop, office, commercial plot


class Evidence(BaseModel):
    """The exact words a field was read from."""

    field: str
    quote: str


class ExtractedPropertyLead(BaseModel):
    """What the model must return. Every value field may be null: never guess."""

    roman_text: str = Field(description="the transcript in Roman Urdu (copy it if already Roman)")
    message_type: MessageType
    intent: LeadIntent | None = None
    property_type: Kind | None = None
    city: str | None = None
    society: str | None = None
    phase: str | None = Field(None, description="phase / sector / block, e.g. 'Phase 6', 'Block J'")
    area_marla: float | None = Field(None, gt=0)
    price_pkr: int | None = Field(None, ge=0, description="demand, budget or monthly rent")
    down_payment_pkr: int | None = Field(None, ge=0)
    features: list[str] = Field(default_factory=list)
    summary: str = Field(description="one short English line for the dealer")
    evidence: list[Evidence] = Field(default_factory=list)


SYSTEM = """You read messages from property dealers in Lahore, Pakistan. They speak Roman Urdu \
mixed with English. Fill the JSON fields from the message only. Rules:
- Never guess. If the message does not say it, use null.
- message_type: lead (someone wants or offers a property), price_query (asks market rate),
  negotiation (bargaining on a deal), visit (arranging a visit), other.
- intent: buy (wants to buy, "chahiye"), sell (has one to sell, "available hai", "demand"),
  rent (wants to take on rent), rent_out (offers on rent, "for rent", "kiraya" with a place).
- property_type: house (ghar, kothi, portion, house), plot (plot, file), flat, commercial (shop,
  office, commercial plot).
- area_marla: convert to marla. 1 kanal = 20 marla. "das marla" = 10.
- price_pkr: the demand, budget or monthly rent in rupees as an integer. 1 lakh = 100000,
  1 crore = 10000000, dhaai = 2.5, dedh = 1.5, sawa = 1.25. "ek crore das lakh" = 11000000.
- down_payment_pkr only for a down payment or token amount.
- society: the housing society or area name (DHA, Bahria Town, Johar Town...). phase: the
  phase, sector or block if said ("Phase 6", "Sector C", "Block J", "3" for Gulberg 3).
- city: Lahore if the society is in Lahore, else as said.
- features: short tags like corner, park facing, possession, installments, main road, negotiable.
- roman_text: the message in Roman Urdu (Latin letters). If it is in Urdu or Hindi script,
  transliterate it, do not translate. If it is already Roman Urdu, copy it unchanged.
- evidence: for every non-null field except city and roman_text/summary, the exact words from
  the message it came from (in Roman Urdu as in roman_text).
- summary: one short English line, e.g. "Buyer wants a 1 kanal plot in DHA Phase 6, budget
  3 crore"."""


def schema() -> dict:
    """JSON schema both providers accept: plain types, enums, nullable via type lists."""
    nullable_enum = lambda e: {"type": ["string", "null"], "enum": [m.value for m in e] + [None]}  # noqa: E731
    return {
        "type": "object",
        "properties": {
            "roman_text": {"type": "string"},
            "message_type": {"type": "string", "enum": [m.value for m in MessageType]},
            "intent": nullable_enum(LeadIntent),
            "property_type": nullable_enum(Kind),
            "city": {"type": ["string", "null"]},
            "society": {"type": ["string", "null"]},
            "phase": {"type": ["string", "null"]},
            "area_marla": {"type": ["number", "null"]},
            "price_pkr": {"type": ["integer", "null"]},
            "down_payment_pkr": {"type": ["integer", "null"]},
            "features": {"type": "array", "items": {"type": "string"}},
            "summary": {"type": "string"},
            "evidence": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"field": {"type": "string"}, "quote": {"type": "string"}},
                    "required": ["field", "quote"],
                },
            },
        },
        "required": [
            "roman_text",
            "message_type",
            "intent",
            "property_type",
            "city",
            "society",
            "phase",
            "area_marla",
            "price_pkr",
            "down_payment_pkr",
            "features",
            "summary",
            "evidence",
        ],
    }


@dataclass
class Extraction:
    """A checked lead with our confidence, reasons, cost and the tries made."""

    lead: ExtractedPropertyLead
    confidence: dict[str, float]
    checks: dict[str, str]  # field -> why its confidence is what it is
    meta: CallMeta
    attempts: list[str] = field(default_factory=list)  # "gemini: HTTP 503", then who answered


def _in_text(quote: str, *texts: str) -> bool:
    q = quote.lower().strip()
    return bool(q) and any(fuzz.partial_ratio(q, t.lower()) >= QUOTE_MATCH for t in texts if t)


WHO = {
    "buy": "Buyer wants",
    "sell": "Seller has",
    "rent": "Tenant wants",
    "rent_out": "Landlord offers",
}
PRICE_WORD = {"buy": "budget", "sell": "demand", "rent": "rent up to", "rent_out": "rent"}


def _pkr(v: int) -> str:
    for size, name in ((10_000_000, "crore"), (100_000, "lakh"), (1_000, "hazar")):
        if v >= size:
            n = v / size
            return f"{n:g} {name}"
    return f"Rs {v:,}"


def describe(fields: dict) -> str:
    """The one-line summary of a lead, written from its checked fields (never the model's own
    sentence: a live run said "budget of 30 crore" while the checked price was 3 crore)."""
    intent = fields.get("intent")
    parts = [WHO.get(intent, "Lead:")]
    if fields.get("area_marla"):
        a = fields["area_marla"]
        parts.append(f"{a / 20:g} kanal" if a >= 20 and a % 20 == 0 else f"{a:g} marla")
    parts.append(fields.get("property_type") or "property")
    where = " ".join(x for x in (fields.get("society"), fields.get("phase")) if x)
    if where:
        parts.append(f"in {where}")
    line = " ".join(parts)
    if fields.get("price_pkr"):
        line += f", {PRICE_WORD.get(intent, 'price')} {_pkr(fields['price_pkr'])}"
    return line


def score(lead: ExtractedPropertyLead, transcript: str) -> tuple[dict[str, float], dict[str, str]]:
    """Per-field confidence 0..1 from checks we can explain (see module docstring).
    Corrects `lead` in place when a quoted amount or area reads differently."""
    quotes: dict[str, str] = {}
    for ev in lead.evidence:
        quotes.setdefault(ev.field, ev.quote)
    conf: dict[str, float] = {}
    why: dict[str, str] = {}
    texts = (transcript, lead.roman_text)
    for f in FIELDS:
        value = getattr(lead, f)
        if value is None:
            continue
        if f == "message_type":
            conf[f], why[f] = 0.9, "classified by the model"
            continue
        if f == "city":
            known = (lead.society or "").lower().split(" ")[0] in {
                s.split(" ")[0] for s in LAHORE_SOCIETIES
            }
            if value.lower() == "lahore" and known:
                conf[f], why[f] = 0.9, "inferred: society is in Lahore"
            elif _in_text(value, *texts):
                conf[f], why[f] = 0.95, "said in the note"
            else:
                conf[f], why[f] = 0.5, "inferred, society not on our Lahore list"
            continue
        quote = quotes.get(f)
        if not quote:
            conf[f], why[f] = 0.5, "no evidence quoted"
            continue
        if not _in_text(quote, *texts):
            conf[f], why[f] = 0.3, f"quote '{quote}' is not in the transcript"
            continue
        if f in ("price_pkr", "down_payment_pkr"):
            parsed = parse_amount(quote)
            if parsed is None:
                conf[f], why[f] = 0.6, f"could not read an amount in '{quote}'"
            elif parsed != value:
                setattr(lead, f, parsed)
                conf[f], why[f] = 0.85, f"corrected: model said {value:,}, '{quote}' = {parsed:,}"
            else:
                conf[f], why[f] = 0.95, f"'{quote}' = {parsed:,}"
        elif f == "area_marla":
            parsed_area = parse_area(quote)
            if parsed_area is None:
                conf[f], why[f] = 0.6, f"could not read an area in '{quote}'"
            elif abs(parsed_area - value) > 0.01:
                setattr(lead, f, parsed_area)
                conf[f], why[f] = (
                    0.85,
                    (f"corrected: model said {value:g}, '{quote}' = {parsed_area:g} marla"),
                )
            else:
                conf[f], why[f] = 0.95, f"'{quote}' = {parsed_area:g} marla"
        else:
            conf[f], why[f] = 0.9, f"quoted: '{quote}'"
    return conf, why


# Pakistani mobile numbers in any common writing: 0300-1234567, +92 300 1234567, 923001234567
PHONE = re.compile(r"(?:\+?92|0)[\s-]?3\d{2}[\s-]?\d{7}\b")


def mask_phones(text: str) -> str:
    """Replace phone numbers before text leaves the PC (adopt #17); extraction never needs them."""
    return PHONE.sub("<phone>", text)


def _call(settings, provider: str, text: str) -> tuple[dict, CallMeta]:
    user = f"Message:\n{text}"
    if provider == "gemini":
        user = f"Message:\n{mask_phones(text)}"
        return gemini.generate_json(
            settings,
            [{"text": SYSTEM + "\n\n" + user}],
            schema(),
            model=settings.gemini_model,
            thinking="low",
        )
    return ollama.chat_json(settings, SYSTEM, user, schema())


def extract(settings, transcript: str, *, providers: list[str] | None = None) -> Extraction:
    """Try each provider in order; the first valid answer wins. ModelError if all fail."""
    attempts: list[str] = []
    last: ModelError | None = None
    for provider in providers or settings.llm_order:
        try:
            data, meta = _call(settings, provider, transcript)
            lead = ExtractedPropertyLead.model_validate(data)
        except ModelError as e:
            attempts.append(f"{provider}: {e}")
            last = e
            continue
        except ValidationError as e:
            attempts.append(f"{provider}: answer did not fit the schema ({e.error_count()} errors)")
            last = ModelError(str(e), retryable=True, provider=provider)
            continue
        conf, why = score(lead, transcript)
        if lead.message_type is MessageType.LEAD:
            lead.summary = describe(lead.model_dump(mode="json"))
        attempts.append(f"{provider}: ok in {meta.ms} ms")
        return Extraction(lead, conf, why, meta, attempts)
    assert last is not None
    raise ModelError("; ".join(attempts), retryable=last.retryable, provider=last.provider)
