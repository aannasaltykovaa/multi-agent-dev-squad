"""Validated handoffs. Extra fields are never passed between roles."""

from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1, max_length=2000)]
Items = Annotated[list[Text], Field(min_length=1, max_length=15)]


class Artifact(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class SpecArtifact(Artifact):
    feature_name: Text
    requirements: Items
    test_cases: Items
    interfaces: Text


class CodeArtifact(Artifact):
    implementation_code: str = Field(min_length=1, max_length=24000)
    test_code: str = Field(min_length=1, max_length=24000)
    iteration: int = Field(ge=1, le=4)


class Execution(Artifact):
    exit_code: int
    stdout: str
    stderr: str
    total_tests: int = 0
    failed_tests: int = 0

    @property
    def tests_passed(self) -> bool:
        return self.exit_code == 0


class QAReport(Artifact):
    tests_passed: bool
    total_tests: int = Field(ge=0)
    failed_tests: int = Field(ge=0)
    execution_output: str
    review_feedback: list[str]
    status: Literal["PASSED", "NEEDS_REVISION", "MAX_CYCLES_EXCEEDED"]
    exit_code: int

    @model_validator(mode="after")
    def check(self):
        if (
            self.tests_passed != (self.exit_code == 0)
            or self.tests_passed != (self.status == "PASSED")
            or self.failed_tests > self.total_tests
            or (self.tests_passed and (self.failed_tests or self.total_tests == 0))
        ):
            raise ValueError("Inconsistent test results")
        return self


class Draft(Artifact):
    implementation_code: str
    test_code: str
