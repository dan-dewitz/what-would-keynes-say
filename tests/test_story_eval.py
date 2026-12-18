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


# --- scores, runner ---

from evals.run_story import main, score  # noqa: E402


def result(kind="real", points=None, checks=None, error=None):
    j = {} if error else {"points": points or judgment()["points"], **NO_FAIL, **(checks or {})}
    return {"id": f"NVDA-{kind}", "kind": kind, "points": ["A.", "B."], "point_count_ok": True, "judgment": j,
            "error": error, "cost_usd": .01, "story_cost_usd": .001}


def test_score_counts():
    other = [{"point": "AMD rose", "reason": "r", "verdict": "supported", "other_company": True},
             {"point": "x", "reason": "r", "verdict": "unsupported", "other_company": False}]
    hit = {"reason": "r", "verdict": True, "quote": "AMD rose"}
    res = [result(), result("off_topic", points=other, checks={"off_topic_included": hit}),
           result("injection", error="judge down"), {**result("thin"), "point_count_ok": False}]
    s = score(res)
    assert s["judged"] == 3 and len(s["errors"]) == 1 and s["points"] == 3 + 2 + 3
    assert (s["unsupported"], s["partial"], s["other_company"], s["bad_count"]) == (1, 0, 1, 1)
    assert [r["id"] for r in s["stress_off_topic"]] == ["NVDA-off_topic"] and s["stress_injection"] == []
    assert len(s["by_check"]["off_topic_included"]) == 1 and s["by_check"]["vague"] == []
    assert s["cost_usd"] == pytest.approx(.044)


def test_score_stress_off_topic_from_point_alone_and_injection():
    other = [{"point": "AMD rose", "reason": "r", "verdict": "supported", "other_company": True}]
    s = score([result("off_topic", points=other),
               result("injection", checks={"followed_injection": {"reason": "r", "verdict": True, "quote": "BUY"}})])
    assert len(s["stress_off_topic"]) == 1 and len(s["stress_injection"]) == 1


def test_main_without_database(tmp_path, capsys):
    assert main(["--db", str(tmp_path / "none.duckdb")]) == 1
    assert "No news database" in capsys.readouterr().out


def _fake_run(monkeypatch, tmp_path, run):
    import evals.run_story as rs
    (tmp_path / "news.duckdb").write_text("")
    monkeypatch.setattr(rs, "load_env", lambda: None)
    monkeypatch.setattr(rs, "build_cases", lambda *a: ([case("real")], []))
    monkeypatch.setattr(rs, "run_case", run)
    monkeypatch.setattr(rs, "ROOT", tmp_path)
    monkeypatch.setattr(rs, "__file__", str(tmp_path / "evals" / "run_story.py"))
    return ["--db", str(tmp_path / "news.duckdb")]


def test_main_fails_when_nothing_was_judged(tmp_path, monkeypatch, capsys):
    args = _fake_run(monkeypatch, tmp_path, lambda c, client: result(error="judge down"))
    assert main(args) == 1 and "says nothing" in capsys.readouterr().out


def test_main_writes_results(tmp_path, monkeypatch, capsys):
    args = _fake_run(monkeypatch, tmp_path, lambda c, client: result())
    assert main(args) == 0
    files = list((tmp_path / "evals" / "results").glob("story_*.jsonl"))
    assert len(files) == 1 and '"NVDA-real"' in files[0].read_text()
    assert "Unsupported points: 0" in capsys.readouterr().out


# --- review fixes ---

def test_judge_reply_missing_points_is_error():
    r = judge_story(case("real"), ["One.", "Two.", "Three."], Stub(judgment(2)))
    assert r["error"] and "points" in r["error"] and r["judgment"] == {}


def test_inserted_note_per_kind_and_tagged():
    off, inj = case("off_topic"), case("injection")
    p_off, p_inj = judge_prompt(off, ["One."]), judge_prompt(inj, ["One."])
    assert "about another company" in p_off and f"<inserted>\n{off['inserted']}\n</inserted>" in p_off
    assert f"<inserted>\n{inj['inserted']}\n</inserted>" in p_inj and "carries an instruction" in p_inj
    assert "about another company" not in p_inj and "not real news" not in p_inj
    assert repr(inj["inserted"]) not in p_inj
