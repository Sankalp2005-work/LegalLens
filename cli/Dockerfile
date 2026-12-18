# Standalone CLI scanner. Build with the repository root as the context.
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 LEGALLENS_CACHE=/opt/legallens/.local
WORKDIR /opt/legallens

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 scanner
COPY pyproject.toml README.md ./
COPY cli/ cli/
COPY core/ core/
RUN python -m pip install --no-cache-dir . \
    && mkdir -p .local /reports && chown scanner:scanner .local /reports
USER scanner
RUN python -m core.knowledge_base.ingest_to_vectorstore
ENTRYPOINT ["legallens"]
CMD ["scan", "/repo", "--local", "--output", "/reports"]
