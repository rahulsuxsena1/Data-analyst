"""Tests for the decision engine, letter guardrails, email safety rules and the LLM code paths (LLM mocked)."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import emailer  # noqa: E402
import job_titles  # noqa: E402
import letters  # noqa: E402

HAVE_MODEL = (ROOT / "outputs" / "model" / "policy.json").exists()

DECLINE = {"decision": "DECLINE", "score": 512, "pd": 0.6, "cutoff": 570,
           "reasons": ["Credit score", "Purpose of the loan", "Recent credit applications (last 6 months)"],
           "requested": 20000.0, "max_loan": 0.0, "offered": 0.0, "annual_rate": 0.0, "monthly_payment": 0.0,
           "expected_loss": 0.0, "counter_offer": False, "notes": []}
APPROVE = {"decision": "APPROVE", "score": 575, "pd": 0.144, "cutoff": 570,
           "reasons": ["Credit score", "Purpose of the loan", "Annual income"],
           "requested": 15000.0, "max_loan": 24500.0, "offered": 15000.0, "annual_rate": 13.26,
           "monthly_payment": 507.26, "expected_loss": 1098.0, "counter_offer": False, "notes": []}


# ---------------- guardrails
def test_templates_pass_every_check():
    for d in (DECLINE, APPROVE):
        L = letters.template_letter("Asha Rao", d)
        assert all(L.checks.values()), L.checks


def _letter(body):
    return letters.Letter("Your loan application decision", body, "llm")


def test_guardrail_catches_invented_reason():
    body = letters.template_letter("A", DECLINE).body + "\nYour existing debt payments are also high."
    assert not letters.check(_letter(body), DECLINE)["no_invented_reasons"]


def test_guardrail_catches_missing_reason_and_notice():
    c = letters.check(_letter("Dear A, we are unable to offer you a loan because of your credit score."), DECLINE)
    assert not c["reasons_complete"] and not c["notice_included"]


def test_guardrail_catches_wrong_number_and_sensitive_topic():
    body = letters.template_letter("A", APPROVE).body.replace("$507.26", "$499.00") + " Given your age, ..."
    c = letters.check(_letter(body), APPROVE)
    assert not c["numbers_match"] and not c["no_sensitive_topics"]


def test_guardrail_does_not_flag_harmless_words():
    body = letters.template_letter("A", APPROVE).body + " Our agency will message you."
    assert letters.check(_letter(body), APPROVE)["no_sensitive_topics"]


def test_approval_letter_must_not_sound_like_decline():
    body = letters.template_letter("A", APPROVE).body + " Unfortunately we are unable to offer more."
    assert not letters.check(_letter(body), APPROVE)["right_decision"]


# ---------------- LLM paths (mocked client)
class FakeClient:
    def __init__(self, payload, stop="end_turn"):
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))
        self.payload, self.stop, self.calls = payload, stop, []

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason=self.stop,
                               content=[SimpleNamespace(type="text", text=json.dumps(self.payload))])


def test_llm_letter_falls_back_when_checks_fail(monkeypatch):
    bad = {"subject": "Decision", "body": "Sorry Asha, declined because of your age."}
    import anthropic
    monkeypatch.setattr(anthropic, "Anthropic", lambda: FakeClient(bad))
    L = letters.make_letter("Asha", DECLINE, use_llm=True)
    assert L.source == "template" and "failed checks" in L.fallback_reason


def test_llm_letter_kept_when_checks_pass(monkeypatch):
    good = letters.template_letter("Asha", DECLINE)
    import anthropic
    fake = FakeClient({"subject": good.subject, "body": good.body})
    monkeypatch.setattr(anthropic, "Anthropic", lambda: fake)
    L = letters.make_letter("Asha", DECLINE, use_llm=True)
    assert L.source == "llm"
    kw = fake.calls[0]
    assert kw["model"] == "claude-opus-5-5" and kw["output_config"]["format"]["type"] == "json_schema"


def test_job_title_batch_parses_and_ignores_bad_indexes():
    fake = FakeClient({"labels": [{"i": 0, "group": "HCP"}, {"i": 1, "group": "TRN"}, {"i": 9, "group": "IT"}]})
    out = job_titles.llm_label_batch(fake, ["registered nurse", "truck driver"])
    assert out == {"registered nurse": "HCP", "truck driver": "TRN"}
    enum = fake.calls[0]["output_config"]["format"]["schema"]["properties"]["labels"]["items"]["properties"]["group"]["enum"]
    assert set(enum) == set(job_titles.GROUPS)


def test_job_title_refusal_returns_nothing():
    assert job_titles.llm_label_batch(FakeClient({}, stop="refusal"), ["x"]) == {}


def test_rule_labels():
    assert job_titles.rule_label("registerd nurse") in ("HCP", "UNC")
    assert job_titles.rule_label("truck driver") == "TRN"
    assert job_titles.rule_label("account manager") == "SAL"
    assert job_titles.rule_label("us army") == "MIL"
    assert job_titles.rule_label("") == "MISSING"


# ---------------- email safety
@pytest.fixture
def mail_env(tmp_path, monkeypatch):
    monkeypatch.setattr(emailer, "OUTBOX", tmp_path)
    monkeypatch.setattr(emailer, "LOG", tmp_path / "log.csv")
    monkeypatch.setattr(emailer, "load_env", lambda *a, **k: None)
    for k in ("GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "DRY_RUN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("EMAIL_ALLOWLIST", "me@example.com,@friends.org")
    return tmp_path


def test_allowlist_blocks_strangers(mail_env):
    status, _ = emailer.send("stranger@gmail.com", "s", "b")
    assert status == "blocked"


def test_dry_run_is_default_and_writes_file(mail_env, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("SMTP must not be used in dry run")
    monkeypatch.setattr(emailer.smtplib, "SMTP_SSL", boom)
    status, _ = emailer.send("pal@friends.org", "subject", "body")
    assert status == "dry_run" and list(mail_env.glob("*.eml"))


def test_live_send_needs_credentials(mail_env, monkeypatch):
    monkeypatch.setenv("DRY_RUN", "false")
    status, detail = emailer.send("me@example.com", "s", "b")
    assert status == "error" and "GMAIL_ADDRESS" in detail


# ---------------- decision engine (needs the pipeline outputs)
@pytest.mark.skipif(not HAVE_MODEL, reason="run the pipeline first")
def test_engine_matches_documented_example():
    from decision import Applicant, Engine
    d = Engine().decide(Applicant("Asha", "a@x.com", 705, 62000, 18.5, 45, 1, 0, "RENT", "debt_consolidation", 15000))
    assert d.decision == "APPROVE" and d.score == 575 and d.max_loan == 24500


@pytest.mark.skipif(not HAVE_MODEL, reason="run the pipeline first")
def test_counter_offer_and_no_room():
    from decision import Applicant, Engine
    e = Engine()
    big = e.decide(Applicant("M", "m@x.com", 742, 95000, 12, 20, 0, 2, "MORTGAGE", "home_improvement", 45000))
    assert big.counter_offer and big.offered == big.max_loan < 45000
    full = e.decide(Applicant("N", "n@x.com", 760, 60000, 39.9, 10, 0, 1, "MORTGAGE", "credit_card", 10000))
    assert full.decision == "DECLINE" and full.offered == 0
