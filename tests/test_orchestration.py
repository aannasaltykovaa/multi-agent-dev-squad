import asyncio
from src.orchestrator import develop
from src.agents.spec_agent import EXAMPLE
from src.schemas import Execution


def test_first_pass():
    calls = []

    def success(code):
        calls.append(code.iteration)
        return Execution(exit_code=0, total_tests=1, stdout="", stderr="")

    result = asyncio.run(develop(EXAMPLE, runner=success))
    assert result.report.status == "PASSED" and calls == [1]


def test_limit():
    calls = []

    def fail(code):
        calls.append(code.iteration)
        return Execution(
            exit_code=1,
            total_tests=1,
            failed_tests=1,
            stdout="ALL PASSED",
            stderr="failure",
        )

    result = asyncio.run(develop(EXAMPLE, runner=fail))
    assert calls == [1, 2, 3, 4]
    assert (
        result.report.status == "MAX_CYCLES_EXCEEDED" and not result.report.tests_passed
    )


def test_real_repair():
    events = []
    result = asyncio.run(
        develop(EXAMPLE, inject=True, notify=lambda n, a: events.append(a))
    )
    assert result.code.iteration == 2 and result.report.tests_passed
    assert "test_burst" in events[2].execution_output
    assert events[1].test_code == events[3].test_code


def test_context_partition():
    from src.schemas import Draft, SpecArtifact
    from src.agents.spec_agent import specify

    captured = []

    def generate(role, payload, contract):
        captured.append(payload)
        if contract == SpecArtifact:
            return specify(EXAMPLE)
        return Draft(implementation_code="x=1", test_code="def test_one(): assert True")

    def fail(code):
        return Execution(exit_code=1, stdout="x" * 5000, stderr="")

    asyncio.run(develop(EXAMPLE, generate=generate, runner=fail))
    assert list(captured[1]) == ["spec"]
    assert set(captured[-1]) == {"spec", "previous", "feedback", "trace"}
    assert (
        len(captured[-1]["trace"]) <= 2500
        and captured[-1]["previous"]["iteration"] == 3
    )


def test_external_generation_requires_worker():
    import pytest

    with pytest.raises(ValueError):
        asyncio.run(develop(EXAMPLE, generate=lambda *a: None))
