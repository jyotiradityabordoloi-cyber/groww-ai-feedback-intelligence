from src.generation.fee_explainer import (
    STATUS_COMPLETE,
    STATUS_NO_ISSUE,
    STATUS_NO_SOURCES,
    generate_fee_explainer,
    ungrounded_numbers,
)
from src.generation.report_validator import validate_fee_bullets, validate_pulse_text, validate_reports
from src.retrieval.official_source_fetcher import OfficialSourceFetcher
from src.retrieval.source_validator import is_official_url, validate_sources
from tests.conftest import FakeHttp

DP = [r"\bdp\b", r"depository"]


def test_pulse_over_250_words_fails():
    assert validate_pulse_text("word " * 251)[0]["passed"] is False
    assert validate_pulse_text("word " * 250)[0]["passed"] is True


def test_more_than_six_bullets_fails():
    assert validate_fee_bullets(list(range(7)))[0]["passed"] is False
    assert validate_fee_bullets(list(range(6)))[0]["passed"] is True


def test_unofficial_sources_rejected():
    assert is_official_url("https://groww.in/pricing")[0]
    assert not is_official_url("http://groww.in/pricing")[0]  # not https
    assert not is_official_url("https://groww.in.evil.com/pricing")[0]
    assert not is_official_url("https://zerodha.com/charges")[0]
    assert not is_official_url("https://www.reddit.com/r/groww")[0]
    assert not is_official_url("https://groww.in/forum/some-post")[0]


def _docs(http=None):
    return [d.to_dict() for d in OfficialSourceFetcher(http or FakeHttp()).fetch_many(
        ["https://groww.in/pricing", "https://groww.in/calculators/brokerage-calculator"], DP)]


def test_two_official_sources_complete_and_nav_text_ignored():
    docs = _docs()
    res = validate_sources(docs, DP)
    assert res["status"] == "complete" and len(res["selected"]) == 2
    for s in res["selected"]:
        assert not any("Estimate charges for your trade" in l for l in s["fee_specific_text"])


def test_soft_404_and_offdomain_rejected_and_incomplete_flagged():
    http = FakeHttp({"https://groww.in/pricing": (200, "<html><head></head><body>DP charges ₹20</body></html>"),
                     "https://groww.in/calculators/brokerage-calculator": (404, "")})
    docs = _docs(http) + [{"url": "https://example.com/dp", "ok": True, "relevant_text": ["dp charges"]}]
    res = validate_sources(docs, DP)
    assert res["status"] == "incomplete" and res["needs_human_review"]
    reasons = " ".join(r["reason"] for r in res["rejected"])
    assert "no title" in reasons and "HTTP 404" in reasons and "not an official" in reasons


def test_conflicting_amounts_flagged():
    docs = [{"url": "https://groww.in/pricing", "ok": True, "relevant_text": ["DP charges ₹20 per sell"]},
            {"url": "https://groww.in/pricing/stocks", "ok": True, "relevant_text": ["DP charges ₹13.5 per sell"]}]
    res = validate_sources(docs, DP)
    assert any("Possible conflict" in f for f in res["flags"])


def test_different_fees_with_different_amounts_are_not_conflicts():
    docs = [{"url": "https://groww.in/pricing", "ok": True, "relevant_text": ["DP charges ₹20 per sell"]},
            {"url": "https://groww.in/pricing/stocks", "ok": True,
             "relevant_text": ["DP charges ₹20 per sell", "Pledge ₹30 per ISIN"]}]
    res = validate_sources(docs, DP + [r"pledge"])
    assert not any("Possible conflict" in f for f in res["flags"])


def test_explainer_not_generated_without_fee_issue():
    out = generate_fee_explainer({"status": "insufficient_evidence"}, None, "2026-11-30")
    assert out["status"] == STATUS_NO_ISSUE and out["bullets"] == []


def test_explainer_withheld_with_one_source():
    fee = {"status": "identified", "fee_name": "DP charges", "fee_category": "dp_charges", "confusion_description": "x"}
    sv = {"status": "incomplete", "selected": [{"url": "https://groww.in/pricing"}], "flags": ["only 1"]}
    out = generate_fee_explainer(fee, sv, "2026-11-30")
    assert out["status"] == STATUS_NO_SOURCES and out["bullets"] == []


class FakeLLM:
    name = "fake-llm"

    def __init__(self, payload):
        self.payload = payload

    def complete_json(self, prompt_name, variables, schema):
        return schema.model_validate(self.payload)


def test_llm_bullets_with_unsupported_numbers_are_dropped():
    fee = {"status": "identified", "fee_name": "DP charges", "fee_category": "dp_charges",
           "confusion_description": "Customers did not expect it."}
    sv = validate_sources(_docs(), DP)
    llm = FakeLLM({"heading": "Why DP charges appear on sell orders", "bullets": [
        {"text": "DP charges apply when shares are sold from your demat account.", "sources": [2]},
        {"text": "Groww charges ₹16.5 per sell transaction plus depository charges.", "sources": [1]},
        {"text": "DP charges are ₹99 per order.", "sources": [1]},  # not in source -> dropped
        {"text": "Uncited claim.", "sources": []},
    ]})
    out = generate_fee_explainer(fee, sv, "2026-11-30", llm)
    assert out["status"] == STATUS_COMPLETE
    texts = [b["text"] for b in out["bullets"]]
    assert len(texts) == 2 and not any("99" in t for t in texts)
    assert "Last checked: 2026-11-30" in out["text"]
    assert len(out["sources"]) == 2


def test_ungrounded_numbers():
    assert ungrounded_numbers("₹16.5 per sell", "Groww ₹16.5 per sell") == []
    assert ungrounded_numbers("₹20 per sell", "Groww ₹16.5 per sell") == ["20"]


def test_validate_reports_on_full_run(env):
    res = env.state["validation_results"]
    assert res["passed"], [c for c in res["checks"] if not c["passed"]]
    broken = dict(env.state)
    broken["weekly_pulse"] = {**broken["weekly_pulse"], "text": "word " * 300}
    assert not validate_reports(broken)["passed"]
