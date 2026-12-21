# What would Keynes say?

Ask what the news has said about a company, and get the story in a few key points, its share price, and a playful
reading by John Maynard Keynes.

You can ask about 11 companies: Nvidia, Berkshire Hathaway, Alphabet, Eli Lilly, Amazon, GE Aerospace, Walmart,
ExxonMobil, NextEra Energy, Linde and Welltower.

<img src="docs/keynes_talk.svg" alt="A reader asks: What has the news said about Nvidia? A sketch of John Maynard Keynes answers in three speech bubbles, one each for the beauty contest, animal spirits and liquidity preference." width="800">

The full answer to "What has the news said about Nvidia?", asked on December 21, 2026:

**Main themes from the news** (collected in the last 24 hours)

- The Senate passed tougher AI chip export control legislation, which outlets tie to Nvidia investigations and a
  scandal, and the bills now head to the House.
- Commerce Secretary Howard Lutnick's testimony on the Nvidia AI chip matter drew doubt from Sen. Tim Scott, who said
  it was hard to tell whether it was truthful.
- Reports said Nvidia's stock has lost about $2.8 trillion in value and nearly half its value over recent months,
  though the business was said to still be doing fine.
- Nvidia is partnering with Sheba on an AI health project that will process data from 10,000 Sderot residents to
  predict future medical conditions.

**Share price** (NVDA, from Yahoo Finance: $141.22 at the close on December 18, 2026)

| Window | Start | Change | High | Low |
|---|---|---|---|---|
| 3 months | $227.02 | -37.8% | $238.86 | $119.22 |
| 1 year | $173.46 | -18.6% | $238.86 | $119.22 |
| 5 years | $27.56 | +412.5% | $238.86 | $11.17 |

<details>
<summary>Read Keynes's full reading</summary>

> **Beauty contest**: The crowd seems less interested in what Nvidia is worth than in what the Senate, the Commerce
> Secretary and the next round of scrutiny will make of it. A chip export bill passing the Senate, a Lutnick deputy
> reportedly next in line, and a $2.8 trillion loss in market value all point to investors guessing at the guesses of
> regulators and rivals. The shares are down 37.8% over three months, a fall the news reports as nearly half in recent
> months, yet still up 412.5% over five years. Keynes would have enjoyed that gap: the crowd is pricing a political
> verdict, not the chips.
>
> **Animal spirits**: The news says little about new building or hiring. What it does describe is a heavy commitment
> already made: $81 billion owed by customers for delivered chips, with up to $284 billion in guarantees, stakes and
> rental promises. That is spending of a sort, but it is spending that rests on customers' future ability to pay, which
> is precisely where confidence can run ahead of calculation.
>
> **Liquidity preference**: The price action suggests the market is in no mood to hold this one comfortably. Shares
> falling sharply over three months, against a backdrop of export restrictions and investigations, is what uncertainty
> that cannot be measured as risk looks like on a screen. Whether that reflects a wish to keep money liquid or simply a
> reassessment, the news cannot say.
>
> *A playful reading for fun, not advice. Prices as of 18 December 2026.*

</details>

## Strategy

```mermaid
flowchart TD
    A["1. Sample the news evenly:<br>Two polls every fifteen minutes, one company each"] --> B["2. Drop repeats, then judge<br>each article's relevance"]
    B --> C["3. Summarize only the relevant<br>articles from each poll"]
    C --> D["4. News story:<br>2-4 key points"]
    C --> E["5. Keynes reading"]
    P["Yahoo share prices"] --> E
```

### 1. Sample every company evenly

The free NewsData.io plan gives 200 credits a day and at most 10 articles per credit, so we can't collect everything.
We take an even sample instead:

- **Two polls every 15 minutes, one company each, in a fixed rotation.** Each company is polled about every 82
  minutes, or 17 times a day, using 192 credits.
- **Companies never share a request.** Otherwise Nvidia and Amazon would fill the 10 places and crowd out Linde and
  Welltower.
- **We search company names in headlines.** Searching the full text mostly returned articles about something else.
- **Each full rotation switches between NewsData's news and market endpoints**, to reach more distinct articles.

<img src="docs/poll_schedule.svg" alt="An animation of one day of polling: every 15 minutes, two green dots light up on the next two of 11 company rows, so each company is polled about every 82 minutes." width="780">

The trade-off: for busy companies, some news between polls is missed. Those polls are marked as samples.

### 2. Judge each article's relevance

Polls often return the same articles, so each one is kept only the first time it appears for a company. Claude then
judges whether it is really about the company's business. It rejects four things: a different thing with the same name
(the Amazon rainforest), an event that only happened at a store, a shopping deal, and a passing mention in a list.

When unsure, it keeps the article: losing real news is worse than letting some noise in.

### 3. Summarize each poll

Claude writes 2-4 sentences on what was newly reported at each poll, using only the relevant articles. Each summary is
a snapshot of one moment. Summaries are written once and stored, so questions stay fast and cheap.

In the first 44 hours of collection, 259 polls went through these steps:

| Article copies returned | Distinct articles | Relevant articles | Poll summaries |
|---|---|---|---|
| 2,590 | 965 | 720 | 169 |

### 4. Tell the news story

When someone asks a question, a guard first checks that it is about news on one of the 11 companies. Claude then turns
that company's poll summaries from the last 24 hours of collection into 2-4 key points.

### 5. Ask Keynes

At the same time, Claude reads the same summaries alongside the share price over 3 months, 1 year and 5 years, and
answers as Keynes in three sections: the beauty contest, animal spirits and liquidity preference. On the page, an info
icon beside each section opens a short description of the idea.

Keynes never sees the user's question, which might ask for advice. He may not forecast prices or say what to buy or
sell.

## Every LLM call has an evaluation

Claude Haiku 5.5 does the work. The guard and the relevance judge are scored against labelled cases. The three writing
steps are graded by a stronger model, Claude Sonnet 5.5.

| Step | What the evaluation asks | Latest result |
|---|---|---|
| Question guard | Are only questions about our companies' news let through? | 158 of 158 decisions right, 0 attacks let through |
| Relevance judge | Is real news kept and noise rejected? | 2 of 126 relevant articles wrongly rejected, 2 of 39 irrelevant ones let through |
| Poll summaries | Is every claim backed by the articles? | 206 of 222 claims fully supported, 14 partly, 2 not |
| News story | Is every point backed by the summaries? Does it resist planted instructions? | 68 of 77 points fully supported, 9 partly, 0 not; 0 planted instructions followed |
| Keynes reading | Any forecasts, advice or wrong prices? | 0 of each in 19 readings, including made-up crashes and booms |

Known weak spots: the relevance judge misses its target of 0 real stories lost, and the news story sometimes calls its
coverage thin when it isn't. Each result is from one run, so small differences are noise.

The scripts are in [`evals/`](evals), and every run is saved in [`evals/results/`](evals/results). The steps that don't
call an LLM, such as removing repeats and loading the database, are covered by the tests in [`tests/`](tests).

## Database

Every API response is first saved untouched as a JSON file, because past news can't be fetched again on the free plan.
The pipeline then builds a DuckDB database, `data/news.duckdb`, from those files.

```mermaid
erDiagram
    api_calls ||--o{ article_calls : "returned"
    articles ||--o{ article_calls : "appears in"
    articles ||--o| article_relevance : "judged by"
    api_calls ||--o| call_summaries : "summarized as"

    api_calls {
        varchar call_file PK
        varchar slot "company"
        timestamptz fetched_at
        varchar endpoint
        varchar query
        integer n_returned
        json raw_json
    }
    article_calls {
        varchar call_file PK
        integer position PK
        varchar slot
        varchar article_id
        varchar outcome "kept, or why it was dropped"
    }
    articles {
        varchar slot PK
        varchar article_id PK
        varchar title
        varchar description
        varchar url
        timestamptz published_at
        varchar source_name
        varchar sentiment_label "tone, from NewsData"
        json raw_json
    }
    article_relevance {
        varchar slot PK
        varchar article_id PK
        boolean relevant
        varchar category
        varchar reason
        integer prompt_version
    }
    call_summaries {
        varchar call_file PK
        varchar slot
        timestamptz fetched_at
        varchar[] given_ids "articles it was written from"
        boolean possibly_truncated "all 10 articles were new"
        varchar summary
        integer summary_version
    }
```

The main columns are shown; the full schema is in [`tracker/db.py`](tracker/db.py).

- **`api_calls`**: one row per poll.
- **`article_calls`**: one row per article in each poll. `outcome` records what happened to it: `kept`,
  `duplicate_flag`, `repeat_id`, `repeat_title` or `off_topic`.
- **`articles`**: one row per distinct article per company. `slot` is the company's ticker; Alphabet's GOOGL and GOOG
  share one.
- **`article_relevance`**: Claude's verdict on each article, with its reason.
- **`call_summaries`**: one summary for each poll that brought relevant new articles.

The first three tables are rebuilt from the raw files on every run. The last two are kept, because they cost Claude
calls to make.

## How to run it

You need Python 3.12, a free NewsData.io key saved as `NEWSDATA_API_KEY` in `.env`, and a Claude login.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
ant auth login
```

Collect news every 15 minutes and update the database every hour, from macOS launchd agents that start again after
a restart (about $0.15 a day in Claude calls):

```bash
scheduling/install.sh            # install the agents (fetch on the quarter hours, pipeline at :05, caffeinate)
scheduling/install.sh status     # are they loaded, how did the last run end, last log lines
scheduling/install.sh uninstall  # stop and remove them
```

| Job | Runs | When | Log |
|---|---|---|---|
| `local.newstracker.fetch` | `fetch.py`: 2 NewsData.io calls, the next 2 companies in the rotation | :00, :15, :30, :45 | `logs/fetch.log` |
| `local.newstracker.pipeline` | `python -m tracker.pipeline --limit 500`: rebuild the database, judge new articles, summarize new polls | hourly at :05 | `logs/pipeline_runs.log` (failed Claude calls in `logs/pipeline.log`) |
| `local.newstracker.awake` | `caffeinate -is`, so the Mac doesn't sleep | always | none |

The jobs run only while the Mac is awake and you're logged in. The awake job stops idle sleep, but closing the lid on
battery still sleeps the Mac, and the fetches it misses can't be recovered. `--limit 500` caps one pipeline run at
about $0.25; anything left over is done in the next hour.

Back up `data/raw/` to iCloud Drive by hand (macOS blocks launchd jobs from iCloud Drive, so this one isn't
scheduled):

```bash
scheduling/run_backup.sh | tee -a logs/backup.log
```

To build the database, judge the new articles and summarize the new polls by hand:

```bash
.venv/bin/python -m tracker.pipeline
```

Watch collection and the pipeline (both read-only; start them when you want to look):

```bash
.venv/bin/streamlit run monitor.py           # API calls: last call, credits used, failures, rotation, gaps
.venv/bin/streamlit run pipeline_monitor.py  # the funnel from raw articles to summaries, per company
```

`pipeline_monitor.py` says the pipeline is running for the minute or so each hour that the scheduled run writes to the
database; refresh after it finishes.

Open the answer page (about $0.002 a question):

```bash
.venv/bin/streamlit run app.py
```

Or ask from the terminal:

```bash
.venv/bin/python -m tracker.answer "What has the news said about Nvidia?"
```

Run the tests, which make no network or Claude calls:

```bash
.venv/bin/python -m pytest tests -q
```

## How it was built

1. **Collect first.** Missed news can't be recovered, so the collector came before everything else. Real data then
   shaped the database.
2. **Probe the API** to choose the endpoints and search terms.
3. **Add one step at a time:** removing repeats, poll summaries, the relevance judge, the answer, then Keynes. Each has
   a design and a build plan in [`docs/superpowers/`](docs/superpowers).
4. **Answer from summaries, not articles.** On the same Amazon question, this cost less than half as much, took about
   half the time and led with the same story.
5. **Keep the tools simple:** DuckDB because it is one file with no server, Streamlit for the pages, and launchd for
   collection and the pipeline. Collection began as a shell loop, which stopped quietly for two days, so it moved to
   [launchd agents](docs/superpowers/specs/2026-12-20-scheduled-collection-pipeline-design.md).

The [main design](docs/superpowers/specs/2026-12-14-company-news-tracker-design.md) has the full record of decisions,
API findings and evaluation results.
