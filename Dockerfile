# FinQuery — Streamlit app container.
#
# Target: Azure Container Apps, scale-to-zero (min replicas 0), same region as
# the Flexible Server. Container Apps supports the WebSocket connection
# Streamlit needs for its rerun channel.
#
# Build:  docker build -t finquery:local .
# Run:    docker run --rm -p 8000:8000 --env-file .env finquery:local

FROM python:3.13-slim

# Python: no .pyc files, unbuffered logs so Container Apps log streaming is live.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Dependencies first so the layer caches across code changes.
# psycopg2-binary ships manylinux wheels, so no compiler is needed here.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application code. SQL/ and scripts/ come along: scripts/refresh_molap.py runs
# SQL/03_molap/molap_tables.sql from the same image in the scheduled job.
COPY main.py .
COPY app/ ./app/
COPY scripts/ ./scripts/
COPY SQL/ ./SQL/

# Run as a non-root user.
RUN useradd --create-home --uid 10001 finquery \
    && chown -R finquery:finquery /app
USER finquery

EXPOSE 8000

# Streamlit's own health endpoint; Container Apps probes this for readiness.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/_stcore/health', timeout=4).status == 200 else 1)"

# enableCORS and enableXsrfProtection both stay on (their defaults), which is
# consistent with Container Apps ingress: ingress terminates TLS and forwards to
# this port, so the browser talks to a single origin and the WebSocket upgrade
# is same-origin. Do not disable CORS here — on a public URL that would let any
# origin open a WebSocket to the app, and XSRF protection does not stop it.
CMD ["streamlit", "run", "main.py", \
     "--server.port=8000", \
     "--server.address=0.0.0.0", \
     "--server.headless=true", \
     "--server.enableXsrfProtection=true", \
     "--browser.gatherUsageStats=false"]
