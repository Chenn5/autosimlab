ARG BASE_IMAGE=ghcr.io/astral-sh/uv:python3.12-trixie-slim
FROM ${BASE_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AUTOSIMLAB_DATA_ROOT=/var/lib/autosimlab

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        net-tools \
        netcat-openbsd \
        openssh-client \
        rsync \
        $(if ! command -v python3 >/dev/null 2>&1; then echo python3 python3-pip; elif ! python3 -m pip --version >/dev/null 2>&1; then echo python3-pip; fi) \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --shell /bin/bash autosimlab

WORKDIR /app

COPY pyproject.toml /app/pyproject.toml
COPY src /app/src
COPY scripts /app/scripts
COPY autosimlab_cp2k_codex_pack /app/autosimlab_cp2k_codex_pack
COPY config /app/config
COPY README.md /app/README.md

RUN python3 -m pip install --no-cache-dir .

RUN mkdir -p /var/lib/autosimlab /home/autosimlab/.ssh \
    && chown -R autosimlab:autosimlab /var/lib/autosimlab /home/autosimlab /app

USER autosimlab

CMD ["python3", "scripts/autosimlab", "dashboard", "--host", "0.0.0.0", "--port", "8787"]
