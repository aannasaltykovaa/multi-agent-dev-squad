"""Sequential state machine with a hard four-submission budget."""

import asyncio
from dataclasses import dataclass
from typing import Callable
from .agents import spec_agent, coder_agent, reviewer_agent
from .schemas import CodeArtifact, QAReport, SpecArtifact
from .sandbox import run

MAX_ITERATIONS = 4


@dataclass
class Build:
    spec: SpecArtifact
    code: CodeArtifact
    report: QAReport


async def develop(
    request: str,
    *,
    inject=False,
    generate=None,
    runner=run,
    notify: Callable = lambda *args: None,
) -> Build:
    if generate is not None and runner is run:
        raise ValueError("Generated code needs a separate worker.")
    spec = await asyncio.to_thread(spec_agent.specify, request, generate)
    notify("Spec", spec)
    previous = report = None
    for attempt in range(1, MAX_ITERATIONS + 1):
        code = await asyncio.to_thread(
            coder_agent.write, spec, attempt, previous, report, generate, inject
        )
        notify("Coder", code)
        report = await asyncio.to_thread(reviewer_agent.review, code, runner)
        if not report.tests_passed and attempt == MAX_ITERATIONS:
            report = report.model_copy(update={"status": "MAX_CYCLES_EXCEEDED"})
        notify("QA", report)
        if report.status != "NEEDS_REVISION":
            return Build(spec, code, report)
        previous = code
    raise RuntimeError("Invalid transition")
