FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive \
    TZ=UTC

RUN apt-get update && apt-get install -y --no-install-recommends \
    openssh-client \
    git curl nano vim rsync jq ca-certificates iputils-ping \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user that matches common UID
RUN useradd -ms /bin/bash -u 1000 dev
USER dev
WORKDIR /workspace

# Helper entrypoint to set SSH perms & known_hosts
COPY docker/ops-entrypoint.sh /ops-entrypoint.sh
RUN chmod +x /ops-entrypoint.sh

ENTRYPOINT ["/ops-entrypoint.sh"]
CMD ["bash"]
