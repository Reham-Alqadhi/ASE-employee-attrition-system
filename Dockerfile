# Runtime image for the Employee Attrition Prediction System.
#
# Two stages, so the final image carries only the installed packages and the
# application: no compiler, no pip cache, no test tooling. The process runs as an
# unprivileged user, which is one of the controls listed in the security section of
# the documentation.

# ---------------------------------------------------------------- build stage
FROM python:3.11-slim AS build

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build
COPY requirements.txt .
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

# -------------------------------------------------------------- runtime stage
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    ATTRITION_DB=/app/data/attrition.db \
    ATTRITION_MODEL=/app/model/model.json \
    ATTRITION_PORT=8000

# A named, unprivileged account. Nothing in the container runs as root.
RUN useradd --create-home --uid 10001 appuser

WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY src/ ./src/
COPY model/ ./model/

# The database lives on a volume mounted here, so the directory must belong to appuser.
RUN mkdir -p /app/data && chown -R appuser:appuser /app

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3).status==200 else 1)"

# The entry point creates the database on first start, then serves the application.
CMD ["python", "-m", "attrition.web.app"]
