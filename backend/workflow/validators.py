"""Rules a JSON schema can't hold: plausible prices and sizes, and the scrape error contract.

    issues = check_lead(lead, extracted)          # [] when the lead makes sense
    row, problem = check_listing(raw_dict)        # exactly one of them is None

Leads (PLAN W4 "validators for incomplete records"): a lead can be incomplete (fields the dealer
fills in later) but must not be absurd. Each Issue names the field, so the workflow can lower
that one field's confidence and send it to review instead of rejecting the whole note.

Listings (PLAN W4 "malformed-scrape error contract"): every scraped row is either a clean
ListingIn or a ScrapeIssue with a fixed reason code. The crawler logs issues (never drops a
row silently) and the fill-rate report counts them by code (week 6).
"""

from enum import StrEnum

from pydantic import BaseModel, Field, ValidationError

from backend.workflow.state import LeadRecord

# rupees; generous on purpose: only nonsense is flagged, not a bargain or a palace
SALE_PRICE = (500_000, 50_000_000_000)  # 5 lakh .. 50 arab
MONTHLY_RENT = (5_000, 10_000_000)  # 5 hazar .. 1 crore a month
AREA_MARLA = (1, 2_000)  # 1 marla .. 100 kanal
PRICE_PER_MARLA = (50_000, 200_000_000)  # sale only: 50 hazar .. 20 crore per marla


class Issue(BaseModel):
    """One implausible field and why."""

    field: str
    message: str


def check_lead(lead: LeadRecord, extracted: dict | None = None) -> list[Issue]:
    """Implausible values in a lead. An empty field is not an issue (review asks for it)."""
    issues: list[Issue] = []
    renting = lead.intent in ("rent", "rent_out")
    if lead.price_pkr is not None:
        lo, hi = MONTHLY_RENT if renting else SALE_PRICE
        if not lo <= lead.price_pkr <= hi:
            kind = "monthly rent" if renting else "sale price"
            issues.append(
                Issue(
                    field="price_pkr",
                    message=f"{lead.price_pkr:,} is outside a normal {kind} ({lo:,} to {hi:,})",
                )
            )
    if lead.area_marla is not None and not AREA_MARLA[0] <= lead.area_marla <= AREA_MARLA[1]:
        issues.append(
            Issue(field="area_marla", message=f"{lead.area_marla:g} marla is not a plausible size")
        )
    if (
        not renting
        and lead.price_pkr
        and lead.area_marla
        and not any(i.field in ("price_pkr", "area_marla") for i in issues)
    ):
        per = lead.price_pkr / lead.area_marla
        if not PRICE_PER_MARLA[0] <= per <= PRICE_PER_MARLA[1]:
            issues.append(
                Issue(field="price_pkr", message=f"{per:,.0f} per marla does not look like Lahore")
            )
    down = (extracted or {}).get("down_payment_pkr")
    if down and lead.price_pkr and down > lead.price_pkr:
        issues.append(Issue(field="price_pkr", message="down payment is more than the price"))
    return issues


class ScrapeProblem(StrEnum):
    """Why a scraped row was not stored."""

    MISSING_PRICE = "missing_price"
    MISSING_AREA = "missing_area"
    MISSING_LOCATION = "missing_location"
    BAD_NUMBER = "bad_number"  # a price or area that doesn't parse or is out of range
    NOT_LAHORE = "not_lahore"
    UNKNOWN_TYPE = "unknown_type"
    INVALID = "invalid"  # anything else the model refused


class ListingIn(BaseModel):
    """One scraped listing, cleaned enough for market_listings (no agent name or phone)."""

    source: str
    source_id: str = Field(min_length=1, max_length=120)
    url: str | None = None
    property_type: str
    purpose: str = "sale"
    city: str
    society: str = Field(min_length=2)
    phase: str | None = None
    area_marla: float = Field(gt=0)
    price_pkr: int = Field(gt=0)
    beds: int | None = Field(None, ge=0, le=30)
    baths: int | None = Field(None, ge=0, le=30)


class ScrapeIssue(BaseModel):
    """Why a scraped row was not stored. `raw` keeps the row for the fill-rate report."""

    problem: ScrapeProblem
    detail: str
    source_id: str | None = None
    raw: dict = Field(default_factory=dict)


TYPES = {"house", "plot", "flat", "commercial"}


def check_listing(raw: dict) -> tuple[ListingIn | None, ScrapeIssue | None]:
    """Clean row or a reason code: never both, never neither."""
    sid = raw.get("source_id")

    def issue(problem: ScrapeProblem, detail: str) -> tuple[None, ScrapeIssue]:
        return None, ScrapeIssue(problem=problem, detail=detail, source_id=sid, raw=raw)

    if raw.get("price_pkr") in (None, "", 0):
        return issue(ScrapeProblem.MISSING_PRICE, "no price on the listing")
    if raw.get("area_marla") in (None, "", 0):
        return issue(ScrapeProblem.MISSING_AREA, "no area on the listing")
    if not raw.get("society"):
        return issue(ScrapeProblem.MISSING_LOCATION, "no society / area name")
    if (raw.get("city") or "").strip().lower() != "lahore":
        return issue(ScrapeProblem.NOT_LAHORE, f"city is {raw.get('city')!r}")
    if raw.get("property_type") not in TYPES:
        return issue(ScrapeProblem.UNKNOWN_TYPE, f"type {raw.get('property_type')!r}")
    try:
        row = ListingIn.model_validate(raw)
    except ValidationError as e:
        numeric = {"price_pkr", "area_marla", "beds", "baths"}
        bad = [str(err["loc"][0]) for err in e.errors()]
        if bad and set(bad) <= numeric:
            return issue(ScrapeProblem.BAD_NUMBER, ", ".join(bad))
        return issue(
            ScrapeProblem.INVALID,
            "; ".join(f"{b}: {err['msg']}" for b, err in zip(bad, e.errors(), strict=True)),
        )
    lead_like = LeadRecord(
        price_pkr=row.price_pkr,
        area_marla=row.area_marla,
        intent="rent_out" if row.purpose == "rent" else "sell",
    )
    problems = check_lead(lead_like)
    if problems:
        return issue(ScrapeProblem.BAD_NUMBER, problems[0].message)
    return row, None
