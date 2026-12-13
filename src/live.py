"""The OpenAI host sends only the two candidate files and attempt number to the worker."""

import json
import os
import httpx
from openai import OpenAI
from .schemas import CodeArtifact, Execution
from .sandbox import ALLOWED


def generate(role, payload, contract):
    instructions = role + " Allowed import roots: " + ", ".join(sorted(ALLOWED))
    with OpenAI(timeout=60, max_retries=0) as client:
        reply = (
            client.beta.chat.completions.parse
            if not hasattr(client.chat.completions, "parse")
            else client.chat.completions.parse
        )
        response = reply(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=[
                {"role": "system", "content": instructions},
                {"role": "user", "content": json.dumps(payload)},
            ],
            response_format=contract,
        )
        return contract.model_validate(response.choices[0].message.parsed)


def remote_run(code: CodeArtifact) -> Execution:
    with httpx.Client(timeout=16, trust_env=False) as client:
        response = client.post("http://runner:8000/check", json=code.model_dump())
        return Execution.model_validate_json(response.raise_for_status().content)
