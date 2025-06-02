FROM python:3.11-slim-bookworm

LABEL maintainer="flowledger"

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        git \
        curl \
        postgresql-client \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt --break-system-packages

COPY . /app

RUN pip install --no-cache-dir build==1.2.1 \
    && python -m build --wheel \
    && pip install --no-cache-dir ./dist/flowledger-0.1.0-py3-none-any.whl

RUN mkdir -p /logs/verifier \
    && echo 0 > /logs/verifier/reward.txt \
    && chmod -R 0777 /logs

RUN mkdir -p /tmp/flowledger

USER root

HEALTHCHECK --interval=5s --timeout=2s --start-period=2s --retries=2 CMD true

ENTRYPOINT []
CMD ["bash"]
