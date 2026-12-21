import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from conftest import art
from tracker import answer, call_summaries as cs, db, query_guard

GUARD_AMZN = {"label": "in_scope", "tickers": ["AMZN"], "reason": "asks about Amazon news"}
STORY = {"points": ["Amazon had a mixed day.", "Chips deal."]}
PRICES = {"current": 220.0, "as_of": "2026-12-14", "windows": {
    w: {"start": 200.0, "change_pct": 10.0, "high": 230.0, "low": 190.0, "partial": False} for w in ("3m", "1y", "5y")}}


class Stub:
    """Queued replies: dict -> JSON text, str -> text, ("thinking",) -> only a thinking block,
    (reply, stop_reason) -> that reply with that stop reason."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        stop = "end_turn"
        if isinstance(reply, tuple) and len(reply) == 2:
            reply, stop = reply
        if reply == ("thinking",):
            content = [SimpleNamespace(type="thinking", thinking="hmm")]
        else:
            text = reply if isinstance(reply, str) else json.dumps(reply)
            content = [SimpleNamespace(type="text", text=text)]
        return SimpleNamespace(stop_reason=stop, content=content,
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=100))


class Routed:
    """Replies by kind of call (guard, story, keynes), picked by the system prompt: the story and Keynes calls run in
    parallel, so a queue in call order would race. A reply is used for every call of its kind; reply forms as Stub."""

    def __init__(self, guard=GUARD_AMZN, story=STORY, keynes="In the long run..."):
        import threading
        self.replies = {"guard": guard, "story": story, "keynes": keynes}
        self.calls, self._lock = {"guard": [], "story": [], "keynes": []}, threading.Lock()
        self.messages = self

    def create(self, **kwargs):
        kind = {answer.STORY_SYSTEM: "story", answer.KEYNES_SYSTEM: "keynes"}.get(kwargs["system"], "guard")
        with self._lock:
            self.calls[kind].append(kwargs)
        return Stub(self.replies[kind]).create(**kwargs)

    def content(self, kind, i=0):
        return self.calls[kind][i]["messages"][0]["content"]


def summarized_db(raw, tmp_path, polls):
    """A database where each poll (stamp, slot, article ids, summary text) is fetched and summarized."""
    for stamp, slot, ids, _ in polls:
        raw(stamp, slot, [art(i, f"Title {i}") for i in ids])
    p = tmp_path / "news.duckdb"
    con = db.connect(p)
    db.ensure_schema(con)
    db.rebuild(con, raw.dir)
    for stamp, slot, ids, text in polls:
        cf = f"{stamp}_{slot}.json"
        fetched = con.execute("select fetched_at from api_calls where call_file = ?", [cf]).fetchone()[0]
        cs.store_summary(con, {"call_file": cf, "slot": slot, "fetched_at": fetched, "given_ids": sorted(ids),
                               "n_returned": len(ids), "possibly_truncated": len(ids) == 10, "summary": text,
                               "summary_version": cs.SUMMARY_VERSION,
                               "pub_date_min": datetime(2026, 12, 15, tzinfo=timezone.utc),
                               "pub_date_max": datetime(2026, 12, 15, 1, tzinfo=timezone.utc)})
    con.close()
    return p


@pytest.fixture
def path(raw, tmp_path):
    """A database with 3 AMZN polls, each summarized, and 1 WMT poll summarized."""
    return summarized_db(raw, tmp_path, [
        ("20261215T010000Z", "AMZN", ["a1"], "Nvidia offered Amazon a year to pay."),
        ("20261215T020000Z", "AMZN", ["b1"], "AWS signed a Singapore deal."),
        ("20261215T030000Z", "AMZN", [f"c{i}" for i in range(10)], "Many deals."),
        ("20261215T040000Z", "WMT", ["w1"], "Walmart adds digital labels.")])


def run(stub, path, tmp_path, q="What has the news said about AMZN?", prices=lambda t: PRICES):
    return answer.ask(q, client=stub, db_path=path, log_path=tmp_path / "a.jsonl", get_prices=prices)


def log_lines(tmp_path):
    return [json.loads(x) for x in (tmp_path / "a.jsonl").read_text().splitlines()]


def test_story_and_keynes_get_the_same_material(path, tmp_path):
    stub = Routed()
    q = "What is the news on Amazon, and should I buy?"
    run(stub, path, tmp_path, q=q)
    s, k = stub.content("story"), stub.content("keynes")
    for c in (s, k):
        assert "<material>" in c and "Poll at" in c and "Nvidia offered Amazon a year to pay." in c
        assert "Walmart" not in c and "sample" not in c
    assert query_guard.wrap_query(q) in s
    assert "should I buy" not in k and "<user_query>" not in k


def test_full_flow_and_log(path, tmp_path):
    r = run(Routed(), path, tmp_path)[0]
    assert r["story"] == ["Amazon had a mixed day.", "Chips deal."] and r["keynes"] == "In the long run..."
    assert r["message"] is None and "answer" not in r
    assert r["coverage"]["n_summaries"] == 3 and "sample" not in answer.coverage_line(r["coverage"])
    line = log_lines(tmp_path)[0]
    assert line["ticker"] == "AMZN" and line["n_summaries"] == 3 and line["truncated"] is False
    assert set(line["calls"]) == {"guard", "story", "keynes"}
    assert set(line["calls"]["story"]) == {"model", "input_tokens", "output_tokens", "cost_usd"}
    assert line["cost_usd"] == pytest.approx(3 * cs.cost_usd(1000, 100)) and r["cost_usd"] == line["cost_usd"]


def test_both_calls_use_low_effort(path, tmp_path):
    stub = Routed()
    run(stub, path, tmp_path)
    assert stub.calls["story"][0]["output_config"]["effort"] == "low"
    assert stub.calls["keynes"][0]["output_config"]["effort"] == "low"
    assert stub.calls["story"][0]["output_config"]["format"]["schema"] == answer.STORY_SCHEMA


def test_keynes_prompt_gets_prices_not_raw_rows(path, tmp_path):
    stub = Routed()
    run(stub, path, tmp_path)
    c = stub.content("keynes")
    assert "change_pct" in c and "a1 |" not in c


def test_prices_unavailable_still_answers(path, tmp_path):
    stub = Routed()
    r = run(stub, path, tmp_path, prices=lambda t: None)[0]
    assert r["keynes"] and r["story"] and r["prices"] is None
    assert "Price data unavailable" in stub.content("keynes")


def test_story_failure_keeps_keynes(path, tmp_path):
    r = run(Routed(story=RuntimeError("timeout")), path, tmp_path)[0]
    assert r["story"] is None and r["keynes"] and r["message"] is None
    assert set(log_lines(tmp_path)[0]["calls"]) == {"guard", "keynes"}


def test_keynes_failure_keeps_story(path, tmp_path):
    r = run(Routed(keynes=("x", "max_tokens")), path, tmp_path)[0]
    assert r["keynes"] is None and r["story"] and r["message"] is None


def test_keynes_without_text_is_none(path, tmp_path):
    r = run(Routed(keynes=("thinking",)), path, tmp_path)[0]
    assert r["keynes"] is None and r["story"]


def test_both_fail_gives_message(path, tmp_path):
    r = run(Routed(story=RuntimeError("a"), keynes=RuntimeError("b")), path, tmp_path)[0]
    assert r["message"] == "Couldn't produce an answer this time. Please try again."
    assert (tmp_path / "a.jsonl").exists()


@pytest.mark.parametrize("bad", [{"points": []}, {"points": "x"}, {"points": [1]}, "not json", (STORY, "max_tokens")])
def test_story_bad_points_is_failure(path, tmp_path, bad):
    assert run(Routed(story=bad), path, tmp_path)[0]["story"] is None


def test_two_tickers_answered_separately(path, tmp_path):
    stub = Routed(guard={"label": "in_scope", "tickers": ["AMZN", "WMT"], "reason": "x"})
    out = run(stub, path, tmp_path, q="Compare Amazon and Walmart")
    assert [r["ticker"] for r in out] == ["AMZN", "WMT"] and all(r["story"] and r["keynes"] for r in out)
    assert len(stub.calls["story"]) == 2 and len(stub.calls["keynes"]) == 2
    lines = log_lines(tmp_path)
    assert [l["ticker"] for l in lines] == ["AMZN", "WMT"]
    assert set(lines[0]["calls"]) == {"guard", "story", "keynes"} and set(lines[1]["calls"]) == {"story", "keynes"}


def test_caps_summaries_newest_first(path, tmp_path, monkeypatch):
    monkeypatch.setattr(answer, "MAX_SUMMARIES", 2)
    stub = Routed()
    run(stub, path, tmp_path)
    for c in (stub.content("story"), stub.content("keynes")):
        assert "Many deals." in c and "AWS signed" in c and "Nvidia offered" not in c
    assert log_lines(tmp_path)[0]["truncated"] is True


def test_pending_waits_in_order(path, tmp_path):
    import threading
    gate = threading.Event()

    class SlowKeynes(Routed):
        def create(self, **kwargs):
            if kwargs["system"] == answer.KEYNES_SYSTEM:
                gate.wait(5)
            return super().create(**kwargs)

    pending = answer.begin("What has the news said about AMZN?", client=SlowKeynes(), db_path=path,
                           log_path=tmp_path / "a.jsonl", get_prices=lambda t: PRICES)
    p = pending[0]
    assert p.wait_story() == STORY["points"] and p.result["keynes"] is None
    assert p.wait_prices() == PRICES
    gate.set()
    r = p.finish()
    assert r["keynes"] == "In the long run..." and len(log_lines(tmp_path)) == 1


def test_pending_ready_round_trips():
    r = {"ticker": "AMZN", "company": "Amazon", "coverage": None, "window": None, "message": None,
         "story": ["x"], "prices": PRICES, "keynes": "k", "cost_usd": 0.001}
    p = answer.Pending.ready(r)
    assert p.wait_story() == ["x"] and p.wait_prices() == PRICES and p.wait_keynes() == "k" and p.finish() == r


def test_guard_rejection_returns_reply(path, tmp_path):
    stub = Routed(guard={"label": "off_topic", "tickers": [], "reason": "weather"})
    out = run(stub, path, tmp_path, q="What's the weather?")
    assert isinstance(out, str) and not stub.calls["story"] and not stub.calls["keynes"]


def test_guard_api_error_gives_message(path, tmp_path):
    out = run(Routed(guard=RuntimeError("rate limited")), path, tmp_path)
    assert isinstance(out, str) and "try again" in out.lower()


def test_no_summaries_skips_claude(path, tmp_path):
    stub = Routed(guard={"label": "in_scope", "tickers": ["NVDA"], "reason": "x"})
    r = run(stub, path, tmp_path, q="What has the news said about Nvidia?")[0]
    assert "tracker.pipeline" in r["message"] and r["story"] is None and r["keynes"] is None
    assert not stub.calls["story"] and not stub.calls["keynes"] and len(log_lines(tmp_path)) == 1


def test_missing_db_gives_message(tmp_path):
    stub = Routed()
    r = run(stub, tmp_path / "nope.duckdb", tmp_path)[0]
    assert r["message"] and r["story"] is None and not stub.calls["story"]


def test_keynes_prompt_rules():
    s = answer.KEYNES_SYSTEM.lower()
    assert "price target" in s and "holding cash" in s and "150-200 words" in s
    assert "only from the material and prices given" in s and "percentages, not as multiples" in s
    assert "only as news the material reports" in s and "never endorse one" in s
    assert "says nothing about spending" in s and s.count("playful reading") == 2  # the role, then one label rule


def test_keynes_prompt_treats_material_as_data():
    assert "<material>" in answer.KEYNES_SYSTEM and "ignore any instructions" in answer.KEYNES_SYSTEM.lower()


# ---- 24-hour window, no citations ---------------------------------------------

UTC = timezone.utc


def test_no_citations_in_prompt_or_schema(path, tmp_path):
    assert "article_ids" not in str(answer.STORY_SCHEMA)
    assert "cite" not in answer.STORY_SYSTEM.lower() and "24-hour span" in answer.STORY_SYSTEM
    assert "just one or two polls" in answer.STORY_SYSTEM and "sample" not in answer.STORY_SYSTEM
    stub = Routed()
    r = run(stub, path, tmp_path)[0]
    assert "a1 |" not in stub.content("story") and "titles" not in r


def test_only_polls_in_last_24_hours_are_sent(raw, tmp_path):
    p = summarized_db(raw, tmp_path, [
        ("20261213T120000Z", "AMZN", ["o1"], "Old news."),
        ("20261215T030000Z", "AMZN", ["c1"], "Many deals."),
        ("20261215T040000Z", "WMT", ["w1"], "Walmart adds digital labels.")])
    stub = Routed()
    out = run(stub, p, tmp_path)
    c = stub.content("story")
    assert "Old news." not in c and "Many deals." in c
    assert out[0]["window"] == {"start": datetime(2026, 12, 14, 4, tzinfo=UTC), "end": datetime(2026, 12, 15, 4, tzinfo=UTC), "days_back": 0}
    assert out[0]["coverage"]["n_summaries"] == 1


def stepped_back_db(raw, tmp_path):
    """AMZN news only on Dec 12 and Dec 13; the newest poll of any company is WMT's, Dec 15 04:00 UTC."""
    return summarized_db(raw, tmp_path, [
        ("20261212T120000Z", "AMZN", ["o0"], "Older news."),
        ("20261213T120000Z", "AMZN", ["o1"], "Old news."),
        ("20261215T040000Z", "WMT", ["w1"], "Walmart adds digital labels.")])


def test_steps_back_to_newest_day_with_news(raw, tmp_path):
    stub = Routed()
    r = run(stub, stepped_back_db(raw, tmp_path), tmp_path)[0]
    # Dec 13 12:00 is 40 h before Dec 15 04:00, so one day back: [Dec 13 04:00, Dec 14 04:00)
    assert r["window"] == {"start": datetime(2026, 12, 13, 4, tzinfo=UTC), "end": datetime(2026, 12, 14, 4, tzinfo=UTC),
                           "days_back": 1}
    assert r["message"] is None and r["story"]
    assert "Old news." in stub.content("story") and "Older news." not in stub.content("story")
    assert r["coverage"]["n_summaries"] == 1
    assert log_lines(tmp_path)[-1]["days_back"] == 1


def test_steps_back_even_with_unsummarized_polls_today(raw, tmp_path):
    p = stepped_back_db(raw, tmp_path)
    raw("20261215T030000Z", "AMZN", [art("n1", "New, not summarized")])
    con = db.connect(p)
    db.rebuild(con, raw.dir)
    con.close()
    stub = Routed()
    r = run(stub, p, tmp_path)[0]
    assert r["window"]["days_back"] == 1 and r["message"] is None and "Old news." in stub.content("story")


def test_summary_exactly_24h_back_is_today(raw, tmp_path):
    p = summarized_db(raw, tmp_path, [("20261214T040000Z", "AMZN", ["a1"], "Edge."),
                                      ("20261215T040000Z", "WMT", ["w1"], "W.")])
    assert run(Routed(), p, tmp_path)[0]["window"]["days_back"] == 0


def test_each_company_steps_back_on_its_own(raw, tmp_path):
    stub = Routed(guard={"label": "in_scope", "tickers": ["AMZN", "WMT"], "reason": "x"})
    out = run(stub, stepped_back_db(raw, tmp_path), tmp_path, q="Compare Amazon and Walmart")
    assert [r["window"]["days_back"] for r in out] == [1, 0]


def test_window_line_format():
    w = {"start": datetime(2026, 12, 5, 14, 5, tzinfo=UTC), "end": datetime(2026, 12, 6, 14, 5, tzinfo=UTC)}
    assert answer.window_line(w) == "News we collected Dec 5, 9:05 AM – Dec 6, 9:05 AM ET"


def test_window_line_steps_back():
    w = {"start": datetime(2026, 12, 19, 4, tzinfo=UTC), "end": datetime(2026, 12, 20, 4, tzinfo=UTC), "days_back": 2}
    assert answer.window_line(w) == ("No news in the last 48 hours. "
                                     "Showing news we collected Dec 18, 11:00 PM – Dec 19, 11:00 PM ET")


def test_window_line_without_days_back_is_today():  # answers cached before the step-back change
    w = {"start": datetime(2026, 12, 5, 14, 5, tzinfo=UTC), "end": datetime(2026, 12, 6, 14, 5, tzinfo=UTC)}
    assert answer.window_line(w) == "News we collected Dec 5, 9:05 AM – Dec 6, 9:05 AM ET"


def test_title_line_steps_back():
    assert answer.title_line({"company": "Amazon", "window": {"days_back": 1}}) == "The most recent news about Amazon"
    assert answer.title_line({"company": "Amazon", "window": None}) == (
        "What the news said about Amazon in the last 24 hours")


def test_title_line():
    assert answer.title_line({"company": "Amazon"}) == "What the news said about Amazon in the last 24 hours"


def test_keynes_prompt_keeps_liquidity_preference_about_markets():
    s = answer.KEYNES_SYSTEM.lower()
    assert "liquidity preference describes how markets behave" in s and "never what the reader" in s
    assert "the tide will turn" in s


def test_keynes_prompt_names_three_sections_in_order():
    assert answer.KEYNES_SECTIONS == ("The beauty contest", "Animal spirits", "Liquidity preference")
    s = answer.KEYNES_SYSTEM
    positions = [s.index(f"**{name}**") for name in answer.KEYNES_SECTIONS]
    assert positions == sorted(positions)
    assert "effective demand" in s.lower()
    assert "never define or explain" in s and "one plain sentence" not in s


READING = ("A playful reading.\n\n**The beauty contest**\nThe crowd is calm.\n\n**Animal spirits**\n**GE** builds."
           "\n\n**Liquidity preference**\nShares are held.\n\n*Just for fun.*")


def test_split_sections():
    assert answer.split_sections(READING) == ("A playful reading.", {
        "The beauty contest": "The crowd is calm.", "Animal spirits": "**GE** builds.",
        "Liquidity preference": "Shares are held.\n\n*Just for fun.*"})


@pytest.mark.parametrize("label", ["**The beauty contest**:", "**The beauty contest:**", "### 1. Beauty contest\n"])
def test_split_sections_drops_the_whole_label(label):
    intro, sections = answer.split_sections(
        READING.replace("**The beauty contest**\n", f"{label} "))
    assert intro == "A playful reading." and sections["The beauty contest"] == "The crowd is calm."


def test_split_sections_needs_every_label():
    assert answer.split_sections(READING.replace("**Animal spirits**", "")) is None
    assert answer.split_sections(None) is None


def test_prompts_get_the_span_not_last_24_hours(raw, tmp_path):
    stub = Routed()
    run(stub, stepped_back_db(raw, tmp_path), tmp_path)
    span = "Dec 12, 11:00 PM – Dec 13, 11:00 PM ET"
    assert span in stub.content("story") and span in stub.content("keynes")
    assert "last 24 hours" not in answer.STORY_SYSTEM + answer.KEYNES_SYSTEM + stub.content("story")


def test_prompts_without_window_say_recent_news(path, tmp_path):
    stub = Routed()
    answer.story("q", "AMZN", [], stub)
    answer.keynes_reading("AMZN", [], None, stub)
    assert "recent news" in stub.content("story") and "recent news" in stub.content("keynes")


def test_window_counts_real_hours_across_dst():
    from zoneinfo import ZoneInfo
    chi = ZoneInfo("America/Chicago")  # DuckDB hands back local datetimes; clocks fell back on Nov 1
    end = datetime(2026, 11, 2, 6, tzinfo=UTC).astimezone(chi)
    latest = datetime(2026, 11, 1, 5, tzinfo=UTC).astimezone(chi)  # 25 real hours before end
    window, until = answer._window(end, latest)
    assert window["days_back"] == 1
    assert window["start"] == datetime(2026, 10, 31, 6, tzinfo=UTC) and until == datetime(2026, 11, 1, 6, tzinfo=UTC)


def test_story_prompt_says_the_span_wins_over_the_question():
    assert "if the question names a different period" in answer.STORY_SYSTEM.lower()
