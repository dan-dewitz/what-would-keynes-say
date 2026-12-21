# Step back a day when a company has no news: design

Short design (a small change). Approved by the user 2026-12-20. Extends the
[24-hour answer design](2026-12-16-24-hour-answer-design.md).

## Intent

A quiet company shouldn't get an empty answer. Today, when a company has no summarized news in the 24-hour window,
the page shows only a warning ("No news collected for X in the last 24 hours."). Instead, the answer goes back one day
at a time until it finds news, answers from that day, and says plainly that it did.

## User decisions (2026-12-20)

- **Step back 24 hours at a time** until a window has news, and note it in the line under "Main themes from the news"
  (the window line), e.g.

  > No news in the last 24 hours. Showing news we collected Dec 18, 11:00 PM – Dec 19, 11:00 PM ET

- **Step back even when the last 24 hours have polls still waiting for a summary.** With the pipeline running hourly
  (launchd, since 2026-12-20), unsummarized polls are short-lived, so a "not summarized yet" message isn't worth
  keeping as a stop. (An earlier proposal to keep that message was rejected.)

## Approaches

- **Step back in whole 24-hour windows, each company on its own (chosen).** Windows stay aligned to the same anchor
  (the newest poll of any company), so the dates read cleanly, and the material sent to the story and Keynes calls is
  always one day's polls, as now.
- *One window widened to 48 h, 72 h, …:* same summaries (the newer day was empty), but the caption would cover a
  span that was mostly empty. Not chosen.
- *Take the company's latest N polls whatever their age:* drops the day boundary the rest of the answer is built on.
  Not chosen.

## Design

- **Window search:** windows are `[end − 24h·(k+1), end − 24h·k)` for k = 0, 1, 2, …, with `end` the newest poll of any
  company (unchanged). k = 0 keeps today's inclusive end. Stop at the first window with current summaries for the
  company. Stop searching once the window starts before the company's oldest poll. Each company in a multi-company
  question steps back on its own.
- **Nothing anywhere:** if the company has no current summaries at all, keep the existing "No news summaries for X
  yet" message.
- **Window line:** when k > 0, prefix it with "No news in the last 24 hours." (or "…in the last 48 hours." when k = 2,
  and so on: 24·k hours). Exact wording is the builder's, keeping that shape.
- **Title:** "What the news said about X in the last 24 hours" when k = 0; "The most recent news about X" when k > 0
  (my call).
- **Prompts:** the story and Keynes prompts and the story's user message stop saying "the last 24 hours" and say the
  material is the news collected in a given span, with the span's dates. Re-run `evals/run_story.py` and
  `evals/run_keynes.py` after the prompt change.
- **Prices:** unchanged: current prices, fetched as now.
- **Log:** the answer log line records the step-back count k.

## Left to the builder

Where the search lives (`_load` is the natural place), the field name for k in the result, and the tests: a company
with news only two days back, a company with no summaries at all, and k = 0 behaving exactly as today.
