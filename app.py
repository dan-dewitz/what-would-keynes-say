"""Answer page: what would Keynes say about a tracked company's last 24 hours of news (by collection time)?

    .venv/bin/streamlit run app.py

A front end for tracker.answer.begin(): the query guard, then the company's call summaries in data/news.duckdb
(build them with `python -m tracker.pipeline`) go to two calls at once: a short story (the main themes)
and a Keynes reading. Yahoo prices are shown first, then the themes, then Keynes, each as soon as it's back. Each question costs about $0.003, so the page asks
only when Ask is pressed and reuses a finished answer for 10 minutes.
"""

import re
import time
from pathlib import Path

import streamlit as st

from tracker import answer
from tracker.query_guard import COMPANIES

WINDOWS = {"3m": "3 months", "1y": "1 year", "5y": "5 years"}
REUSE_SECONDS = 600
KEYNES_SKETCH = Path(__file__).parent / "assets" / "keynes_sketch.png"  # grey lines, transparent: any theme


def md(text):
    """Escape model and article text for Markdown: `$` starts a LaTeX formula and brackets break links."""
    return re.sub(r"([\\$\[\]])", r"\\\1", str(text))


@st.cache_resource
def finished_answers():
    """Finished answers by question, shared across sessions: {question: (time, str or list of result dicts)}."""
    return {}


def fill_question():
    if st.session_state.pick:
        st.session_state.question = f"What has the news said about {st.session_state.pick} in the last 24 hours?"


def reusable(out):
    """Whether a finished answer may be shown again: not one that tells the user to try again, nor one whose
    prices couldn't be fetched (a result with a message, such as no news, never asked for prices)."""
    if isinstance(out, str):
        return out not in answer.TRANSIENT
    return not any(r["message"] in answer.TRANSIENT or (not r["message"] and not r["prices"]) for r in out)


def remember(question, out):
    if reusable(out):
        finished_answers()[question] = (time.time(), out)


def show_prices(p):
    if not p:
        st.info("Price data unavailable: Yahoo couldn't be reached.")
        return
    with st.container(horizontal=True):
        st.metric(f"Price on {p['as_of']}", f"${p['current']:,.2f}", border=True)
        for key, name in WINDOWS.items():
            w = p["windows"][key]
            st.metric(name + (" (partial)" if w["partial"] else ""), f"{w['change_pct']:+.1f}%", border=True)


def show_reading(reading):
    """The Keynes reading, with an info icon beside each section's label that opens what the idea means."""
    split = answer.split_sections(reading)
    if not split:  # a label is missing: show the text as it came
        st.markdown(md(reading))
        return
    intro, sections = split
    if intro:
        st.markdown(md(intro))
    for name, body in sections.items():
        with st.container(horizontal=True, vertical_alignment="center", gap="xsmall"):
            st.markdown(f"**{name}**", width="content")
            with st.popover("", icon=":material/info:", type="tertiary", help=f"What is {name[0].lower()}{name[1:]}?"):
                st.markdown(f"**{name}**")
                st.markdown(answer.KEYNES_IDEAS[name])
        st.markdown(md(body))


def show(p):
    """One company's answer, piece by piece: prices as soon as they're back, then the news themes, then Keynes."""
    result = p.result
    st.header(md(f"{result['company']} ({result['ticker']})"), divider="gray")
    if result["message"] and result["message"] != answer.FAILED:  # FAILED is known only once both calls are back
        if result.get("window"):
            st.caption(answer.window_line(result["window"]))
        st.warning(result["message"])
        return
    with st.spinner("Fetching share prices..."):
        prices = p.wait_prices()
    show_prices(prices)
    st.subheader("Main themes from the news")
    if result.get("window"):
        st.caption(answer.window_line(result["window"]))
    st.caption(md(answer.coverage_line(result["coverage"])))
    with st.spinner("Reading the news..."):
        points = p.wait_story()
    if points:
        st.markdown("\n".join(f"- {md(point)}" for point in points))
    else:
        st.caption("No themes this time.")
    st.subheader("Keynes's analysis")
    with st.spinner("Keynes is thinking..."):
        reading = p.wait_keynes()
    if reading:
        show_reading(reading)
    else:
        st.caption("No reading this time.")
    if not points and not reading:
        st.warning(answer.FAILED)


st.set_page_config(page_title="What would Keynes say?")
sketch, heading = st.columns([1, 4], vertical_alignment="center")
sketch.image(KEYNES_SKETCH, width=140, alt="Sketch of John Maynard Keynes")
heading.title("What would Keynes say?")
heading.caption("Pick a company to see its share price, the main themes in the news we collected over the last "
                "24 hours, and what Keynes might make of it all.")

st.pills("Company", list(COMPANIES), key="pick", on_change=fill_question,
         format_func=lambda t: f"{COMPANIES[t]} ({t})")
with st.form("ask_form", border=False):
    st.text_input("Your question", key="question", placeholder="What has the news said about AMZN in the last 24 hours?")
    submitted = st.form_submit_button("Ask", type="primary", icon=":material/search:")

if submitted:
    question = st.session_state.question.strip()
    if not question:
        st.warning("Type a question or pick a company first.")
    else:
        st.session_state.error, st.session_state.out = None, None
        hit = finished_answers().get(question)
        inflight = st.session_state.get("inflight")
        if inflight and inflight[0] == question:
            pass  # already on its way: keep showing it rather than paying again
        elif hit and time.time() - hit[0] < REUSE_SECONDS:
            st.session_state.out, st.session_state.inflight = hit[1], None
        else:
            try:
                with st.spinner("Checking the question..."):
                    out = answer.begin(question)
            except Exception as exc:  # e.g. no API credentials: show it rather than a traceback
                st.session_state.error, st.session_state.inflight = str(exc), None
            else:
                if isinstance(out, str):
                    st.session_state.out, st.session_state.inflight = out, None
                    remember(question, out)
                else:
                    # Kept in session state so a click while Keynes is thinking picks the answer up again
                    st.session_state.inflight = (question, out)

if st.session_state.get("error"):
    st.error(f"Couldn't answer the question: {st.session_state.error}")
out = st.session_state.get("out")
inflight = st.session_state.get("inflight")
if inflight:
    question, pending = inflight
    for p in pending:
        show(p)  # waits only for what isn't back yet
    results = [p.finish() for p in pending]
    st.session_state.out = results
    del st.session_state["inflight"]
    remember(question, results)
elif isinstance(out, str):
    st.info(out)
elif out:
    for result in out:
        show(answer.Pending.ready(result))
