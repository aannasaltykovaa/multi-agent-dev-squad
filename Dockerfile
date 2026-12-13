FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project && useradd --create-home squad
COPY src ./src
COPY tests ./tests
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
USER squad
CMD ["streamlit","run","src/app.py","--server.address=0.0.0.0","--server.headless=true","--browser.gatherUsageStats=false"]
