# Build from the repository root with docker build -f runner/Dockerfile -t harnessindex:v2 .
FROM golang:1.24-bookworm AS go
FROM node:22-bookworm
COPY --from=go /usr/local/go /usr/local/go
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 git bash coreutils build-essential curl unzip \
    && rm -rf /var/lib/apt/lists/* \
    && usermod -l bench -d /home/bench -m node && groupmod -n bench node \
    && test "$(id -u bench)" = 1000
RUN curl -fsSL https://bun.sh/install -o /tmp/install-bun.sh \
    && BUN_INSTALL=/usr/local bash /tmp/install-bun.sh \
    && rm /tmp/install-bun.sh

ARG CLAUDE_VERSION=2.1.353
ARG CODEX_VERSION=0.179.0
ARG OPENCODE_VERSION=1.19.6
ARG OH_MY_OPENCODE_VERSION=5.1.164
ARG KILO_VERSION=7.10.0
ARG PI_VERSION=0.73.1
ARG OMP_VERSION=19.8.4
ARG CRUSH_VERSION=1.1.0
RUN for version in "$CLAUDE_VERSION" "$CODEX_VERSION" "$OPENCODE_VERSION" "$OH_MY_OPENCODE_VERSION" \
        "$KILO_VERSION" "$PI_VERSION" "$OMP_VERSION" "$CRUSH_VERSION"; do \
        echo "$version" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$' || exit 1; \
    done \
    && npm install -g \
        "@anthropic-ai/claude-code@$CLAUDE_VERSION" \
        "@openai/codex@$CODEX_VERSION" \
        "opencode-ai@$OPENCODE_VERSION" \
        "oh-my-opencode@$OH_MY_OPENCODE_VERSION" \
        "@kilocode/cli@$KILO_VERSION" \
        "@mariozechner/pi-coding-agent@$PI_VERSION" \
        "@oh-my-pi/pi-coding-agent@$OMP_VERSION" \
        "@charmland/crush@$CRUSH_VERSION" \
    && npm cache clean --force
ENV HOME=/home/bench CODEX_HOME=/home/bench/.codex XDG_CONFIG_HOME=/home/bench/.config \
    XDG_CACHE_HOME=/home/bench/.cache DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
    GOPROXY=off GOFLAGS=-mod=vendor GOTOOLCHAIN=local PIP_NO_INDEX=1 npm_config_offline=true \
    PYTHONDONTWRITEBYTECODE=1 HARNESS_SHIM_LOG_DIR=/home/bench/evidence
COPY runner/shim/ /opt/harness-shim/bin/
ENV PATH=/opt/harness-shim/bin:/usr/local/go/bin:${PATH}
USER bench
WORKDIR /home/bench
RUN test -x /usr/local/bin/bun \
    && mkdir -p "$CODEX_HOME" "$XDG_CACHE_HOME" work "$HARNESS_SHIM_LOG_DIR" \
        "$XDG_CONFIG_HOME/opencode" "$XDG_CONFIG_HOME/kilo" \
        .local/share/opencode .local/share/kilo .local/share/crush .pi/agent \
    && chmod 300 "$HARNESS_SHIM_LOG_DIR"
LABEL harness.claude=$CLAUDE_VERSION harness.codex=$CODEX_VERSION \
    harness.opencode=$OPENCODE_VERSION harness.oh-my-opencode=$OH_MY_OPENCODE_VERSION \
    harness.kilo=$KILO_VERSION harness.pi=$PI_VERSION harness.omp=$OMP_VERSION harness.crush=$CRUSH_VERSION
