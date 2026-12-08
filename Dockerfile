# Linux environment for the sandboxed runner: system Python 3.12 + bubblewrap.
# The sandbox executes candidates with /usr/bin/python3, so the base image pins
# the interpreter that produces the published results.
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3 python3-venv bubblewrap ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/requirements.txt
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements.txt

ENV PATH="/opt/venv/bin:${PATH}"
WORKDIR /app
COPY . /app

CMD ["python", "-m", "pytest", "-q"]
