# syntax=docker/dockerfile:1.7

ARG BASE_IMAGE=ghcr.io/astral-sh/uv:python3.12-trixie-slim
ARG HTTP_PROXY=
ARG HTTPS_PROXY=
ARG ALL_PROXY=
ARG NO_PROXY=
ARG PIP_INDEX_URL=
ARG PIP_EXTRA_INDEX_URL=
ARG PIP_TRUSTED_HOST=
ARG PIP_DEFAULT_TIMEOUT=180
ARG PIP_RETRIES=10
ARG DEBIAN_MIRROR=https://deb.debian.org/debian
ARG DEBIAN_SECURITY_MIRROR=https://deb.debian.org/debian-security
ARG DEBIAN_FAKEIP_FALLBACK_MIRROR=https://mirrors.aliyun.com/debian
ARG DEBIAN_FAKEIP_FALLBACK_SECURITY_MIRROR=https://mirrors.aliyun.com/debian-security
FROM ${BASE_IMAGE}

ARG HTTP_PROXY=
ARG HTTPS_PROXY=
ARG ALL_PROXY=
ARG NO_PROXY=
ARG PIP_INDEX_URL
ARG PIP_EXTRA_INDEX_URL
ARG PIP_TRUSTED_HOST
ARG PIP_DEFAULT_TIMEOUT
ARG PIP_RETRIES
ARG DEBIAN_MIRROR
ARG DEBIAN_SECURITY_MIRROR
ARG DEBIAN_FAKEIP_FALLBACK_MIRROR
ARG DEBIAN_FAKEIP_FALLBACK_SECURITY_MIRROR

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AUTOSIMLAB_DATA_ROOT=/var/lib/autosimlab \
    HTTP_PROXY=${HTTP_PROXY} \
    HTTPS_PROXY=${HTTPS_PROXY} \
    ALL_PROXY=${ALL_PROXY} \
    NO_PROXY=${NO_PROXY} \
    http_proxy=${HTTP_PROXY} \
    https_proxy=${HTTPS_PROXY} \
    all_proxy=${ALL_PROXY} \
    no_proxy=${NO_PROXY} \
    PIP_INDEX_URL=${PIP_INDEX_URL} \
    PIP_EXTRA_INDEX_URL=${PIP_EXTRA_INDEX_URL} \
    PIP_TRUSTED_HOST=${PIP_TRUSTED_HOST} \
    PIP_DEFAULT_TIMEOUT=${PIP_DEFAULT_TIMEOUT} \
    PIP_RETRIES=${PIP_RETRIES} \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    set -eux; \
    normalize_proxy() { \
      value="$1"; \
      printf '%s' "$value" | sed 's/127\.0\.0\.1/host.docker.internal/g; s/localhost/host.docker.internal/g'; \
    }; \
    HTTP_PROXY="$(normalize_proxy "${HTTP_PROXY}")"; \
    HTTPS_PROXY="$(normalize_proxy "${HTTPS_PROXY}")"; \
    ALL_PROXY="$(normalize_proxy "${ALL_PROXY}")"; \
    export HTTP_PROXY HTTPS_PROXY ALL_PROXY NO_PROXY; \
    export http_proxy="${HTTP_PROXY}" https_proxy="${HTTPS_PROXY}" all_proxy="${ALL_PROXY}" no_proxy="${NO_PROXY}"; \
    export DEBIAN_FRONTEND=noninteractive; \
    debian_mirror="${DEBIAN_MIRROR}"; \
    debian_security_mirror="${DEBIAN_SECURITY_MIRROR}"; \
    resolved_fake_ip_hosts="$(getent ahostsv4 deb.debian.org | awk '{print $1}' | sort -u || true)"; \
    if printf '%s\n' "${resolved_fake_ip_hosts}" | grep -Eq '^198\.(18|19)\.'; then \
      echo "Detected fake-IP DNS for deb.debian.org (${resolved_fake_ip_hosts}); switching APT mirrors."; \
      debian_mirror="${DEBIAN_FAKEIP_FALLBACK_MIRROR}"; \
      debian_security_mirror="${DEBIAN_FAKEIP_FALLBACK_SECURITY_MIRROR}"; \
    fi; \
    sed -i \
      -e "s|http://deb.debian.org/debian|${debian_mirror}|g" \
      -e "s|http://deb.debian.org/debian-security|${debian_security_mirror}|g" \
      /etc/apt/sources.list.d/debian.sources; \
    apt_options="-o Acquire::Retries=3 -o Acquire::ForceIPv4=true -o Acquire::PDiffs=false -o Acquire::Languages=none"; \
    install_packages() { \
      apt-get ${apt_options} update && \
      apt-get ${apt_options} install -y --no-install-recommends \
        ca-certificates \
        net-tools \
        netcat-openbsd \
        openssh-client \
        rsync \
        $(if ! command -v python3 >/dev/null 2>&1; then echo python3 python3-pip; elif ! python3 -m pip --version >/dev/null 2>&1; then echo python3-pip; fi); \
    }; \
    for attempt in 1 2 3 4 5; do \
      if install_packages; then \
        apt-get clean; \
        break; \
      fi; \
      if [ "$attempt" = 5 ]; then \
        exit 1; \
      fi; \
      apt-get clean; \
      sleep $((attempt * 5)); \
    done

RUN useradd --create-home --shell /bin/bash autosimlab

WORKDIR /app

COPY pyproject.toml /app/pyproject.toml
COPY src /app/src
COPY scripts /app/scripts
COPY autosimlab_cp2k_codex_pack /app/autosimlab_cp2k_codex_pack
COPY config /app/config
COPY README.md /app/README.md

RUN set -eux; \
    normalize_proxy() { \
      value="$1"; \
      printf '%s' "$value" | sed 's/127\.0\.0\.1/host.docker.internal/g; s/localhost/host.docker.internal/g'; \
    }; \
    HTTP_PROXY="$(normalize_proxy "${HTTP_PROXY}")"; \
    HTTPS_PROXY="$(normalize_proxy "${HTTPS_PROXY}")"; \
    ALL_PROXY="$(normalize_proxy "${ALL_PROXY}")"; \
    export HTTP_PROXY HTTPS_PROXY ALL_PROXY NO_PROXY; \
    export http_proxy="${HTTP_PROXY}" https_proxy="${HTTPS_PROXY}" all_proxy="${ALL_PROXY}" no_proxy="${NO_PROXY}"; \
    install_autosimlab() { \
      python3 -m pip install \
        --no-cache-dir \
        --disable-pip-version-check \
        --retries "${PIP_RETRIES}" \
        --timeout "${PIP_DEFAULT_TIMEOUT}" \
        .; \
    }; \
    for attempt in 1 2 3; do \
      if install_autosimlab; then \
        break; \
      fi; \
      if [ "$attempt" = 3 ]; then \
        exit 1; \
      fi; \
      sleep $((attempt * 10)); \
    done

RUN mkdir -p /var/lib/autosimlab /home/autosimlab/.ssh \
    && chown -R autosimlab:autosimlab /var/lib/autosimlab /home/autosimlab /app

USER autosimlab

CMD ["python3", "scripts/autosimlab", "dashboard", "--host", "0.0.0.0", "--port", "8787"]
