ARG BASE_IMAGE=ghcr.io/astral-sh/uv:python3.12-trixie-slim
ARG HTTP_PROXY=
ARG HTTPS_PROXY=
ARG ALL_PROXY=
ARG NO_PROXY=
ARG DEBIAN_MIRROR=https://deb.debian.org/debian
ARG DEBIAN_SECURITY_MIRROR=https://deb.debian.org/debian-security
ARG DEBIAN_FAKEIP_FALLBACK_MIRROR=https://mirrors.tuna.tsinghua.edu.cn/debian
ARG DEBIAN_FAKEIP_FALLBACK_SECURITY_MIRROR=https://mirrors.tuna.tsinghua.edu.cn/debian-security
FROM ${BASE_IMAGE}

ARG HTTP_PROXY=
ARG HTTPS_PROXY=
ARG ALL_PROXY=
ARG NO_PROXY=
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
    NO_PROXY=${NO_PROXY}

RUN set -eux; \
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
    install_packages() { \
      apt-get -o Acquire::Retries=3 -o Acquire::ForceIPv4=true update && \
      apt-get -o Acquire::Retries=3 -o Acquire::ForceIPv4=true install -y --no-install-recommends \
        ca-certificates \
        net-tools \
        netcat-openbsd \
        openssh-client \
        rsync \
        $(if ! command -v python3 >/dev/null 2>&1; then echo python3 python3-pip; elif ! python3 -m pip --version >/dev/null 2>&1; then echo python3-pip; fi); \
    }; \
    for attempt in 1 2 3 4 5; do \
      if install_packages; then \
        rm -rf /var/lib/apt/lists/*; \
        break; \
      fi; \
      if [ "$attempt" = 5 ]; then \
        exit 1; \
      fi; \
      rm -rf /var/lib/apt/lists/*; \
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

RUN python3 -m pip install --no-cache-dir .

RUN mkdir -p /var/lib/autosimlab /home/autosimlab/.ssh \
    && chown -R autosimlab:autosimlab /var/lib/autosimlab /home/autosimlab /app

USER autosimlab

CMD ["python3", "scripts/autosimlab", "dashboard", "--host", "0.0.0.0", "--port", "8787"]
