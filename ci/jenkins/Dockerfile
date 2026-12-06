# Jenkins for gonogo-agents: LTS + Docker CLI (builds via the host's Docker socket),
# kubectl (deploys to the kind cluster) and Python (eval baseline check).
FROM jenkins/jenkins:2.580.2-lts-jdk21

USER root
ARG KUBECTL_VERSION=v1.31.0
# Some networks cannot reach the deb.debian.org redirector; override with
# DEBIAN_MIRROR=ftp.debian.org (see docker-compose.yml).
ARG DEBIAN_MIRROR=deb.debian.org
RUN sed -i -e "s|http://deb.debian.org/debian-security|http://security.debian.org/debian-security|" \
      -e "s|http://deb.debian.org/debian\$|http://${DEBIAN_MIRROR}/debian|" \
      /etc/apt/sources.list.d/debian.sources \
 && apt-get -o Acquire::Retries=5 update \
 && apt-get -o Acquire::Retries=5 install -y --no-install-recommends \
      docker.io docker-cli docker-buildx python3 curl ca-certificates \
 && curl -fsSLo /usr/local/bin/kubectl \
      "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" \
 && chmod +x /usr/local/bin/kubectl \
 && rm -rf /var/lib/apt/lists/*
# BuildKit shares the host daemon's build cache, so layers already built there (by hand or by
# an earlier run) are reused instead of downloading every Python package again.
ENV DOCKER_BUILDKIT=1

USER jenkins
COPY plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
