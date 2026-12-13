"""Review policy: inspect both files, execute pytest, trust process results only."""

import subprocess
from ..schemas import CodeArtifact, QAReport, Execution
from ..sandbox import run


def review(code: CodeArtifact, runner=run) -> QAReport:
    try:
        result = runner(code)
    except subprocess.TimeoutExpired:
        result = Execution(
            exit_code=124,
            stdout="",
            stderr="Exceeded 10 second limit. Check loop termination.",
        )
    output = result.stdout + "\n" + result.stderr
    feedback = []
    if not result.tests_passed:
        feedback = [
            line[:350]
            for line in output.splitlines()
            if line.startswith(("FAILED", "ERROR", "E ", "Preflight", "Exceeded"))
        ][-6:]
        if not feedback:
            feedback = [
                "Inspect the latest pytest diagnostic. Preserve all existing test cases."
            ]
        if (
            "test_burst" in output
            and "self.balance <= tokens" in code.implementation_code
        ):
            feedback.append(
                "Exact capacity must be allowed. Reject only amounts greater than the balance."
            )
    return QAReport(
        tests_passed=result.tests_passed,
        total_tests=result.total_tests,
        failed_tests=result.failed_tests,
        execution_output=output,
        review_feedback=feedback,
        status="PASSED" if result.tests_passed else "NEEDS_REVISION",
        exit_code=result.exit_code,
    )
