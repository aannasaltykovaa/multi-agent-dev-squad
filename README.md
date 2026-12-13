# 3-Agent Collaborative Software Development Squad & Iterative QA Convergence

The squad turns an algorithm request into a specification, a Python implementation and a pytest suite. A deterministic reviewer runs the tests and returns a diagnostic report. The controller accepts a passing candidate or stops after four submissions.

## Local example on macOS or Linux

Install [uv](https://docs.astral.sh/uv/) and open this folder in a terminal. Python 3.11 is pinned. The package supports Python 3.11 through 3.13.

```sh
uv sync --frozen
uv run streamlit run src/app.py
```

Open http://localhost:8501. Choose **Local example** and click **Run squad**. This mode uses a predefined specification, code template and targeted repair rule for the Token Bucket task. It executes real pytest without an API key. It does not call an LLM.

Turn on **Inject first-pass bug** and run again. Iteration one incorrectly rejects spending the exact available balance. Expand the QA output to inspect test_burst. The coder uses that diagnostic to change the comparison from <= to < and runs the same nine cases again. The clock uses integer microseconds and the tests use a controlled clock instead of sleeping. Download the passing candidate and QA report with **Download passing build**.

## OpenAI mode and container demo

Use Docker Desktop with Compose v2. Stop any existing Streamlit process on port 8501. For custom tasks copy the environment template once.

```sh
cp -n .env.example .env
```

Set OPENAI_API_KEY in .env. The default model is gpt-4o-mini. Keep the key out of Git and off camera. Start both services from this directory.

```sh
docker compose up --build
```

Open http://localhost:8501 and select **OpenAI**. Try this request.

> Build an LRU cache with capacity three, expiration in seconds and an injectable clock. Test eviction order, expiration at the exact boundary and updates to existing keys.

The Spec and Coder roles make separate structured model calls. QA is a rules-based reviewer. The OpenAI injection toggle adds a deliberate assertion failure to the first module. The model receives the failed candidate and the latest trace for repair. Model output can vary. A run uses one specification call and at most four coding calls. Provider fees may apply. Use only nonconfidential requests. A missing key or unavailable worker stops live generation. Local mode also works inside Compose without a key.

In another terminal use these commands to inspect the services and run project tests.

```sh
docker compose ps
docker compose exec web pytest -v -p no:cacheprovider
```

Stop with `docker compose down`. Recreate the containers after changing credentials.

## Collaboration diagram

```mermaid
flowchart TD
    U[Feature request] --> S[Product Spec Agent]
    S -->|SpecArtifact| C[Coder Agent]
    C -->|CodeArtifact| R[Reviewer and QA Agent]
    R --> B[AST, Ruff and sandboxed pytest]
    B -->|Exit code, logs and XML counts| G{QA review gate}
    G -->|Passed| D[Download build]
    G -->|Failed before attempt four| F[Latest QA feedback and candidate]
    F --> C
    G -->|Fourth failure| X[MAX_CYCLES_EXCEEDED]
```

## Contracts and responsibilities

- **src/agents/spec_agent.py** turns the request into SpecArtifact with feature_name, requirements, test_cases and interfaces. It has no access to prior candidates.
- **src/agents/coder_agent.py** returns implementation_code and test_code. The controller supplies the iteration number in CodeArtifact. On retries the coder gets the specification, one previous candidate and the latest feedback plus a bounded trace.
- **src/agents/reviewer_agent.py** checks the runner result. QAReport contains tests_passed, total_tests, failed_tests, execution_output, review_feedback, status and exit_code. It never asks a model to decide whether tests passed.
- **src/schemas.py** forbids extra fields and validates types, lengths, counters and status consistency. **src/orchestrator.py** runs the async loop and keeps UI events separate from model context. **src/app.py** presents each submission and offers a ZIP only after approval.

## Execution boundaries

The runner accepts two fixed filenames and checks imports and AST operations. Ruff checks selected error rules. Each pytest invocation uses an argument list, shell=False, an isolated interpreter, fresh temporary storage, no inherited API key, no automatic third-party pytest plugins and a 10-second deadline. A separate lint stage has a three-second timeout. CPU and file-size limits apply to the child, with an additional Linux address-space limit. The reviewer retains the last 12 KB of each output stream and reads test counts from JUnit XML. A preflight failure, timeout or nonzero exit prevents approval.

Only bundled fixture code runs locally through the UI. The Compose worker for model-generated files runs without the OpenAI key, host mounts or a published port. It uses a private internal network, a read-only root filesystem, temporary writable storage, dropped capabilities and resource limits. It shares a network with the web service. This classroom sandbox is unsuitable for hostile multi-tenant execution. AST checks and passing generated tests cannot guarantee security or full correctness. Keep the interface local and inspect downloaded code before reuse.

## QA and audit

```sh
uv run pytest -v
```

The suite checks execution, assertion output, timeout termination, cleanup, schema validation, context pruning, the four-attempt ceiling, the worker endpoint and Streamlit repair flow. The timeout test uses a shorter one-second deadline for speed and another test checks the default ten-second setting.

[AI audit](ai_prompt_log.md) includes the assignment prompt and fixes for skipped suites, empty solutions and conflicting QA reports. [Test results](audit/final.txt) and both local demonstration attempts are included under audit/.
