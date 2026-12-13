"""Single-session execution timeline. Only the most recent attempt feeds the coder."""

import asyncio
from io import BytesIO
import os
from pathlib import Path
import sys
from zipfile import ZipFile
import streamlit as st
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.agents.spec_agent import EXAMPLE
from src.orchestrator import develop

load_dotenv(ROOT / ".env")
st.set_page_config(page_title="Dev Squad", layout="wide")
ss = st.session_state
ss.setdefault("events", [])
ss.setdefault("failure", False)
with st.sidebar:
    st.header("Run settings")
    live = st.radio("Generation", ["Local example", "OpenAI"]) == "OpenAI"
    inject = st.toggle("Inject first-pass bug")
    st.caption(
        "Local mode changes the burst comparison. OpenAI mode adds an explicit first-pass failure."
    )
    st.divider()
    st.write("**4 attempts maximum**")
    st.write("**10 seconds per pytest run**")
    st.caption(
        "QA uses the process exit code. The timeline keeps previous versions for comparison."
    )
    if st.button("Clear history"):
        ss.events = []
        ss.failure = False

st.title("Development squad")
st.caption(
    "Product specification  /  Python implementation  /  Independent test review"
)
if live:
    st.info(
        "Custom requests require Docker Compose and an OpenAI key. Use nonconfidential prompts. Generated code runs in a separate worker."
    )
else:
    st.caption(
        "Deterministic Token Bucket example with real pytest execution. No API key required."
    )
request = st.text_area(
    "Feature request",
    EXAMPLE,
    key="custom" if live else "example",
    disabled=not live,
    max_chars=1800,
)
clicked = st.button("Run squad", type="primary", disabled=not request.strip())
status = st.empty()
timeline = st.container()


def render(role, item):
    with timeline:
        if role == "Spec":
            st.subheader("Spec board")
            st.write(item.feature_name)
            st.code(item.interfaces, language=None, wrap_lines=True)
            a, b = st.columns(2)
            for panel, label, lines in [
                (a, "Requirements", item.requirements),
                (b, "Acceptance tests", item.test_cases),
            ]:
                panel.write("**" + label + "**")
                for line in lines:
                    panel.text("• " + line)
        elif role == "Coder":
            st.divider()
            st.subheader(f"Iteration {item.iteration} / 4")
            with st.expander("Coder terminal", expanded=True):
                a, b = st.tabs(["solution.py", "test_solution.py"])
                a.code(item.implementation_code, language="python")
                b.code(item.test_code, language="python")
        else:
            st.write("**QA test runner**")
            (st.success if item.tests_passed else st.error)(
                f"{item.status}  /  Exit {item.exit_code}  /  {item.total_tests} tests  /  {item.failed_tests} failures or errors"
            )
            for comment in item.review_feedback:
                st.text(comment)
            with st.expander(
                "Pytest output and diagnostics", expanded=not item.tests_passed
            ):
                st.code(item.execution_output, language=None, wrap_lines=True)


def notify(role, item):
    ss.events.append((role, item))
    render(role, item)
    n = sum(r == "Coder" for r, _ in ss.events)
    stage = "Running QA" if role == "Coder" else "Preparing implementation"
    status.warning(
        f"IN PROGRESS  /  {stage}  /  Iteration {n if role == 'Coder' else min(n + 1, 4)} of 4"
    )


if clicked:
    ss.events = []
    ss.failure = False
    status.warning("IN PROGRESS  /  Writing specification")
    options = {}
    if live:
        if not os.getenv("OPENAI_API_KEY") or os.getenv("SQUAD_WORKER") != "enabled":
            st.error("Configure the API key and launch with Docker Compose.")
            st.stop()
        from src.live import generate, remote_run

        options = dict(generate=generate, runner=remote_run)
    try:
        asyncio.run(develop(request, inject=inject, notify=notify, **options))
    except Exception:
        ss.failure = True
else:
    for role, item in ss.events:
        render(role, item)

if ss.failure:
    status.error(
        "Run interrupted. Check model access, worker availability and response format. No build approved."
    )
elif ss.events and ss.events[-1][0] == "QA":
    code = ss.events[-2][1]
    report = ss.events[-1][1]
    if report.tests_passed:
        status.success(
            f"CONVERGED (ALL TESTS PASS)  /  Iteration {code.iteration} of 4"
        )
        bundle = BytesIO()
        with ZipFile(bundle, "w") as z:
            z.writestr("solution.py", code.implementation_code)
            z.writestr("test_solution.py", code.test_code)
            z.writestr("qa_report.json", report.model_dump_json(indent=2))
        st.download_button(
            "Download passing build", bundle.getvalue(), "build.zip", "application/zip"
        )
    else:
        status.error("TERMINATED (MAX CYCLES)  /  4 of 4")
