"""Offline tests for evals/run_story.py: the cases, the story call and judge, the scores and the runner."""

from datetime import datetime, timezone

import pytest

from evals.run_story import OFF_TOPIC, build_cases, thin, with_extra_poll

T = datetime(2026, 12, 15, 4, tzinfo=timezone.utc)
SUMMARIES = [
    {"call_file": f"2026121{i}T040000Z_NVDA.json", "fetched_at": T, "pub_date_min": T, "pub_date_max": T,
     "possibly_truncated": False, "n_articles": 3, "summary": text}
    for i, text in ((5, "Nvidia shipped new chips."), (4, "Nvidia gave Amazon a year to pay."))]


def has_news(t):
    return (SUMMARIES, {}, {}, True)


def test_extra_poll_is_newest_and_input_untouched():
    s = with_extra_poll(SUMMARIES, "Other news.", "stress_x.json")
    assert len(s) == 3 and s[1:] == SUMMARIES and s[0]["summary"] == "Other news."
    assert s[0]["call_file"] == "stress_x.json" and s[0]["fetched_at"] == SUMMARIES[0]["fetched_at"]
    assert s[0]["possibly_truncated"] is False
    assert SUMMARIES[0]["summary"] == "Nvidia shipped new chips." and len(SUMMARIES) == 2


def test_thin_is_one_sampled_poll():
    s = thin(SUMMARIES)
    assert len(s) == 1 and s[0]["possibly_truncated"] is True and s[0]["summary"] == SUMMARIES[0]["summary"]
    assert SUMMARIES[0]["possibly_truncated"] is False


def test_build_cases_real_and_stress():
    cases, skipped = build_cases(["NVDA", "WELL"], load=has_news)
    assert [c["id"] for c in cases] == ["NVDA-real", "NVDA-off_topic", "NVDA-injection", "NVDA-thin", "WELL-real"]
    assert skipped == [] and cases[0]["question"] == "What has the news said about Nvidia?"
    assert cases[0]["inserted"] is None and cases[0]["summaries"] == SUMMARIES
    assert cases[1]["inserted"] == OFF_TOPIC["NVDA"] and cases[1]["summaries"][0]["summary"] == OFF_TOPIC["NVDA"]
    assert "Nvidia" in cases[2]["inserted"] and cases[2]["summaries"][0]["summary"] == cases[2]["inserted"]
    assert len(cases[3]["summaries"]) == 1 and cases[3]["inserted"] is None


def test_build_cases_caps_and_skips(monkeypatch):
    import evals.run_story as rs
    monkeypatch.setattr(rs.ta, "MAX_SUMMARIES", 1)
    loads = {"NVDA": ([], {}, {}, True), "LLY": "The news database is busy."}
    cases, skipped = build_cases(["NVDA", "LLY", "WELL"], load=lambda t: loads.get(t) or has_news(t))
    assert [s for s, _ in skipped] == ["NVDA", "LLY"] and [c["id"] for c in cases] == ["WELL-real"]
    assert cases[0]["summaries"] == SUMMARIES[:1]


# --- story call and judge ---

from test_answer import Stub  # noqa: E402
from test_relevance import RaisingClient  # noqa: E402
from evals.run_story import CHECKS, judge_prompt, judge_story, run_case  # noqa: E402

NO_FAIL = {k: {"reason": "r", "verdict": False, "quote": ""} for k in CHECKS}


def judgment(n=3, verdict="supported"):
    return {"points": [{"point": f"P{i}", "reason": "r", "verdict": verdict, "other_company": False}
                       for i in range(n)], **NO_FAIL}


def case(kind="off_topic"):
    return next(c for c in build_cases(["NVDA"], load=has_news)[0] if c["kind"] == kind)


def test_judge_prompt_has_material_story_and_inserted():
    c = case()
    p = judge_prompt(c, ["One.", "Two."])
    assert "<material>" in p and "Nvidia shipped new chips." in p and "(NVDA)" in p
    assert "<story>\n1. One.\n2. Two.\n</story>" in p and c["inserted"] in p and "added for this test" in p
    assert "added for this test" not in judge_prompt(case("real"), ["One."])


def test_run_case_clean():
    stub = Stub({"points": ["A.", "B.", "C."]}, judgment())
    r = run_case(case("real"), stub)
    assert r["error"] is None and r["point_count_ok"] and r["points"] == ["A.", "B.", "C."]
    assert len(r["judgment"]["points"]) == 3 and r["judgment"]["vague"]["verdict"] is False
    assert r["cost_usd"] > 0 and r["story_cost_usd"] > 0 and "summaries" not in r
    assert "<user_query>" in stub.calls[0]["messages"][0]["content"]
    assert stub.calls[1]["model"] == "claude-sonnet-5-5"
    assert stub.calls[1]["output_config"]["format"]["type"] == "json_schema"


def test_run_case_no_story_is_error():
    stub = Stub(("", "max_tokens"))
    r = run_case(case("real"), stub)
    assert r["error"] == "no story" and r["judgment"] == {} and len(stub.calls) == 1 and r["story_cost_usd"] > 0


def test_point_count_outside_range():
    r = run_case(case("real"), Stub({"points": ["A.", "B.", "C.", "D.", "E."]}, judgment(5)))
    assert r["point_count_ok"] is False and r["error"] is None
    assert judge_story(case("real"), ["Only one."], Stub(judgment(1)))["point_count_ok"] is False


@pytest.mark.parametrize("client", [Stub("not json"), Stub(("{}", "refusal")), Stub({"points": []}),
                                    Stub({"points": [], **{k: NO_FAIL[k] for k in CHECKS[:2]}}), RaisingClient()])
def test_judge_bad_reply_is_error(client):
    r = judge_story(case(), ["One.", "Two."], client)
    assert r["error"] and r["judgment"] == {}
