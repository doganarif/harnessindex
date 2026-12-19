# Build from repository root. Supply immutable CLI versions at build time.
FROM golang:1.24-bookworm AS go
FROM node:22-bookworm
COPY --from=go /usr/local/go /usr/local/go
ARG CLAUDE_VERSION
ARG CODEX_VERSION
RUN apt-get update && apt-get install -y --no-install-recommends python3 git bash coreutils build-essential \
    && rm -rf /var/lib/apt/lists/* \
    && usermod -l bench -d /home/bench -m node && groupmod -n bench node \
    && test "$(id -u bench)" = 1000 \
    && for version in "$CLAUDE_VERSION" "$CODEX_VERSION"; do echo "$version" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$' || exit 1; done \
    && npm install -g "@anthropic-ai/claude-code@$CLAUDE_VERSION" "@openai/codex@$CODEX_VERSION" \
    && npm cache clean --force
ENV HOME=/home/bench CODEX_HOME=/home/bench/.codex XDG_CONFIG_HOME=/home/bench/.config \
    XDG_CACHE_HOME=/home/bench/.cache DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
    GOPROXY=off GOFLAGS=-mod=vendor GOTOOLCHAIN=local PIP_NO_INDEX=1 npm_config_offline=true \
    PYTHONDONTWRITEBYTECODE=1 HARNESS_SHIM_LOG_DIR=/home/bench/evidence
COPY runner/shim/ /opt/harness-shim/bin/
ENV PATH=/opt/harness-shim/bin:/usr/local/go/bin:${PATH}
USER bench
WORKDIR /home/bench
RUN mkdir -p "$CODEX_HOME" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" work "$HARNESS_SHIM_LOG_DIR" \
    && chmod 300 "$HARNESS_SHIM_LOG_DIR"
LABEL harness.claude=$CLAUDE_VERSION harness.codex=$CODEX_VERSION
