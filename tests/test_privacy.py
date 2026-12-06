"""Adopt #17: phone numbers in a transcript never reach the cloud model (extraction needs none)."""

import pytest
from tests.test_extract import _lead

from backend.ai import gemini
from backend.ai.gemini import CallMeta
from backend.core.config import Settings
from backend.extract.lead import extract, mask_phones


@pytest.mark.parametrize(
    "number", ["0300-1234567", "+92 300 1234567", "923001234567", "03001234567", "0321 7654321"]
)
def test_phone_numbers_never_reach_the_cloud(number, monkeypatch):
    sent = {}

    def fake(settings, parts, schema, **kw):
        sent["text"] = parts[0]["text"]
        return _lead().model_dump(mode="json"), CallMeta("gemini", "m", 1)

    monkeypatch.setattr(gemini, "generate_json", fake)
    extract(
        Settings(_env_file=None, gemini_api_key="k"),
        f"client ka number {number} hai, DHA phase 6",
        providers=["gemini"],
    )
    assert number not in sent["text"] and "<phone>" in sent["text"]


def test_prices_sizes_and_phases_are_not_mistaken_for_phones():
    text = "DHA phase 6, 20 marla, demand 3 crore, kiraya 150000, plot 3001"
    assert mask_phones(text) == text
