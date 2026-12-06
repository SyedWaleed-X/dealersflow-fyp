"""Lead extraction: confidence checks, provider fallback, field scoring, and the clients' errors.

No network here except the two `live` tests at the bottom, which run only when a Gemini key and
the real voice notes are on this PC (they are skipped on a fresh clone).
"""

import json
from pathlib import Path

import httpx
import pytest

from backend.ai import gemini, ollama
from backend.ai.gemini import CallMeta, ModelError
from backend.audio import asr
from backend.core.config import Settings
from backend.eval.fields import accuracy, field_matches, overall
from backend.extract import lead as lead_mod
from backend.extract.lead import ExtractedPropertyLead, extract, schema, score
from backend.workflow.state import TranscriptRecord

REPO = Path(__file__).resolve().parents[3]
NOTES = REPO / ".data" / "voice"
TEXT = "mujhe DHA phase 6 mein ek kanal ka plot chahiye, budget teen crore tak hai"


def _lead(**kw) -> ExtractedPropertyLead:
    base = {
        "roman_text": TEXT,
        "message_type": "lead",
        "intent": "buy",
        "property_type": "plot",
        "city": "Lahore",
        "society": "DHA",
        "phase": "Phase 6",
        "area_marla": 20,
        "price_pkr": 30_000_000,
        "summary": "Buyer wants 1 kanal in DHA 6",
        "evidence": [
            {"field": "society", "quote": "DHA"},
            {"field": "phase", "quote": "phase 6"},
            {"field": "area_marla", "quote": "ek kanal"},
            {"field": "price_pkr", "quote": "budget teen crore"},
            {"field": "intent", "quote": "chahiye"},
            {"field": "property_type", "quote": "plot"},
        ],
    }
    return ExtractedPropertyLead.model_validate(base | kw)


def test_grounded_fields_score_high_and_city_is_inferred():
    conf, why = score(_lead(), TEXT)
    assert conf["price_pkr"] == conf["area_marla"] == 0.95
    assert conf["society"] >= 0.9 and conf["city"] == 0.9
    assert "inferred" in why["city"]


def test_a_price_that_disagrees_with_its_own_quote_is_corrected_with_a_trail():
    # regression: a live Gemini run read "teen crore" as 300,000,000 (6 Dec 2026)
    lead = _lead(price_pkr=300_000_000)
    conf, why = score(lead, TEXT)
    assert lead.price_pkr == 30_000_000 and conf["price_pkr"] == 0.85
    assert why["price_pkr"] == "corrected: model said 300,000,000, 'budget teen crore' = 30,000,000"


def test_an_area_that_disagrees_is_corrected_too():
    lead = _lead(area_marla=1)  # "ek kanal" read as 1
    conf, why = score(lead, TEXT)
    assert lead.area_marla == 20 and why["area_marla"].startswith("corrected")


def test_a_quote_that_is_not_in_the_transcript_is_flagged():
    lead = _lead(evidence=[{"field": "society", "quote": "Bahria Orchard"}])
    conf, why = score(lead, TEXT)
    assert conf["society"] == 0.3 and "not in the transcript" in why["society"]
    assert conf["price_pkr"] == 0.5  # no evidence at all: not trusted either


def test_fuzzy_quotes_survive_asr_spelling():
    conf, _ = score(
        _lead(evidence=[{"field": "society", "quote": "DHA Phase Six"}]),
        "DHA Phase Six mein ek kanal",
    )
    assert conf["society"] == 0.9


def test_schema_accepts_null_and_lists_every_field():
    s = schema()
    assert set(s["required"]) == set(ExtractedPropertyLead.model_fields)
    assert None in s["properties"]["intent"]["enum"]


def _fake_call(answers: dict):
    def call(settings, provider, text):
        a = answers[provider]
        if isinstance(a, Exception):
            raise a
        return a, CallMeta(provider, f"{provider}-model", 5)

    return call


def test_extract_falls_back_to_the_next_provider(monkeypatch):
    good = _lead().model_dump(mode="json")
    monkeypatch.setattr(
        lead_mod,
        "_call",
        _fake_call(
            {"gemini": ModelError("HTTP 503", retryable=True, provider="gemini"), "ollama": good}
        ),
    )
    ex = extract(Settings(_env_file=None), TEXT, providers=["gemini", "ollama"])
    assert ex.meta.provider == "ollama"
    assert ex.attempts[0].startswith("gemini: HTTP 503") and ex.attempts[1].startswith("ollama: ok")


def test_extract_treats_a_schema_miss_as_a_failure(monkeypatch):
    monkeypatch.setattr(lead_mod, "_call", _fake_call({"gemini": {"roman_text": "x"}}))
    with pytest.raises(ModelError, match="did not fit the schema") as e:
        extract(Settings(_env_file=None), TEXT, providers=["gemini"])
    assert e.value.retryable


def test_field_rules():
    assert field_matches("phase", "Phase 6", "6") and field_matches("phase", "Block J", "j")
    assert field_matches("society", "Askari 11", "Askari")
    assert not field_matches("price_pkr", 2_000_000, 25_000_000)
    assert field_matches("intent", None, None) and not field_matches("intent", "buy", None)
    table = accuracy([({"intent": "buy", "society": "DHA"}, {"intent": "?", "society": "DHA"})])
    assert table["intent"] == (0, 0) and table["society"] == (1, 1)
    assert 0 < overall(table) <= 1


def _response(status: int, body: dict) -> httpx.Response:
    return httpx.Response(status, json=body, request=httpx.Request("POST", "http://x"))


@pytest.mark.parametrize(
    ("status", "retryable"), [(429, True), (503, True), (400, False), (403, False)]
)
def test_gemini_errors_say_whether_a_retry_can_help(monkeypatch, status, retryable):
    monkeypatch.setattr(
        httpx, "post", lambda *a, **k: _response(status, {"error": {"message": "nope"}})
    )
    s = Settings(_env_file=None, gemini_api_key="k")
    with pytest.raises(ModelError) as e:
        gemini.generate(s, [{"text": "hi"}])
    assert e.value.retryable is retryable and f"HTTP {status}" in str(e.value)
    assert "k" not in str(e.value).split(":")[0]  # the key never appears in messages


def test_gemini_json_and_usage(monkeypatch):
    body = {
        "candidates": [{"content": {"parts": [{"text": json.dumps({"a": 1})}]}}],
        "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 3},
        "modelVersion": "m",
    }
    sent = {}

    def post(url, headers, json, timeout):
        sent.update(url=url, headers=headers, body=json)
        return _response(200, body)

    monkeypatch.setattr(httpx, "post", post)
    data, meta = gemini.generate_json(
        Settings(_env_file=None, gemini_api_key="k"), [{"text": "x"}], {"type": "object"}, model="m"
    )
    assert data == {"a": 1} and meta.input_tokens == 9
    assert "key=" not in sent["url"] and sent["headers"]["x-goog-api-key"] == "k"
    assert sent["body"]["generationConfig"]["responseJsonSchema"] == {"type": "object"}


def test_gemini_without_a_key_says_where_to_put_it():
    with pytest.raises(ModelError, match="DF_GEMINI_API_KEY") as e:
        gemini.generate(Settings(_env_file=None), [{"text": "x"}])
    assert not e.value.retryable


def test_ollama_down_is_not_retryable_and_says_how_to_fix(monkeypatch):
    def post(*a, **k):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "post", post)
    with pytest.raises(ModelError, match="ollama serve") as e:
        ollama.chat_json(Settings(_env_file=None), "s", "u", {})
    assert not e.value.retryable


def _rec(provider="whisper", text="DHA phase 6") -> TranscriptRecord:
    return TranscriptRecord(
        text=text,
        duration_s=1,
        model="m",
        device="cpu",
        compute_type="int8",
        decode_s=0.2,
        provider=provider,
    )


@pytest.fixture(autouse=True)
def speech_everywhere(monkeypatch):
    # the chain's tests below use stand-in paths; the speech gate has its own tests
    monkeypatch.setattr(asr, "speech_seconds", lambda wav: 5.0)


def test_asr_chain_falls_back_to_whisper(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise ModelError("timed out", retryable=True, provider="gemini")

    monkeypatch.setattr(asr, "transcribe_gemini", boom)
    monkeypatch.setattr(asr, "whisper_note", lambda s, wav: _rec())
    rec, attempts = asr.transcribe_note(
        Settings(_env_file=None),
        src=tmp_path,
        wav=tmp_path,
        duration_s=1,
        providers=["gemini", "whisper"],
    )
    assert rec.provider == "whisper"
    assert attempts == ["vad: 5.0 s of speech", "gemini: timed out", "whisper: ok in 200 ms"]


def test_asr_chain_skips_an_empty_transcript_and_fails_loudly(monkeypatch, tmp_path):
    monkeypatch.setattr(asr, "whisper_note", lambda s, wav: _rec(text=" "))
    with pytest.raises(ModelError, match="no speech provider worked"):
        asr.transcribe_note(
            Settings(_env_file=None),
            src=tmp_path,
            wav=tmp_path,
            duration_s=1,
            providers=["whisper"],
        )


def test_config_puts_gemini_first_and_keeps_a_local_fallback():
    s = Settings(_env_file=None, gemini_api_key="k", model_mode="cloud")
    assert s.llm_order == ["gemini", "ollama"] and s.asr_order == ["gemini", "whisper"]
    local = Settings(_env_file=None, model_mode="local")
    assert local.llm_order == ["ollama"] and local.asr_order == ["whisper"]


live = pytest.mark.skipif(
    not (Settings().has_gemini_key and (NOTES / "04.ogg").is_file()),
    reason="needs DF_GEMINI_API_KEY and the real notes in <repo>/.data/voice",
)


@live
def test_live_gemini_writes_roman_urdu_for_note_04():
    # Whisper hallucinated "I I I ..." on this note; Gemini should get it nearly word for word
    from backend.audio.gemini_asr import transcribe_gemini
    from backend.eval.wer import score as wer

    rec = transcribe_gemini(Settings(), NOTES / "04.ogg", duration_s=4)
    ref = "Gulberg 3 mein commercial plot ka rate kya chal raha hai aaj kal"
    assert wer(ref, rec.text).wer < 0.35, rec.text


@live
def test_live_gemini_extracts_note_01():
    ex = extract(Settings(), TEXT, providers=["gemini"])
    assert ex.lead.society and "dha" in ex.lead.society.lower()
    # after our check: the model's own number may slip, the checked one may not
    assert ex.lead.price_pkr == 30_000_000 and ex.lead.area_marla == 20
    assert ex.confidence["price_pkr"] >= 0.85


def test_the_summary_is_written_from_checked_fields_not_by_the_model():
    # regression (6 Dec 2026, live run): the model wrote "budget of 30 crore", the checked
    # price was 3 crore; the stored summary must never disagree with the fields
    from backend.extract.lead import describe

    assert describe(
        {
            "intent": "buy",
            "property_type": "plot",
            "society": "DHA",
            "phase": "Phase 6",
            "area_marla": 20,
            "price_pkr": 30_000_000,
        }
    ) == ("Buyer wants 1 kanal plot in DHA Phase 6, budget 3 crore")
    assert (
        describe(
            {"intent": "rent", "property_type": "house", "society": "Valencia", "price_pkr": 75_000}
        )
        == "Tenant wants house in Valencia, rent up to 75 hazar"
    )
    assert describe({}) == "Lead: property"


def test_a_note_without_speech_fails_at_once_and_calls_no_model(monkeypatch, tmp_path):
    # regression (6 Dec 2026): Gemini turned the smoke test's beep into a made-up lead
    monkeypatch.setattr(asr, "speech_seconds", lambda wav: 0.0)
    called = []
    monkeypatch.setattr(asr, "transcribe_gemini", lambda *a, **k: called.append(1))
    with pytest.raises(ModelError, match="no speech found") as e:
        asr.transcribe_note(
            Settings(_env_file=None),
            src=tmp_path,
            wav=tmp_path,
            duration_s=2.3,
            providers=["gemini"],
        )
    assert not e.value.retryable and called == []
