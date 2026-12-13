import pytest
from pydantic import ValidationError
from src.schemas import SpecArtifact, CodeArtifact, QAReport
from src.agents.spec_agent import specify, EXAMPLE


def test_round_trip():
    a = specify(EXAMPLE)
    assert SpecArtifact.model_validate_json(a.model_dump_json()) == a


def test_invalid_spec():
    with pytest.raises(ValidationError):
        SpecArtifact(
            feature_name="x", requirements=[], interfaces="x", test_cases=["x"]
        )


@pytest.mark.parametrize("i", [0, 5, "2", True])
def test_invalid_attempt(i):
    with pytest.raises(ValidationError):
        CodeArtifact(implementation_code="x", test_code="y", iteration=i)


def test_inconsistent_report():
    with pytest.raises(ValidationError):
        QAReport(
            tests_passed=True,
            total_tests=2,
            failed_tests=1,
            execution_output="",
            review_feedback=[],
            status="PASSED",
            exit_code=0,
        )
