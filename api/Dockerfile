FROM node:22-bookworm-slim AS frontend
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/index.html web/tsconfig.json web/vite.config.ts ./
COPY web/src/ src/
RUN npm run build

FROM python:3.11-slim
WORKDIR /opt/legallens
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    LEGALLENS_HOST=0.0.0.0 PORT=10000 \
    LEGALLENS_CACHE=/opt/legallens/.local LEGALLENS_DATA=/var/data/jobs

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libseccomp2 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 scanner \
    && mkdir -p .local /var/data && chown scanner:scanner .local /var/data
COPY pyproject.toml README.md ./
COPY cli/ cli/
COPY core/ core/
COPY api/requirements.txt api/requirements.txt
RUN python -m pip install --no-cache-dir . -r api/requirements.txt

USER scanner
# Keep the model and index in the image, separate from the mounted job database.
RUN python -m core.knowledge_base.ingest_to_vectorstore
COPY api/*.py api/
COPY docs/demo/ docs/demo/
COPY --from=frontend /web/dist/ web/dist/
EXPOSE 10000
CMD ["python", "-m", "api"]
