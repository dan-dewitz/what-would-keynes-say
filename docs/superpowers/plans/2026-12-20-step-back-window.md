# Step-back window Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When a company has no summarized news in the last 24 hours, answer from the most recent earlier 24-hour window that has news, and say so on the page.

**Architecture:** `_load` in `tracker/answer.py` finds the company's newest current summary and computes how many whole days back its window is (`days_back`), so no loop is needed. The window dict gains `days_back`. `window_line`, `title_line` and the two prompts read it. `current_summaries` and `coverage` gain an exclusive `until` bound.

**Tech Stack:** Python, DuckDB, pytest, Streamlit (no page code changes: `app.py` already shows `window_line`).

**Spec:** `docs/superpowers/specs/2026-12-20-step-back-window-design.md`

## Global Constraints

- `WINDOW = timedelta(hours=24)`. `end` = newest poll of any company (`call_summaries.window_end`), unchanged.
- Window k: k = 0 is `[end − 24h, end]` (inclusive, as today). k ≥ 1 is `[end − 24h·(k+1), end − 24h·k)`.
- Step back even when the newer window has polls waiting for a summary (user decision, 2026-12-20).
- No current summaries for the company at all: keep the message "No news summaries for X yet. Run `python -m tracker.pipeline` to summarize the collected news."
- Window line when k ≥ 1: `No news in the last {24·k} hours. Showing news we collected <start> – <end> ET`. k = 0: unchanged (`News we collected <start> – <end> ET`).
- Title when k ≥ 1: `The most recent news about {company}`. k = 0: unchanged.
- Prices: unchanged.

## Review Focus

- A summary fetched exactly at `end − 24h` belongs to k = 0, not k = 1 (Task 2 test).
- A company with unsummarized polls today and a summary yesterday steps back, with no "not summarized yet" message (Task 2 test).
- Two companies in one question get their own `days_back` (Task 2 test).
- A window dict without `days_back` (an answer cached before this change) still renders as k = 0 (Task 3 test).
- A summarized poll exactly at a k ≥ 1 window's `until` falls in the newer window, never both (Task 1 test: `until` is exclusive).

---

### Task 1: Exclusive upper bound on summaries and coverage

**Files:**
- Modify: `tracker/call_summaries.py:82-118` (`_CURRENT_SQL`, `current_summaries`, `coverage`)
- Test: `tests/test_call_summaries.py`

**Interfaces:**
- Produces: `current_summaries(con, slot, limit=None, since=None, until=None) -> list[dict]` and `coverage(con, slot, since=None, until=None) -> dict`; `until` keeps polls with `fetched_at < until`. `calls_needing_summary` gets the same `until` so `n_pending` counts the same window.

- [ ] **Step 1: Write the failing test** `test_until_is_exclusive` next to the existing `since` test (~line 245), using that test's fixtures: three NVDA polls at 01:00, 02:00, 03:00Z on 2026-12-15, all summarized, plus one unsummarized at 02:30Z.

```python
until = datetime(2026, 12, 15, 3, tzinfo=timezone.utc)
since = datetime(2026, 12, 15, 2, tzinfo=timezone.utc)
assert [s["call_file"] for s in cs.current_summaries(con, "NVDA", since=since, until=until)] == ["20261215T020000Z_NVDA.json"]
assert cs.coverage(con, "NVDA", since, until)["n_pending"] == 1
assert len(cs.current_summaries(con, "NVDA", until=until)) == 2
```

- [ ] **Step 2: Run it, expect FAIL** (`unexpected keyword argument 'until'`): `.venv/bin/python -m pytest tests/test_call_summaries.py -k until -v`
- [ ] **Step 3: Implement** the `until` parameter in all three functions: one more `(? is null or c.fetched_at < ?)` clause, the same way `since` is done.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/test_call_summaries.py -v`. Expected: all pass.
- [ ] **Step 5: Commit** `git add tracker/call_summaries.py tests/test_call_summaries.py && git commit -m "call_summaries: exclusive until bound"`

### Task 2: `_load` steps back to the newest day with news

**Files:**
- Modify: `tracker/answer.py:221-241` (`_load`), `:299-321` (`_start`)
- Test: `tests/test_answer.py` (the "24-hour window" section, ~line 255 on)

**Interfaces:**
- Consumes: Task 1's `until`.
- Produces: `_load(db_path, ticker)` still returns `(summaries, cover, window, any_summaries)` or a message str. `window` is `{"start", "end", "days_back": int}`, or None when there are no polls or no current summaries for the ticker. The answer log line gains `"days_back"`.

- [ ] **Step 1: Write the failing tests** (replace `test_no_polls_in_window_gives_message` and `test_unsummarized_polls_in_window_say_so`; the two messages they test become unreachable). In `test_only_polls_in_last_24_hours_are_sent`, add `"days_back": 0` to the expected window.

```python
def test_steps_back_to_newest_day_with_news(raw, tmp_path):
    p = summarized_db(raw, tmp_path, [
        ("20261212T120000Z", "AMZN", ["o0"], "Older news."),
        ("20261213T120000Z", "AMZN", ["o1"], "Old news."),
        ("20261215T040000Z", "WMT", ["w1"], "Walmart adds digital labels.")])
    stub = Routed()
    r = run(stub, p, tmp_path)[0]
    # end = Dec 15 04:00; Dec 13 12:00 is 40 h back, so k = 1: [Dec 13 04:00, Dec 14 04:00)
    assert r["window"] == {"start": datetime(2026, 12, 13, 4, tzinfo=UTC), "end": datetime(2026, 12, 14, 4, tzinfo=UTC), "days_back": 1}
    assert r["message"] is None and "Old news." in stub.content("story") and "Older news." not in stub.content("story")
    assert log_lines(tmp_path)[-1]["days_back"] == 1

def test_steps_back_even_with_unsummarized_polls_today(raw, tmp_path):
    # as the old test_unsummarized_polls_in_window_say_so setup: Dec 13 summarized, Dec 15 03:00 AMZN not
    ...
    assert r["window"]["days_back"] == 1 and r["message"] is None and "Old news." in stub.content("story")

def test_summary_exactly_24h_back_is_today(raw, tmp_path):
    p = summarized_db(raw, tmp_path, [("20261214T040000Z", "AMZN", ["a1"], "Edge."),
                                      ("20261215T040000Z", "WMT", ["w1"], "W.")])
    assert run(Routed(), p, tmp_path)[0]["window"]["days_back"] == 0

def test_each_company_steps_back_on_its_own(raw, tmp_path):
    # AMZN only on Dec 13 12:00, WMT at Dec 15 04:00; question names both (guard returns both tickers)
    ...
    assert [r["window"]["days_back"] for r in out] == [1, 0]
```

- [ ] **Step 2: Run, expect FAIL:** `.venv/bin/python -m pytest tests/test_answer.py -v`
- [ ] **Step 3: Implement.** In `_load`: `latest = current_summaries(con, ticker, limit=1)`; if none, `window = None` and `any_summaries = False`. Otherwise:

```python
gap = end - latest[0]["fetched_at"]
k = max(0, math.ceil(gap / WINDOW) - 1)
start, until = end - WINDOW * (k + 1), (end - WINDOW * k if k else None)
```

then `current_summaries(..., since=start, until=until)` and `coverage(..., since=start, until=until)`. In `_start`, drop the `elif not summaries` branch (unreachable now). Put `days_back` in the log dict.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/test_answer.py tests/test_app.py -v`. Expected: all pass.
- [ ] **Step 5: Commit** `git commit -am "answer: step back a day at a time to the newest news"`

### Task 3: Window line and title say when the answer stepped back

**Files:**
- Modify: `tracker/answer.py:378-384` (`window_line`, `title_line`)
- Test: `tests/test_answer.py` (`test_window_line_format`, `test_title_line`)

**Interfaces:**
- Consumes: `window["days_back"]`, read with `.get("days_back", 0)`.
- Produces: `window_line(window) -> str`, `title_line(result) -> str`, and `span_text(window) -> str` (`"Dec 18, 11:00 PM – Dec 19, 11:00 PM ET"`) for Task 4.

- [ ] **Step 1: Write the failing tests**

```python
def test_window_line_steps_back():
    w = {"start": datetime(2026, 12, 19, 4, tzinfo=UTC), "end": datetime(2026, 12, 20, 4, tzinfo=UTC), "days_back": 2}
    assert answer.window_line(w) == ("No news in the last 48 hours. "
                                     "Showing news we collected Dec 18, 11:00 PM – Dec 19, 11:00 PM ET")

def test_window_line_without_days_back_is_today():  # answers cached before this change
    w = {"start": datetime(2026, 12, 5, 14, 5, tzinfo=UTC), "end": datetime(2026, 12, 6, 14, 5, tzinfo=UTC)}
    assert answer.window_line(w) == "News we collected Dec 5, 9:05 AM – Dec 6, 9:05 AM ET"

def test_title_line_steps_back():
    assert answer.title_line({"company": "Amazon", "window": {"days_back": 1}}) == "The most recent news about Amazon"
```

`test_title_line` stays as is: a result with no `window` key, or `window` None (a message-only result), gets today's title.
- [ ] **Step 2: Run, expect FAIL:** `.venv/bin/python -m pytest tests/test_answer.py -k "window_line or title_line" -v`
- [ ] **Step 3: Implement** `span_text`, then `window_line` and `title_line` on top of it, with the Global Constraints wording.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/ -q`. Expected: all pass.
- [ ] **Step 5: Commit** `git commit -am "answer: say when the window stepped back"`

### Task 4: Prompts name the actual span; evals pass it

**Files:**
- Modify: `tracker/answer.py` (`STORY_SYSTEM` ~line 39, `KEYNES_SYSTEM` ~line 77, `story` ~line 151, `keynes_reading` ~line 175, `_start` call sites ~line 326-328)
- Modify: `evals/run_story.py:58-80,182`, `evals/run_keynes.py:66-90,172` (store `loaded[2]` as `case["window"]`, pass it)
- Test: `tests/test_answer.py` (`test_no_citations_in_prompt_or_schema` asserts `"last 24 hours"` in `STORY_SYSTEM`: change it)

**Interfaces:**
- Consumes: Task 3's `span_text(window)`.
- Produces: `story(question, ticker, summaries, client, window=None)`, `keynes_reading(ticker, summaries, price_stats, client, window=None)`. With a window, the user message says `news collected <span_text>`; with None it says `recent news`.

- [ ] **Step 1: Write the failing test**

```python
def test_prompts_get_the_span_not_last_24_hours(raw, tmp_path):
    # the stepped-back DB from test_steps_back_to_newest_day_with_news
    stub = Routed()
    run(stub, p, tmp_path)
    span = "Dec 12, 11:00 PM – Dec 13, 11:00 PM ET"
    assert span in stub.content("story") and span in stub.content("keynes")
    assert "last 24 hours" not in answer.STORY_SYSTEM + answer.KEYNES_SYSTEM + stub.content("story")
```

- [ ] **Step 2: Run, expect FAIL:** `.venv/bin/python -m pytest tests/test_answer.py -k span -v`
- [ ] **Step 3: Implement.** In both system prompts, replace "collected about the company in the last 24 hours" with "collected about the company over one 24-hour span (given with the material)". Add the span to both user messages, pass `result["window"]` from `_start`, and pass `case["window"]` in both evals. Change the evals' skip reason to "no summaries".
- [ ] **Step 4: Run** `.venv/bin/python -m pytest tests/ -q`. Expected: all pass.
- [ ] **Step 5: Re-run the prompt evals** (live, about $0.48 total; CLAUDE.md requires it after a prompt change): `.venv/bin/python evals/run_story.py` and `.venv/bin/python evals/run_keynes.py`. Expected: no new flags against the baselines in the main spec. Report the numbers.
- [ ] **Step 6: Commit** `git commit -am "answer: prompts name the news span; evals pass it"`

### Task 5: Check it on the real page

- [ ] **Step 1:** `.venv/bin/python -m tracker.answer "What has the news said about <a company with no news today>?"`. Expected: the "No news in the last N hours. Showing…" line and a story. If no company is quiet today, check with the test DBs only, and say so.
- [ ] **Step 2:** Open `app.py` in the preview and pick that company. Expected: the same line under "Main themes from the news" and under the price header, with the stepped-back title.
