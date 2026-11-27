FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv/oral
COPY requirements.txt .
RUN --mount=type=secret,id=oral_build_ca \
    if [ -s /run/secrets/oral_build_ca ]; then \
        cat /etc/ssl/certs/ca-certificates.crt /run/secrets/oral_build_ca > /tmp/oral-build-ca.pem; \
        export PIP_CERT=/tmp/oral-build-ca.pem; \
        trap 'rm -f /tmp/oral-build-ca.pem' EXIT; \
    fi; \
    pip install -r requirements.txt && useradd --create-home --uid 10001 oral
COPY alembic.ini .
COPY app app
COPY migrations migrations
COPY scripts scripts
USER oral
